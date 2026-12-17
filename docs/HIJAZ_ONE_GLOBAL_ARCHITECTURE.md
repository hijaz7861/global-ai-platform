# HIJAZ ONE — Global Architecture and Definition of Done

**Product:** HIJAZ ONE — Integrated Business & Services Ecosystem  
**Canonical repository:** `hijaz7861/global-ai-platform`  
**Status:** Engineering in progress; release Definition of Done is NOT SATISFIED.  
**Last verified:** 2026-12-07 (GitHub evidence; no production environment changed).

## 1. Product and safety invariants

- Preserve the complete Git history of `hijaz7861/global-ai-platform`. Repository rename to `hijaz-one` is a final release task only.
- The existing live Hatchable application at `https://hijaz-construction.hatchable.site` remains authoritative until an owner-approved, isolated export/import and reconciliation rehearsal passes. Do not modify, replace, migrate or delete it as part of routine engineering.
- `hijaz1.com` ownership is unconfirmed. No purchase, paid service or DNS cutover is authorized.
- Keep implementation PRs Draft until exact-head checks, security review and owner approval. Never merge, deploy, change secrets, enable real payment/communications providers or delete production data autonomously.
- Never activate paid entitlements from user-submitted references. Require authorized manual review or a cryptographically verified, idempotent provider webhook. Professional roles require adult verification; student-minor guardian consent is a separate control.
- Seller declarations are not property-title verification. Straight-line GPS is not road distance or ETA.

## 2. Verified canonical baseline (2026-12-07)

- Default branch: `master`, head `11ad7da84e73126a450cb0d194e4859b90263a4a`.
- Master Alembic revision: `0034_postgres_approval_nonces`. The migration tree on master contains revisions 0001–0034; candidate revisions on unmerged PR branches are not part of master.
- PR #21 AI Agent Operating Layer is merged at `21480c93f105052ad35f343b84a6f7858de5631d`.
- PR #20 read-only MCP bridge is Draft/unmerged. CI or GET health does not satisfy the required authenticated Streamable HTTP POST sequence: `initialize`, `tools/list`, and `tools/call`.
- PR #22 architecture/roadmap is Draft/unmerged. Its architecture file is on `integration/hijaz-one-platform-v2`; it is not present at this canonical path on master.
- PR #23 multi-role entitlement foundation is Draft/unmerged. Do not treat revision 0035 or its tests as merged.
- PR #86 verified-email security and PR #87 construction attachment authorization are Draft/unmerged, stacked on older branches. PR #87 head is `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`; its description records earlier CI on `84deb88`, but explicitly says the follow-up code commit `c8eb595` and documentation head have no exact-head CI. No submitted review or inline review threads were returned for #87.
- PR #88 Dependabot cryptography range update targets master at head `112f22e45e1291e61389f7458dc1a7c4d556bc31`. Exact-head workflow run [47748296512](https://github.com/hijaz7861/global-ai-platform/actions/runs/47748296512) completed successfully with all five jobs: Python 3.11, 3.12, 3.13, PostgreSQL integration and dependency/security audit. This is evidence for #88 only, not for the master head or unrelated PRs.
- The repository currently has an open Dependabot update; dependency changes still require normal review and must not be silently merged.

## 3. Hatchable Version 40 source inventory — read-only

The recorded inventory reports 46 PostgreSQL tables, 25 API functions, 75 project files and 14 Hatchable SQL migrations (0001–0014). Business domains include construction/projects/BOQ/quotes/cashbook/labour/materials; suppliers and procurement; transport/vehicles/bookings; property; workforce/hiring; education; bilingual customer engagement/consent; and admin governance.

The existing admin-only `GET /api/backup` selects 17 of the 46 tables, exports media metadata/storage keys but not object bytes, and has no paired import endpoint in the inventoried API function set. It is not a complete backup or migration artifact. Do not execute it against production as a substitute for a designed export.

No business records, identity documents, deeds, media bytes or secrets were copied in this inventory. The live application remains unchanged.

## 4. Target architecture

Use a modular monolith before considering microservices:

