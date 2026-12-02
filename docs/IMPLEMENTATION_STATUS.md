# Implementation Status

## Current scope

This public `master` branch is the reviewable foundation for the **Global AI Platform**. Latest inspected `master` commit at this branch base: `11ad7da84e73126a450cb0d194e4859b90263a4a` (`docs: record merged CI evidence and current implementation status`); the AI operating layer was merged earlier as `21480c93f105052ad35f343b84a6f7858de5631d`. Its merge commit message records that exact-head CI run #737 passed; per-job counts were not present in the fetched commit metadata. Project owner and maintainer: Muhammad Naeem Khan (`hijaz7861`). Hosting and deployment are intentionally deferred while implementation and test coverage are improved.

## Implemented foundation

- FastAPI application, versioned API, OpenAPI documentation, SQLAlchemy models, Alembic migrations, local SQLite development, and optional Docker packaging.
- Identity and tenancy: registration, Argon2 password hashing, email verification, password reset, short-lived access tokens, rotating refresh tokens with replay-family revocation, logout revocation, persistent rate limiting, account lockout, encrypted TOTP MFA, single-use recovery codes, memberships, and expiring email invitations.
- Security: signing-key validation and rotation support, trusted-proxy-only client IP parsing, allowlisted audit details, database-enforced append-only audit events, and bounded security maintenance.
- Commerce: tenant-scoped listings, public search, multi-item orders, stock reservation, idempotency, cancellation and expiry workflows, seller summaries, inventory adjustment history, and audit events.
- Supplier operations: onboarding and review, procurement requests, quote submission/revisions, single-winner awards, purchase orders, cancellation, and fulfilment.
- Accounting: double-entry journals, reversals, accounting periods, trial balance, account ledger, income statement, balance sheet, manual bank reconciliation, and bounded CSV statement imports.
- AI connectivity: explicit capability-aware text routing across allowlisted OpenAI-compatible providers (OpenAI API, Groq, OpenRouter, Together AI, and explicitly configured loopback/local endpoint); native Anthropic Messages and Google Gemini adapters; fixed provider origins, bounded request/response sizes, timeouts, redacted errors, prompt-size bounds, mocked transport tests, and live calls disabled by default.
- AI autonomy controls: fail-closed release gate, HMAC-SHA-256 signed artifact-bound evidence, freshness checks, SQLite atomic nonce storage for local use, and shared PostgreSQL nonce storage for multi-worker replay protection (`0034_postgres_approval_nonces`). The gate accepts an injected nonce-consumer backend; production must inject the shared PostgreSQL implementation.
- Human approval integration: signed envelopes bind the exact artifact SHA-256 digest and a distinct action identifier; verification enforces signature integrity, authorized actor allowlisting, expiry/freshness bounds, and one-time nonce consumption. Technical evidence and rollback checks precede nonce consumption. The caller-controlled legacy approval boolean is not trusted. These are library-level policy helpers, not an HTTP release API or deployment controller.
- Sandbox execution primitive: digest-pinned Docker image requirement, rootless-daemon check, no network, read-only root filesystem and mounts, dropped capabilities, non-root UID, resource/time/output bounds, and trusted-test separation. Unit/CI tests do not prove real-host isolation; no actual Docker worker run has been verified.
- AI operating layer: durable tenant-scoped task submission/inspection/cancellation API; bounded single-agent runner; explicit model routing; six static audited read-only tools; provenance-aware user-private and organization-shared memory with integrity digests; owner-authorized hard purge and bounded expiry-based memory retention; immutable versioned skills with owner approval; cooperative cancellation and transactional task-event outbox. Live calls remain disabled by default; agent execution requires PostgreSQL, an explicit configured provider, and a positive rolling request limit. No model-generated code, shell access, arbitrary HTTP, financial writes, or deployment tools are enabled.
- Privacy: authenticated self-service export endpoint for basic profile data, organization memberships, and buyer orders. Credential hashes, tokens, and MFA secrets are intentionally excluded.

## Verification evidence and limitations

