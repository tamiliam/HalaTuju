# HalaTuju — architecture (current state, v3.0.0)

Written at the v3.0.0 release cut (2026-10-06) as the release workflow's architecture review. It
describes the system **as it is**; how it got here is in `CHANGELOG.md` and `docs/sprint-history.md`.
Operating detail (deploy steps, env vars, gates) is in `halatuju_api/CLAUDE.md`; the domain rules the
code depends on are in `docs/domain-rules.md`.

## What changed since the last release (v2.0-rc, 2026-03-20)

v2.0-rc was a course-recommendation site: a Django API, a Next.js front end and one Supabase
database. v3.0.0 is that **plus a multi-tenant bursary platform**. Structurally:

- a third Django app, `apps/scholarship` (169 migrations, ~215 new routes), now larger than the rest;
- tenancy: **organisation → gift (programme) → intake year (cohort)**, with an organisation fence on
  every admin endpoint and a gift gate inside it;
- outside services the course guide never needed: Cloud Vision, Gemini (and OpenAI as a fallback),
  Brevo SMTP, Twilio (WhatsApp, Verify), Google Workspace (Meet, Drive, Sheets — keyless), Vircle
  (the eWallet that pays students), Cloudflare Turnstile, Sentry;
- scheduled work: Cloud Scheduler → a secret-guarded cron endpoint on the running api, plus one Cloud
  Run Job (`release-decisions`);
- the deploy is gated: both Cloud Build triggers run the test suites before anything is pushed, and
  code-standard budgets are tests inside that gate.

## The pieces

```
 Browser ──► halatuju-web (Next.js 15, Cloud Run, Node 24)
   │            student pages · /admin console · /sponsor portal
   │  Supabase Auth (3 PKCE clients: student / admin / sponsor) — sign-in only
   ▼
 halatuju-api (Django REST, Cloud Run, asia-southeast1)
   ├─ apps/courses      course guide: eligibility (golden masters), ranking, quiz, search,
   │                    profiles, IC claim, organisations, staff (PartnerAdmin), themes
   ├─ apps/reports      the AI counsellor report
   └─ apps/scholarship  the bursary platform (below)
        │
        ├─► Supabase PostgreSQL (Singapore) — one database, RLS on every table
        ├─► Supabase Storage — private `b40-documents` bucket (+ weekly GCS backup)
        ├─► Cloud Vision · Gemini · OpenAI (fallback)      document reading, drafting
        ├─► Brevo SMTP · Twilio WhatsApp / Verify           student, staff, sponsor mail
        ├─► Google Workspace via keyless DWD                Meet links, Drive filing, the relay Sheet
        └─◄► Vircle (Airtable webhooks)                     who to onboard ↔ which wallet

 Cloud Scheduler ──POST /api/v1/internal/cron/<job>/ (X-Cron-Secret)──► halatuju-api
 Cloud Run Job `release-decisions` (api image, follows each deploy) ──► send_pending_decision_emails
```

## The course guide (apps/courses, apps/reports)

- **Eligibility** is a hybrid engine: `CourseRequirement` rows load into a pandas DataFrame at start-up
  (`CoursesConfig.ready()`); `engine.py` (SPM) and `stpm_engine.py` (STPM) are pinned by golden
  masters — SPM 5,319, STPM 2,025 (2,026 until 2026-10-29: one subject counted twice). Matric/STPM pre-U tracks are `pathways.py`.
- **Ranking** (`ranking_engine.py`, `stpm_ranking.py`) adds fit scores from the quiz signals
  (`quiz_engine.py`, `stpm_quiz_engine.py`, RIASEC for STPM).
- **Catalogue upkeep** is manual and annual (MOHE e-Panduan scrapes, UP_TVET inventory); the
  read-only Course Data dashboard and its weekly health check show freshness and broken links.
- **Reports** (`apps/reports`) write a counsellor narrative with Gemini, OpenAI as the fallback.
- **Identity**: a student profile is keyed on the Supabase user; the IC claim is a LINK
  (`ProfileLoginAlias`) resolved in `SupabaseAuthMiddleware`, which sets `request.auth_sub` (who holds
  the token) and `request.user_id` (whose student data). `NricGateMiddleware` blocks data access
  without an IC.

## The bursary platform (apps/scholarship)

The student's road, and the module that owns each step:

