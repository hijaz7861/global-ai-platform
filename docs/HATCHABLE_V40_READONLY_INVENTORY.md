# Hatchable Version 40 — read-only inventory and migration gate

Inventory date: 2026-12-01. Scope: the existing live project \`hijaz-construction.hatchable.site\`, Version 40. This is a read-only structural inventory. No personal rows, property documents, identity documents, payment references, tokens, file bytes or secrets were retrieved. No project files, tables, deployments or records were changed.

## Verified project surface

| Item | Verified value |
|---|---:|
| Project state | Active |
| Current live deployment | Version 40 |
| Project files | 75 |
| API functions | 25 |
| Public/static files | 34 |
| SQL migrations | 14 (0001–0014) |
| Other files | 2 (\`AGENTS.md\`, \`hatchable.toml\`) |
| PostgreSQL tables | 46 |

API function inventory:

- \`/api/assistant\`, \`/api/assistant-admin\`, \`/api/backup\`
- \`/api/education\`, \`/api/education-admin\`
- \`/api/engagement\`, \`/api/engagement-admin\`, scheduled \`/api/jobs/follow-up\`
- \`/api/management\`, \`/api/marketplace\`, \`/api/marketplace-action\`, \`/api/marketplace-admin\`
- \`/api/media-upload\`, \`/api/phone-otp\`
- \`/api/property-action\`, \`/api/property-admin\`, \`/api/property-marketplace\`, \`/api/property-submit\`
- \`/api/provider-workspace\`
- \`/api/supplier-account\`, \`/api/supplier-admin\`, \`/api/suppliers\`
- \`/api/transport-action\`, \`/api/transport-marketplace\`, \`/api/unsubscribe\`

The 34 public/static files include the dashboard, construction estimator, supplier/marketplace, property, transport, education, workforce, assistant, customer-engagement and admin screens. The 14 SQL migrations are the Hatchable database history and are not interchangeable with the portable platform's Alembic migrations.

## Database inventory and aggregate row counts

Exact \`COUNT(*)\` aggregates were read for all 46 tables on 2026-12-01. Only counts were returned; no row contents were selected.

| Table | Rows | Table | Rows |
|---|---:|---|---:|
| users | 3 | clients | 0 |
| projects | 0 | quotes | 0 |
| transactions | 0 | labour_entries | 0 |
| material_entries | 0 | pricing_items | 0 |
| audit_events | 2 | suppliers | 1 |
| supplier_products | 0 | quote_requests | 0 |
| workforce_profiles | 0 | service_requests | 0 |
| material_orders | 0 | platform_reviews | 0 |
| platform_media | 0 | platform_fee_settings | 1 |
| property_listings | 0 | property_payments | 0 |
| property_transactions | 0 | transport_profiles | 0 |
| transport_vehicles | 0 | transport_bookings | 0 |
| transport_registration_fee_settings | 1 | teacher_profiles | 0 |
| academies | 0 | courses | 0 |
| course_enrollments | 0 | course_materials | 0 |
| student_profiles | 0 | platform_education_settings | 1 |
| membership_plans | 3 | user_memberships | 0 |
| registration_fee_payments | 0 | platform_fee_payments | 0 |
| platform_otp_attempts | 0 | user_phone_verifications | 0 |
| workforce_registration_fee_settings | 4 | assistant_runtime_settings | 1 |
| engagement_leads | 0 | engagement_messages | 0 |
| engagement_conversations | 0 | engagement_chat_messages | 0 |
| engagement_agent_events | 0 | engagement_unsubscribe_tokens | 0 |

The aggregate is 17 rows across the current schema: 3 users, 1 supplier, 2 audit events and 11 configuration/plan rows. The remaining business tables currently report zero rows. \`platform_media\` reports zero rows and zero metadata bytes. These are point-in-time counts, not a promise that future data will remain empty.

## Sensitive-field classification — names only

The schema contains personal, commercial and regulated operational fields that must be treated as restricted during export:

- Accounts: \`users.email\`, \`name\`, \`hatchable_user_id\`, \`google_sub\`; phone verification E.164 values.
- Clients/projects/quotes: phone, address, notes, customer names, contract amounts, BOQ/line items and worker names.
- Suppliers: contact name, phone, WhatsApp, address, location coordinates and product catalogue.
- Transport: owner/operator names and phone numbers, registration numbers, document references, identity/age-verification references and coordinates.
- Property: seller phone, private address, GPS coordinates, \`document_keys\`, seller declarations, title/dispute state, payment references and buyer/seller transaction identifiers.
- Education: student display names, age bands and guardian-consent flags; teacher qualifications, adult declaration and age-verification references; course materials and resource URLs; enrolment payment references.
- Workforce: phone, coordinates, identity/age-verification references and adult declarations.
- Customer engagement: lead email/phone, free-text interests, marketing/channel consent, message text, delivery references and unsubscribe-token hashes.
- Finance/audit/media: payment references, fee settings, audit summaries, media storage keys, content types and byte counts.

No values from these fields were retrieved. Property deed/identity-document bytes and storage objects were not opened.

## Backup/export capability assessment

The deployed \`GET /api/backup\` function declares \`access = 'admin'\`. Read-only access-tier checks returned 401 for a public caller and 403 for a signed-in end user; the handler was not executed for those callers.

The current backup function selects 17 tables:

\`clients\`, \`projects\`, \`transactions\`, \`labour_entries\`, \`material_entries\`, \`pricing_items\`, \`quotes\`, \`audit_events\`, \`suppliers\`, \`supplier_products\`, \`quote_requests\`, \`workforce_profiles\`, \`service_requests\`, \`material_orders\`, \`platform_reviews\`, \`platform_media\`, \`platform_fee_settings\`.

It does **not** cover all 46 tables. It omits, among others, user/account mappings, property listings/payments/transactions, transport profiles/vehicles/bookings, education and enrolments, engagement/consent data, membership/payment verification, phone verification and several fee/configuration tables. It has no paired import endpoint in the 25-function inventory, no complete dependency manifest, no demonstrated checksum/restore rehearsal, and no media-byte export. It must not be described as a complete backup or migration package.

The existing \`POST /api/media-upload\` route accepts JPEG/PNG/WebP/MP4/WebM up to 15 MiB, checks basic file signatures and stores metadata in \`platform_media\` with moderation pending. It is not a malware scanner and is separate from property \`document_keys\` and other storage references. The public marketplace route resolves approved media through storage URLs. The property public listing query deliberately omits \`address_private\` and \`document_keys\`; preserve that separation in any portable API.

## Access-policy review item

\`hatchable.toml\` currently declares public read/write table access for \`engagement_leads\`, \`engagement_messages\` and \`engagement_unsubscribe_tokens\`, with a comment explaining the scheduled follow-up worker's no-user context. The \`/api/engagement\` route itself is declared \`access = 'user'\` and a public access-tier check returned 401; the engagement-admin route rejected a signed-in end user with 403. These route checks do not prove whether direct table access is exposed to browser clients. Treat the public table policy as a high-priority security review item; verify effective client access in an isolated clone and replace it with a least-privilege scheduler/service identity before any data migration. Do not change the live policy without an approved, tested plan.

## Required staged export/import and reconciliation gate

Before any live data or media moves:

1. Obtain owner approval for a read-only export window and an isolated staging clone; do not run the current backup endpoint as admin until its scope and handling of personal data are approved.
2. Build a versioned export manifest for all 46 tables, preserving primary keys, foreign keys, dependency order, schema version, row counts and per-table canonical checksums. Include explicit exclusions and redaction rules.
3. Inventory object storage separately: map every \`storage_key\` / \`document_keys\` reference to object size, content type, checksum, owner, moderation/title status and retention class. Never copy identity/deed files into public buckets.
4. Define identity mapping for Hatchable users to portable users and tenant/org memberships; preserve provenance without treating an unverified seller declaration as title verification.
5. Rehearse import into an empty disposable PostgreSQL database, then upgrade-path import into a second disposable database. Reconcile counts, checksums, financial totals, fee/payment states, consent/opt-out state, audit sequence and media references.
6. Test idempotent re-run, interrupted import recovery, duplicate detection, rollback/restore and access-control negatives. Require zero unexplained count/hash/financial discrepancies.
7. Obtain owner review of the reconciliation report and cutover/rollback plan. Only then propose any production migration. The current live Hatchable deployment must remain untouched until that gate is approved and tested.

## Evidence and limitations

- Inventory source: live Version 40 project metadata, \`get_schema\`, \`list_files\`, \`list_functions\`, \`list_deployments\`, read-only reads of \`api/backup.js\`, \`api/media-upload.js\`, \`api/marketplace.js\`, \`api/property-marketplace.js\`, \`api/engagement.js\` and \`hatchable.toml\`.
- Row counts: read-only aggregate \`COUNT(*)\` queries across all 46 tables at the inventory date.
- Access gates: \`run_function\` as public/user for backup and engagement admin routes; no admin export or data-bearing endpoint was invoked.
- No file, table, record, secret, deployment, environment variable, DNS record or live Hatchable setting was changed.