- FastAPI API with explicit identity, organization/tenant, ownership and entitlement boundaries.
- Independent durable worker and scheduler using database-backed queue/outbox patterns and idempotent handlers.
- PostgreSQL with Alembic; SQLite remains useful for fast tests but does not replace PostgreSQL integration coverage.
- S3-compatible object-storage interface with quarantine/scanning states, checksums, access control and retention policy.
- Provider-neutral email, SMS, WhatsApp, payments, maps/routing and AI interfaces. No real provider activation without owner-supplied credentials and explicit setup.
- Docker Compose local/portable runtime, health/readiness, graceful shutdown, structured redacted logs, secret injection, backup/restore and operational runbooks.
- Decimal-safe monetary values, ISO 4217 currencies, auditable FX rates, country/locale/time-zone/address policies, tax configuration hooks, signed/idempotent webhooks, refunds, disputes, settlement and reconciliation.
- AI controls: trusted approval issuer/release API, checkpoints/resumption, bounded orchestration, memory retention/deletion, automatic skill selection, token/cost reservation, provider health/circuit breakers, DLP, evaluation/observability and sandboxed tool permissions.

## 5. Multi-role entitlement invariants

Use normalized role definitions and per-user/per-organization entitlements, not a mutable global `user.role` field. Enforce lifecycle, fee policy, verification, adult age policy, expiry, suspension and revocation on every protected endpoint. A role grant in one organization or vertical must not authorize another. Payment evidence is not payment verification. Audit transitions append-only and avoid storing secrets or sensitive document contents.

## 6. Release Definition of Done

Release is blocked until every applicable item has direct evidence:

1. **Migrations:** clean install from an empty PostgreSQL database; linear, reviewed Alembic graph; supported upgrade path; SQLite compatibility where claimed.
2. **Security:** no unresolved high/critical findings; verified email for privileged actions; tenant, role, ownership and resource-scope positive/negative tests; concurrency and revocation tests; safe upload/quarantine/scanning lifecycle; secret and PII redaction.
3. **Verticals:** all source workflows mapped from inspected Hatchable schema/API, then implemented with ownership, moderation, audit, fee and regression coverage. Unknown source behavior must remain explicitly unmapped, not guessed.
4. **Commerce:** decimal-safe multi-currency ledger; signed/replay-safe webhooks; idempotent payment intents; refunds, disputes, commissions, settlement and reconciliation; provider credentials and activation only by owner.
5. **AI:** human approval, resumable execution, bounded agent/tool permissions, cost controls, retention/deletion, DLP and observability.
6. **Portability:** independent API/worker/scheduler, PostgreSQL, object storage, provider adapters, health/readiness, structured logs and secret management run on an independent container host.
7. **Recovery:** encrypted backup, verified restore, object recovery, operational runbooks and a rehearsed recovery drill.
8. **Hatchable transition:** owner-approved staging export scope; complete manifest for all 46 tables and referenced object bytes; redaction/minimization; identity and tenant mapping; idempotent import; row-count, checksum, FK, financial, consent, audit and media reconciliation; interrupted-import recovery, rollback and restore; zero unexplained discrepancies; owner-approved cutover plan. Until then the live Hatchable system is untouched.
9. **MCP:** authenticated Streamable HTTP POST interoperability for initialize, tools/list and tools/call, with least privilege and negative tests.
10. **Release governance:** exact-head CI for release candidate, PostgreSQL integration, dependency/security audit, operational and portability rehearsal, owner review and explicit release approval.
11. **Branding:** only after all gates pass, propose repository rename to `hijaz-one`, preserving history and updating remotes, workflows, docs, integrations and automation targets. Domain use requires verified ownership and separate owner authorization.

## 7. Immediate verified engineering queue

