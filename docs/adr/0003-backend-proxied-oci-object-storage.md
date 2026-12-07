# ADR 0003 — Proxy diagram uploads through the backend to OCI Object Storage

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [Data and Storage](../architecture/DATA_AND_STORAGE.md),
  [Security and Quotas](../architecture/SECURITY_AND_QUOTAS.md)

## Context

Candidates attach one architecture diagram per turn (PNG, JPEG or WebP). In cloud mode the bytes
should not live on the container's disk, and they should be readable only by the session's owner.
The obvious S3 pattern is a browser-direct `PUT` to a presigned URL, which keeps large bodies off
the API process.

That pattern depends on bucket CORS rules that allow a cross-origin `PUT` with the signed headers.
OCI Object Storage buckets do not support arbitrary custom CORS headers, so a presigned `PUT`
from the browser is unreliable and, where it does work, leaks the validation decision to the
client: the browser controls the declared content type, and an attacker controls the presigned
URL for its whole TTL. It would also require a signing library (botocore/boto3) in the Python
image, changing the locked dependency set.

## Decision

**Stream raw bytes through the backend** to the S3-compatible bucket.

- The browser sends the image as the request body to
  `POST /interview/{session_id}/attachments` with `Content-Type` and an
  `X-Attachment-Name` header (URL-encoded client filename, sanitized to a 120-character display
  label). The route is owner-checked first and returns `404` if the session does not exist.
- The route enforces `OBJECT_STORAGE_MAX_BYTES` (default `4_194_304`) twice: a `Content-Length`
  pre-check and the length check inside `validate_image_bytes()`, both mapped to `413` (`400` for
  the empty-body case).
- `validate_image_bytes()` is the **only** trust boundary, and it is a magic-number check:
  `\x89PNG\r\n\x1a\n`, `\xff\xd8\xff`, or `RIFF…` with `WEBP` at bytes 8–12. A mismatch is `400`;
  the declared content type is discarded and the stored `Content-Type` is derived from the detected
  format.
- Keys are minted server-side and always **prefix-isolated**:
  `sessions/<session_id>/<uuid4 hex>.<ext>`. `validate_session_id()` rejects `/`, `\`, `..`,
  whitespace and control characters, and `ATTACHMENT_ID_RE` pins ids to `<32 hex>.<png|jpg|webp>`,
  so one session's purge can never touch another's bytes.
- `S3CompatibleObjectStorage` (`core/object_storage.py`) speaks path-style S3 over the existing
  `httpx` client, signing requests with a **pure-stdlib AWS SigV4** implementation
  (`sign_s3_headers`, `presign_s3_get_url`). No new Python dependency is introduced, so
  `uv sync --frozen` and the lockfile stay intact. Reads are streamed back through the
  authenticated download route (`GET /interview/{id}/attachments/{attachment_id}`) rather than
  handed out as public URLs; the local backend's `presign_get()` returns `None` by design.
- `get_object_storage()` fails loudly when `oci_s3` is selected with a blank endpoint, region,
  bucket, key id or secret, instead of silently degrading to local disk.

## Consequences

**Positive**

- The trust boundary sits in one function on the server; a client cannot smuggle a non-image or an
  oversized payload past it.
- No CORS dependency on the object store, and the store's credentials never reach the browser.
- Zero new runtime dependencies and no change to the lockfile or image size.
- Objects are opaque, session-scoped keys, and deletion is prefix-scoped
  (`delete_prefix("sessions/<id>")`, paginated on S3).

**Negative / costs**

- Upload bandwidth and memory pass through the API process: a 4 MiB body per turn is buffered by
  FastAPI, and Caddy's `request_body { max_size 6MB }` ceiling sits just above it.
- The backend must be able to reach the bucket, which means egress and an S3-compatible endpoint
  per region (`https://<namespace>.compat.objectstorage.<region>.oraclecloud.com`).
- Presigned reads exist in the code for a possible future direct-download path but are unused;
  every view costs an API round trip.
- Large diagrams must be compressed client-side (the composer already caps at 4 MiB before upload).
