# Portable object storage and private file registry

HIJAZ ONE exposes a provider-neutral \x60ObjectStorage\x60 contract in \x60app/storage.py\x60:

- \x60LocalFilesystemObjectStorage\x60 for local development and deterministic tests.
- \x60S3CompatibleObjectStorage\x60 for AWS S3 and compatible APIs such as MinIO or Cloudflare R2 when explicitly configured.

## Explicit provider and scanner setup

The S3 adapter accepts an injected boto3-compatible client. Importing the core application does not create a cloud client, read storage credentials, or make a network request. The optional factory requires the isolated \x60requirements-storage.txt\x60 dependency and explicit owner-supplied configuration.

The API accepts a storage implementation only through the host-injected \x60app.state.object_storage\x60 seam. If it is absent or invalid, file endpoints return HTTP 503. No provider, bucket, endpoint, credential, or cloud account is configured by this change.

A trusted host may also inject a \x60ContentScanner\x60 through \x60app.state.file_scanner\x60. There is no scanner implementation bundled or enabled by default. Missing, failing, or unavailable scanners leave files quarantined. A client-supplied scan status is never accepted.

## File API and ownership rules

- \x60POST /api/v1/me/files?filename=...\x60 accepts a bounded raw request body; an optional \x60organization_id\x60 scopes the metadata to an organization.
- The upload limit is 25 MiB. Content-Length is checked before streaming when present, and streamed bytes are bounded independently.
- Supported detected formats are PDF, PNG, JPEG, GIF, WebP and UTF-8 plain text. Detection uses content signatures/decoding, not the request Content-Type. Active HTML/SVG and archive formats are not accepted as media types.
- Object keys are opaque random identifiers and are never returned by the API. The original filename is metadata only; separators and control characters are rejected.
- The owner is the only user who can list, inspect, download or delete an object. Organization-scoped uploads additionally require current membership. Membership is also enforced by a composite database foreign key; organization membership does not imply file sharing.
- No API supports sharing or public access. Cross-user access returns the same 404 as a missing file.
- Files are downloadable only after an injected trusted scanner returns \x60clean\x60. Missing or failing scanners produce \x60quarantined\x60; infected results produce \x60rejected\x60 and the adapter is asked to delete the object.
- Downloads use attachment disposition, \x60nosniff\x60, private/no-store caching and restrictive content security headers.
- Delete is retryable: metadata first enters \x60delete_pending\x60, immediately denying downloads. The storage delete is retried on subsequent owner DELETE calls; only then is metadata marked \x60deleted\x60. A failed provider delete never re-enables reads.

Migration \x600051_stored_objects\x60 stores owner/scope, opaque key, sanitized filename, detected media type, byte size, SHA-256, scan status and lifecycle timestamps. Audit events record only allowlisted media type, size, scan state and scope; they do not contain the filename, object key, file bytes or credentials.

## Adapter and database security

- Object keys reject absolute paths, empty/dot segments, backslashes, NUL bytes and keys over 1,024 UTF-8 bytes.
- Adapters enforce bounded payload sizes (default 25 MiB; adapter hard maximum 1 GiB). The API has a stricter 25 MiB limit.
- Content types reject CR/LF. The detected media type is stored as metadata, but this is not a malware scan.
- Local writes are atomic and resolved symlink escapes are rejected. Local storage is not a multi-host shared store and has no encryption-at-rest guarantee.
- S3 provider failures propagate; only recognized not-found responses make \x60exists()\x60 return false.
- Organization-scoped metadata has a composite foreign key to \x60memberships(user_id, organization_id)\x60, preventing a non-member from registering an organization object even if application checks are bypassed.

## Remaining release gates

This is a secure upload/metadata foundation, not a complete document-management system. Before business verticals rely on it, still implement and verify:

- A real malware-scanning provider and operational quarantine review/expiry policy.
- Owner-configured encryption-at-rest/KMS and S3 bucket policy, versioning and lifecycle.
- Per-user/per-tenant upload rate and quota controls, archive/decompression limits and content-specific parsers.
- Explicit business-resource attachment authorization (project, BOQ, property, course, workforce request) and controlled sharing.
- Retention/legal-hold policies, background cleanup of abandoned \x60delete_pending\x60 records, backup/restore and independent-host rehearsal.
- Disposable S3-compatible integration tests and a security review of the chosen host/provider.

No bucket, cloud account, credential, external service, or Hatchable resource was configured or contacted. No Hatchable rows or media were exported, copied or modified.
