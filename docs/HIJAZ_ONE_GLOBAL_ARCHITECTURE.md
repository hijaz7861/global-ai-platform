# HIJAZ ONE — Global Architecture and Definition of Done

**Product:** HIJAZ ONE — Integrated Business & Services Ecosystem  
**Canonical repository:** `hijaz7861/global-ai-platform`  
**Status:** Engineering in progress; release Definition of Done is NOT SATISFIED.  
**Last verified:** 2026-12-18 (GitHub metadata, exact-head Actions and PR review APIs).

## 1. Product and safety invariants

- Preserve the complete Git history. Repository rename to `hijaz-one` is a final release task only.
- The live Hatchable application at https://hijaz-construction.hatchable.site remains authoritative until an owner-approved, isolated export/import and reconciliation rehearsal passes. Do not alter it during routine engineering.
- `hijaz1.com` ownership is unconfirmed. No purchase, paid service or DNS cutover is authorized.
- Keep implementation PRs Draft until exact-head checks, security review and owner approval. Never merge, deploy, change secrets, enable real payment/communications providers or delete production data autonomously.
- Never activate paid entitlements from user-submitted references. Require authorized manual review or a cryptographically verified, idempotent provider webhook. Professional roles require adult verification; student-minor guardian consent is separate.
- Seller declarations are not title verification. Straight-line GPS is not road distance or ETA.

## 2. Canonical baseline and candidate boundaries

- Repository default branch: `master`. Latest baseline SHA independently confirmed in the preceding audit: `11ad7da84e73126a450cb0d194e4859b90263a4a`; master migration head recorded as `0034_postgres_approval_nonces`. Candidate migrations on unmerged PRs are not master migrations.
- PR #21 AI Agent Operating Layer is merged at `21480c93f105052ad35f343b84a6f7858de5631d`.
- PR #20 read-only MCP bridge remains open/Draft/unmerged. Its historical CI and preview do not prove authenticated Streamable HTTP POST interoperability. Required evidence remains POST `initialize`, `tools/list`, and `tools/call` using authorized credentials, plus negative authorization tests.
- PR #22 architecture/roadmap remains open/Draft/unmerged; it is not the canonical document branch used here.
- PR #23 remains open/Draft/unmerged and reports mergeable=false; its old role branch is not the integration source of truth.
- PR #69 is open/Draft/unmerged, targets master directly, and current head is `c923b4aa81c17e8c25689a816e94c24749b52173`. Exact-head workflow Run [#49582789719](https://github.com/hijaz7861/global-ai-platform/actions/runs/49582789719) completed successfully with five jobs: dependency audit, PostgreSQL integration, and Python 3.11/3.12/3.13. All five job conclusions were fetched and were success. This is evidence for this exact PR #69 head only; it is not owner approval or release authorization.
- PR #69 candidate migrations are `0035_role_entitlements` → `0036_transport_marketplace` → `0037_construction_operations` → `0038_construction_quotes` → `0039_construction_cashbook`. These are not applied to master or production.
- PR #69's migration 0035 contains FKs from role-event entitlement ID to entitlement (RESTRICT) and actor ID to user (SET NULL), plus SQLite/PostgreSQL append-only triggers. The PR patch also contains an orphan-entitlement negative test. This is stronger than the inspected PR #63 migration variant, which lacks those two FKs. PR #63 remains a comparison source, not a second migration to combine.
- PR #69's body contains an earlier 2026-12-13 note saying the FK follow-up lacked exact-head CI. That note is superseded for the current head by Run #49582789719 on `c923b4a...`; do not carry the stale “not tested” status forward. The workflow job API confirms all five jobs succeeded, including PostgreSQL migration/schema and integration job.
- PR #87 remains open/Draft/unmerged, based on PR #86. Its current head `cfef6bcacce5e70a35de9a25fdd3f9855740e74c` has no exact-head workflow run returned. Its earlier successful run on `84deb88` does not cover later code. No submitted reviews or inline review threads were returned for #87.
- PR #89 (this documentation branch) remains Draft/unmerged. Its previous head `5aaaa4986c961fbf614e9fba76a929abb8a765dd` has not been represented as CI-tested by this update. No inline review threads or submitted reviews were returned for #89.
- PR #69 has no submitted reviews or inline review threads. The empty review result is not equivalent to approval.

## 3. Hatchable Version 40 source inventory — read-only

The recorded inventory reports 46 PostgreSQL tables, 25 API functions, 75 project files and 14 Hatchable SQL migrations (0001–0014). Domains include construction/projects/BOQ/quotes/cashbook/labour/materials; suppliers/procurement; transport/vehicles/bookings; property; workforce/hiring; education; bilingual engagement/consent; and admin governance.

The inventoried admin-only `GET /api/backup` covers only 17 of 46 tables, exports media metadata/storage keys but not object bytes, and has no paired import endpoint in the inventoried API set. It is not a complete migration artifact. No production records or media were exported; live Hatchable remains unchanged.

## 4. Target architecture