| Step | What happens | Where it lives |
|---|---|---|
| Apply | The apply link names a gift (`?p=<code>`); the intake answer and ONE apply gate decide | `views.py` intake, `services/apply_gate.py`, `student_status.py` |
| Score | A silent deterministic shortlist at submit; the reveal email after an embargo | `shortlisting.py`, `send_pending_decision_emails` |
| Documents | Upload → stage → judge → promote; Vision OCR, deterministic parsers, Gemini fallback, genuineness signature models | `vision.py`, `doc_parse*.py`, `genuineness/`, `promotion.py`, `document_snapshot.py` |
| Income | Per-earner evidence, STR precedence, salary route, declared-wage ask | `income_engine/`, `income_shown.py`, `income_str_ownership.py`, `verdict_income_salary.py` |
| Verdict | Facts with confidence bands (Identity · Academic · Pathway · Income); versioned | `verdict_engine.py` (`VERDICT_ENGINE_VERSION`), `verdict_ladder.py`, `pathway_engine.py`, `offer_pathway.py` |
| Check 2 | AI clarify queries to the student, resolution items, the Action Centre | `check2_queries.py`, `resolution.py`, `help_engine.py` |
| Interview | Reviewer assignment, proposed times, booking, Meet link, reminders (email + WhatsApp) | `scheduling.py`, `meeting.py`, `whatsapp.py`, `review_sla.py` |
| Decide | Reviewer verdict → QC gate (accept / reopen / decline) → recommended | `services/`, `reopen.py`, `closure.py` |
| Sponsor | Anonymised pool, wallet credits with a maker/approver chain, funding, terms | `pool.py`, `sponsorship.py`, `sponsor_terms.py`, `views_sponsor.py` |
| Award | Offer email after a cool-off, Vircle onboarding, the bursary agreement (dark) | `award.py`, `vircle.py`, `vircle_airtable.py`, `contracts.py`, `bursary.py` |
| Pay | Payment runs per gift (maker → finance checker → approver), Drive filing, Vircle email | `payments.py`, `disbursement.py` |
| Spend | Vircle spending reports read from Drive, categorised, summarised for officers and sponsors | `spending_import.py`, `spend_category.py`, `spend_summary.py`, `spend_sponsor.py` |
| Bill | Usage meter, cost ledger, tenant invoices and receipts | `usage.py`, `platform_cost.py`, `invoicing.py` |

**The console** (`/admin`) is one route registry behind a scope sidebar, a breadcrumb with
organisation and gift switchers, and a command palette. Organisations configure their own
programme (requirements catalogue, document limits, interview grid, clocks, comms templates, apply
copy, theme with a contrast gate, Overview layout). Requests (`org_requests.py`) is the tenant's
channel to the engineer: forms, an AI triage, an engineer's analysis, owner-gated quotes.

**Emails** live in the `emails/` package; a golden master pins every rendered email in three
languages. Partner, sponsor and student comms each have a platform switch and a per-template switch.

## Tenancy and access

- **Organisation** (`partner_organisations`) owns gifts, staff, templates, themes and billing.
  Referral organisations are a different thing and never grant access. Since the sources-and-referrals
  arc (2026-10-19) there are three categories: organisations (`tenants()`); SOURCES
  (`referral_sources`, owned by an organisation; each application keeps its own answer,
  `referral_code` / `source`); and platform REFERRAL PARTNERS (`partner_organisations` rows marked
  `is_referral_partner`, marked by a super; a `?ref=` link fills `referred_by_org` and the
  course-selector chip). The bursary never writes the profile's referral columns.
- **Gift** (`scholarship_programmes`, code + aliases) owns intake years, the apply copy, the agreement
  template, payment runs and spending. **Intake year** (`scholarship_cohorts`) holds the academic
  thresholds and the "born in" state rule (`allowed_birth_states`), and has four states, one final.
  From criteria Sprint 2 the gate reads its `criteria` (JSON, nullable): the rules as one tree
  (`apps/scholarship/criteria.py`; results, merit, income and born-in sections, the course-start
  flag). NULL keeps today's meaning: the requirement columns read live, exactly the old gate
  (`criteria.tree_of`). `build_criteria_trees --apply` stores the trees (intake 5's CGPA trap
  switches off there, not at deploy). The columns stay; the old admin form rebuilds a STORED tree
  from them on a requirement save and leaves a NULL one NULL.
