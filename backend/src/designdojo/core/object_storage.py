"""Diagram attachment storage: local disk in dev, S3-compatible (OCI) in cloud.

Zero new dependencies: the AWS SigV4 signer below is pure stdlib, and the S3 backend
rides the `httpx` client the backend already ships. Keys are opaque and always scoped
under ``sessions/<session_id>/<attachment_id>`` so one session's purge can never touch
another session's bytes.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import re
import tempfile
import urllib.parse
import uuid
import xml.etree.ElementTree as ET  # noqa: N814 - conventional alias
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import httpx

if TYPE_CHECKING:
    from designdojo.config import Settings

DEFAULT_MAX_BYTES = 4_194_304
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
ATTACHMENT_ID_RE = re.compile(r"^[a-f0-9]{32}\.(png|jpg|webp)$")

_MEDIA_TYPES: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
}

_SESSION_ID_FORBIDDEN = ("/", "\\", "..")


class InvalidImageError(ValueError):
    """Raised when uploaded bytes are not a supported PNG, JPEG or WebP image."""


class ImageTooLargeError(ValueError):
    """Raised when an upload exceeds the configured byte ceiling."""


# ---------------------------------------------------------------------------
# Image validation
# ---------------------------------------------------------------------------


def validate_image_bytes(
    data: bytes,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> tuple[str, str]:
    """Returns ``(media_type, extension)`` for supported image bytes.

    The magic-number check is the only trust boundary: browsers already set the MIME
    type, and an attacker controls it. Raises :class:`InvalidImageError` for empty or
    unrecognized bytes and :class:`ImageTooLargeError` past ``max_bytes``.
    """
    if not data:
        raise InvalidImageError("The uploaded file is empty.")
    if len(data) > max_bytes:
        raise ImageTooLargeError(
            f"Images must be at most {max_bytes} bytes."
        )
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    raise InvalidImageError("Only PNG, JPEG and WebP images are supported.")


# ---------------------------------------------------------------------------
# Key & identifier helpers
# ---------------------------------------------------------------------------


def validate_session_id(session_id: str) -> str:
    """Rejects session ids that could escape a storage prefix."""
    if not session_id or not session_id.strip():
        raise ValueError("session_id must not be empty.")
    if any(token in session_id for token in _SESSION_ID_FORBIDDEN):
        raise ValueError("session_id contains an illegal path sequence.")
    if any(ch.isspace() or ord(ch) < 32 for ch in session_id):
        raise ValueError("session_id contains whitespace or control characters.")
    return session_id


def validate_attachment_id(attachment_id: str) -> str:
    """Rejects attachment ids that don't look like ``<32 hex>.<png|jpg|webp>``."""
    if not isinstance(attachment_id, str) or not ATTACHMENT_ID_RE.fullmatch(attachment_id):
        raise ValueError("Invalid attachment id.")
    return attachment_id


def object_key_for(session_id: str, attachment_id: str) -> str:
    """Builds the canonical, session-scoped object key for one attachment."""
    return f"sessions/{validate_session_id(session_id)}/{validate_attachment_id(attachment_id)}"


def media_type_for_attachment_id(attachment_id: str) -> str:
    """Maps a validated attachment id's extension onto its media type."""
    ext = validate_attachment_id(attachment_id).rsplit(".", 1)[-1]
    return _MEDIA_TYPES[ext]


def sanitize_attachment_name(raw_name: str | None, ext: str) -> str:
    """Reduces a client-supplied filename to a safe display label."""
    fallback = f"diagram.{ext}"
    if not raw_name:
        return fallback
    decoded = urllib.parse.unquote(raw_name)
    basename = decoded.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in basename if ch.isprintable())
    cleaned = " ".join(cleaned.split())[:120].strip()
    return cleaned or fallback