Use a modular monolith before considering microservices:
- FastAPI API with explicit identity, organization/tenant, ownership and entitlement boundaries.
- Independent durable worker and scheduler using database-backed queue/outbox patterns and idempotent handlers.
- PostgreSQL with Alembic; SQLite is supplementary, not a replacement for PostgreSQL integration.
- S3-compatible object-storage interface with quarantine/scanning states, checksums, access control and retention.
- Provider-neutral email, SMS, WhatsApp, payment, maps/routing and AI interfaces. No real provider activation without owner credentials and explicit setup.
- Docker Compose portable runtime, health/readiness, graceful shutdown, structured redacted logs, secret injection, backup/restore and runbooks.
- Decimal-safe monetary values, ISO 4217 currencies, auditable FX rates, country/locale/time-zone/address policies, tax hooks, signed/idempotent webhooks, refunds, disputes, settlement and reconciliation.
- AI controls: trusted approval issuer/release API, checkpoints/resumption, bounded orchestration, memory retention/deletion, automatic skill selection, token/cost reservation, provider health/circuit breakers, DLP, evaluation/observability and sandboxed tool permissions.

## 5. Release Definition of Done

Release remains blocked until every applicable item has direct evidence:

1. **Migrations:** clean install from empty PostgreSQL; one linear reviewed Alembic graph; supported upgrade path; SQLite compatibility where claimed; downgrade/recovery behavior documented and tested.
2. **Security:** no unresolved high/critical findings; verified email for privileged actions; tenant, role, ownership and resource-scope positive/negative tests; concurrency and revocation tests; safe upload/quarantine/scanning; secret/PII redaction.
3. **Verticals:** all source workflows mapped from inspected Hatchable schema/API and implemented with ownership, moderation, audit, fee and regression coverage. Unknown source behavior remains explicitly unmapped.
4. **Commerce:** decimal-safe multi-currency ledger; signed/replay-safe webhooks; idempotent payment intents; refunds, disputes, commissions, settlement and reconciliation. Provider activation remains owner-controlled.
5. **AI:** human approval, resumable execution, bounded agent/tool permissions, cost controls, retention/deletion, DLP and observability.
6. **Portability:** independent API/worker/scheduler, PostgreSQL, object storage, provider adapters, health/readiness, structured logs and secret management on an independent container host.
7. **Recovery:** encrypted backup, verified restore, object recovery, operational runbooks and rehearsed recovery drill.
8. **Hatchable transition:** owner-approved staging export scope; complete manifest for all 46 tables and referenced object bytes; redaction/minimization; identity/tenant mapping; idempotent import; row-count, checksum, FK, financial, consent, audit and media reconciliation; interrupted-import recovery, rollback and restore; zero unexplained discrepancies; owner-approved cutover plan. Until then live Hatchable is untouched.
9. **MCP:** authenticated Streamable HTTP POST interoperability for initialize, tools/list and tools/call, with least privilege and negative tests.
10. **Release governance:** exact-head CI for release candidate, PostgreSQL integration, dependency/security audit, operational and portability rehearsal, owner review and explicit release approval.
11. **Branding:** only after all gates pass, propose repository rename to `hijaz-one`, preserving history and updating remotes, workflows, docs, integrations and automation. Domain use requires verified ownership and separate authorization.

## 6. Immediate verified engineering queue

1. Review PR #69 migration chain 0035–0039 against master 0034, including SQLite/PostgreSQL behavior, FK integrity, uniqueness, trigger privileges and downgrade safety. Do not merge.
2. Compare PR #63 role models, API behavior, tests, indexes and constraints against PR #69; retain one canonical migration implementation.
3. Reconcile the stacked PR #83 → #84 → #85 → #86 → #87 sequence in dependency order. Do not rebase blindly; #87 exact head has no CI evidence.
4. Complete the authenticated MCP POST protocol test.
5. Build a versioned, redacted 46-table plus object manifest and disposable PostgreSQL import/restore rehearsal. Never use production export for rehearsal.
6. Continue missing verticals, commerce, AI controls and portable-host release gates.

**Current decision: NOT RELEASE READY.** No PR merge, deployment, migration execution, Hatchable modification, production export/import, secret change, provider activation or domain purchase is authorized by this engineering run.


## 2026-12-19 scheduled engineering audit

- Repository metadata reconfirmed default branch `master`; PR #89 remains the only branch currently carrying this canonical architecture file. A fetch from the default branch returned 404, so this document is not yet part of master.
- PR #69 remains open, Draft and unmerged, based on master SHA `11ad7da84e73126a450cb0d194e4859b90263a4a`. Its exact head is `c923b4aa81c17e8c25689a816e94c24749b52173`. Exact-head workflow run [#49582789719](https://github.com/hijaz7861/global-ai-platform/actions/runs/49582789719) was fetched again: completed SUCCESS. Job API confirms all five jobs succeeded, including dependency-audit, PostgreSQL migration/schema/integration, and Python 3.11/3.12/3.13 test jobs. This confirms the current PR #69 head only; it does not approve or merge the PR.
- PR #69 has no submitted reviews and no inline review threads in the current review APIs. The role migration 0035 and downstream 0036–0039 remain candidate-only; master remains recorded at 0034. The separate PR #63 revision 0035 must not be combined with this chain.
- PR #87 remains Draft/unmerged, based on PR #86, at head `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`. Exact-head workflow lookup returned no runs and combined commit status returned no statuses. Its prior Run #46921308517 on `84deb88...` does not cover the subsequent code change `c8eb595...` or the current documentation tip. No submitted reviews or inline review threads were returned.
- PR #87's current diff is limited to the file API/model, migration 0052, storage documentation/status and file/PostgreSQL/SQLite tests. The reviewed route code uses owner-scoped file lookup, same-organization checks, a clean scan verdict, construction-provider entitlement checks, and refreshed row state under lock for management operations. This source inspection is not a substitute for current-head tests or independent security review.
- PR #20 remains Draft/unmerged. Authenticated Streamable HTTP POST interoperability for `initialize`, `tools/list`, and `tools/call` remains unverified; historical CI does not satisfy this protocol gate.
- PR #22 and PR #23 remain open Draft/unmerged. PR #23 is an older standalone role branch and must not be integrated independently of the consolidated migration chain.
- PR #89 remains Draft/unmerged. Review APIs returned no submitted reviews or inline review threads. This documentation commit is not claimed as CI-tested.