- GitHub Actions run [#738](https://github.com/hijaz7861/global-ai-platform/actions/runs/43386822453) passed on merged `master` commit `21480c93f105052ad35f343b84a6f7858de5631d`. All five jobs passed: Python 3.11, 3.12, and 3.13 each reported **246 passed, 15 skipped, 58 warnings**; the dedicated PostgreSQL 16 integration job reported **15 passed, 3 warnings**; dependency audit and Bandit passed.
- The Python matrix jobs also passed Ruff lint, Python compilation, and Alembic migration consistency checks. The 15 skipped cases per Python job are PostgreSQL-only tests and ran in the dedicated PostgreSQL job.
- The PostgreSQL job applied migration `0034_postgres_approval_nonces` and completed the full PostgreSQL integration suite successfully. Run [#737](https://github.com/hijaz7861/global-ai-platform/actions/runs/42742352589) had already passed on the pre-merge feature head; #738 confirms the merged commit.
- Non-fatal warnings remain: Starlette/httpx TestClient deprecation, SQLAlchemy `Session.flush(objects=...)` deprecation, and test warnings. CI is successful but not warning-free and is not a production-readiness certification.
- Dependency audit reported **No known vulnerabilities found**; Bandit completed successfully. The workflow does not replace an independent security review.
- No live deployment, live payment processing, paid AI-provider call, or real-host Docker isolation test has been performed. Hosting remains deferred.
## Current checkpointing change under review

- Active integrated candidate: Draft PR [#83](https://github.com/hijaz7861/global-ai-platform/pull/83), branch `feat/hijaz-one-ai-checkpoints-ci-20261127`. It ports encrypted resumable checkpoints onto the current HIJAZ ONE role/vertical/workforce/customer-engagement stack.
- Migration collision is reconciled on this candidate: `0050_ai_agent_checkpoints` follows `0049_customer_engagement`. Original PR #68's `0035_ai_agent_checkpoints` conflicts with `0035_role_entitlements`; PR #68 remains Draft for provenance and is marked superseded for integration. Do not merge it independently.
- Exact code head `eb13f83d1929b30b922bc2e117fa2eb661e81320` passed Run [#979](https://github.com/hijaz7861/global-ai-platform/actions/runs/46029767865) and duplicate exact-head Run [#980](https://github.com/hijaz7861/global-ai-platform/actions/runs/46029870353), both **5/5 jobs successful**. Python 3.11/3.12/3.13 each reported **476 passed / 30 skipped**; PostgreSQL integration reported **30 passed**; SQLite/PostgreSQL migrations applied through 0050 and Alembic check reported no new upgrade operations.
- The initial integrated Run #978 failed in all three Python jobs because two SQLite migration tests still expected `0049_customer_engagement`; both assertions were corrected to `0050_ai_agent_checkpoints` before the verified code head above.
- Dependency audit passed. Bandit reported 16 low-severity findings and zero medium/high findings. Python matrix logs contained 111–112 warnings; CI is successful but not warning-free.
- Checkpoints use AES-GCM with task/organization/revision associated-data binding and an envelope SHA-256 integrity digest. `SECRET_KEY` must be at least 32 characters; retain old keys in `PREVIOUS_SECRET_KEYS` until no checkpoint needs them.
- Checkpoint persistence is bound to the active worker lease and cancellation state. Recovery resumes only from saved safe phases. A lease expiry during `model_call_started` fails closed as `agent_call_outcome_unknown`; the potentially billable provider call is never automatically replayed. The approved memory/skill context digest must match before resume. Static read-only tools remain the only available tools; a read may repeat if a worker dies after tool execution but before its result checkpoint commits.
- PR #83 remains Draft/unmerged and has no owner review or inline review thread. A subsequent documentation-only `[skip ci]` commit will not be counted as a new CI run; the exact CI evidence above applies to code head `eb13f83d1929b30b922bc2e117fa2eb661e81320`. No checkpoint is deployed or enabled in production.

## Remaining implementation work

### Highest-priority coding and tests
1. Run the complete test suite and resolve any current-head failures; validate Alembic upgrades and downgrade assumptions against disposable databases.
2. Extend PostgreSQL race coverage for reconciliation completion/editing, order expiry, stock reservation, accounting posting/period closure, and procurement state transitions.
3. Finish the privacy/data lifecycle: define export coverage, user consent records, retention rules, and a carefully constrained deletion/anonymization workflow that preserves legally required financial/audit records.
4. Complete trusted identity/RBAC issuance, key management, durable approval audit integration, and a release API around the now-integrated library policy gate; add automatic provider failover, usage accounting, explicit monetary/token budgets, and finer-grained tenant/capability-aware tool grants. Explicit text routing and the initial static read-only tool allowlist are implemented; automatic failover and production cost enforcement remain incomplete.
5. Implement the runtime Security Gateway and Universal Connector Hub: inbound authenticated MCP endpoint, OAuth/webhook lifecycle, encrypted secret-manager integration, protocol-specific signature verification, scoped grants, retries, revocation, and tenant-isolation tests. The public MCP endpoint and connector lifecycle are not implemented; the existing read-only AI tool gateway is an internal static registry, not a universal connector hub.
6. Complete financial workflows incrementally: cash-flow reporting, accounting close/roll-forward, payment/refund sandbox contracts, tax/commission/settlement calculations, and domain review. The existing manual reconciliation MVP does not connect to banks or move money.
7. Build remaining product domains as independently tested vertical slices: logistics/returns, rentals, real estate, jobs/freelancers, education, and broader business operations.

### Operational gates (deferred until coding/testing is ready)
- SMTP and delivery-failure verification; PostgreSQL TLS and least-privilege credentials.
- Secret-manager configuration, HTTPS ingress, trusted proxy settings, scheduler, monitoring, encrypted backup/restore drills, incident response, load testing, and independent security/accounting review.
- Real rootless Docker execution and isolation testing on a disposable host.
- Staging deployment and production release approval.

## Release principle

A feature is not complete merely because a route or document exists. Mark it complete only after implementation, focused tests, regression tests, and relevant PostgreSQL integration evidence pass. CI success is not a production-readiness certification.


### AI memory deletion and expiry retention (Draft implementation)
- A dedicated purge endpoint physically deletes a caller-owned private memory record; organization-shared records require the organization owner. The existing DELETE endpoint remains archive-only.
- The one-shot maintenance runner now purges only records with an explicit, elapsed `expires_at`, in a bounded batch. It preserves metadata-only audit events and never copies memory content into the audit log.
- No default TTL is imposed on records without `expires_at`; a complete retention schedule and self-service memory export remain release gaps. Expiry cleanup is invoked by the one-shot maintenance command and is not proof that a portable durable scheduler is deployed.



## Portable runtime integration candidate — Draft PR #84 (2026-11-28)

- Candidate branch is stacked on the encrypted-checkpoint integration in PR #83 and preserves scheduler/object-storage source histories from PRs #61 and #62 as additional Git parents; neither source PR is merged independently.
- Adds a separate bounded maintenance scheduler using a PostgreSQL session advisory lock on the same connection as the maintenance work, a committed audit-event checkpoint, and one-run missed-interval coalescing. The current role-entitlement expiry maintenance is included and only aggregate counts are emitted.
- Fixes a production Compose startup gap: API, worker, and scheduler now receive the required workforce message-encryption key configuration. The key remains owner-supplied and is not generated, committed, or rotated by this change.
- Adds local filesystem and injected-client S3-compatible object storage adapters with bounded payloads, safe object-key validation, symlink-escape tests, and explicit provider setup. The adapter is not yet wired to upload/business endpoints.
- Exact-head Run [#46281390793](https://github.com/hijaz7861/global-ai-platform/actions/runs/46281390793) passed 5/5 jobs on `c99480ff5f16981f4e412494ee252b78df30e1e3`. Python 3.11/3.12/3.13 each reported 505 passed / 31 skipped (111–112 warnings); PostgreSQL 16 integration reported 31 passed / 3 warnings. `requirements-audit.txt` includes both core `requirements.txt` and optional `requirements-storage.txt`; the dependency-audit job reported no known vulnerabilities. Bandit completed with existing B108 `nosec` notices.
- The latest branch tip after this documentation-only `[skip ci]` update is distinct from the tested code head above; no CI result is claimed for the documentation commit. No scheduler has been started, no storage provider/bucket has been contacted, and no backup/restore, media transfer, Hatchable export/import, or host rehearsal is claimed.


### Optional storage dependency audit — 2026-11-29

- Added a consolidated `requirements-audit.txt` including core and optional storage dependencies.
- CI now audits the optional S3 adapter dependency without adding boto3 to core runtime requirements.
- Added a regression test that asserts both dependency manifests remain in the CI audit input.
- Exact code-head verification: Run [#46281390793](https://github.com/hijaz7861/global-ai-platform/actions/runs/46281390793), SUCCESS (5/5).


## Quarantine-first file registry — Draft PR #85 (2026-12-01)

- Added Alembic migration `0051_stored_objects` after the candidate checkpoint head `0050_ai_agent_checkpoints`.
- Added owner-only file metadata and API routes with opaque object keys, strict 25 MiB streaming bounds, byte-based MIME detection, verified-email gating, organization membership checks, and a composite database foreign key tying organization-scoped objects to the uploader's membership.
- Missing/unavailable scanner leaves an upload quarantined; only a trusted injected scanner's clean verdict permits attachment download. Infected verdicts are rejected and deletion is attempted. Downloads use attachment disposition and nosniff/private caching headers.
- Deletion commits a `delete_pending` state before provider deletion; this denies reads and makes failed deletion retryable without restoring access.
- Audit details are allowlisted and omit filenames, object keys, file bytes and credentials. No provider, scanner, cloud credential, business-resource attachment, or Hatchable media transfer is configured.
- Added API negative tests and SQLite/PostgreSQL migration/tenant-FK regression coverage. Exact-head CI subsequently passed on code commit `d3db871d6f7092193003443ececc9b94b84daf89`; detailed evidence follows below.
- Remaining: real malware scanner, quota/rate limiting, encryption-at-rest/KMS, resource-specific attachment authorization/sharing, retention/legal hold, background retry cleanup, backup/restore and independent-host/provider rehearsal.


### Exact-head CI verification — 2026-12-01

- GitHub Actions Run [#46683441358](https://github.com/hijaz7861/global-ai-platform/actions/runs/46683441358) completed SUCCESS (5/5 jobs) on code commit `d3db871d6f7092193003443ececc9b94b84daf89`.
- Python 3.11, 3.12 and 3.13 each reported 513 passed / 32 skipped (112–113 warnings).
- PostgreSQL 16 integration reported 32 passed / 3 warnings, including the new composite owner-membership foreign-key negative cases.
- Dependency audit and Bandit job succeeded; dependency audit reported no known issues. Existing Bandit B108 `nosec` notices remain.
- Ruff lint, Python compilation, SQLite migration checks, PostgreSQL migration upgrade and schema checks all passed.
- The branch tip after this documentation-only `[skip ci]` update is not the tested code commit. No CI result is claimed for the documentation commit.

## Construction resource file attachments — Draft PR #87 (2026-12-02)

- Adds Alembic revision 0052_stored_object_attachments after 0051_stored_objects.
- Adds a private attachment relation for construction projects and BOQ lines only. The relation is tenant-scoped, unique per file/resource pair, and the database requires the attaching actor to be a current member of the same organization.
- Attach/detach is restricted to the project creator or organization owner/admin and requires the active, verified construction_provider entitlement in the exact organization.
- Reads are limited to active construction-role members of the same organization. Files remain non-public; only a trusted clean scanner verdict permits attachment.
- File and project organization IDs must match. A project attachment listing includes direct project and BOQ-line attachments. Deleting a stored object removes its attachment links after storage deletion succeeds.
- Negative tests cover missing role, wrong tenant, non-manager attachment, quarantined files, user-scoped cross-organization attachment, unsupported resource types and PostgreSQL membership/resource-type constraints.
- This does not enable property, education or workforce attachments, public sharing, a malware provider, S3 credentials, production deployment or Hatchable data transfer. Owner review remains required.

### Exact-head CI verification — PR #87

- Code commit 84deb883a4e09e5984704684f8093f341c4fd206 passed GitHub Actions Run [#46921308517](https://github.com/hijaz7861/global-ai-platform/actions/runs/46921308517): SUCCESS, 5/5 jobs.
- Python 3.11: 517 passed / 33 skipped / 112 warnings. Python 3.12 and 3.13: 517 passed / 33 skipped / 113 warnings each.
- PostgreSQL 16 integration: 33 passed / 3 warnings. The new attachment membership-FK and resource-type check-constraint negative tests executed in this job.
- Ruff lint, Python compilation, SQLite migration upgrade/Alembic check, PostgreSQL migration/schema check, dependency audit and Bandit all succeeded. Dependency audit reported no known vulnerabilities.
- This CI result applies to the code commit above. The following documentation-only commit is marked [skip ci] and is not separately CI-tested. PR #87 remains Draft/unmerged and has no owner review.


### Final concurrency refresh follow-up — 2026-12-02

- Follow-up code commit c8eb595b83b71f462dde101ca4e46bf05eb292d0 refreshes the locked entitlement and role-definition ORM identity-map state before the second authorization check. This closes the stale-session-state gap in the row-lock recheck.
- The earlier exact-head Run #46921308517 passed 5/5 jobs on code commit 84deb883a4e09e5984704684f8093f341c4fd206; it does not cover the later concurrency-refresh commit.
- No GitHub Actions run is currently visible for c8eb595b83b71f462dde101ca4e46bf05eb292d0. The branch run inventory contains only Run #46921308517 on the earlier code SHA. No CI pass is claimed for the follow-up.
- A local test environment was unavailable. The follow-up remains Draft and requires an exact-head CI run plus owner review before merge.