def decode_image_data_url(
    data_url: str,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> tuple[bytes, str, str]:
    """Decodes ``data:image/...;base64,<payload>`` into ``(bytes, media_type, ext)``."""
    header, _, payload = data_url.partition(",")
    if not header.startswith("data:") or ";base64" not in header or not payload:
        raise InvalidImageError("Attachment must be a base64 image data URL.")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidImageError("Attachment payload is not valid base64.") from exc
    media_type, ext = validate_image_bytes(raw, max_bytes=max_bytes)
    return raw, media_type, ext


def new_attachment_id(ext: str) -> str:
    """Mints an unguessable ``<32 hex>.<ext>`` attachment id."""
    return f"{uuid.uuid4().hex}.{ext}"


# ---------------------------------------------------------------------------
# AWS Signature Version 4 (pure stdlib)
# ---------------------------------------------------------------------------


def _uri_encode(value: str, safe: str = "-_.~") -> str:
    return urllib.parse.quote(value, safe=safe)


def _canonical_query(query: str) -> str:
    pairs = urllib.parse.parse_qsl(query, keep_blank_values=True)
    encoded = sorted((_uri_encode(k), _uri_encode(v)) for k, v in pairs)
    return "&".join(f"{k}={v}" for k, v in encoded)


def _collapse(value: str) -> str:
    return " ".join(value.split())


def _signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = hmac.new(f"AWS4{secret_key}".encode(), date_stamp.encode(), hashlib.sha256).digest()
    k_region = hmac.new(k_date, region.encode(), hashlib.sha256).digest()
    k_service = hmac.new(k_region, service.encode(), hashlib.sha256).digest()
    return hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()


def _canonical_request(
    method: str,
    parsed: urllib.parse.SplitResult,
    headers: Mapping[str, str],
    signed_headers: str,
    payload_hash: str,
) -> str:
    canonical_uri = _uri_encode(parsed.path or "/", safe="/-_.~")
    return "\n".join(
        [
            method.upper(),
            canonical_uri,
            _canonical_query(parsed.query),
            "".join(f"{name}:{headers[name]}\n" for name in signed_headers.split(";")),
            signed_headers,
            payload_hash,
        ]
    )


def _string_to_sign(amz_date: str, scope: str, canonical_request: str) -> str:
    return "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )


def sign_s3_headers(
    method: str,
    url: str,
    headers: dict[str, str] | None,
    payload_hash: str,
    access_key: str,
    secret_key: str,
    region: str,
    service: str = "s3",
    now: datetime | None = None,
) -> dict[str, str]:
    """Returns the SigV4 headers (``x-amz-date``, content hash, ``Authorization``)."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = moment.strftime("%Y%m%d")
    parsed = urllib.parse.urlsplit(url)

    merged: dict[str, str] = {"host": parsed.netloc}
    for name, value in (headers or {}).items():
        merged[name.lower()] = value
    merged["x-amz-content-sha256"] = payload_hash
    merged["x-amz-date"] = amz_date
    normalized = {name: _collapse(str(value)) for name, value in merged.items()}

    signed_headers = ";".join(sorted(normalized))
    canonical = _canonical_request(
        method, parsed, normalized, signed_headers, payload_hash
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = _string_to_sign(amz_date, scope, canonical)
    signature = hmac.new(
        _signing_key(secret_key, date_stamp, region, service),
        string_to_sign.encode(),
        hashlib.sha256,
    ).hexdigest()

    out: dict[str, str] = {}
    for name, value in (headers or {}).items():
        if name.lower() not in ("host", "x-amz-date", "x-amz-content-sha256", "authorization"):
            out[name] = value
    out["x-amz-date"] = amz_date
    out["x-amz-content-sha256"] = payload_hash
    out["Authorization"] = (
        "AWS4-HMAC-SHA256 "
        f"Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )
    return out


def presign_s3_get_url(
    endpoint: str,
    bucket: str,
    object_key: str,
    access_key: str,
    secret_key: str,
    region: str,
    ttl_seconds: int = 300,
    now: datetime | None = None,
    service: str = "s3",
) -> str:
    """Builds a path-style presigned GET URL for one object."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    amz_date = moment.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = moment.strftime("%Y%m%d")
    scope = f"{date_stamp}/{region}/{service}/aws4_request"

    base = f"{endpoint.rstrip('/')}/{bucket}/{object_key.lstrip('/')}"
    parsed = urllib.parse.urlsplit(base)

    query_params: dict[str, str] = {
        "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
        "X-Amz-Credential": f"{access_key}/{scope}",
        "X-Amz-Date": amz_date,
        "X-Amz-Expires": str(max(1, int(ttl_seconds))),
        "X-Amz-SignedHeaders": "host",
    }
    canonical_query = "&".join(
        f"{k}={v}"
        for k, v in sorted(
            (_uri_encode(name), _uri_encode(value)) for name, value in query_params.items()
        )
    )
    canonical_uri = _uri_encode(parsed.path or "/", safe="/-_.~")
    canonical_request = "\n".join(
        [
            "GET",
            canonical_uri,
            canonical_query,
            f"host:{parsed.netloc}\n",
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = _string_to_sign(amz_date, scope, canonical_request)
    signature = hmac.new(
        _signing_key(secret_key, date_stamp, region, service),
        string_to_sign.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{parsed.scheme}://{parsed.netloc}{canonical_uri}?{canonical_query}&X-Amz-Signature={signature}"


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------


class ObjectStorage(Protocol):
    """Minimal blob store: put, get, purge a prefix, presign a read."""

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None: ...

    def get_bytes(self, key: str) -> bytes | None: ...

    def delete_prefix(self, prefix: str) -> int: ...

    def presign_get(self, key: str, ttl_seconds: int = 300) -> str | None: ...


class LocalObjectStorage:
    """Filesystem-backed store rooted at one directory (development default)."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir)
        self._root = self.root_dir.resolve()

    def _resolve(self, rel: str) -> Path:
        if not rel or rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", rel):
            raise ValueError("Object key must be a relative path.")
        parts = rel.replace("\\", "/").split("/")
        clean = [part for part in parts if part not in ("", ".")]
        if not clean or any(part == ".." for part in clean):
            raise ValueError("Object key escapes the storage root.")
        target = (self._root / Path(*clean)).resolve()
        if not target.is_relative_to(self._root):
            raise ValueError("Object key escapes the storage root.")
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        """Atomically writes one object (temp file + ``os.replace``)."""
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(  # noqa: SIM115 - closed via replace
            dir=target.parent, delete=False, suffix=".part"
        )
        try:
            with handle:
                handle.write(data)
            os.replace(handle.name, target)
        except BaseException:
            Path(handle.name).unlink(missing_ok=True)
            raise

    def get_bytes(self, key: str) -> bytes | None:
        """Returns the stored bytes, or ``None`` when the object is absent."""
        try:
            target = self._resolve(key)
        except ValueError:
            return None
        if not target.is_file():
            return None
        return target.read_bytes()

    def delete_prefix(self, prefix: str) -> int:
        """Deletes every object under ``prefix`` and prunes the emptied directories."""
        try:
            target = self._resolve(prefix)
        except ValueError:
            return 0
        deleted = 0
        if target.is_file():
            target.unlink()
            deleted = 1
            parent = target.parent
        elif target.is_dir():
            for path in sorted(target.rglob("*"), reverse=True):
                if path.is_file():
                    path.unlink()
                    deleted += 1
                elif path.is_dir():
                    try:
                        path.rmdir()
                    except OSError:
                        pass
            try:
                target.rmdir()
            except OSError:
                pass
            parent = target.parent
        else:
            return 0

        while parent != self._root and parent.is_relative_to(self._root):
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
        return deleted

    def presign_get(self, key: str, ttl_seconds: int = 300) -> str | None:
        """Local storage serves through the API, so there is nothing to presign."""
        return None


class S3CompatibleObjectStorage:
    """Path-style S3 backend usable against OCI Object Storage's S3 compatibility."""

    def __init__(
        self,
        endpoint: str,
        bucket: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.bucket = bucket
        self.region = region
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self._client = client or httpx.Client(timeout=timeout_seconds)

    def _url(self, key: str = "") -> str:
        clean = key.lstrip("/")
        suffix = f"/{clean}" if clean else ""
        return f"{self.endpoint}/{self.bucket}{suffix}"

    def _signed(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        payload_hash: str = EMPTY_SHA256,
    ) -> dict[str, str]:
        return sign_s3_headers(
            method,
            url,
            headers,
            payload_hash,
            self.access_key_id,
            self.secret_access_key,
            self.region,
        )

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        url = self._url(key)
        payload_hash = hashlib.sha256(data).hexdigest()
        signed = self._signed(
            "PUT",
            url,
            headers={"Content-Type": content_type},
            payload_hash=payload_hash,
        )
        response = self._client.put(url, content=data, headers=signed)
        response.raise_for_status()

    def get_bytes(self, key: str) -> bytes | None:
        url = self._url(key)
        response = self._client.get(url, headers=self._signed("GET", url))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.content

    def delete_prefix(self, prefix: str) -> int:
        """Lists every key under ``prefix`` (paginated) and deletes them one by one."""
        deleted = 0
        continuation: str | None = None
        while True:
            params = {"list-type": "2", "prefix": prefix}
            if continuation:
                params["continuation-token"] = continuation
            url = f"{self._url()}?{urllib.parse.urlencode(params)}"
            response = self._client.get(url, headers=self._signed("GET", url))
            response.raise_for_status()
            root = ET.fromstring(response.text)
            keys = [
                elem.text or ""
                for elem in root.iter()
                if elem.tag == "Key" or elem.tag.endswith("}Key")
            ]
            truncated = False
            next_token: str | None = None
            for elem in root.iter():
                local = elem.tag.rsplit("}", 1)[-1]
                if local == "IsTruncated":
                    truncated = (elem.text or "").strip().lower() == "true"
                elif local == "NextContinuationToken":
                    next_token = (elem.text or "").strip() or None

            for key in filter(None, keys):
                del_url = self._url(key)
                resp = self._client.delete(del_url, headers=self._signed("DELETE", del_url))
                if resp.status_code == 404:
                    continue
                resp.raise_for_status()
                deleted += 1

            if not truncated or not next_token:
                break
            continuation = next_token
        return deleted

    def presign_get(self, key: str, ttl_seconds: int = 300) -> str | None:
        return presign_s3_get_url(
            self.endpoint,
            self.bucket,
            key,
            self.access_key_id,
            self.secret_access_key,
            self.region,
            ttl_seconds=ttl_seconds,
        )


_REQUIRED_OCI_SETTINGS: tuple[tuple[str, str], ...] = (
    ("object_storage_endpoint", "OBJECT_STORAGE_ENDPOINT"),
    ("object_storage_region", "OBJECT_STORAGE_REGION"),
    ("object_storage_bucket", "OBJECT_STORAGE_BUCKET"),
    ("object_storage_access_key_id", "OBJECT_STORAGE_ACCESS_KEY_ID"),
    ("object_storage_secret_access_key", "OBJECT_STORAGE_SECRET_ACCESS_KEY"),
)


def get_object_storage(cfg: Settings) -> ObjectStorage:
    """Builds the configured backend, failing loud when OCI settings are incomplete."""
    if cfg.object_storage_provider == "oci_s3":
        missing = [
            env_name
            for attr, env_name in _REQUIRED_OCI_SETTINGS
            if not str(getattr(cfg, attr, "") or "").strip()
        ]
        if missing:
            raise RuntimeError(
                "OBJECT_STORAGE_PROVIDER=oci_s3 requires: " + ", ".join(missing)
            )
        return S3CompatibleObjectStorage(
            endpoint=str(cfg.object_storage_endpoint).strip(),
            bucket=str(cfg.object_storage_bucket).strip(),
            region=str(cfg.object_storage_region).strip(),
            access_key_id=str(cfg.object_storage_access_key_id).strip(),
            secret_access_key=str(cfg.object_storage_secret_access_key).strip(),
        )
    return LocalObjectStorage(Path(cfg.object_storage_local_dir))