No PR was merged, no production migration or deployment was performed, no live Hatchable data or media was exported or changed, no secrets or providers were configured, and no domain or paid service was purchased. Remaining blockers include current-head CI for PR #87, owner/code review, full stack reconciliation, authenticated MCP testing, portable backup/restore and independent-host rehearsal, and the complete Hatchable export/import reconciliation rehearsal.


## 2026-12-20 scheduled engineering audit

- Repository metadata fetched directly: canonical repository is public, default branch is `master`, and the open-PR search still reports PR #69, #87 and #89 as open. PR #89 remains the only branch found carrying this architecture document; fetching the same path from default branch returned 404. This document therefore remains unmerged and is not yet canonical on master.
- PR #87 metadata confirms Draft/open/unmerged, base branch `fix/hijaz-one-verified-supplier-review-20261201` at `eb879d3091a12fcc28fa846d12021aed46e6b134`, head branch `feat/hijaz-one-construction-project-attachments-20261202` at `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`. It is a child of the unmerged stacked dependency chain; do not merge or retarget it independently.
- A fresh exact-SHA lookup for PR #87 head `cfef6bcacce5e70a35de9a25fdd3f9855740e74c` returned no pull_request workflow runs. Combined commit status also returned no statuses. The successful Run #46921308517 belongs to earlier code commit `84deb883a4e09e5984704684f8093f341c4fd206`, not the current head. No CI pass is claimed for the current head.
- PR #87 source diff was inspected. It adds construction project/BOQ attachment authorization, clean-scan gating, same-organization checks, membership/role checks, attachment uniqueness/resource-type constraints, and negative tests. Source inspection is not execution evidence; exact-head tests and independent security review remain required. The attachment model is intentionally limited to construction projects and BOQ items; its polymorphic resource identifier is not a database FK.
- PR #69 remains a separate consolidated candidate. The previous exact-head successful run #49582789719 applies to `c923b4aa81c17e8c25689a816e94c24749b52173`; it does not validate PR #87 or the current documentation commit. PR #69 remains Draft and its migration 0035–0039 chain remains candidate-only.
- The architecture file on this branch was read at blob `38d2b41b9ed29c5938a06c73aa1ca916489e94c9`. No source code, migration, production data, Hatchable application, secret, provider, or deployment was changed in this audit. No workflow was dispatched because the connected GitHub action surface exposes run lookup/retry but no workflow-dispatch operation; no local test runtime is available in this session. The exact blocker for PR #87 is therefore missing exact-head CI execution capability, not a test failure.
- Review-thread and submitted-review evidence from the prior audit remains historical; this run did not obtain a successful fresh review API result for every open PR. No owner approval is inferred.

**Decision remains NOT RELEASE READY.** Next safe engineering action is to execute the PR #87 focused attachment/security test suite and its PostgreSQL migration/integration job on the exact current head, then reconcile the full #83→#87 stack in dependency order. Do not merge, rebase, deploy, migrate production, or touch live Hatchable data.


## 2026-12-21 scheduled engineering audit

- Direct repository API confirms default branch `master` at `11ad7da84e73126a450cb0d194e4859b90263a4a`. The latest commit list on master is still headed by that SHA; the master migration directory contains revisions `0001` through `0034`, with `0034_postgres_approval_nonces` the latest numbered revision. No candidate migration from an open PR is on master.
- The canonical architecture document is still absent from master (default-branch contents API returned 404) and present only on Draft PR #89. PR #89 head is `c5396880fcd57e038a3f025d2ac71961c7e23394`; it remains open, Draft and unmerged.
- Exact-head workflow lookup for PR #89 commit `c5396880fcd57e038a3f025d2ac71961c7e23394` returned Run [#50644185109](https://github.com/hijaz7861/global-ai-platform/actions/runs/50644185109), completed with conclusion `success`. The job endpoint was fetched separately and confirms five successful jobs: `dependency-audit`, `postgres-integration`, and `test (3.11)`, `test (3.12)`, `test (3.13)`. This is CI evidence for this exact documentation-branch head only; it does not make PR #89 merged or owner-approved. The combined commit-status endpoint still reports no statuses and `pending`; do not conflate that endpoint with the successful Actions workflow result.
- PR #69 remains open/Draft/unmerged on head `c923b4aa81c17e8c25689a816e94c24749b52173`; the previously verified Run #49582789719 applies to that exact head only. PR #87 remains open/Draft/unmerged on head `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`; the current exact-head workflow lookup returned no run. Earlier CI for a different SHA does not validate #87.
- PR #20, #22 and #23 remain open/Draft/unmerged. PR #22 is not the canonical document branch. PR #23 remains an older role-entitlement candidate; do not merge its migration independently of the consolidated chain. PR #20 still lacks authenticated Streamable HTTP POST evidence for `initialize`, `tools/list`, and `tools/call`.
- The open PR inventory also includes the stacked feature sequence #83–#87 and earlier vertical/runtime candidates. These branches must be reconciled by dependency and migration ancestry; the current default branch has not absorbed them. No new code or migration was added in this audit, and no PR was merged, rebased or retargeted.
- Review-thread queries for PR #89, #87 and #69 returned empty arrays; this is not owner approval. No independent review approval was inferred.