1. Reconcile stacked Draft PR dependencies before reviewing or merging: role entitlements → verified-email and storage foundations → construction attachment slice. Do not rebase blindly; inspect migration parentage and conflicts at every step.
2. Run focused tests and exact-head CI for the latest PR #87 code head; previous CI on an earlier commit is not transferable.
3. Complete entitlement lifecycle and endpoint coverage, including expiry, suspension/revocation, verified email, adult professional eligibility and organization uniqueness.
4. Complete the MCP authenticated POST protocol test.
5. Build a versioned, redacted 46-table plus object manifest and disposable PostgreSQL import/restore rehearsal. No production export.
6. Continue missing verticals, commerce, AI controls and portable-host release gates.

**Current decision:** NOT RELEASE READY. This document is a canonical master-branch baseline proposal, not owner approval, migration approval, production readiness or a deployment instruction.

## 8. Fresh repository audit — 2026-12-10

This section supersedes earlier queue assumptions where the live GitHub metadata below differs. It is an audit of public repository metadata and PR records, not a local test or release certification.

### Canonical state
- Repository default branch remains `master`; latest commit remains `11ad7da84e73126a450cb0d194e4859b90263a4a`.
- The canonical architecture document in this PR is still not present on `master`; PR #89 remains Draft and unmerged.
- Master migration directory is `migrations/versions`. Its current master lineage is the 0001–0034 chain; PR candidate revisions must not be treated as applied.

