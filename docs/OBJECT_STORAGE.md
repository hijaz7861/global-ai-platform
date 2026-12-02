# Portable object storage and private file registry

HIJAZ ONE exposes a provider-neutral `ObjectStorage` contract in `app/storage.py`:

- `LocalFilesystemObjectStorage` for local development and deterministic tests.
- `S3CompatibleObjectStorage` for AWS S3 and compatible APIs such as MinIO or Cloudflare R2 when explicitly configured.

## Explicit provider and scanner setup

The S3 adapter accepts an injected boto3-compatible client. Importing the core application does not create a cloud client, read storage credentials, or make a network request. The optional factory requires the isolated `requirements-storage.txt` dependency and explicit owner-supplied configuration.

The API accepts a storage implementation only through the host-injected `app.state.object_storage` seam. If it is absent or invalid, file endpoints return HTTP 503. No provider, bucket, endpoint, credential, or cloud account is configured by this change.

A trusted host may also inject a `ContentScanner` through `app.state.file_scanner`. There is no scanner implementation bundled or enabled by default. Missing, failing, or unavailable scanners leave files quarantined. A client-supplied scan status is never accepted.

## File API and ownership rules

- `POST /api/v1/me/files?filename=...` accepts a bounded raw request body; an optional `organization_id` scopes the metadata to an organization.
- The upload limit is 25 MiB. Content-Length is checked before streaming when present, and streamed bytes are bounded independently.
- Supported detected formats are PDF, PNG, JPEG, GIF, WebP and UTF-8 plain text. Detection uses content signatures/decoding, not the request Content-Type. Active HTML/SVG and archive formats are not accepted as media types.
- Object keys are opaque random identifiers and are never returned by the API. The original filename is metadata only; separators and control characters are rejected.
- The owner is the only user who can list, inspect, download or delete an object. Organization-scoped uploads additionally require current membership. Membership is also enforced by a composite database foreign key; organization membership does not imply file sharing.
- No API supports sharing or public access. Cross-user access returns the same 404 as a missing file.
- Files are downloadable only after an injected trusted scanner returns `clean`. Missing or failing scanners produce `quarantined`; infected results produce `rejected` and the adapter is asked to delete the object.
- Downloads use attachment disposition, `nosniff`, private/no-store caching and restrictive content security headers.
- Delete is retryable: metadata first enters `delete_pending`, immediately denying downloads. The storage delete is retried on subsequent owner DELETE calls; only then is metadata marked `deleted`. A failed provider delete never re-enables reads.

Migration `0051_stored_objects` stores owner/scope, opaque key, sanitized filename, detected media type, byte size, SHA-256, scan status and lifecycle timestamps. Audit events record only allowlisted media type, size, scan state and scope; they do not contain the filename, object key, file bytes or credentials.

## Adapter and database security

- Object keys reject absolute paths, empty/dot segments, backslashes, NUL bytes and keys over 1,024 UTF-8 bytes.
- Adapters enforce bounded payload sizes (default 25 MiB; adapter hard maximum 1 GiB). The API has a stricter 25 MiB limit.
- Content types reject CR/LF. The detected media type is stored as metadata, but this is not a malware scan.
- Local writes are atomic and resolved symlink escapes are rejected. Local storage is not a multi-host shared store and has no encryption-at-rest guarantee.
- S3 provider failures propagate; only recognized not-found responses make `exists()` return false.
- Organization-scoped metadata has a composite foreign key to `memberships(user_id, organization_id)`, preventing a non-member from registering an organization object even if application checks are bypassed.

## Remaining release gates

This is a secure upload/metadata foundation, not a complete document-management system. Before business verticals rely on it, still implement and verify:

- A real malware-scanning provider and operational quarantine review/expiry policy.
- Owner-configured encryption-at-rest/KMS and S3 bucket policy, versioning and lifecycle.
- Per-user/per-tenant upload rate and quota controls, archive/decompression limits and content-specific parsers.
- Explicit business-resource attachment authorization (project, BOQ, property, course, workforce request) and controlled sharing.
- Retention/legal-hold policies, background cleanup of abandoned `delete_pending` records, backup/restore and independent-host rehearsal.
- Disposable S3-compatible integration tests and a security review of the chosen host/provider.

No bucket, cloud account, credential, external service, or Hatchable resource was configured or contacted. No Hatchable rows or media were exported, copied or modified.


## Construction resource attachments — Draft PR #87

The first resource-sharing slice supports only construction_project and construction_boq_item:

- A file must be owned by the attaching user, uploaded into the same organization as the project, and have a trusted clean scan verdict.
- Attach/detach requires the project creator or organization owner/admin, plus the active, verified construction_provider entitlement in that exact organization.
- Reads require current organization membership and the same active role. The project attachment list includes direct project files and BOQ-line files; the API does not make them public.
- Other organization members do not gain access merely by joining the organization. They must also hold the active construction role. A removed member or expired/suspended/revoked role loses access on the next request.
- Attachment records are unique per object/resource pair. The database binds the attaching actor to an actual membership in the same organization; the route also checks that the file organization exactly matches the resolved project organization.
- Deleting a file removes its attachment links after provider deletion succeeds. A failed provider delete remains delete_pending and does not restore access.

Routes:

- POST /api/v1/me/files/{object_id}/attachments
- GET /api/v1/organizations/{organization_id}/construction/projects/{project_id}/attachments
- DELETE /api/v1/me/files/{object_id}/attachments/{attachment_id}

Property listings, education courses, workforce requests and other resource types are intentionally not accepted yet. Their owner/participant, payment, guardian-consent and role rules must be implemented as separate reviewed authorization slices; do not widen the allowlist by guesswork.