**Current gate:** NOT RELEASE READY. Next work is to obtain exact-head CI for PR #87 and review its dependency stack, reconcile one migration graph from master 0034, and complete authenticated MCP plus portable backup/restore and Hatchable 46-table/object reconciliation rehearsals. The live Hatchable app remains untouched.


## 2026-12-22 scheduled engineering audit

- Repository API reconfirmed the canonical repository is public and its default branch is `master`. The current master commit remains `11ad7da84e73126a450cb0d194e4859b90263a4a`; the architecture document is still absent from master (default-branch contents lookup returned 404) and is present on this Draft PR branch.
- PR #89 current head is `5904e84f98c39788ea76251fac5c1ee99e820f69`. Exact-head Actions lookup returned Run [#50845280251](https://github.com/hijaz7861/global-ai-platform/actions/runs/50845280251), completed successfully. The jobs endpoint independently confirms all five jobs succeeded: dependency-audit, postgres-integration, and Python 3.11, 3.12 and 3.13 tests. PostgreSQL migration application/schema verification and integration tests passed in that job. This validates the documentation branch head only; it does not imply merge, owner approval or production readiness.
- PR #87 remains Draft/open/unmerged at `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`, based on `fix/hijaz-one-verified-supplier-review-20261201` at `eb879d3091a12fcc28fa846d12021aed46e6b134`. Exact-head workflow lookup still returns no run. Its prior successful Run #46921308517 belongs to earlier code commit `84deb883a4e09e5984704684f8093f341c4fd206`; follow-up code commit `c8eb595b83b71f462dde101ca4e46bf05eb292d0` and current documentation head are not covered by that run.
- PR #69 remains Draft/unmerged; its successful Run #49582789719 applies only to its exact head `c923b4aa81c17e8c25689a816e94c24749b52173`. PR #20, #22 and #23 remain Draft/unmerged. No PR merge, retarget, rebase or deployment was performed.
- Review-thread API returned empty arrays for #20, #23, #87 and #89; empty thread results are not approvals. No review approval is inferred.
- Migration 0034 remains the latest numbered revision on master. Candidate migration sequences in unmerged PRs remain isolated and must be reconciled in dependency order; no candidate migration is considered deployed or part of master.

**Decision remains NOT RELEASE READY.** The #89 documentation branch now has successful exact-head CI. The immediate code gate remains PR #87: obtain exact-head CI for its current code and its stacked dependencies before any merge consideration. Authenticated MCP Streamable HTTP POST verification, full Hatchable export/import reconciliation, portable backup/restore and independent-host rehearsal, and owner review remain outstanding. No Hatchable data, production state, secrets, paid services or domain registration were touched.


## 2026-12-24 exact-head verification — construction attachments

- Repository metadata reconfirmed default branch `master`; master remains at `11ad7da84e73126a450cb0d194e4859b90263a4a`. The canonical architecture document is still absent from master and remains on Draft PR #89. The current PR inventory contains 37 open PRs; the implementation is spread across multiple Draft branches and must be reviewed as dependency stacks, not merged independently.
- Draft PR #87 current head is `49a52d57f3603e4a878ab2ebe99dea42ad2511d3`, based on Draft PR #86. Exact-head GitHub Actions Run [#51373564088](https://github.com/hijaz7861/global-ai-platform/actions/runs/51373564088) completed `success`. The jobs API independently confirms all five jobs succeeded: `dependency-audit`, `postgres-integration`, and Python `3.11`, `3.12`, `3.13`. Each Python job completed lint, compilation, SQLite migration verification and tests; PostgreSQL completed migration application, schema verification and integration tests; dependency audit and Bandit succeeded.
- The tested code includes the 2026-12-23 negative test in `tests/test_file_storage.py`: a request whose declared Content-Length differs from the streamed body must return HTTP 400 and leave the stored-object list empty. This exact test is covered by Run #51373564088; this supersedes the prior statement that no exact-head run existed for PR #87.
- PR #87 remains Draft/unmerged with no submitted reviews or inline review threads. Its parent PR #86 remains Draft and is stacked on #85 → #84 → #83. Migration `0052_stored_object_attachments` follows candidate `0051_stored_objects` on this stack; neither is on master. Attachment support remains limited to construction projects and BOQ items. The polymorphic resource ID is not a database FK. Malware scanning, quotas/rate limits, KMS encryption, retention/legal hold, cleanup, backup/restore, S3 and independent-host rehearsal remain open.
- PR #89 remains Draft/unmerged; its exact tested head before this documentation addendum was `73131f8bc5cf0c334bdc7544ac1a341caa102c03`, with Run [#50845280251](https://github.com/hijaz7861/global-ai-platform/actions/runs/50845280251) successful 5/5. This new documentation-only commit is marked `[skip ci]`; no CI result is claimed for the new documentation head.
- PR #20 authenticated Streamable HTTP POST verification remains outstanding. Hatchable Version 40 inventory remains read-only: 46 tables, 75 project files, 25 API functions and 14 SQL migrations were catalogued; the existing backup covers only 17/46 tables and omits media bytes. No Hatchable rows/files were exported or copied, and the live app was not changed.