- **Roles** (`PartnerAdmin.role`): super, org_admin, admin, reviewer, qc, finance, partner. Sponsors
  are a separate identity. Fences: `_AdminBase` (`_org_scoped` / `_org_allows`), the gift narrowing
  (`?programme=`), assignment for reviewers. Full matrix: `docs/scholarship/role-matrix.md`; review:
  `docs/security-posture.md`.

## Data

- One Supabase PostgreSQL database for both products. RLS is on for every table (an event trigger
  switches it on at creation); the scholarship tables are deny-all to the public key and reached only
  through Django with the service role; the four advisory tables are read-only to students.
- Documents: private bucket `b40-documents`, mirrored weekly to the GCS bucket named by
  `DOCUMENT_BACKUP_BUCKET`. Daily database backups (Supabase Pro); no point-in-time recovery, by choice.
- Migrations are applied to production BY HAND before the code that needs them (the triggers never
  run `migrate`); `docs/releases/v3.0.0-migrations.md` lists every file.
- Rate limits use the database cache table `django_cache` (shared across instances).
- Student maintenance tables (2026-10-29 onward): `student_activity` (the file's log), `results_expectations`,
  `student_email_templates` / `student_email_switches` / `student_email_log` (Student communications, S4b–S6a) and
  `letters` / `letter_templates` (S6b): a letter's text frozen at issue, its PDF at `<org>/<app>/letters/<id>.pdf`
  in the private bucket, never edited or deleted (withdrawn with a reason instead).
- Partner, reviewer and invitation email wording (TD-966, 2026-12-12; scholarship 0229): `partner_email_templates.organisation_id` (nullable, CASCADE). NULL = the platform default (partial unique on `kind`); a set value = that organisation's own copy (partial unique on `organisation_id, kind`). Read only through `apps/scholarship/partner_templates.py` (the copy, else the default; one query); `seed_partner_email_templates` reads, creates and resets the defaults only (its `--reset` never touches an organisation's copy). No new table, so no new RLS policy. Reversing 0229 fails while any organisation copy exists: delete the copies first.
- Staff activity (common profile S3, 2026-10-31): `staff_activity` — one row per thing a staff member or source
  user did (actor, organisation, a verb from a closed list, subject type + id, a `meta` of ids and codes only,
  `created_at`, `backfilled`). Own-only (rows go with the person), ids never copied text, `subject_id` not a
  foreign key (a purge never touches it). Written only by `apps/scholarship/staff_activity.record`, best-effort.
  Read only through `GET admin/me/activity/` (`staff_activity_read.py`: own rows; names decided at read time, D8);
  rebuilt from older records by `backfill_staff_activity` (S4; rows marked `backfilled`).
- Staff membership (Sprint M1a, 2026-11-10; courses 0096): `partner_admins.archived_at` / `archived_by_email` (a
  Delete with records ARCHIVES the row: off every list, out of reach by id, name kept; a re-invite restores the same
  row; `apps/courses/staff_archive.py`, `apps/scholarship/mentor_archive.py`) and the role `member` ("No group").
  Unfinished work per group: `apps/scholarship/staff_work.py`. The Staff list: `GET admin/staff/`
  (`apps/courses/views_staff_list.py`, rows in `apps/scholarship/staff_list.py`). Read fence for the person page:
  `apps/courses/staff_fence.staff_target_readable`.
- Stored role membership (ACCESS-BY-SWITCHES S6a, 2026-12-06; courses 0103): `team_role_memberships` — `partner_admin`
  (PROTECT), `role` (`admin` | `reviewer` | `org_admin`, CHECK), `joined_at` (db default now), `joined_by` /
  `left_by` (SET_NULL; NULL for a sign-in or the D1 seed), `left_at` (NULL while in the role), `invitation`
  (SET_NULL). History is kept: a Leave stamps `left_at`, never deletes; at most one open row per person and role
  (partial unique index). In S6a a DUAL WRITE only: written by `apps/courses/staff_membership.sync` beside the derived
  tables, read by nothing yet (S6b turns the readers); seeded by `seed_role_memberships` (D1). The Mentor role stays
  on the mentor record. RLS on, one `service_role` policy.