### Consolidated role/vertical candidate
- PR #69 is the current consolidated integration candidate and targets `master` directly. Its current PR head is `0d65de4b80081a5096a31bf446035fbd4099383e`, not the older `12786917...` SHA mentioned in an earlier PR-body verification note.
- The exact current PR head has a completed successful workflow run [#45855196934](https://github.com/hijaz7861/global-ai-platform/actions/runs/45855196934), whose GitHub run record identifies that exact head SHA and PR #69. This run is dated 2026-11-26; it is not fresh evidence of a new run on 2026-12-10 and must not be represented as such.
- PR #69 declares candidate migrations `0035_role_entitlements` → `0036_transport_marketplace` → `0037_construction_operations` → `0038_construction_quotes` → `0039_construction_cashbook`. These are candidate revisions on the PR branch, not master migrations.
- PR #69 remains Draft/unmerged. No inline review threads were returned. Its successful CI does not constitute owner approval, real-database upgrade rehearsal, backup/restore evidence or release authorization.

### Separate role refresh candidate
- PR #63 remains a separate Draft/unmerged integration candidate with head `fe01c3bebd8b6dfc383ad0754de4b379da8abec9`. Its base is an older commit (`5add4c1...`), not the current master SHA. Its earlier successful workflow run cannot be used as proof that PR #69 or any downstream PR has passed.
- PR #63's description documents a role migration `0035_role_entitlements` from its own refreshed base. Do not combine that migration file independently with PR #69's 0035. Select and review one canonical role implementation, then reconcile dependent verticals against its exact migration parentage.

### Downstream dependency order (candidate only)
- PR #69 is the safest currently documented integration anchor because it targets current master directly and contains the role + supplier + transport + construction foundation.
- PRs #70–#81, #83–#87 are separate or stacked candidates. Their branch ancestry, file overlap, migration revisions and exact-head workflow results must be checked individually before integration. PR number order alone is not a dependency graph.
- PR #87's current head `cfef6bcacce5e70a35de9a25fdd3f9855740e74c` has no workflow run returned for its exact head in this audit. Earlier CI on another SHA is not transferable.
- PR #20 MCP still lacks authenticated Streamable HTTP POST evidence for initialize, tools/list and tools/call.
- No PR was merged, no workflow was re-run, and no production/Hatchable data was accessed or changed during this audit.

### Next safe engineering action
1. Review PR #69's current diff and all migrations 0035–0039 against master 0034, including SQLite/PostgreSQL dialect behavior and downgrade safety.
2. Inspect the exact PR #69 run's job matrix/logs and verify which checks it actually executed; preserve its date and SHA in all claims.
3. Compare PR #63 and PR #69 role models/tests, then document a single selected source of truth without merging either.
4. Reconcile one downstream PR at a time onto the selected base; run focused tests locally or in an authorized environment before spending Actions minutes.
5. Keep all candidates Draft until owner review, existing-database upgrade rehearsal, restore and the remaining release gates pass.

**Audit outcome:** repository remains NOT RELEASE READY. The migration 0035–0039 sequence is a PR #69 candidate chain only; master remains at 0034. No migration was executed.


## 2026-12-17 scheduled engineering audit — exact current GitHub state

Repository metadata and refs were fetched directly from GitHub on 2026-12-17:
- Default branch is still `master`, at `11ad7da84e73126a450cb0d194e4859b90263a4a`; the master ref was independently fetched. The repository's default-branch architecture document path still returns 404, so this canonical document remains on Draft PR #89 and is not yet part of master.
- There are 45 open pull requests. The active integration chain is highly stacked; PR #87 is based on PR #86, #86 on #85, #85 on #84, and #84 on #83. These are not independent master-based branches.
- PR #22 is confirmed open, Draft and unmerged (head `34bd2027845ea3fd55a041a5e05d616798d232a4`). PR #20 is open/Draft/unmerged. PR #23 is open/Draft/unmerged and reports mergeability false. Do not treat the original baseline assumptions as merged.
- PR #69 is open/Draft/unmerged, targets master directly, and current head is `c923b4aa81c17e8c25689a816e94c24749b52173`. Exact-head workflow run [#49582789719](https://github.com/hijaz7861/global-ai-platform/actions/runs/49582789719) is completed/success; all five jobs passed (dependency audit, PostgreSQL integration, Python 3.11/3.12/3.13). No inline review threads were returned.
- PR #63 is open/Draft/unmerged, targets master directly, head `fe01c3bebd8b6dfc383ad0754de4b379da8abec9`. Exact-head workflow run [#44920981420](https://github.com/hijaz7861/global-ai-platform/actions/runs/44920981420) is completed/success; all five jobs passed. This is separate evidence for PR #63 only. No inline review threads were returned.
- The two candidate files named `0035_role_entitlements.py` have the same revision and parent (`0035_role_entitlements` / `0034_postgres_approval_nonces`) but are not byte-equivalent. PR #69's version adds database foreign keys on `role_entitlement_events.entitlement_id` (RESTRICT) and `actor_user_id` (SET NULL); PR #63's inspected version declares those columns without foreign keys. Both include SQLite append-only triggers. This is a concrete schema divergence, not merely a duplicate filename. Do not select by PR number or merge both. PR #69 is the newer current-master candidate, but its full migration chain and downstream dependencies still require review and rehearsal.
- PR #87 current head remains `cfef6bcacce5e70a35de9a25fdd3f9855740e74c`; exact-head workflow lookup returned no runs. No CI pass is claimed for that head. Its inline review thread list was empty.
- PR #89 head is `37c9a5e5e0a63ba42bdd0eb9004ae29919d774d2`; exact-head workflow run [#48612912241](https://github.com/hijaz7861/global-ai-platform/actions/runs/48612912241) completed successfully with all five jobs passing. PR #89 remains Draft/unmerged and has no inline review threads.

### Revised safe integration decision
1. Treat PR #69's migration 0035 as the preferred review candidate because it is based directly on current master and includes the stronger event foreign keys. This is a review preference, not approval or merge authorization.
2. Retain PR #63 as a comparison source only. Before integration, compare all models, API behavior, tests, indexes, constraints, and migration downgrade paths; explicitly reconcile the FK divergence in tests for both SQLite and PostgreSQL.
3. Do not rebase or merge the stacked PR #83–#87 chain blindly. First validate each parent and migration head in sequence, starting at PR #83, then #84, #85, #86 and #87. The current #87 head has no exact-head CI evidence.
4. Run no redundant workflow in this audit; the three successful exact-head runs above were read-only fetched evidence. No application code or migration was changed, no database was migrated, and no production/Hatchable system was accessed.

**Current release gate:** NOT RELEASE READY. Master remains at migration 0034; role/vertical migrations remain candidate-only. Authenticated MCP verification, full portable runtime/backup rehearsal, Hatchable export/import reconciliation, and owner review remain outstanding.
