# HIJAZ ONE portable runtime integration

**Status:** Draft implementation candidate in PR #84; not a production deployment or release certification.

## Process topology

- **API:** FastAPI application and readiness endpoint; owns HTTP requests and Alembic startup.
- **AI worker:** claims bounded tenant-scoped durable tasks from PostgreSQL, subject to leases and configured provider controls.
- **Maintenance scheduler:** separate polling process for bounded expiry and cleanup; it does not execute arbitrary user-defined cron jobs.
- **PostgreSQL 16:** durable coordination and application state; the database is not published as a host port in the Compose topology.

The scheduler waits for database health and API readiness before starting. It does not depend on an in-process timer or API worker thread.

## Scheduler contract

- A committed `platform.maintenance_completed` audit event is the durable last-success checkpoint.
- PostgreSQL replicas coordinate through a session-level advisory lock held on the same SQLAlchemy connection used by maintenance work.
- SQLite uses a process-local mutex only; it is suitable for single-process development, not multi-host scheduling.
- Missed intervals coalesce into one bounded run rather than a catch-up burst.
- The maintenance batch includes unpaid-order expiry, role-entitlement expiry, expired security-record cleanup, and explicitly expired AI-memory purge.
- Logs expose aggregate counts/status only; order IDs, entitlement IDs, memory contents, credentials and raw exception strings are not emitted.
- Poll interval, schedule interval, order limit and role-entitlement limit are bounded by settings and CLI validation.

Production Compose services require an owner-generated `SECRET_KEY` and valid Fernet `WORKFORCE_MESSAGE_ENCRYPTION_KEY`. Previous encryption keys may be supplied during rotation. No secret value is stored in the repository.

## Object storage contract

`app/storage.py` defines a provider-neutral `ObjectStorage` protocol:

- `LocalFilesystemObjectStorage` provides atomic local writes for development and tests.
- `S3CompatibleObjectStorage` accepts an injected boto3-compatible client. Client creation is explicit and lazy; importing the core application does not read cloud credentials or make network requests.
- Object keys reject absolute paths, empty/dot segments, backslashes, NUL bytes and keys over 1,024 UTF-8 bytes.
- Read/write payload sizes are bounded. Content-type values reject CR/LF and are metadata only, not proof of file type.
- Local filesystem operations reject resolved symlink escapes. S3 provider failures are propagated; only recognized not-found responses return false from `exists()`.



Before the scheduler can be treated as operational, run it against a disposable PostgreSQL deployment, verify replica exclusion/restart behavior, observe readiness/metrics/logging, and perform backup/restore and failure-injection drills.

## Explicit non-claims

This implementation does not connect to Hatchable, copy source files/rows, migrate live media, configure a cloud provider, create paid resources, deploy to production, or prove a backup. The existing Hatchable application remains unchanged.


## Exact-head verification

GitHub Actions Run [#46177153962](https://github.com/hijaz7861/global-ai-platform/actions/runs/46177153962) passed all five jobs on code commit `e87a563d7a0c5a9d7098b61f993d8b5df47ab4a0`:

- Python 3.11, 3.12 and 3.13: 504 passed / 31 skipped each; 111–112 warnings.
- PostgreSQL 16 integration: 31 passed / 3 warnings, including the advisory-lock exclusion regression.
- SQLite and PostgreSQL migrations upgraded; Alembic schema checks, lint, compilation, dependency audit and Bandit job succeeded.
- GitHub Actions Run [#46281390793](https://github.com/hijaz7861/global-ai-platform/actions/runs/46281390793) on code commit `c99480ff5f16981f4e412494ee252b78df30e1e3` passed all five jobs. The dependency-audit job executed `pip-audit -r requirements-audit.txt` and reported no known vulnerabilities; that manifest includes core `requirements.txt` and optional `requirements-storage.txt`. Optional boto3 remains outside core runtime dependencies. Bandit emitted existing B108 `nosec` notices.

This CI run verifies the code head only. It does not prove scheduler uptime, a real S3 provider, data migration, backups, restore, or a production-host deployment.


### Follow-up CI verification — 2026-11-29

- Exact code head: `c99480ff5f16981f4e412494ee252b78df30e1e3`.
- GitHub Actions Run [#46281390793](https://github.com/hijaz7861/global-ai-platform/actions/runs/46281390793): SUCCESS, 5/5 jobs.
- Python 3.11/3.12/3.13: 505 passed / 31 skipped each (111–112 warnings).
- PostgreSQL 16 integration: 31 passed / 3 warnings; SQLite and PostgreSQL migrations and Alembic checks passed.
- Dependency audit included both core and optional storage requirements and reported no known vulnerabilities; Bandit completed with existing B108 `nosec` notices.
- The current branch tip after this record is documentation-only and marked `[skip ci]`; no CI result is claimed for that later documentation commit.


## Quarantine-first private file registry — Draft PR #85

The current follow-on slice adds migration 0051 and owner-scoped file metadata/API routes:

- POST /api/v1/me/files accepts a raw request body up to 25 MiB, validates Content-Length and streamed size, detects PDF/image/UTF-8 text formats from bytes, and creates a random opaque object key.
- Organization uploads require membership in the API and a composite database foreign key tying owner_user_id + organization_id to memberships. Organization membership does not grant file sharing: only the uploader can read metadata or content.
- The provider object key, raw bytes, filename and credentials are excluded from audit details. API payloads do not expose object keys.
- A host must inject an ObjectStorage instance into app.state.object_storage. If absent, file endpoints fail closed with HTTP 503; no provider or credentials are configured.
- A host may inject a trusted ContentScanner into app.state.file_scanner. Without a scanner, or when it fails, uploads stay quarantined and cannot be downloaded. Only a trusted clean verdict enables attachment downloads.
- Downloads use attachment disposition, nosniff and private/no-store headers.
- DELETE first commits delete_pending, which blocks reads; provider deletion can be retried safely until metadata becomes deleted.

This is not yet an integration with project, property, course or workforce resource ownership, and it does not provide sharing or public URLs. A real malware-scanning service, quotas/rate limits, encryption-at-rest/KMS, retention/cleanup, backups and S3/host rehearsals remain release gates.

## Required operational controls

Before object storage can back business uploads, complete scanner provisioning and quarantine review, business-resource attachment authorization, owner-approved encryption and bucket policy, quota/rate controls, retention/legal-hold rules, delete-pending cleanup, backup/restore, disposable S3-compatible tests and independent-host rehearsal.
