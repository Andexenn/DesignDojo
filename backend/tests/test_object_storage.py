"""Workstream B: OCI S3-compatible diagram storage, SigV4 signing and upload routes."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.parse
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from designdojo.config import Settings
from designdojo.core.auth import create_access_token
from designdojo.core.dependencies import (
    get_checkpointer,
    get_interview_service,
    get_settings,
    get_trace_store,
)
from designdojo.core.object_storage import (
    ATTACHMENT_ID_RE,
    ImageTooLargeError,
    InvalidImageError,
    LocalObjectStorage,
    S3CompatibleObjectStorage,
    decode_image_data_url,
    get_object_storage,
    media_type_for_attachment_id,
    object_key_for,
    presign_s3_get_url,
    sanitize_attachment_name,
    sign_s3_headers,
    validate_attachment_id,
    validate_image_bytes,
    validate_session_id,
)
from designdojo.core.rate_limiter import free_tier_rate_limiter
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.main import create_app
from designdojo.observability.store import LocalTraceStore
from designdojo.services.interview_service import InterviewService
from fastapi.testclient import TestClient

JWT_SECRET = "object-storage-test-secret"  # noqa: S105 - test-only signing secret

TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
TINY_PNG = "data:image/png;base64," + base64.b64encode(TINY_PNG_BYTES).decode()
TINY_JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 60
TINY_JPEG = "data:image/jpeg;base64," + base64.b64encode(TINY_JPEG_BYTES).decode()
TINY_WEBP_BYTES = b"RIFF" + (26).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"\x00" * 16
TINY_WEBP = "data:image/webp;base64," + base64.b64encode(TINY_WEBP_BYTES).decode()

FIXED_NOW = datetime(2026, 12, 7, 9, 30, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# SigV4
# ---------------------------------------------------------------------------


def test_sign_s3_headers_is_deterministic_and_well_formed() -> None:
    url = "https://ns.compat.objectstorage.ap-singapore-1.oraclecloud.com/dojo-uploads/a/b%20c.png"
    headers = {"Content-Type": "image/png", "X-Custom": "  a   b  "}
    payload_hash = hashlib.sha256(b"hello").hexdigest()

    first = sign_s3_headers(
        "PUT",
        url,
        headers,
        payload_hash,
        "AKIDEXAMPLE",
        "secret",
        "ap-singapore-1",
        now=FIXED_NOW,
    )
    second = sign_s3_headers(
        "PUT",
        url,
        headers,
        payload_hash,
        "AKIDEXAMPLE",
        "secret",
        "ap-singapore-1",
        now=FIXED_NOW,
    )
    assert first == second
    assert first["x-amz-date"] == "20261207T093000Z"
    assert first["x-amz-content-sha256"] == payload_hash
    # Collapsed whitespace outside of host, passed through for the caller.
    assert first["X-Custom"] == "  a   b  "
    assert headers.get("Authorization") is None

    authorization = first["Authorization"]
    assert authorization.startswith(
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/"
        "20261207/ap-singapore-1/s3/aws4_request, "
    )
    signed_headers = re.search(r"SignedHeaders=([^,]+)", authorization)
    assert signed_headers is not None
    # `host`, the payload hash and the date are always signed, lowercased and sorted.
    names = signed_headers.group(1).split(";")
    assert names == sorted(names)
    assert {"host", "x-amz-content-sha256", "x-amz-date"} <= set(names)
    assert re.search(r"Signature=[0-9a-f]{64}$", authorization)


def test_sign_s3_headers_canonical_query_and_header_handling() -> None:
    url = (
        "https://example.com/bucket?list-type=2&prefix=a/b&empty=&zeta=1&alpha=0"
    )
    body_hash = hashlib.sha256(b"").hexdigest()
    signed = sign_s3_headers(
        "GET",
        url,
        None,
        body_hash,
        "AKID",
        "SECRET",
        "us-east-1",
        now=FIXED_NOW,
    )

    # Recompute the signature by hand from the documented canonical form.
    canonical_uri = urllib.parse.quote("/bucket", safe="/-_.~")
    canonical_query = "alpha=0&empty=&list-type=2&prefix=a%2Fb&zeta=1"
    canonical_headers = (
        "host:example.com\n"
        f"x-amz-content-sha256:{body_hash}\n"
        "x-amz-date:20261207T093000Z\n"
    )
    canonical_request = "\n".join(
        [
            "GET",
            canonical_uri,
            canonical_query,
            canonical_headers,
            "host;x-amz-content-sha256;x-amz-date",
            body_hash,
        ]
    )
    scope = "20261207/us-east-1/s3/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            "20261207T093000Z",
            scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )

    def _hmac(key: bytes, msg: str) -> bytes:
        import hmac as _hmac_mod

        return _hmac_mod.new(key, msg.encode(), hashlib.sha256).digest()

    key = _hmac(b"AWS4SECRET", "20261207")
    key = _hmac(key, "us-east-1")
    key = _hmac(key, "s3")
    key = _hmac(key, "aws4_request")
    expected = _hmac(key, string_to_sign).hex()
    assert signed["Authorization"].endswith(f"Signature={expected}")


def test_presign_s3_get_url_is_path_style_and_deterministic() -> None:
    url = presign_s3_get_url(
        "https://ns.compat.objectstorage.ap-singapore-1.oraclecloud.com/",
        "dojo-uploads",
        "/sessions/sess-1/abc.png",
        "AKID",
        "SECRET",
        "ap-singapore-1",
        ttl_seconds=120,
        now=FIXED_NOW,
    )
    parsed = urllib.parse.urlsplit(url)
    # RFC 3986 percent-encode key & value, so the credential's slashes arrive escaped.
    params = urllib.parse.parse_qs(parsed.query)

    assert (
        f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        == "https://ns.compat.objectstorage.ap-singapore-1.oraclecloud.com"
        "/dojo-uploads/sessions/sess-1/abc.png"
    )
    assert "X-Amz-Credential=AKID%2F20261207%2Fap-singapore-1%2Fs3%2Faws4_request" in parsed.query
    assert params["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert params["X-Amz-Credential"] == [
        "AKID/20261207/ap-singapore-1/s3/aws4_request"
    ]
    assert params["X-Amz-Date"] == ["20261207T093000Z"]
    assert params["X-Amz-Expires"] == ["120"]
    assert params["X-Amz-SignedHeaders"] == ["host"]
    assert re.fullmatch(r"[0-9a-f]{64}", params["X-Amz-Signature"][0])

    again = presign_s3_get_url(
        "https://ns.compat.objectstorage.ap-singapore-1.oraclecloud.com",
        "dojo-uploads",
        "sessions/sess-1/abc.png",
        "AKID",
        "SECRET",
        "ap-singapore-1",
        ttl_seconds=120,
        now=FIXED_NOW,
    )
    assert again == url


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def test_validate_image_bytes_accepts_png_jpeg_and_webp() -> None:
    assert validate_image_bytes(TINY_PNG_BYTES) == ("image/png", "png")
    assert validate_image_bytes(TINY_JPEG_BYTES) == ("image/jpeg", "jpg")
    assert validate_image_bytes(TINY_WEBP_BYTES) == ("image/webp", "webp")


def test_validate_image_bytes_rejects_empty_invalid_and_oversized() -> None:
    with pytest.raises(InvalidImageError):
        validate_image_bytes(b"")
    with pytest.raises(InvalidImageError):
        validate_image_bytes(b"GIF89a" + b"\x00" * 32)
    with pytest.raises(InvalidImageError):
        validate_image_bytes(b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8)
    with pytest.raises(ImageTooLargeError):
        validate_image_bytes(TINY_PNG_BYTES, max_bytes=8)


def test_attachment_id_helpers_round_trip() -> None:
    attachment_id = f"{uuid.uuid4().hex}.webp"
    assert ATTACHMENT_ID_RE.fullmatch(attachment_id)
    assert validate_attachment_id(attachment_id) == attachment_id
    assert media_type_for_attachment_id(attachment_id) == "image/webp"
    assert object_key_for("sess-1", attachment_id) == f"sessions/sess-1/{attachment_id}"

    for bad in ("../../etc/passwd", "ABC.png", f"{uuid.uuid4().hex}.gif", ""):
        with pytest.raises(ValueError):
            validate_attachment_id(bad)
    for bad_session in ("", "..", "a/b", "a\\b", "a b", "a\tb"):
        with pytest.raises(ValueError):
            validate_session_id(bad_session)


def test_sanitize_attachment_name_strips_paths_and_controls() -> None:
    assert sanitize_attachment_name("whiteboard.png", "png") == "whiteboard.png"
    assert sanitize_attachment_name("..%2F..%2Fetc%2Fpasswd", "png") == "passwd"
    assert sanitize_attachment_name("..\\..\\windows\\evil.png", "png") == "evil.png"
    assert sanitize_attachment_name("  bad\x00name.png  ", "png") == "badname.png"
    assert sanitize_attachment_name(None, "jpg") == "diagram.jpg"
    assert sanitize_attachment_name("", "webp") == "diagram.webp"
    assert len(sanitize_attachment_name("x" * 400, "png")) == 120


def test_decode_image_data_url_validates_format_and_bytes() -> None:
    raw, media_type, ext = decode_image_data_url(TINY_JPEG)
    assert raw == TINY_JPEG_BYTES
    assert (media_type, ext) == ("image/jpeg", "jpg")

    with pytest.raises(InvalidImageError):
        decode_image_data_url("data:text/plain;base64,aGVsbG8=")
    with pytest.raises(InvalidImageError):
        decode_image_data_url("data:image/png;base64,@@not-base64@@")
    with pytest.raises(InvalidImageError):
        decode_image_data_url("data:image/png;base64,aGVsbG8=")  # valid b64, not an image
    with pytest.raises(ImageTooLargeError):
        decode_image_data_url(TINY_PNG, max_bytes=8)


# ---------------------------------------------------------------------------
# LocalObjectStorage
# ---------------------------------------------------------------------------


def test_local_storage_round_trip_and_prefix_purge(tmp_path: Path) -> None:
    store = LocalObjectStorage(tmp_path / "uploads")
    key = object_key_for("sess-1", f"{'a' * 32}.png")

    store.put_bytes(key, TINY_PNG_BYTES, "image/png")
    assert store.get_bytes(key) == TINY_PNG_BYTES
    assert store.presign_get(key) is None
    assert store.get_bytes("sessions/missing/none.png") is None

    store.put_bytes(object_key_for("sess-1", f"{'b' * 32}.webp"), TINY_WEBP_BYTES, "image/webp")
    store.put_bytes(object_key_for("sess-2", f"{'c' * 32}.png"), TINY_PNG_BYTES, "image/png")

    assert store.delete_prefix("sessions/sess-1/") == 2
    # The emptied session directory is pruned, the sibling session is untouched.
    assert not (tmp_path / "uploads" / "sessions" / "sess-1").exists()
    assert store.get_bytes(object_key_for("sess-2", f"{'c' * 32}.png")) == TINY_PNG_BYTES
    # Root itself is never removed.
    assert (tmp_path / "uploads").is_dir()
    assert store.delete_prefix("sessions/sess-1/") == 0


def test_local_storage_rejects_traversal_and_absolute_keys(tmp_path: Path) -> None:
    store = LocalObjectStorage(tmp_path / "uploads")
    for key in ("../escape.png", "sessions/../../escape.png", "a\\..\\..\\escape.png"):
        with pytest.raises(ValueError):
            store.put_bytes(key, b"x", "image/png")
    absolute = str(tmp_path / "elsewhere" / "x.png")
    with pytest.raises(ValueError):
        store.put_bytes(absolute, b"x", "image/png")
    # A rooted-but-relative key may not climb back out of the root either.
    with pytest.raises(ValueError):
        store.put_bytes("/../../escape.png", b"x", "image/png")
    assert not (tmp_path / "escape.png").exists()
    assert not (tmp_path / "uploads" / "escape.png").exists()
    assert store.get_bytes("../escape.png") is None
    assert store.delete_prefix("../escape") == 0


# ---------------------------------------------------------------------------
# S3CompatibleObjectStorage over httpx.MockTransport
# ---------------------------------------------------------------------------


def _s3(handler: object, **overrides: object) -> S3CompatibleObjectStorage:
    client = httpx.Client(transport=httpx.MockTransport(handler))  # type: ignore[arg-type]
    kwargs: dict[str, object] = {
        "endpoint": "https://ns.example.compat.objectstorage.ap-singapore-1.oraclecloud.com",
        "bucket": "dojo-uploads",
        "region": "ap-singapore-1",
        "access_key_id": "AKID",
        "secret_access_key": "SECRET",
    }
    kwargs.update(overrides)
    return S3CompatibleObjectStorage(client=client, **kwargs)  # type: ignore[arg-type]


def test_s3_put_get_and_missing_object() -> None:
    seen: list[tuple[str, str, dict[str, str]]] = []
    stored: dict[str, bytes] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), dict(request.headers)))
        assert request.headers["authorization"].startswith("AWS4-HMAC-SHA256 ")
        key = request.url.path.lstrip("/")
        if request.method == "PUT":
            stored[key] = request.content
            assert request.headers["content-type"] == "image/png"
            assert request.headers["x-amz-content-sha256"] == hashlib.sha256(
                request.content
            ).hexdigest()
            return httpx.Response(200)
        body = stored.get(key)
        return httpx.Response(200, content=body) if body else httpx.Response(404)

    store = _s3(handler)
    key = "dojo-uploads/sessions/sess-1/abc.png"
    store.put_bytes("sessions/sess-1/abc.png", TINY_PNG_BYTES, "image/png")

    assert seen[0][0] == "PUT"
    assert seen[0][1] == (
        "https://ns.example.compat.objectstorage.ap-singapore-1.oraclecloud.com/" + key
    )
    assert store.get_bytes("sessions/sess-1/abc.png") == TINY_PNG_BYTES
    assert store.get_bytes("sessions/sess-1/missing.png") is None


def test_s3_list_is_paginated_and_deletes_every_key() -> None:
    deleted: list[str] = []
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("AWS4-HMAC-SHA256 ")
        params = urllib.parse.parse_qs(request.url.query.decode())
        if request.method == "GET":
            calls.append(request.url.query.decode())
            assert params["list-type"] == ["2"]
            assert params["prefix"] == ["sessions/sess-1/"]
            if "continuation-token" not in params:
                body = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                    "<IsTruncated>true</IsTruncated>"
                    "<NextContinuationToken>page-2</NextContinuationToken>"
                    "<Contents><Key>sessions/sess-1/a.png</Key></Contents>"
                    "</ListBucketResult>"
                )
            else:
                assert params["continuation-token"] == ["page-2"]
                body = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                    "<IsTruncated>false</IsTruncated>"
                    "<Contents><Key>sessions/sess-1/b.webp</Key></Contents>"
                    "</ListBucketResult>"
                )
            return httpx.Response(200, text=body)
        deleted.append(request.url.path)
        if request.url.path.endswith("b.webp"):
            return httpx.Response(404)  # race: already gone, still not a failure
        return httpx.Response(204)

    store = _s3(handler)
    assert store.delete_prefix("sessions/sess-1/") == 1
    assert len(calls) == 2
    assert deleted == [
        "/dojo-uploads/sessions/sess-1/a.png",
        "/dojo-uploads/sessions/sess-1/b.webp",
    ]


def test_s3_presign_get_delegates_to_sigv4() -> None:
    store = _s3(lambda request: httpx.Response(500))
    url = store.presign_get("sessions/sess-1/abc.png", ttl_seconds=90)
    assert url is not None
    params = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert params["X-Amz-Expires"] == ["90"]
    assert params["X-Amz-SignedHeaders"] == ["host"]
    assert "X-Amz-Signature" in params


def test_get_object_storage_requires_complete_oci_config() -> None:
    cfg = Settings(
        _env_file=None,
        object_storage_provider="oci_s3",
        object_storage_endpoint="https://ns.example.com",
        object_storage_region="",
        object_storage_bucket="dojo-uploads",
        object_storage_access_key_id="AKID",
        object_storage_secret_access_key="",
    )
    with pytest.raises(RuntimeError) as excinfo:
        get_object_storage(cfg)
    message = str(excinfo.value)
    assert "OBJECT_STORAGE_REGION" in message
    assert "OBJECT_STORAGE_SECRET_ACCESS_KEY" in message

    complete = Settings(
        _env_file=None,
        object_storage_provider="oci_s3",
        object_storage_endpoint="https://ns.example.com",
        object_storage_region="ap-singapore-1",
        object_storage_bucket="dojo-uploads",
        object_storage_access_key_id="AKID",
        object_storage_secret_access_key="SECRET",
    )
    assert isinstance(get_object_storage(complete), S3CompatibleObjectStorage)


def test_get_object_storage_defaults_to_local_disk(tmp_path: Path) -> None:
    cfg = Settings(_env_file=None, object_storage_local_dir=str(tmp_path / "uploads"))
    store = get_object_storage(cfg)
    assert isinstance(store, LocalObjectStorage)
    assert store.root_dir == tmp_path / "uploads"


# ---------------------------------------------------------------------------
# FastAPI integration
# ---------------------------------------------------------------------------


def _local_config(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "deployment_mode": "local",
        "llm_provider": "mock",
        "jev_mode": "off",
        "object_storage_local_dir": str(tmp_path / "uploads"),
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _cloud_config(tmp_path: Path, **overrides: object) -> Settings:
    return _local_config(
        tmp_path,
        deployment_mode="cloud",
        auth_enabled=True,
        auth_jwt_secret=JWT_SECRET,
        free_tier_sessions_per_hour=1000,
        free_tier_turns_per_hour=1000,
        **overrides,
    )


def _client(tmp_path: Path, cfg: Settings) -> TestClient:
    chk = InterviewCheckpointer(db_path=str(tmp_path / "obj.db"))
    traces = LocalTraceStore(db_path=tmp_path / "traces.db")
    service = InterviewService(checkpointer=chk, trace_store=traces)
    app = create_app(custom_settings=cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_checkpointer] = lambda: chk
    app.dependency_overrides[get_interview_service] = lambda: service
    app.dependency_overrides[get_trace_store] = lambda: traces
    return TestClient(app)


def _start(client: TestClient, headers: dict[str, str] | None = None) -> dict:
    res = client.post(
        "/interview/start", json={"problem": "url-shortener"}, headers=headers or {}
    )
    assert res.status_code == 200, res.text
    return res.json()


def _user(user_id: str) -> dict[str, str]:
    token = create_access_token(user_id=user_id, secret=JWT_SECRET, ttl_seconds=900)
    return {"Authorization": f"Bearer {token}"}


def _upload(client: TestClient, session_id: str, **kwargs: object) -> httpx.Response:
    return client.post(
        f"/interview/{session_id}/attachments",
        content=TINY_PNG_BYTES,
        headers={"Content-Type": "image/png", **kwargs.get("headers", {})},  # type: ignore[dict-item]
        **{k: v for k, v in kwargs.items() if k != "headers"},
    )


@pytest.fixture()
def local_env(tmp_path: Path) -> TestClient:
    client = _client(tmp_path, _local_config(tmp_path))
    yield client
    client.close()


@pytest.fixture()
def cloud_env(tmp_path: Path) -> TestClient:
    free_tier_rate_limiter.reset()
    client = _client(tmp_path, _cloud_config(tmp_path))
    yield client
    client.close()
    free_tier_rate_limiter.reset()


def test_upload_then_download_round_trip(local_env: TestClient, tmp_path: Path) -> None:
    session_id = _start(local_env)["session_id"]

    up = _upload(
        local_env,
        session_id,
        headers={"X-Attachment-Name": "%2E%2E%2F%2E%2E%2Fwhiteboard.png"},
    )
    assert up.status_code == 201, up.text
    ref = up.json()
    assert ref["name"] == "whiteboard.png"
    assert ref["media_type"] == "image/png"
    assert ref["size_bytes"] == len(TINY_PNG_BYTES)
    assert ATTACHMENT_ID_RE.fullmatch(ref["attachment_id"])
    assert ref["object_key"] == f"sessions/{session_id}/{ref['attachment_id']}"
    assert (tmp_path / "uploads" / ref["object_key"]).read_bytes() == TINY_PNG_BYTES

    down = local_env.get(f"/interview/{session_id}/attachments/{ref['attachment_id']}")
    assert down.status_code == 200
    assert down.content == TINY_PNG_BYTES
    assert down.headers["content-type"] == "image/png"
    assert down.headers["cache-control"] == "private, no-store"
    assert "authorization" in down.headers["vary"].lower()
    assert down.headers["x-content-type-options"] == "nosniff"


def test_upload_rejects_bad_bytes_bad_id_and_missing_session(
    local_env: TestClient,
) -> None:
    session_id = _start(local_env)["session_id"]

    invalid = local_env.post(
        f"/interview/{session_id}/attachments",
        content=b"not an image at all",
        headers={"Content-Type": "image/png"},
    )
    assert invalid.status_code == 400

    empty = local_env.post(f"/interview/{session_id}/attachments", content=b"")
    assert empty.status_code == 400

    bad_id = local_env.get(f"/interview/{session_id}/attachments/..%2F..%2Fsecret.png")
    assert bad_id.status_code in (400, 404)

    wrong_shape = local_env.get(f"/interview/{session_id}/attachments/not-a-real-id.png")
    assert wrong_shape.status_code == 400

    missing = local_env.get(
        f"/interview/{session_id}/attachments/{'0' * 32}.png"
    )
    assert missing.status_code == 404

    # Local mode is single-tenant, so an unknown session is a plain 404 (cloud is 403).
    unknown_session = str(uuid.uuid4())
    assert _upload(local_env, unknown_session).status_code == 404


def test_upload_rejects_oversized_bodies(tmp_path: Path) -> None:
    client = _client(tmp_path, _local_config(tmp_path, object_storage_max_bytes=32))
    try:
        session_id = _start(client)["session_id"]

        # Declared length is rejected before the body is buffered.
        declared = _upload(client, session_id)
        assert declared.status_code == 413

        # A chunked body without Content-Length is still rejected after decoding.
        streamed = client.post(
            f"/interview/{session_id}/attachments",
            content=iter([TINY_PNG_BYTES]),
            headers={"Content-Type": "image/png"},
        )
        assert streamed.status_code == 413
    finally:
        client.close()


def test_attachments_are_owner_scoped_in_cloud(cloud_env: TestClient) -> None:
    session = _start(cloud_env, _user("user-a"))
    session_id = session["session_id"]
    ref = _upload(cloud_env, session_id, headers=_user("user-a")).json()

    path = f"/interview/{session_id}/attachments/{ref['attachment_id']}"
    assert cloud_env.get(path, headers=_user("user-b")).status_code == 403
    assert cloud_env.get(path).status_code == 403
    assert _upload(cloud_env, session_id, headers=_user("user-b")).status_code == 403
    assert cloud_env.get(path, headers=_user("user-a")).status_code == 200

    guest = _start(cloud_env)
    guest_headers = {"Authorization": f"Bearer {guest['guest_token']}"}
    other_guest = _start(cloud_env)
    other_headers = {"Authorization": f"Bearer {other_guest['guest_token']}"}
    guest_ref = _upload(cloud_env, guest["session_id"], headers=guest_headers).json()
    guest_path = f"/interview/{guest['session_id']}/attachments/{guest_ref['attachment_id']}"
    assert cloud_env.get(guest_path, headers=guest_headers).status_code == 200
    assert cloud_env.get(guest_path, headers=other_headers).status_code == 403


def test_share_token_reads_but_cannot_upload(cloud_env: TestClient) -> None:
    session_id = _start(cloud_env, _user("user-a"))["session_id"]
    ref = _upload(cloud_env, session_id, headers=_user("user-a")).json()
    share = cloud_env.post(f"/interview/{session_id}/share", headers=_user("user-a"))
    share_token = share.json()["share_token"]

    path = f"/interview/{session_id}/attachments/{ref['attachment_id']}"
    assert cloud_env.get(path).status_code == 403
    ok = cloud_env.get(f"{path}?share_token={share_token}")
    assert ok.status_code == 200
    assert ok.content == TINY_PNG_BYTES

    denied = cloud_env.post(
        f"/interview/{session_id}/attachments?share_token={share_token}",
        content=TINY_PNG_BYTES,
        headers={"Content-Type": "image/png"},
    )
    assert denied.status_code == 403


def test_inline_data_url_is_materialized_on_turn(local_env: TestClient) -> None:
    session_id = _start(local_env)["session_id"]
    res = local_env.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "Here is my diagram.",
            "attachments": [
                {"name": "diagram.png", "media_type": "image/png", "data_url": TINY_JPEG}
            ],
        },
    )
    assert res.status_code == 200, res.text
    candidate = [m for m in res.json()["state"]["messages"] if m["sender"] == "candidate"][-1]
    ref = candidate["attachments"][0]
    assert ref["media_type"] == "image/jpeg"
    assert ref["attachment_id"].endswith(".jpg")
    assert "data_url" not in ref

    download = local_env.get(f"/interview/{session_id}/attachments/{ref['attachment_id']}")
    assert download.status_code == 200
    assert download.content == TINY_JPEG_BYTES


def test_inline_data_url_is_materialized_on_stream(local_env: TestClient) -> None:
    session_id = _start(local_env)["session_id"]
    res = local_env.post(
        f"/interview/{session_id}/turns/stream",
        json={
            "session_id": session_id,
            "user_message": "Streaming with a diagram.",
            "attachments": [
                {"name": "diagram.webp", "media_type": "image/webp", "data_url": TINY_WEBP}
            ],
        },
    )
    assert res.status_code == 200, res.text
    assert "event: done" in res.text
    done = [
        json.loads(line[len("data: ") :])
        for line in res.text.splitlines()
        if line.startswith("data: ") and '"speaker"' in line
    ][-1]
    candidate = [m for m in done["state"]["messages"] if m["sender"] == "candidate"][-1]
    ref = candidate["attachments"][0]
    assert ref["media_type"] == "image/webp"
    assert ref["size_bytes"] == len(TINY_WEBP_BYTES)
    assert (
        local_env.get(f"/interview/{session_id}/attachments/{ref['attachment_id']}").content
        == TINY_WEBP_BYTES
    )


def test_oversized_inline_data_url_is_rejected(tmp_path: Path) -> None:
    client = _client(tmp_path, _local_config(tmp_path, object_storage_max_bytes=8))
    try:
        session_id = _start(client)["session_id"]
        res = client.post(
            "/interview/turn",
            json={
                "session_id": session_id,
                "user_message": "Too big.",
                "attachments": [
                    {"name": "big.png", "media_type": "image/png", "data_url": TINY_PNG}
                ],
            },
        )
        assert res.status_code == 413, res.text
    finally:
        client.close()


def test_preuploaded_attachment_id_drives_a_turn(local_env: TestClient) -> None:
    session_id = _start(local_env)["session_id"]
    ref = _upload(local_env, session_id, headers={"X-Attachment-Name": "pre.png"}).json()

    res = local_env.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "Using the pre-uploaded diagram.",
            "attachments": [
                {
                    "name": ref["name"],
                    "media_type": ref["media_type"],
                    "attachment_id": ref["attachment_id"],
                }
            ],
        },
    )
    assert res.status_code == 200, res.text
    candidate = [m for m in res.json()["state"]["messages"] if m["sender"] == "candidate"][-1]
    stored = candidate["attachments"][0]
    assert stored["attachment_id"] == ref["attachment_id"]
    assert stored["object_key"] == ref["object_key"]
    assert stored["size_bytes"] == len(TINY_PNG_BYTES)

    forged = local_env.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": "Forged id.",
            "attachments": [
                {
                    "name": "x.png",
                    "media_type": "image/png",
                    "attachment_id": "../escape.png",
                }
            ],
        },
    )
    assert forged.status_code == 400


def test_delete_session_purges_stored_attachments(
    local_env: TestClient, tmp_path: Path
) -> None:
    session_id = _start(local_env)["session_id"]
    ref = _upload(local_env, session_id).json()
    stored = tmp_path / "uploads" / ref["object_key"]
    assert stored.is_file()

    deleted = local_env.delete(f"/interview/{session_id}")
    assert deleted.status_code == 200, deleted.text
    assert not stored.exists()
    assert not (tmp_path / "uploads" / "sessions" / session_id).exists()