- Notes for the reviewer (request #55, 2026-11-07; scholarship 0205): `reviewer_notes` — `application`
  (CASCADE), `body` (varchar 2000, CHECK not empty), `author` (SET_NULL) + `author_email` (counted by
  `staff_footprint`), `created_at`; oldest first. Append-only (no edit or delete endpoint; `save()` refuses an
  update). Written only by `reviewer_notes.add_note`; read only by `GET/POST admin/scholarship/applications/<pk>/
  reviewer-notes/`. Never in a student or sponsor payload or an AI prompt (`test_reviewer_notes.py` lists the
  only modules that may name it). RLS on, one `service_role` policy.
- Kept OCR text (OCR-first S0b, 2026-11-18; scholarship 0214): `applicant_document_ocr_text` — one row per
  document (`document` is the primary key, CASCADE, also `ON DELETE CASCADE` in the database, from 0214's hand-run
  SQL only), `text` (one joined text exactly as the read saw it: a digital PDF's whole text layer, or Cloud Vision on
  the image / page 1 of a scan; at most 200,000 characters, the head plus a cut marker), `source` (`pdf_text_layer` /
  `vision_ocr` / `other`), `reader` (which read stored it), `stored_at`. Written only by `ocr_keep.keep`, called from
  `vision/ocr.py` (`ocr_document_full`, `ocr_document`), after the caller's commit (`on_commit`, robust);
  best-effort, never fails the read; a blank read keeps the earlier text. A side table so the hot `applicant_documents` rows stay small. PRIVATE:
  no reverse accessor, no serializer, admin or export, never copied into `vision_fields` (`test_ocr_keep.py` lists
  the only modules that may name it). Not kept for the MyKad read (`extract_mykad` returns fields only). RLS on, one
  `service_role` policy.
- Org admin and reviewer notes (request #73, 2026-11-16; scholarship 0216): `reviewer_notes.author_role`
  (`org_admin` | `reviewer`, decided on the locked row). `staff_notifications` — `recipient` (PartnerAdmin,
  CASCADE), `org`, `application`, `kind` (`reviewer_note`), `source_id`, `created_at`, `seen_at`; unique
  (recipient, kind, source_id); ids only, never text. ONE writer and reader: `apps/scholarship/staff_notifications.py`
  (rows for the other side only, on write; the email to them after the commit, billed to the case's organisation
  through `usage_context`, at most one per person per case every 10 minutes while their earlier row is unseen;
  `mark_seen` on the notes GET and after a note is added; `sweep` on every new note and in the assign-emails cron,
  which drops unseen rows that no longer show, reading the holder inside its DELETE; at assignment the cron also
  marks the holder for org admin notes no reviewer has read (`after_assignment`, logged and never blocking the
  mail); the list's `new_note` EXISTS column and the bell count, fenced to the caller's organisation). RLS on, one
  `service_role` policy.

## Scheduled work

All jobs are `CronRunView.JOBS` entries reached by Cloud Scheduler; each runs a management command
inside the live api. The ones that move students or money: decision emails, application and query
reminders, award offer emails (after the cool-off), sign-invitation emails, Vircle install emails and
the relay sheet (daily), bursary signing reminders, sponsor real-time and digest mail, monthly tenant
invoices, the lapse of expired offers, review nudges, interview reminders, the stuck-read sweep
(`reprocess-ic-vision`), the weekly document backup and the weekly course-data health check. Some
entries are one-shot doors (backfills, repairs) scoped by an env var and run by hand.

## Delivery

- **Gates:** api — `manage.py check`, `makemigrations --check`, `pytest -n auto`; web — `npm run gates`
  (typecheck, lint, i18n parity, jest) and `npm run bundle-budget -- --gate`. Both run in Cloud Build
  in parallel with the image build; red stops the push.
- **Code standards** are ratchets in two `code-standards.json` files: file and function size,
  duplication, skips, suppressions, unguarded mirrors, dependencies, the app boundary, the test
  factory, first-load JS per route, and the applicant-detail query budget (38).
- **Images:** the api installs `requirements.lock` (exact pins); the web builds on `node:24-alpine`
  and stamps `NEXT_PUBLIC_APP_VERSION` from the commit.

## Key files

| File | Role | Sacred? |
|---|---|---|
| `apps/courses/engine.py` | SPM eligibility | YES — golden master |
| `apps/courses/stpm_engine.py` | STPM eligibility | YES — golden master |
| `apps/courses/apps.py` | Start-up data load (DB → DataFrame) | Careful |
| `halatuju/middleware/supabase_auth.py` | Auth, the login alias, the IC gate | Careful — identity |
| `apps/scholarship/verdict_engine.py` | The verdict | Eligibility — owner rulings |
| `apps/scholarship/income_engine/` | Income evidence | Eligibility — owner rulings |
| `apps/scholarship/services/completeness.py` | `application_completeness` | ⛔ do not tidy |
| `apps/scholarship/payments.py`, `sponsorship.py`, `contracts.py` | Money and the agreement | Money — adversarial review |
| `apps/scholarship/views_admin/` | The console's endpoints (package, fenced) | No |
| `apps/scholarship/emails/` | Every email (golden master) | Careful |
| `halatuju-web/src/lib/messages.ts` | The one place catalogues load | Careful — weight |
| `halatuju-web/scripts/bundle-budget.js` | First-load JS budget | Gate |
| `halatuju_api/code-standards.json`, `halatuju-web/code-standards.json` | The ratchets | Never raise |

## Known structural debt

Seventeen files are still over 1,000 lines (TD-361: split `scholarship/views.py` and
`officerCockpit.ts` first); one English message file rides on almost every route (TD-360); production
lacks Django's bookkeeping tables and is managed by hand (TD-058); two applications to two
organisations at once wait for M2 (TD-353). The full list is the register's Open Items Index.

## Moved from halatuju_api/CLAUDE.md, 2026-11-03

Moved word for word from halatuju_api/CLAUDE.md on 2026-11-03. CLAUDE.md keeps the short rules; this is the full text.

### The old opening paragraph of halatuju_api/CLAUDE.md

This is the operating manual: how the system is built, run, tested and deployed **today**, the rules
the gates enforce, and the current Next Sprint. It holds current state only. The sprint, batch and
incident notes that used to fill it are in **[`docs/sprint-history.md`](../docs/sprint-history.md)**,
word for word; the system map is **[`docs/architecture.md`](../docs/architecture.md)**; the deeper
domain rules (profile claim, apply gate, course data, document snapshot, income) are in
**[`docs/domain-rules.md`](../docs/domain-rules.md)**. Open debt: `docs/technical-debt.md` (Open Items
Index). Every ruling: `docs/decisions.md`. Release notes: `docs/releases/`.

## Architecture

The whole-system map (services, apps, data, scheduled jobs, outside services) is
[`docs/architecture.md`](../docs/architecture.md). The course engine's own shape:

```
┌─────────────────────────────────┐
│  Next.js Frontend (Cloud Run)   │
│  halatuju-web                   │
└──────────────┬──────────────────┘
               │ POST /api/v1/eligibility/check/
               │ POST /api/v1/profile/sync/
               │ GET/POST/PUT/DELETE /api/v1/outcomes/
               │ POST /api/v1/admin/invite/
               │ GET /api/v1/admin/orgs/
               ▼
┌─────────────────────────────────┐
│  Django API (Cloud Run)         │
│  halatuju-api                   │
│                                 │
│  ┌─ Serializer ──────────────┐  │
│  │ Grade key mapping         │  │
│  │ BM→bm, BI→eng, MAT→math  │  │
│  │ Gender/nationality norm.  │  │
│  │ Bool passthrough           │  │
│  └───────────┬───────────────┘  │
│              ▼                  │
│  ┌─ Hybrid Engine ───────────┐  │
│  │ DB → Pandas at startup    │  │
│  │ engine.py (GOLDEN MASTER) │  │
│  │ 5319 baseline matches     │  │
│  └───────────────────────────┘  │
└──────────────┬──────────────────┘
               │ Django ORM (startup only)
               ▼
┌─────────────────────────────────┐
│  Supabase PostgreSQL            │
│  pbrrlyoyyiftckqvzvvo           │
│  (Singapore)                    │
└─────────────────────────────────┘
```

### Hybrid Engine Approach

- At startup, `CoursesConfig.ready()` loads all `CourseRequirement` rows from DB into a Pandas DataFrame
- The engine runs eligibility checks against this in-memory DataFrame
- **Why**: Avoids cold start CSV loading (5-10s). DB is source of truth, DataFrame is runtime cache.
- **Trade-off**: ~1GB RAM per container. Acceptable for correctness.

### Subject Keys (Unified)

Frontend and backend both use the same lowercase engine keys (`bm`, `eng`, `math`, `phy`, etc.). The single source of truth is `halatuju-web/src/lib/subjects.ts` which exports `SPM_SUBJECTS`, `SPM_CORE_SUBJECTS`, `SPM_STREAM_POOLS`, and `SPM_ALL_ELECTIVE_SUBJECTS`. No serializer mapping is needed — keys pass through as-is.

## Key Files

| File | Role | Sacred? |
|------|------|---------|
| `apps/courses/eligibility_service.py` | Extracted business logic (merit, PISMP dedup, sort, stats) | No |
| `apps/courses/engine.py` | Eligibility logic | YES — Golden Master |
| `apps/courses/pathways.py` | Matric/STPM eligibility + fit scoring (virtual courses) | No |
| `apps/courses/serializers.py` | Request normalization (grade keys, gender, booleans) | No |
| `apps/courses/views.py` | API endpoints | No |
| `apps/courses/apps.py` | Startup data loading (DB → DataFrame) | Careful |
| `apps/courses/models/` | Django ORM models, a package since A3.7 (catalogue, organisations, student, outcomes; `__init__` re-exports every old name) | No |
| `apps/courses/quiz_data.py` | Quiz questions (6 Qs × 3 languages) | No |
| `apps/courses/quiz_engine.py` | Stateless quiz signal accumulator | No |
| `apps/courses/ranking_engine.py` | Fit score calculation + course ranking | No |
| `apps/courses/stpm_engine.py` | STPM eligibility logic | YES — STPM Golden Master |
| `apps/courses/stpm_ranking.py` | STPM fit score calculation + ranking | No |
| `apps/courses/stpm_quiz_data.py` | STPM quiz questions (~35 Qs × 3 languages, branching) | No |
| `apps/courses/stpm_quiz_engine.py` | RIASEC seed, branch routing, signal accumulation | No |
| `apps/courses/utils.py` | Shared utilities (proper_case_name, build_mohe_url) | No |
| `apps/courses/management/commands/scrape_mohe_stpm.py` | MOHE ePanduan scraper (annual) | No |
| `apps/courses/management/commands/sync_stpm_mohe.py` | STPM data sync with diff report | No |
| `apps/courses/management/commands/sync_spm_mohe.py` | SPM `Course` sync (MOHE-coded UA/Asasi subset; restriction + mass-deactivation guard) | No |
| `apps/courses/management/commands/validate_stpm_urls.py` | Dead link checker | No |
| `apps/courses/management/commands/scrape_uptvet.py` | UP_TVET catalogue scraper (mohon.tvet.gov.my → CSV; no DB writes) | No |
| `apps/courses/management/commands/audit_uptvet.py` | UP_TVET coverage inventory (Awam/Swasta split, new-vs-held; no DB writes) | No |
| `apps/courses/management/commands/audit_data.py` | Data completeness report (records dashboard `audit` status) | No |
| `apps/courses/management/commands/course_data_check.py` | READ-ONLY dashboard health check: audit + concurrent link reachability (no writes) | No |
| `apps/courses/course_data_status.py` | Course Data dashboard support: `record_status` + live `coverage_snapshot` | No |
| `apps/courses/management/commands/refresh_institution_urls.py` | Re-source institution URLs from authoritative index (matrikulasi/poly/kk); dry-run, --apply writes canonicalisations; run from a MY-capable network | No |
| `apps/courses/management/commands/generate_stpm_headlines.py` | Gemini-powered STPM headline generator | No |
| `apps/courses/management/commands/backfill_spm_field_key.py` | Deterministic SPM field_key classifier + backfill | No |
| `apps/courses/management/commands/classify_stpm_fields.py` | Deterministic STPM field_key classifier + backfill | No |
| `apps/courses/management/commands/enrich_stpm_riasec.py` | RIASEC type, difficulty, efficacy domain classifier for StpmCourse + FieldTaxonomy | No |
| `apps/courses/management/commands/derive_institution_modifiers.py` | Derive urban + cultural_safety_net modifiers from state/address | No |
| `apps/courses/insights_engine.py` | Deterministic insights from eligibility results | No |
| `apps/reports/report_engine.py` | Gemini-powered narrative report generator | No |
| `apps/reports/prompts.py` | SPM/STPM × BM/EN counselor report prompt templates | No |
| `apps/reports/views.py` | Report API endpoints (generate, detail, list) | No |