**Decision: Definition of Done NOT SATISFIED.** No PR merge, production migration/deployment, Hatchable modification, secret/provider activation, paid service or domain purchase occurred. Next engineering work: reconcile the full PR #83–#87 stack and migration graph against master 0034; complete scanner/quota/KMS/retention and backup/restore controls; then verify portable-host and staged Hatchable reconciliation. Owner review remains mandatory.


## 2026-12-25 scheduled engineering run

- Re-inspected repository metadata: canonical repository remains public `hijaz7861/global-ai-platform` with default branch `master`. The architecture document is still absent from master (404) and remains on Draft PR #89.
- Open PR inventory was refreshed. The active implementation chain remains #83 → #84 → #85 → #86 → #87; all are Draft/unmerged. PR #87 exact head `49a52d57f3603e4a878ab2ebe99dea42ad2511d3` remains validated by Run [#51373564088](https://github.com/hijaz7861/global-ai-platform/actions/runs/51373564088), whose five jobs were independently fetched and successful.
- Added Draft PR #90, stacked on PR #87, with a new negative regression test: a second organization member can read a clean construction attachment while membership and active role exist; after that reader's membership is removed, content access must return 404 while the owner's stored object remains intact. This avoids deleting the uploader's membership, which the stored-object composite FK intentionally protects.
- PR #90 current head `7da347ba847b4b605e29db528238a8a9f71c35d0` has exact-head workflow run [#51808845672](https://github.com/hijaz7861/global-ai-platform/actions/runs/51808845672), currently pending. Jobs were not yet available when queried. No test success is claimed for PR #90.
- PR #83, #84 and #85 currently have no exact-head workflow runs returned; PR #86 has Run #46688033659 successful. This is not evidence for the untested parent heads or the full stack. Review APIs returned no submitted reviews or inline review threads for PR #90; the preceding #83–#87 chain also has no owner approvals recorded in the latest checks.
- Candidate migration chain observed in PR #87: 0051 stored objects → 0052 stored object attachments, with PR #84 introducing 0050 and PR #83 introducing 0049. Master remains on its recorded 0034 baseline; candidate revisions are not applied to master.
- No PR was merged, no production migration/deployment occurred, and no live Hatchable records/media, secrets, providers, paid services or domain settings were changed. Definition of Done remains NOT SATISFIED.


## 2026-12-26 scheduled engineering run — PR #90 regression correction

