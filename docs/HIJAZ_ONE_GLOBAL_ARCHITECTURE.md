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