- Re-read repository metadata: canonical repository remains public `hijaz7861/global-ai-platform`, default branch `master`; master ref remains `11ad7da84e73126a450cb0d194e4859b90263a4a`. The architecture document is not present on master (default-branch content lookup returned 404); it remains on Draft PR #89's documentation branch.
- PR #90 is open, Draft, unmerged, based on PR #87 head `49a52d57f3603e4a878ab2ebe99dea42ad2511d3`. Its original exact-head Run [#51808845672](https://github.com/hijaz7861/global-ai-platform/actions/runs/51808845672) failed in all three Python matrix jobs because the new test module requested `file_client`, a fixture local to `tests/test_file_storage.py`. Each Python job otherwise reached 518 passed / 33 skipped before this single fixture setup error. The dependency-audit and PostgreSQL integration jobs passed.
- Inspected the failing job logs directly. Corrected the test by moving it into `tests/test_file_storage.py`, reusing its established `file_client`, `CleanScanner`, `upload`, and construction helpers; imported `sqlalchemy.delete` and `StoredObject`; removed the duplicate test module. The regression asserts a member can download a clean shared project attachment before membership removal, receives 404 afterward, and the owner's underlying object remains in storage.
- Correction commits on PR #90 branch: `ee8d96c28c93462e65d83662f4d5842f61486a06`, `a52aaa4b9972f07d0200d8d10e101788d792a502`, `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2`. PR description updated to record the failure and correction.
- Exact-head workflow lookup for corrected head `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2` returned Run [#51971375558](https://github.com/hijaz7861/global-ai-platform/actions/runs/51971375558), queued at audit time. No test pass is claimed until this run completes.
- PR #90 has no submitted reviews and no inline review threads. PR #87 remains Draft/unmerged; its exact head `49a52d5...` passed Run #51373564088 (5/5), but that does not validate PR #90's new regression. PR #69 remains Draft/unmerged. PR #20's authenticated MCP POST sequence remains unverified; PR #22 and #23 remain Draft/unmerged.
- Master remains at migration 0034. PR #69's candidate role/construction chain 0035–0039 and PR #83–#87's candidate runtime/checkpoint/storage chain are not applied to master. Candidate migration lineage still requires a single topologically reconciled chain before any integration.
- No PR merge, production migration/deployment, Hatchable change/export/import, secret/provider activation, paid service or domain purchase occurred. Full Definition of Done remains NOT SATISFIED.


## 2026-12-27 scheduled engineering run — PR #90 exact-head CI completion

- Reconfirmed repository metadata: public canonical repository `hijaz7861/global-ai-platform`, default branch `master`, repository permission includes push; master commit remains `11ad7da84e73126a450cb0d194e4859b90263a4a`. The architecture document still returns 404 on master and exists on this Draft documentation branch.
- PR #90 remains open, Draft, unmerged, based on PR #87 head `49a52d57f3603e4a878ab2ebe99dea42ad2511d3`; PR #90 head is `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2`.
- Exact-head Actions Run [#51971375558](https://github.com/hijaz7861/global-ai-platform/actions/runs/51971375558) for PR #90 head `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2` completed with conclusion SUCCESS. The jobs API was fetched independently: dependency-audit, postgres-integration, test (3.11), test (3.12), and test (3.13) all completed successfully.
- The passing head contains the membership-revocation regression in `tests/test_file_storage.py`: a separate member can read a clean shared construction attachment while membership and role are valid; after membership removal, the member receives 404 while the stored object remains present. The prior fixture failure on Run #51808845672 was corrected by using the existing module-local `file_client` fixture and helpers.
- PR #90 review APIs currently return zero submitted reviews and zero inline review threads. This is not owner approval. PR #90 is intentionally stacked on PR #87 and must not be merged or retargeted independently.
- PR #87 remains Draft and its own exact head `49a52d57f3603e4a878ab2ebe99dea42ad2511d3` passed Run #51373564088 (5/5). That result is distinct from PR #90's run.
- Master migration head remains the documented 0034 baseline. Candidate role/construction migrations in PR #69 and runtime/checkpoint/object-storage migrations in PR #83–#87 remain unmerged; their overlapping revision lineage must be reconciled into one topologically valid sequence before integration.
- No PR was merged, no production migration/deployment occurred, and no Hatchable records/media, secrets, external providers, paid services or domain settings were changed. Definition of Done remains NOT SATISFIED.


## 2026-12-28 scheduled engineering run — exact-head and baseline recheck

- Repository metadata confirms the canonical repository is public `hijaz7861/global-ai-platform`, default branch `master`; the master ref remains `11ad7da84e73126a450cb0d194e4859b90263a4a`. The architecture document remains absent from master (default-branch lookup returned 404) and is present only on this Draft PR branch.
- PR #90 remains open, Draft, unmerged and intentionally stacked on PR #87. Its head is `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2`, based on PR #87 head `49a52d57f3603e4a878ab2ebe99dea42ad2511d3`.
- Exact-head Actions Run [#51971375558](https://github.com/hijaz7861/global-ai-platform/actions/runs/51971375558) completed successfully on 2026-12-26. The jobs endpoint independently confirms all five jobs succeeded: dependency-audit, postgres-integration, test (3.11), test (3.12), test (3.13). PostgreSQL migration application, schema verification and integration test steps passed in the dedicated PostgreSQL job. This validates PR #90's exact head only.
- PR #90 and PR #89 review-thread APIs returned no inline threads; the available PR metadata shows no submitted owner review. Empty review results are not approval. PR #90 must remain stacked and must not be merged independently of #87 and its parents.
- The latest master SHA is still the 2026-11-20 commit recorded above. No newer master commit was observed. The default-branch architecture file lookup still returns 404; PR #89's architecture document is therefore not yet canonical on master.
- Candidate feature branches and stacked PRs remain unmerged. Candidate migration revisions must not be inferred to exist on master; the prior 0034 baseline remains the only verified master migration head in the current audit. A full candidate-chain integration still requires lineage reconciliation and exact-head validation.
- No code change was made in this run; this is a documentation evidence refresh. No CI is claimed for the new documentation commit unless a run is later returned for its exact SHA. No PR merge, production migration/deployment, Hatchable access/change/export/import, secret/provider activation, paid service or domain purchase occurred. Definition of Done remains NOT SATISFIED.

## 2026-12-29 scheduled engineering update

- Reconfirmed repository metadata: public canonical repository `hijaz7861/global-ai-platform`, default branch `master`. The architecture/Definition of Done document remains on Draft PR #89 and is not present on master.
- PR #90 remains Draft and unmerged, based on PR #87. Its previously verified head `91b1c6f3d1967f0a64cdfb07feea1f06428cdfe2` passed exact-head Run #51971375558 (5/5 jobs).
- Added a second negative test on PR #90 head `fb6ce1ae708381d5cb6ae930b995b54087960837`: a non-owner organization reader with an active construction-provider entitlement must not detach another user's project attachment; the test also asserts the attachment and owner's download remain intact.
- The new head has no workflow run returned by exact-SHA lookup at this audit. CI is pending/not evidenced for `fb6ce1a`; the earlier 5/5 run does not cover this new commit.
- PR #20, #22, #23, #69 and #83–#90 remain Draft/unmerged. The PR #83–#87 stack remains candidate-only; master migration head remains 0034. PR #85 exact head `9f16d244...` has no workflow run; PR #86 exact head `eb879d30...` has an older successful run #46688033659; PR #87 exact head `49a52d57...` has successful run #51373564088; PR #89 previous head `1f28624...` has successful run #52328831225; PR #90 new head `fb6ce1a...` has no run yet.
- Review submissions and inline review threads returned empty for PR #20, #22, #23, #69, #83, and #84 in this audit; PR #85–#90 review-thread recheck is not fully completed. Empty results are not approval.
- No PR was merged; no production deployment/migration, Hatchable change, export/import, secret/provider change, paid service, or domain purchase occurred. Definition of Done remains NOT SATISFIED.


## 2026-12-30 scheduled engineering run — PR #90 latest-head CI and authorization review

- Re-fetched exact-head workflow runs for PR #90 candidate head `fb6ce1ae708381d5cb6ae930b995b54087960837`. Run [#52554214496](https://github.com/hijaz7861/global-ai-platform/actions/runs/52554214496) completed with conclusion SUCCESS. The jobs endpoint was independently fetched: dependency-audit, postgres-integration, test (3.11), test (3.12), and test (3.13) all completed successfully. PostgreSQL migration, schema verification, and integration steps passed.
- Inspected `tests/test_file_storage.py` and `app/api/routes/files.py` on branch `test/hijaz-one-file-membership-revocation-20261225`. The added non-owner detach regression verifies a non-owner organization reader receives 404 when attempting to detach the owner's project attachment, while the owner can still list and download it. The detach route first resolves the stored object through owner-scoped lookup, then checks project management authorization; the test exercises this boundary.
- PR #90 review submissions and inline review threads currently return empty arrays. This is not owner approval. PR #90 remains Draft and stacked on PR #87; do not merge it independently.
- Default-branch lookup for `docs/HIJAZ_ONE_GLOBAL_ARCHITECTURE.md` returns 404, confirming the architecture document is still not on master. Master remains recorded at `11ad7da84e73126a450cb0d194e4859b90263a4a`; its migration baseline is 0034. Candidate migrations in PR #69 and PR #83–#87 remain unmerged and require one reconciled, topologically valid chain.
- No PR merge, production migration/deployment, Hatchable modification or export/import, secret/provider activation, paid service, or domain purchase occurred. Full Definition of Done remains NOT SATISFIED.

## 2026-12-31 scheduled engineering run

- Repository metadata re-confirmed the canonical public repository and default branch `master`. The architecture document remains absent from master (default-branch file lookup 404) and present only on this Draft PR branch.
- PR #90 previous head `fb6ce1ae708381d5cb6ae930b995b54087960837` is verified by Run [#52554214496](https://github.com/hijaz7861/global-ai-platform/actions/runs/52554214496), SUCCESS 5/5; the jobs endpoint confirms all five jobs passed.
- Added a further negative regression test in PR #90 commit `1c980e931e8432df20154c65587426cc4923c5bb`: a non-owner organization member with active construction entitlement cannot delete the owner's shared project object; storage and owner download must remain intact. Exact-head workflow lookup currently returns no run, so CI is pending/not evidenced for this new commit.
- PR #90 and #87 review submissions and inline review threads remain empty; no owner approval is inferred. PR #90 remains Draft and stacked on PR #87.
- Master migration baseline remains documented as 0034. PR #69 and PR #83–#87 migration/runtime stack remains unmerged and requires a reconciled linear chain. No production migration was run.
- No PR merge, deployment, live Hatchable change, export/import, secret/provider activation, paid service or domain purchase occurred. Definition of Done remains NOT SATISFIED.

## 2026-12-31 current-head verification

- Reconfirmed default branch `master` at `11ad7da84e73126a450cb0d194e4859b90263a4a`. The master Alembic directory contains numbered revisions only through `0034_postgres_approval_nonces`; no candidate migration has been applied to master.
- PR #90's previous head `fb6ce1ae708381d5cb6ae930b995b54087960837` is covered by Run [#52554214496](https://github.com/hijaz7861/global-ai-platform/actions/runs/52554214496), SUCCESS 5/5, with all five jobs independently confirmed.
- Added `test_non_owner_cannot_delete_shared_project_attachment_object` on PR #90 in commit `1c980e931e8432df20154c65587426cc4923c5bb`. It asserts a separate organization member with active construction entitlement cannot delete the owner's shared object (404), that the stored bytes remain present, and that the owner can still download them.
- Exact-head workflow Run [#52998045989](https://github.com/hijaz7861/global-ai-platform/actions/runs/52998045989) is currently in progress for `1c980e931e8432df20154c65587426cc4923c5bb`: dependency-audit has passed; PostgreSQL integration and Python 3.11/3.12/3.13 test jobs are still running. No full CI success is claimed yet.
- PR #90 remains Draft and stacked on PR #87. PR #87 and #90 review submissions and inline review threads are empty; no owner approval is inferred. PR #89 remains Draft and unmerged.
- No PR merge, production deployment/migration, Hatchable modification or export/import, secret/provider activation, paid service or domain purchase occurred. Definition of Done remains NOT SATISFIED.


## 2027-01-01 exact-head CI completion

- GitHub Actions Run [#52998045989](https://github.com/hijaz7861/global-ai-platform/actions/runs/52998045989) for PR #90 head `1c980e931e8432df20154c65587426cc4923c5bb` completed with conclusion **SUCCESS (5/5)**.
- Independently fetched job results confirm dependency-audit, postgres-integration, Python 3.11, Python 3.12 and Python 3.13 all completed successfully. PostgreSQL migration application, schema verification and integration tests passed.
- The exact tested commit includes `test_non_owner_cannot_delete_shared_project_attachment_object`, which expects a non-owner delete attempt to return 404, verifies the stored object remains present, and verifies the owner can still download the original bytes.
- PR #90 remains Draft and stacked on PR #87; no owner review or inline review thread is present. Exact-head CI is not merge authorization.
- The canonical architecture document remains absent from master; the master migration baseline remains 0034. Candidate migrations and the runtime/security PR stack remain unmerged and require reconciliation.
- No PR merge, deployment, production migration, Hatchable change/export/import, secret/provider activation, paid service or domain purchase occurred. Definition of Done remains **NOT SATISFIED**.



## 2027-01-02 scheduled engineering audit — fresh GitHub evidence

- Repository metadata confirms the canonical repository remains public `hijaz7861/global-ai-platform`, default branch `master`. The latest commit returned for master is still `11ad7da84e73126a450cb0d194e4859b90263a4a` (2026-11-20); no newer master commit was returned.
- The architecture document is still absent from master: default-branch contents lookup returned 404. It remains on Draft PR #89, whose current head is `3723a1559ed1d22bcccf08c637e75576b83b3df7`. This addendum is being committed to that Draft branch only.
- PR #90 remains Draft/open/unmerged, based on PR #87. Its head `1c980e931e8432df20154c65587426cc4923c5bb` is now verified by exact-head Actions Run [#52998045989](https://github.com/hijaz7861/global-ai-platform/actions/runs/52998045989), completed SUCCESS. The jobs API independently confirms all five jobs succeeded: dependency-audit, postgres-integration, and Python 3.11, 3.12 and 3.13. This supersedes the 2027-01-01 in-progress statement above for this exact SHA.
- PR #90 review submissions and inline review threads returned empty arrays. PR #87 and PR #89 review submissions and inline review threads also returned empty arrays. Empty review results are not owner approval. PR #90 remains stacked on #87 and must not be merged independently.
- PR #89, #90, #87, #69, #83–#86, #20, #22 and #23 are still open Draft PRs in the current open-PR search. PR #22 is not merged; PR #23 is not merged. The separate MCP protocol verification for PR #20 remains outstanding.
- The current master baseline remains migration 0034 as recorded by prior direct tree inspection. Candidate migrations and the stacked PR #83→#87 runtime/security sequence remain unmerged. No single reconciled migration graph has been established or applied to master.
- No PR was merged, no branch was rebased or retargeted, and no production migration/deployment, live Hatchable modification, export/import, secret/provider activation, paid service or domain purchase occurred. Full Definition of Done remains **NOT SATISFIED**.

## Next engineering actions

1. Reconcile migration ancestry and revision identifiers across PR #69 and PR #83–#87 before proposing any integration; preserve a single linear Alembic upgrade path from master 0034 and test both empty-database and upgrade scenarios.
2. Inspect PR #87 and its parent PR #83–#86 as a complete stacked diff, then obtain exact-head CI and independent owner review for every dependency.
3. Verify PR #20 using authenticated Streamable HTTP POST requests for `initialize`, `tools/list`, and `tools/call`; do not infer protocol compatibility from a static unit test.
4. Complete disposable backup/restore and 46-table/object manifest reconciliation rehearsals before any Hatchable transition proposal. Live Hatchable remains untouched.



## 2027-01-02 migration ancestry comparison — concrete divergence found

A direct read of `migrations/versions` on master, PR #69's head branch, and PR #87's head branch establishes:

- Master contains 34 migration files, ending at `0034_postgres_approval_nonces.py`.
- PR #69 contains 39 migration files, adding 0035–0039.
- PR #87 contains 52 migration files, adding 0035–0052. Its 0035→0052 revision headers form a linear `down_revision` sequence in the inspected files.
- PR #69 and PR #87 have byte-identical Git blob IDs for migrations 0036, 0037, 0038 and 0039.
- **Migration 0035 is not identical across the two branches.** The PR #69 version defines `audit_events.entitlement_id` with a foreign key to `user_role_entitlements.id` (`ON DELETE RESTRICT`) and `actor_user_id` with a foreign key to `users.id` (`ON DELETE SET NULL`). The PR #87 version declares those same columns as non-nullable/nullable strings respectively, but omits both foreign-key constraints. The files have different blob IDs.
- This is a real schema divergence, not just a filename collision. Before integration, inspect the audit-event write paths, deletion semantics, SQLite batch migration behavior and PostgreSQL constraints, then select one intentional schema contract and add cross-dialect migration tests. Do not simply overwrite one file or combine both 0035 revisions.
- The PR #87 0036–0039 files match PR #69 exactly, but PR #87 continues with 0040–0052. This makes PR #69's 0035 variant the key reconciliation point before the later chain can be considered canonical.

This is a source-level comparison only. No migration was executed against a database in this run, and no production data or schema was changed.
