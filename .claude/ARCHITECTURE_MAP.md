# HalaTuju Architecture Map

Last updated: 2026-03-14 (system audit — all counts verified)

## Root

```
HalaTuju/
├── halatuju_api/          # Django REST backend
├── halatuju-web/          # Next.js 15 frontend
├── docs/                  # Documentation, retrospectives, plans
├── _archive/streamlit/    # Legacy Streamlit app (preserved, not active)
├── .claude/               # Architecture map
├── CHANGELOG.md           # Full version history
├── README.md              # Project overview
├── .env                   # Root env vars (not committed)
└── .gitignore
```

---

## Backend — halatuju_api/

### Project Config

```
halatuju_api/halatuju/
├── settings/
│   ├── base.py                    # Shared: INSTALLED_APPS, middleware, DB, REST_FRAMEWORK
│   ├── development.py             # DEBUG=True, CORS allow all, SQLite or Supabase via DATABASE_URL
│   └── production.py              # Cloud Run: Supabase PostgreSQL, Sentry, security headers
├── middleware/
│   └── supabase_auth.py           # JWT auth (ES256 JWKS + HS256 legacy), sets request.user_id
├── urls.py                        # Root routing → /api/v1/ (courses) + /api/v1/reports/
└── wsgi.py                        # WSGI entry (gunicorn)
```

### App: courses (core eligibility engine)

```
apps/courses/
├── models.py                      # 11 models (see model registry below)
├── admin.py                       # Admin registration (Course, Institution, StudentProfile, etc.)
├── apps.py                        # Startup: loads Course + CourseRequirement → Pandas DataFrame cache
├── views/                         # package (A3.2): 13 modules, re-exported from __init__ (see endpoint registry below)
├── serializers.py                 # Grade key mapping (BM→bm, BI→eng, etc.), request/response serializers
├── urls.py                        # 21 URL patterns → /api/v1/
│
├── engine.py                      # SACRED — SPM eligibility checker (743 lines, golden master: 8283)
├── stpm_engine.py                 # SACRED — STPM eligibility checker (255 lines, golden master: 1811)
├── ranking_engine.py              # Fit scores, category/institution caps, credential priority (809 lines)
├── stpm_ranking.py                # STPM fit scores: CGPA margin, field match, interview penalty (127 lines)
├── pathways.py                    # Matric track + STPM bidang eligibility + fit scores (315 lines)
├── quiz_engine.py                 # Stateless quiz signal accumulator, 6 questions (176 lines)
├── quiz_data.py                   # Quiz questions in 3 languages: BM/EN/TA (331 lines)
├── insights_engine.py             # Deterministic insights from eligibility results (121 lines)
├── org_config.py                  # Per-organisation settings READ SEAM: value(org, key), validate (org-timing S1 split it, 2026-10-07)
├── org_config_registry.py         # The settings REGISTRY: every key, its unit, default, min/max and group (13 student timings since 2026-10-07)
├── org_config_rules.py            # RULES between settings (R1-R7 + window_inverted), checked on the MERGED values; refusal = {code, key, rule}
├── models_staff.py                # PartnerAdmin (moved out of models.py, request #39 S1; re-exported there) + `permissions`
├── staff_permissions.py           # #39 LEAF: permission catalogue, presets, lead tier, resolve/holds/holders, team_holding (Q for lists; no scholarship import)
├── views_admin.py                 # /admin/role/ (serves permissions/preset/custom), dashboard, students, set-password
├── staff_fence.py                 # M1a: the staff fence (manageable / deletable role sets, `_staff_target_manageable`, `_deletable_now`; the person page's READ fence `staff_target_readable`, owner O10), re-exported from views_admin.py
├── staff_archive.py               # M1a: Delete-as-archive (`archived_at`, sign-in removed, name kept) and the re-invite restore of the same row (owner O7)
├── views_staff_list.py            # M1a: GET admin/staff/ (the Staff list; rows in scholarship `staff_list.py`, fixed query budget)
├── views_profile.py               # GET/PUT /admin/profile/ (a referral partner's name + organisation contact; moved out at common profile S3)
├── staff_activity_hook.py         # Common profile S3: courses' door to the staff activity list (the writer is REGISTERED here by scholarship; no import)
├── views_staff.py                 # staff accounts: invite (+ `already_exists_answer`: own team named / everyone else one neutral 409), resend, list, revoke, delete
│
├── management/commands/
│   ├── load_csv_data.py           # CSV → DB migration (11 loaders, one-time)
│   ├── load_stpm_data.py          # STPM CSV → DB (science 1,003 + arts 677 rows)
│   ├── enrich_stpm_metadata.py    # Gemini API → STPM field/category/description enrichment
│   ├── fix_stpm_names.py          # Proper-case normalisation in Supabase
│   ├── audit_data.py              # Data completeness report
│   └── backfill_masco.py          # MASCO occupation mappings → Course M2M
│
├── data/stpm/
│   ├── stpm_science_requirements_parsed.csv
│   ├── stpm_arts_requirements_parsed.csv
│   ├── stpm_science_merit.csv
│   └── stpm_arts_merit.csv
│
├── migrations/                    # 20 migrations (0001–0020)
│   ├── 0001_initial                     # Course, StudentProfile, CourseTag, Institution, CourseRequirement, CourseInstitution
│   ├── 0002–0007                        # SPM refinements (credit fields, PISMP, institution modifiers, MASCO, bilingual, headline)
│   ├── 0008_add_name_school             # StudentProfile.name_school
│   ├── 0009_add_admission_outcome       # AdmissionOutcome model
│   ├── 0010_expand_student_profile      # NRIC, address, phone, income, siblings
│   ├── 0011_add_interest_status         # SavedCourse.interest_status
│   ├── 0012_stpmcourse_stpmrequirement  # STPM models
│   ├── 0013_studentprofile_exam_type    # exam_type, muet_band, STPM profile fields
│   ├── 0014_stpmcourse_merit_score      # StpmCourse.merit_score
│   ├── 0015_stpm_metadata_columns       # STPM field/category/description enrichment
│   ├── 0016_merit_type_preu_sources     # Course.merit_type branching + matric/stpm source_types
│   ├── 0017_insert_preu_courses         # 6 pre-U courses as Course rows
│   ├── 0018_insert_preu_institutions    # Pre-U institution records
│   ├── 0019_rename_stpm_program_to_course # STPM "programme" → "course" rename
│   └── 0020_remove_stpm_db_column_workaround # Clean up db_column overrides
│
└── tests/                         # 21 test files, 387 tests collected
    ├── test_golden_master.py      # 1 — 50 students × all courses = 8283 baseline
    ├── test_stpm_golden_master.py # 1 — 5 students × all STPM = 1811 baseline
    ├── test_api.py                # 71 — eligibility, ranking, course detail, search, STPM integration, calculate endpoints
    ├── test_ranking.py            # 62 — fit scores, caps, pre-U scoring, tie-breaking
    ├── test_pathways.py           # 37 — matric tracks, STPM bidangs, grade helpers, fit scores
    ├── test_serializers.py        # 27 — grade mapping, normalisation, validation
    ├── test_quiz.py               # 24 — quiz endpoints + engine, multi-select, weights
    ├── test_profile_fields.py     # 19 — expanded profile, saved course, STPM fields
    ├── test_stpm_data_loading.py  # 18 — STPM CSV loader, 1,113 courses
    ├── test_stpm_engine.py        # 16 — CGPA calculator, grade comparison, eligibility
    ├── test_auth.py               # 15 — JWT enforcement (pre-existing failures)
    ├── test_stpm_search.py        # 12 — STPM search filters, pagination, detail
    ├── test_data_loading.py       # 12 — CSV loaders, idempotency, JSON round-trip
    ├── test_report_engine.py      # 12 — report generation + Gemini mock
    ├── test_outcomes.py           # 10 — admission outcome CRUD, auth enforcement
    ├── test_stpm_ranking.py       # 10 — STPM fit scores, CGPA margins
    ├── test_stpm_api.py           # 9 — STPM eligibility + ranking endpoints
    ├── test_preu_courses.py       # 9 — pre-U (matric + STPM) eligibility
    ├── test_insights.py           # 8 — insights generation
    ├── test_stpm_models.py        # 7 — StpmCourse/StpmRequirement CRUD
    ├── test_saved_courses.py      # 3 — save/list/delete
    └── test_views.py              # 4 — report views
```

#### Model Registry

| Model | Table | Purpose | Key Fields |
|-------|-------|---------|------------|
| `Course` | `courses` | Master course catalogue (390 SPM + 6 pre-U = 396 rows) | name, level, field, source_type, merit_type, headline, description |
| `CourseRequirement` | `course_requirements` | Eligibility rules per course | 70+ boolean fields mapping SPM subject requirements |
| `Institution` | `institutions` | Training providers (838 rows) | name, state, district, category, indian_population |
| `CourseInstitution` | `course_institutions` | Course ↔ Institution junction | fees, duration, intake_month, hyperlink |
| `CourseTag` | `course_tags` | Personality profile per course | work_modality, cognitive_type, people_interaction, learning_style, environment |
| `StudentProfile` | `student_profiles` | User eligibility data | SPM grades, gender, nationality, exam_type, muet_band, STPM fields, income, siblings; `angka_giliran` (11: SPM AB123C456 or STPM AB1234/5678, migration 0102); `pre_u_studied_at` (where they COMPLETED STPM / Matric / Asasi / Diploma; not the destination `pre_u_institution`; read by no engine); `held_results_cleared_at` (when the switch to SPM cleared the held results; a stale browser's tertiary completion is dropped unless newer) |
| `SavedCourse` | `saved_courses` | User bookmarks | course, student, interest_status |
| `AdmissionOutcome` | `admission_outcomes` | Track application results | course, student, status (applied/offered/accepted/rejected/withdrawn) |
| `PartnerOrganisation` | `partner_organisations` | Tenant Organisation (`tenants()`) and platform REFERRAL PARTNER (`is_referral_partner`, today `cumig` alone). Since sources Sprint B (2026-10-18) a SOURCE is its own row, `scholarship.ReferralSource` (`referral_sources`, owned by an organisation, SAME ids as the rows copied from here); the old source rows stay here, switched off by Sprint D (courses 0082), never deleted | code, name, per-language branding/persona/sign-off, sender emails, frontend_url, module_* flags, `is_referral_partner` (`db_default` false; a super marks / unmarks it, `/admin/referral-partners/`); `programme` left the model (TD-379, courses 0080) and `show_in_apply` too (Sprint D, courses 0083 drops it after the deploy). NB: `PartnerAdmin.org` = *referring* org; `ScholarshipCohort.owning_organisation` = *owning* tenant (D-8) |
| `PartnerAdmin` | `partner_admins` | A staff account (super / org_admin / admin / finance / qc / reviewer / referral partner; since M1a, courses 0096, also `member` = "No group": signed in, Profile only; and `archived_at` / `archived_by_email`: an archived row is on no list and out of reach by id, `test_m1_archive_reader_census.py`) — and, since source sign-in S1 (2026-10-30, courses 0089), a SOURCE USER (`role='source_partner'`), which is NOT staff. In `models_staff.py` since request #39 S1 (2026-10-19, moves-only; re-exported from `models.py`) | **`source`** (FK → `scholarship.ReferralSource`, PROTECT, related `users`; DB CHECK `partner_admin_source_iff_source_partner`: role `source_partner` ⇔ source set, never a super; `save`/`clean`: `owning_organisation` = the source's organisation). **A source user is DENIED BY DEFAULT**: `PartnerAdminMixin.get_admin` answers None for it unless the view lists the method in `source_partner_methods` (today: `GET admin/role/` — serves `source_id`/`source_name` —, `GET admin/profile/`, `GET admin/scholarship/scopes/` — its source's organisation + `source_access.programmes_for`; since S2 `POST admin/set-password/`; since S3 the `admin/source/` console, "SOURCE CONSOLE API" below); `resolve` → (); `_staff_target_manageable` refuses the row and the super's Team roster omits it (C3) — its own doors are S2's `source_invite.manageable` (see "SOURCES SIGN IN" below); what it may reach is `apps/scholarship/source_access.py` (`applications_for` / `listed_applications_for` / `programmes_for`, org-fenced, empty for a switched-off source); proven by `test_source_user_denied_everywhere.py` (every `api/v1/admin/` route). Roadmap `docs/plans/archive/2026-10-30-source-sign-in-roadmap.md`. — role (= the PRESET label), is_super_admin, owning_organisation (the tenant fence), org (referral), programme (gift narrowing, NULL = every gift), paused_at, is_active, **`permissions`** (nullable JSON, NULL = the preset of `role`, no backfill; courses 0081) — read ONLY via `permission_set` / `has_perm(key)` → `staff_permissions.py` (catalogue of 8 keys, presets = today's powers, org_admin fixed lead tier, super = every key, partner = none, stored list read fail-closed, `holders(org, key)` in Python, never a super). Served on `GET /admin/role/` as `permissions` (resolved) / `preset` / `custom`; web `lib/staffPermissions.ts` (`hasPerm`, drift-tested both ways). Since S2 the PAYMENT gates read it (`apps/scholarship/payments_chain.py`: `next_step_for` / `may_read` / `may_prepare`; preset `finance` = `payments_approve`, the lead tier approves only under the per-run fallback). Since S3 the B40 gates read it too: `_b40_scope` (see_all → all, review → assigned), `_can_review_app` / `_require_qc` (qc), `services.is_review_target` / `may_assign_to` (review + the R1 super override `R1_SUPER_TARGET_ROLES`; the assignable list serves `assignable`), the AI-reliability card, `_SpendingBase` (spending), the Reviewers tab (team members holding review or qc — never the lead tier); web `admitsRow` gives the Applications / Payments / Spending rows and page guards a `perms` predicate, and the cockpit's `canQc` / `canWrite` read `hasPerm`; `tests/test_permission_presets.py` is the golden table proving the presets reproduce today. **Since S4 (2026-10-21) the set is EDITABLE**: `GET / PATCH admin/admins/<id>/permissions/ {permissions, dry_run?}` (`views_admin/staff.AdminStaffPermissionsView`; rules `apps/scholarship/staff_permissions_admin.py`: super / org_admin through `_staff_target_manageable`, never own / org_admin / super / partner rows; refuses unknown, `manage_team`, `qc` without `see_all`, revoked, and stranding `review` / `see_all` from someone holding in-play cases under the person's row lock — `services.assign_reviewer` re-reads its target under the same lock; dry-run consequences `check_on/off`, `approver_fallback_on/off`, `not_signed_in`, `files_widened`, `prepare_and_approve`; a set equal to the preset stored NULL). History: `StaffPermissionChange` (`models/staff_permission_changes.py`, table `staff_permission_changes`, scholarship 0175, RLS + service_role policy) + `AUDIT staff_permissions_changed`. `staff_lifecycle.change_role` resets `permissions` to NULL (served `permissions_reset`). Both People lists serve chips (`custom`, `permissions_added`, `permissions_removed` via `staff_permissions.preset_diff`); the reviewer detail serves `pausable`. Web: `components/admin/PermissionEditor.tsx` (lazy via the person page chunk, `components/admin/person/TeamPersonPage.tsx` — Sprint T3), `PermissionChips.tsx`; the Guide opens sections tagged `perm` for a team member holding that key (`content/manual/index.ts` `visibleChapters(role, permissions)`) |
| `MascoOccupation` | `masco_occupations` | Career occupation codes (274 entries) | code, title_en, title_bm |
| `StpmCourse` | `stpm_courses` | STPM degree programmes (1,113 rows) | name, university, stream, merit_score, field, category |
| `StpmRequirement` | `stpm_requirements` | STPM eligibility rules | min_cgpa, min_muet_band, stpm_min_subjects, stpm_min_grade, subject requirements |

#### API Endpoint Registry

| Endpoint | Method | View Class | Purpose |
|----------|--------|------------|---------|
| `/api/v1/eligibility/check/` | POST | EligibilityCheckView | Run SPM eligibility engine |
| `/api/v1/ranking/` | POST | RankingView | Calculate fit scores + rank eligible courses |
| `/api/v1/courses/` | GET | CourseListView | List all courses (paginated) |
| `/api/v1/courses/<id>/` | GET | CourseDetailView | Single course with tags, occupations, offerings |
| `/api/v1/courses/search/` | GET | CourseSearchView | Search with filters (text, level, field, source_type, state, qualification) |
| `/api/v1/courses/offerings/?pathway=` | GET | PathwayOfferingsView | One pathway's institutions (id, name, state) and the courses each offers — UNFILTERED, Bumi-only and inactive included; the scholarship Plans pickers only (2026-10-30) |
| `/api/v1/institutions/` | GET | InstitutionListView | List all institutions |
| `/api/v1/institutions/<id>/` | GET | InstitutionDetailView | Single institution detail |
| `/api/v1/quiz/questions/` | GET | QuizQuestionsView | 6 quiz questions (BM/EN/TA) |
| `/api/v1/quiz/submit/` | POST | QuizSubmitView | Process answers → student signals |
| `/api/v1/profile/` | GET/PUT | ProfileView | Student profile CRUD |
| `/api/v1/profile/sync/` | POST | ProfileSyncView | Sync profile from Supabase Auth |
| `/api/v1/saved-courses/` | GET/POST/DEL | SavedCoursesView | Bookmark management |
| `/api/v1/saved-courses/<id>/` | GET/PUT/DEL | SavedCourseDetailView | Update interest status |
| `/api/v1/outcomes/` | GET/POST | OutcomeListView | Admission outcome tracking |
| `/api/v1/outcomes/<id>/` | PUT/DEL | OutcomeDetailView | Update/delete outcome |
| `/api/v1/calculate/merit/` | POST | CalculateMeritView | Server-side UPU merit calculation |
| `/api/v1/calculate/cgpa/` | POST | CalculateCgpaView | Server-side STPM CGPA calculation |
| `/api/v1/calculate/pathways/` | POST | CalculatePathwaysView | Server-side pathway eligibility + fit scores |
| `/api/v1/stpm/eligibility/check/` | POST | StpmEligibilityCheckView | STPM eligibility check |
| `/api/v1/stpm/ranking/` | POST | StpmRankingView | STPM fit scores + ranking |
| `/api/v1/stpm/search/` | GET | StpmSearchView | STPM course search (university, stream, text) |
| `/api/v1/stpm/courses/<id>/` | GET | StpmCourseDetailView | STPM course detail |

### App: reports (AI narrative generation)

```
apps/reports/
├── models.py                      # GeneratedReport (student, content_en, content_ms, language, model metadata)
├── report_engine.py               # Gemini-powered narrative generator (150 lines)
├── prompts.py                     # BM/EN counselor prompt templates (system + user)
├── views.py                       # GenerateReportView, ReportDetailView, ReportListView
├── admin.py                       # GeneratedReportAdmin
├── urls.py                        # 3 routes (list, generate, detail)
├── migrations/
│   └── 0001_initial.py            # GeneratedReport model
└── tests/
    ├── test_report_engine.py      # 12 — format helpers, prompt selection, Gemini mock
    └── test_views.py              # 4 — report list/detail, cross-user 404, auth
```

### App: scholarship (B40 Assistance Programme — financing extension)

```
apps/scholarship/                  # Phase 1: intake & profile engine (no money flow)
├── models.py                      # ScholarshipCohort, ScholarshipApplication
├── apps.py                        # ScholarshipConfig (no startup data load)
├── serializers.py                 # ApplicationCreate / ApplicationRead
├── services.py                    # Intake logic (count_spm_a_grades, resolve_open_cohort, create_application)
├── emails.py                      # Trilingual (EN/MS/TA) acknowledgement email
├── views.py                       # ApplicationListCreateView, ApplicationDetailView
├── urls.py                        # /api/v1/scholarship/applications/ (+ <id>/)
├── genuineness/                   # ONE home for all document-genuineness checks (2026-06-16)
│   ├── __init__.py                #   assess(doc_type, ...) — single entry point + re-exports
│   ├── bands.py                   #   shared probability → status bands (suspect/review/genuine)
│   ├── ic.py                      #   ic_genuineness (MyKad markers) — moved from vision.py
│   ├── supporting_doc.py          #   doc_genuineness (STR/BC/EPF) — moved from vision.py
│   ├── results_doc.py             #   probabilistic SIGNATURE scorer (SPM slip + certificate + BC/EPF/offer/STR)
│   ├── salary_doc.py              #   salary_genuineness — statutory-grammar cascade (2026-07-09, MODEL_VERSION 1.0.0)
│   ├── electricity_doc.py         #   electricity_genuineness — issuer identity + bill grammar (2026-07-10, MODEL_VERSION 1.0.0)
│   └── water_doc.py               #   water_genuineness — GRAMMAR-first, operator-as-bonus (2026-07-10, MODEL_VERSION 1.0.0)
├── doc_signatures.py              # back-compat shim → genuineness/results_doc + bands
├── staff_activity.py              # Common profile S3: THE writer of `staff_activity` — record(actor, verb, subject, meta): best-effort, savepoint, ids only; WIRED = every verb's writers, KIND_OF_VERB = the filters
├── staff_activity_read.py         # Common profile S4: the reader behind GET admin/me/activity/ — own rows, cursor paging, labels decided NOW (D8), "(removed)" (D7), one query per subject type; shown by the web's My activity card (S5, "The common Profile page — web")
├── staff_activity_backfill.py     # Common profile S4: `manage.py backfill_staff_activity --dry-run|--apply` — rebuilds rows from history tables + stamps; cut-off + live-twin check; idempotent
├── staff_list.py                  # M1a: the Staff list's rows (groups, kind, manageable, work, delete_never / delete_outcome, revocable) in a fixed query count
├── staff_work.py                  # M1a: 'waiting on them' per group (Admins registry per key, open cases, scholars now): Remove and Delete refusals (O5, O7)
├── mentor_archive.py              # M1a: a mentor login's Delete-as-archive and its restore on re-invite
├── model_registry.py              # Learning loop LL3: ONE register of every AI model (version constant, source files, pins); append-only logs in `model_versions/<model>.json`; guards `test_model_versions.py` / `test_model_digest.py`
├── verdict_context.py             # LL4: builds the PII-free record of what fed a verdict (documents, model versions, HMAC evidence fingerprint); stored in `ai_verdict_context` (migration 0218)
├── fail_reasons.py                # LL2: fixed reason codes for failing a green fact, validator and keep-or-drop filter (stored in `officer_verdict.fail_reasons`)
├── second_look.py                 # LL2b: facts in doubt for the QC, `fact_checks` validator and keep rule (stored in `officer_verdict.qc_fact_checks`)
├── sql/rls_policies.sql           # Deny-by-default RLS for the 2 new tables (apply before deploy)
├── migrations/0001_initial.py     # ScholarshipCohort + ScholarshipApplication
└── tests/                         # test_models.py (4), test_api.py (13)
```
**Genuineness (`genuineness/`):** every "is this document genuine?" check lives here behind `assess()`. IC + STR/BC/EPF
are multimodal "looks official?" reads; the results-slip/certificate check is a deterministic SIGNATURE-probability
scorer over the OCR text (+ a focused QR/crest visual read), soft-bands, calibrated on a labelled corpus. The result
(`vision_fields['authenticity']`) soft-caps the verdict (`verdict_engine`) and raises an officer flag (`anomaly_engine`);
it never blocks. The `vision/` package keeps the shared OCR/Gemini plumbing and re-exports `ic_genuineness`/`doc_genuineness`.

**New tables (created in migration; applied to Supabase at deploy):** `scholarship_cohorts`,
`scholarship_applications`. PRD + roadmap live in `docs/scholarship/`. Phase 1 = 6 sprints;
Sprints 1-3 done. Sprint 3 added `shortlisting.py` (pure rules engine → A/B/FAIL),
`management/commands/send_pending_decision_emails.py` (delayed fail email), and 4 model fields
(`shortlisted_at`, `decision_email_sent_at`, `locale`, `notify_email`; migration 0002). (v2.19.0: the engine result
now also carries a rejection `category` — merit/need/ineligible — which `score_application` persists to
`rejection_category`; the admin buckets interview/contractual are set by `services.admin_reject`/`AdminRejectView`, and
each bucket maps to its own decline email via `emails.send_decline_email(category=…)`. 2026-07-21 adds a THIRD admin
bucket `incomplete` — `services.org_admin_reject`/`AdminOrgRejectView`, super/org_admin only, `shortlisted` only,
IMMEDIATE and irreversible (no cool-off), reason stored verbatim in `rejection_comments` but never emailed; it has
no template of its own so it falls through to the generic `FAIL_*` copy.)

**⚠ EVERY SHORTLISTING THRESHOLD IS OPTIONAL — `NULL` MEANS THE TEST IS NOT APPLIED** (Sabah S2a,
migration `0148`). `min_spm_a_count`, `min_spm_bplus_count`, `min_spm_credit_count` (request #30,
migration `0168`: the TOTAL at C or better — A+ to C, SPM has no C- — NULL on every existing year, no
default), `min_stpm_pngk`, `min_merit_score`,
`income_ceiling` and `per_capita_ceiling` are all nullable (and `allowed_birth_states`, request #31,
migration `0171`, is a JSON list of `birth_state.STATE_KEYS` where EMPTY is off — a hard `ineligible`
gate on the IC's place-of-birth code; abroad, code 82 and an unreadable IC fail closed), and **the value IS the switch** — there
is deliberately no companion `use_x` boolean, because two columns can disagree and one cannot.
Before this every column was `NOT NULL` with a default, so every test always ran: BrightPath never
asked for an STPM requirement and PNGK ≥ 2.90 applied to all nine of its STPM applicants for a whole
intake anyway. Two consequences to know rather than discover: no academic requirement at all PASSES
the academic test, and neither income ceiling set passes the financial test with bucket `''` (not
`'B'` — `'B'` means "passed the income test", and there was none). `min_merit_score` is the UPU merit
out of 100 and applies to **SPM applicants only**; `shortlisting.spm_merit` deliberately does NOT
reuse `serializers_admin._application_merit_score`, whose `held_qualification` docstring said
**"NOT A GATE, AND MUST NOT BECOME ONE"** — until 2026-10-02, when the owner's TD-324 ruling put
the academic gate itself on the same rule (`exam_questions.results_held`); the two now differ only
in the shape of the answer (that one ranks an STPM holder by PNGK; this one scores SPM grades).

**The screens that write them** (Sabah S2b, re-shaped 2026-09-03, sequenced 2026-09-06). The gifts
an organisation runs are a SECTION of `Organisation → Overview`
(`components/admin/GiftProgrammes.tsx`); everything you SET about one gift is
`Programme → Configuration` (`app/admin/programme/page.tsx`), three tabs in this order:
**Intake year · Rules · What we ask for**. Endpoints in `views_admin.py` under
`_ProgrammeScopedBase`, fenced on the programme's `organisation_id` (cross-tenant → 404).
`/admin/organisation/programmes` and `/admin/programme/years` are permanent redirects.

⚠ **THE TAB ORDER FOLLOWS THE DATA, AND IT WAS REVERSED ON 2026-09-06.** It was Rules first
("who qualifies precedes what they are asked to send" — still true of READING a gift already
running). It is not true of SETTING ONE UP: **the rules are COLUMNS ON THE INTAKE YEAR**, so a gift
created a minute ago has nothing for them to write to, and opening it on Rules landed a person on
the one screen that could not work. `?tab=` deep-links a tab; Create lands on `?tab=year`.

A gift is created INACTIVE and a year CLOSED whatever the client sends.

⚠ **ONE OPEN ROUND PER GIFT PROGRAMME — not per organisation** (owner, 2026-09-06: *"if the org has
two programmes, there could be two open applications"*). The admin guard filters on `programme=`.
The apply side is unchanged and still refuses to GUESS between two open rounds — but the refusal
now arrives as a QUESTION before the form (`intake/` returns `choices`), not a 409 at submit.

⚠ **A GIFT'S STATE IS Draft · Live · Archived, AND THE BADGE IS THE CONTROL** (owner, 2026-09-07).
Served as `lifecycle` on the row; **derived**, not stored — `is_active` plus whether anybody has ever
applied (`programme_student_queryset`, the same seam the delete rule reads). The API is unchanged:
the control still PATCHes `is_active`. "Switch on / Switch off" is gone from the card's action row,
which is now two verbs — Settings and Delete.

- **It is NOT a duplicate of the intake year's Open/Close, though it read as one.** A round cannot
  open on an inactive gift and an active gift cannot be switched off while a round is open, so
  *(off + open)* is unreachable and the ROUND decides whether students may apply. The gift's state
  decides whether it is a gift the organisation runs at all — read by payment-run creation, the
  sponsor-invitation picker, the source picker and `signup_programmes_for`.
- **Red is not in the palette here.** Green / grey / blue; `critical` means something is wrong, and a
  gift being set up is the normal state of every gift on its first day.
- ⚠ **Archiving a gift blocks creating a payment run for it.** Existing runs are unaffected. Not
  warned about on screen (named to the owner 2026-09-07).

⚠ **DELETING A GIFT: STUDENTS HOLD IT, INTAKE YEARS DO NOT** (owner ruling, 2026-09-07: *"I don't
[want] the ability to delete a gift programme that has students, and not merely intake years."*).
`programme_delete_blocker()` counts applications, sponsor memberships, donations and payment runs —
**not** intake years — and is read by BOTH the list row (so the Delete button is disabled with the
reason showing) and the delete handler (so it refuses). One function, two readers; two copies would
drift, and the drift is a button that looked safe. Confirmation is the typed phrase `delete <code>`,
checked server-side.

- **An EMPTY intake year is deleted WITH the gift**, explicitly, in one `transaction.atomic()` in
  the handler. `ScholarshipCohort.programme` stays `on_delete=PROTECT` on the model — it is the
  standing answer for every other path, and a year holding an application is still refused. Do not
  relax it to CASCADE. (This closed TD-232: a gift given one stray year used to be permanent,
  because a year cannot be deleted on its own — and still cannot.)
- **The applications query reaches through the cohort** — `Q(programme=p) | Q(cohort__programme=p)`.
  `ScholarshipApplication.programme` is set-once, so a cohort moved between gifts leaves its old
  applications pointing at the old gift; the column alone would call the new gift empty.
- `ProgrammeApplicationItem` and `ProgrammeReferralSource` are CASCADE (the gift's own
  configuration); invitations and reviewers are SET_NULL — a narrowing whose gift is gone falls
  back to "every gift".

⚠ **THE SHELL'S SCOPE LIST IS FETCHED ONCE PER SESSION AND MUST BE REFRESHED AFTER A CREATE.**
`ProgrammeScopeProvider` refuses to resolve a code it does not recognise (correctly — accepting one
showed the owner a different programme's settings on 2026-09-03). A gift created mid-session was
not in the list, so the screen asked forever with every click a no-op. `useProgrammeScope().reload()`
re-fetches; `GiftProgrammes.create` AWAITS it BEFORE selecting. Fix the LIST, never the guard.

⚠ **AN INACTIVE GIFT MUST STAY REACHABLE.** A gift is created inactive and CONFIGURED before it is
switched on, so that is the state an org_admin most often stands inside. Two endpoints filtered
`is_active=True` and made it unreachable — `AdminScopeListView` and
`AdminProgrammeConfigurationView._programme_for` — and both now return the caller's programmes
whatever their state. Do not re-add either filter; the FENCE is the organisation.

**Who is scoped to a gift** (S-ASSIGN, 2026-09-04). Nullable FKs to `Programme`, and on each
**NULL MEANS EVERY GIFT** with **no backfill** — the permissive default every live row still
carries:

| Column | Narrows | Set from |
|---|---|---|
| `SponsorProgrammeMembership` (existing) | which gift's students a benefactor sees, and where their money may be credited | the accept panel on `/admin/sponsors/<id>`, or `signup_programmes_for` at registration (one PENDING row per gift) |
| `ReviewerGift` (`reviewer_gifts`; no rows = every gift; multi-gift 2026-11-07) | who is OFFERED a case in the assignment dropdown (`services/assignment.gift_allows`) | `POST admin/reviewers/<pk>/programme/` `{programme_ids}`, the pencil on Team -> Reviewers, the reviewer invite tick list. `PartnerAdmin.programme` is a write-only mirror, dropped by TD-540 |
| `InvitationGift` (`invitation_gifts`) + `Invitation.every_gift` (Invitations I3, 2026-11-08) | which gifts a sponsor invitation names, or Every gift | the sponsor invite tick list, through `sponsor_invite_gifts.set_gifts` (the one writer; `stated` the one reader). `Invitation.programme` is the rollback mirror (one gift -> that id, else NULL) |

**Referral sources are NOT on this table any more** (per-gift sources, 2026-10-08): each gift
CHOOSES its sources — `ProgrammeReferralSource` (programme, source) rows, set by the "Who referred
you?" card on the gift's Configuration (`AdminProgrammeConfigurationView`, rules in
`apps/scholarship/gift_sources.py`). The card offers only ACTIVE sources (`show_in_apply` AND
`is_active`, never `tenants()`); **no row = not on that form** (the opposite default to the table
above): a newly switched-on source joins no gift and a new gift starts with none. The Sources
page only counts ("On N of M gifts", one annotated query). `PartnerOrganisation.programme` left the
model in sources Sprint B (TD-379); courses 0080 drops the column after that image is live.

⚠ **A GIFT SCOPE IS A NARROWING, NEVER A FENCE.** The organisation boundary is
`_org_scoped`/`_org_allows`; these decide who is offered work. A reviewer scoped to one gift who is
handed another gift's case still passes the fence and can still work it — deliberately, so a tidied
dropdown cannot strand an in-flight review. Every list FLAGS a mismatch and never filters it out
(the `paused` rule: the cockpit unions the current assignee in from that list — bug #66).

⚠ `sponsor_signup.signup_programmes_for` (a list since I3) REPLACED the tenant literal
`DEFAULT_PROGRAMME_CODE`. It answers from evidence — the invitation they answered, else the
platform's sole ACTIVE gift — and **empty is a real answer**: several gifts open and no invitation
writes nothing rather than guessing. **Every gift resolves ONCE** — at registration, frozen into
`InvitationGift` rows with `Invitation.every_gift_resolved_at` stamped even when it resolved to
none (`sponsor_invite_gifts.joined_on_registration`); account vetting reads the frozen rows and
resolves only an invitation never frozen (old image, rollback). `sync_account_membership(sponsor,
programme, …)` takes the programme REQUIRED and POSITIONAL, and **never changes a membership the
organisation rejected by hand** (`rejected_by_hand_at`, stamped by `set_programme_membership`); a
rejection the account cascaded follows the account back.

⚠ **A GIFT'S SOURCE CHOICES ARE THE STUDENT'S LIST** (per-gift sources Sprint 2, 2026-10-08;
closes TD-230). The PUBLIC intake (`ScholarshipIntakeView`) serves `sources: [{code, name}]` —
`gift_sources.public_sources(p)` for the gift `programme_code` names, `[]` when none can be named;
code and name ONLY (a leak test plants contact details). The apply form (`ReferralSelect`, options
from `lib/referralSources.ts`) lists them, then the three FIXED choices `halatuju` / `social` /
`other` always (`gift_sources.FIXED_CODES`, drift-tested); a saved code not in the list is cleared
— but ONLY when the list is known (a `sources` list, for a named gift); otherwise it is kept and
shown by its code. The submit REFUSES any other code (400 `referral_source_not_offered`,
`gift_sources.is_offered`, nothing written) and the form re-reads the list and asks again; on the
apply path `profile_sync` fills the SOURCE column only from the gift's offered sources (never a
tenant, never another organisation's, never for a fixed choice). The fixed codes and the house org's are RESERVED on Sources
(`code_reserved`). `REFERRING_ORG_OPTIONS` is deleted; the legacy `pushparani` / `govind` were moved
to `other` (courses 0077). Admin labels come from the registry's names (`referralLabel`, and
`referralAcronym(code, name)` — a new source reads as its name or its code, never "Other"), never a
per-source message key.

⚠ **A SOURCE BELONGS TO ITS ORGANISATION** (sources and referral partners Sprint B, 2026-10-18;
`apps/scholarship/models/sources.py`). `ReferralSource` rows are owned (`organisation`, PROTECT) and a
code is unique PER organisation — so a source is never looked up by its code alone. The fence
(`views_admin/sources.py` `_sources_in_scope`): an organisation's staff see / add / edit only their
own (another's is a 404; organisation-less → none); a super is global and narrows with `?org=`; a new
source's owner is `?org=`, else the super's own organisation, else the SOLE tenant if there is exactly
one — always a tenant, else 400 `organisation_required`. `gift_sources` reads everything inside
the GIFT's organisation; the email screen and its log show the caller's sources only; the witness
override is one of the APPLICATION's organisation's sources. The five FKs that named a source moved here by a
constraint swap (`ProgrammeReferralSource.source`, `StudentProfile.source` — a STRING reference from
courses, no import — both `witness_org`, `PartnerEmailLog.organisation`, now PROTECT);
`Invitation.organisation` stays the tenant. The house row is not a source. A `partner`
login may be invited only onto an active referral partner (`partner_invite_org`; a NEW organisation
created by that invite is marked), and an `org_admin` never onto one nor onto a source's old row
(`tenant_invite_refusal`, which reads `source_twin` — same id AND code). TD-386 (c), the platform-wide
partner-email templates, is the one seam still crossing organisations.

⚠ **SOURCES SIGN IN** (source sign-in S2, 2026-10-30; roadmap `docs/plans/archive/2026-10-30-source-sign-in-roadmap.md`,
decisions.md 2026-10-30 "Sources sign in"). A source's person is INVITED, and that is how a source is now ADDED:
`POST admin/invitations/` `{audience:'source_partner', name, email, source_id}` or `{…, source_name, source_code,
contact_person?, contact_email?, phone?, show_in_apply?}` (`views_admin/source_users.invite_source`; super or org_admin;
a new source under the old Add source's rules, `sources.new_source_refusal`, owner by `?org=` as before). Rules in
`apps/scholarship/source_invite.py`: the account comes from the staff invite's OWN branches
(`staff_reinvite.provision_for_invite` — Google / temp password / already registered) with `role='source_partner'`,
`source`, `owning_organisation = source.organisation`; ANY existing `PartnerAdmin` row at the address is 409
`already_staff` except a switched-off source user of the SAME source (brought back: never signed in → fresh
password via `bring_back`; signed in → reactivated, invitation filed accepted at once); several people per source;
a blank `contact_email` is filled with the invitee's. `Invitation` gains `referral_source` (FK, PROTECT, scholarship
0190) — `organisation` stays the tenant; `invitations.ACCOUNT_AUDIENCES = ('staff', 'source_partner')` is what
`accept_for_admin` closes on first sign-in and what `purge_expired` never scrubs; `KIND_ROLES['source'] =
('source_partner',)`, which also picks the letter (`invite_source`), sent ONLY by
`emails.send_source_invitation_email` (the staff welcome refuses a source role). `GET admin/invitations/?kind=source`
adds `source_users` (roster, `manageable`) and `sources` (form choices); rows carry `source_id/name/code`. Resend /
Revoke: `POST admin/source-users/<id>/resend|revoke/` (`source_invite.manageable`: super, or org_admin of the user's
organisation; else 404); Cancel is `admin/invitations/<id>/cancel/` for both audiences. Sources API: POST is 410
`use_source_invitation`; PATCH refuses a CHANGE to name / contact person / contact email / phone with 409
`managed_by_source` once an active user has signed in (`source_invite.has_joined`; `show_in_apply` and `is_active`
stay the organisation's); rows serve `sign_in` (`none`/`invited`/`joined`) and `user_count`. Tests:
`tests/test_source_invite.py`.

⚠ **SOURCE CONSOLE API** (source sign-in S3 backend, 2026-10-30; decisions.md 2026-10-30 "What the source console
shows"). Read-only, a SOURCE USER's own, in `views_admin/source_console.py` (gate `_SourceConsoleBase`: a source user
of an active source — every staff role, a super included, 403; switched off / revoked 403) with the payloads in
`apps/scholarship/source_console.py` (allowlists written by hand). Rows ONLY through `source_access`
(`listed_applications_for` for lists, `applications_for` for one application); out of scope 404. `?p=<gift code>`
= one of `source_access.programmes_for` (else 404); absent, no narrowing. Routes:
`GET/PATCH admin/source/profile/` (`{user:{name,email}, source:{name,code,contact_person,contact_email,phone,
organisation}}`; PATCH `user.name`, `source.name/contact_person/contact_email/phone` with `sources.DETAIL_FIELDS`
widths, else 400 `not_editable` — the other side of the Sources page's 409 `managed_by_source`);
`GET admin/source/overview/?p=` (`counts` by stage + `total`, `scholars`, `witness_waiting` — resolved witness
`bursary._resolve_witness_org` = the caller's source, guarantor signed, no witness, only while
`BURSARY_AGREEMENT_ENABLED` — and `missing_items` = the partner email's chase list, `partner_comms.chase_entries`);
`GET admin/source/applications/?p=&q=&stage=` (paged `applications`; `q` = name only);
`GET admin/source/applications/<id>/` (`kind:'listed'` with phone/email, `told_at`, open checklist PART names on a
shortlisted one, `contract` dates + `witness_is_you`; `kind:'witness_only'` = name, gift, contract only);
`GET admin/source/scholars/?p=` and `scholars/<id>/` (listed applications with a maintenance file; status as the
student sees it, contract stage). STAGE = `student_status.student_facing_status` folded on
`partner_comms.STAGE_LINES` (`not_shortlisted`, `shortlisted`, `awaiting_review`, `under_review`, `awarded`,
`rejected`, `closed`) — an embargoed decline and `recommended` read `under_review` (C12). **NEVER in a source
payload:** NRIC/IC, address, postcode, city, income, household, family, guardians/parents, essays (aspirations,
plans, fears, daily life, justification), documents, referees, consents, anomalies, interview, verdicts, AI,
officer, merit, scores, CGPA, grades, QC, rejection reasons, notes, reviewer / assigned, Vircle, disbursements,
amounts, payments, results, semesters, sub-state. `programme_overview.SECTIONS_BY_ROLE` has no `source_partner`
entry (the generic overview stays 403). Never calls `AdminApplicationDetailView` (side effects, C11). Tests:
`tests/test_source_console.py` (shapes, scope, the recursive never-list walk, a query bound per list).

⚠ **A SOURCE WITNESSES THE CONTRACT FROM ITS CONSOLE** (source sign-in S4 backend, 2026-10-30; decisions.md
2026-10-30 "A source witnesses from its console"). The source routes now live in `apps/scholarship/urls_source.py`,
ADDED to `urls.py`'s `urlpatterns` (not an `include()`, so the route walks see them flat; `urls.py` is at its
600-line standard). `GET admin/source/applications/<id>/agreement/?link=1` (`AdminSourceAgreementView`): ONLY the
resolved witness source (`source_console.witness_step_reached`: agreements on, agreement exists, guarantor signed,
`witness_is`) — `{status, *_signed_at, witness_is_you, can_witness, application_id, student_name, pdf_url,
pdf_expires_in, rendered:false}`; `pdf_url` only on `?link=1`, via `scholar_money.pdf_url` (300 s, own path only);
the applicant's own source that is NOT the witness 404s. `POST …/witness/` `{witness_name, confirm:true}`
(`AdminSourceWitnessView`): 404 out of scope / not the witness / agreements off, 400 `not_ready`, 409
`already_witnessed`, 409 `contract_not_live` (status not in `source_console.WITNESS_STATUSES` = awarded / active /
maintenance), 400 `confirm_required` / `name_required` / `name_too_long` (200, the column). It goes through
`source_witness.record_once` (row lock; a second witness from ANY door is `AlreadyWitnessed`) →
`bursary.record_witness` (chain unchanged), then stamps `BursaryAgreement.witness_ip` (REMOTE_ADDR, as the student's
signing) and `witness_admin` (FK → `PartnerAdmin`, SET_NULL; scholarship 0191) — both NULL for a super's record.
`source_console.can_witness` is THE predicate for the Overview's `witness_waiting`, the contract block's and the
agreement's `can_witness`, and the POST. The super's `AdminBursaryWitnessView` stays as the fallback (also through
`record_once`, so 409 after any witness). **Email button rule** `source_witness.console_link` / `has_console`: the
source is active AND an active user of it has signed in (`source_invite.has_joined`) → the witness-pending email
(first ask and reminder) carries a button to `<frontend>/admin/scholarship/<id>` (the web routes a source user to its
own view) and the executed copy to the witness keeps its link; otherwise "reply to this email" and no link. The PDF's
witness block names `witness_name`, else the organisation — never `witness_signed_by`. Tests:
`tests/test_source_witness.py`. **Review fixes (2026-10-30, `tests/test_source_signin_review.py`):** the scholar set
(`source_console.scholar_q`) and witness eligibility (`contract_live`) read the STUDENT-FACING status, so a decline
in its cool-off changes nothing yet; once witnessed, access and `witness_is_you` follow `agreement.witness_org`
(`is_the_witness`; `source_access.applications_for` includes the contracts a source has witnessed); the agreement
GET before a witness only while `can_witness` (`may_read_agreement`); a witness-only case is 404 until the guarantor
has signed (`witness_case_open`); `record_once` locks the application then the agreement and re-checks the witness
organisation (`WitnessChanged`); `witness_ip` = `request_ip.signer_ip`; non-text body values are 400 `bad_request`
(`views_admin/sources.text_of`).

⚠ **EACH APPLICATION KEEPS ITS OWN "WHO REFERRED YOU?"** (sources Sprint C, 2026-10-19; owner's rulings
2026-10-09). `ScholarshipApplication.referral_code` (the answer as given, fixed choices included, `''`
for none — `db_default ''`) and `ScholarshipApplication.source` (that code's source IN THE
APPLICATION'S OWN ORGANISATION, `gift_sources.submitted_source`; PROTECT) are written ONCE at submit
(`services/intake.create_application`, from the frozen `intake_snapshot`) and backfilled by scholarship
0174. Every bursary reader uses them, never the profile's chip: partner emails
(`partner_comms.partner_applications` / `source_tally`, `partner_notify` milestones), the Sources
counts, the Applications Source filter / column / sort (`referral_code`), the cockpit's `source` key
(and the old `referred_by_org` key, same value, one release). The witness is the override, else the
application's source (`bursary._resolve_witness_org`) — never the referral partner — and the witness SOURCE records
it from its console since source sign-in S4 (a super may still, `AdminBursaryWitnessView`; with neither a source nor an override, 400
`no_witness_organisation`). The application's answer is the submit REQUEST's `referral_source`
(absent → `''`), never the profile chip; scholarship 0174 also stamps the milestone backlog the old
chip rule never reached, so no source is emailed about a past event. Source NAMES for every list role (reviewer and QC included):
`GET /admin/scholarship/source-names/` (`AdminSourceNamesView`, fenced like Sources). The apply form's
"Who referred you?" pre-fill is the apply gate's `referral` (`apply_gate.earlier_referral`: her own
latest answer to THIS round's organisation) — never the profile chip, where a `?ref=` code lands.

⚠ **THE BURSARY WRITES NOTHING ON THE PROFILE'S REFERRAL COLUMNS** (sources Sprint D, 2026-10-19 —
the arc is complete). The submit's `sync_profile_fields` no longer carries `referral_source`; the
profile's `source` column left the model (courses 0083 drops it, image-first, owner-run) and the
cockpit's old `referred_by_org` key is gone (the web reads `source`). The chip
`StudentProfile.referral_source` is now the COURSE SELECTOR's: the first `?ref=` code that brought her
(`referral_links.apply_ref_code`, first touch, together with `referred_by_org` for a referral partner),
read by the partner dashboard's Source column / filter / CSV — so a bursary answer never reaches a
referral partner's logins. The sources' old `partner_organisations` rows are switched off (courses
0082: twin by id AND code, not the referral partner, not a tenant; never deleted) and that table's
`show_in_apply` is dropped (0082 gives it `DEFAULT false` first). **Referral partners are marked /
unmarked by a SUPER** through `GET` / `PATCH /api/v1/admin/referral-partners/[<id>/]`
(`apps/courses/views_referral_partners.py`; rules `referral_links.mark_refusal`: never a tenant, a
reserved code, a switched-off row, a source's old row or a code `?ref=` cannot carry; an unmark
waits until its partner logins are revoked, and `AdminRevokeView` never restores a `partner` login
onto a row that is not an active referral partner; `AUDIT referral_partner_marked|unmarked`). courses
0082 also set every referral partner's students' chip to the partner's code (review fix: an old
bursary answer showed on the partner's Source column). No screen yet (TD-387).

⚠ **THE STUDENT RECORD HAS TWO INDEPENDENT REFERRAL COLUMNS** (sources and referral partners Sprint A,
2026-10-09; rules in `apps/courses/referral_links.py`; roadmap
`docs/plans/archive/2026-10-09-sources-and-referrals-roadmap.md`). `StudentProfile.source` = what the BURSARY
form named — written ONLY by the submit (`profile_sync`), NULL for a fixed choice.
`StudentProfile.referred_by_org` = the platform REFERRAL PARTNER whose `?ref=` link brought her —
written ONLY by `ProfileSyncView` → `referral_links.apply_ref_code`: an ACTIVE `is_referral_partner`
row, FIRST TOUCH. Neither writer touches the other; `ProfileView.put` ignores `referral_source`. The
`partner`-role logins' course-selector list (NRIC, phone, address, income) is scoped by
`referred_by_org`, so a bursary answer can never put a student there. The legacy chip
`referral_source` is still written by the submit and, first touch and only while she has no
application, by the `?ref` sync; since Sprint C no bursary surface reads it — only the course-selector
partner dashboard (`/admin/students`, its list, Source filter and CSV) and the student's own
`GET /profile/` do, until Sprint D retires it. `StudentProfile.source` is still written and read by
no bursary surface either (each application keeps its own).

⚠ The B+ requirement is STORED as the total strong count and SHOWN as the extra beyond the A−
grades. Both directions live in `lib/intakeYears.ts` (`draftToRequirements` /
`requirementsToDraft`) with the round-trip test that pins them, and nowhere else — the Rules tab
LOADS a stored value, so a screen that sent what it displays would silently raise "4 plus 1" to
"4 plus 5".

⚠ **RULES AND "WHAT WE ASK FOR" HAVE DIFFERENT BLAST RADIUS**, which is why one tab carries a
warning and the other does not: documents/questions are frozen per application at submit
(`requirements_snapshot`), while `shortlisting.evaluate()` reads the six thresholds LIVE. A
threshold change writes `AUDIT intake_year_requirements_set` carrying old → new.

Sprint 4a
added the `FundingNeed` model (OneToOne → application, `funding_needs`, computed `total`), deeper-info
fields (`aspirations`/`plans`/`fears`/`justification`), a `PATCH` details endpoint, and a
`completeness` block on the read serializer (migration 0003). Sprint 5a added `ApplicantDocument`/
`Referee`/`Consent` models, `storage.py` (signed-URL private-bucket vault), and document/referee/
consent endpoints with a minor→guardian consent gate (migration 0004). Sprint 6a added the
`SponsorProfile` model, `profile_engine.py` (Gemini sponsor-profile drafting), and the MyNadi admin
API (`views_admin.py`/`serializers_admin.py`, reusing `PartnerAdminMixin`) under
`/api/v1/admin/scholarship/` (migration 0005). Sprint 6b added the admin console UI
(`src/app/admin/scholarship/page.tsx` + `[id]/page.tsx`, AI profile generate/edit/publish) and the
admin scholarship client functions in `lib/admin-api.ts`. **Phase 1 build complete (all 6 sprints).**

**Post-shortlist three-engine gap model (S13–v2.17.0):** `vision/` (a package since audit sprint A3.1 — Google
Cloud Vision OCR — IC NRIC/name/address extraction + soft full-text name/address presence checks on supporting docs
+ the shared `_call_gemini_json` seam + doc-assist field extraction, `vision_fields`. Its `__init__.py` is a
re-export shell: `names` / `mykad` (pure matchers and the MyKad parse), `ocr` (Vision, Storage, PDF text layer),
`gemini_read` (every Gemini call; the `doc_read` job in `halatuju/ai_registry.py`), `schemas` / `sanitize` /
`judge` (the field read and the student verdict), `match`, `ic`, `field_extraction` + `authenticity`. Seams are
called through the package (`_v.name`), so `apps.scholarship.vision.<name>` stays the one patch target),
`anomaly_engine.py` (S16 — pure
deterministic `detect_anomalies` → `{code, params}` flags, no LLM), and `gap_engine.py` (v2.17.0 Phase B — Gemini
reads the typed narrative → 3–6 `{code, question, why}` interview gaps, `interview_gaps`). Profile draft + Phase-D
refine: `profile_engine.py` — `generate_sponsor_profile` (draft from the form) and `refine_sponsor_profile`
(v2: draft + submitted `InterviewSession` findings → `SponsorProfile.final_markdown`), both routed through the shared
`_call_gemini_text` seam. Phase C added `InterviewSession` (findings keyed to anomaly/gap codes) + `PartnerAdmin.role`.
All Gemini engines mock one seam in tests (`vision._call_gemini_json` for JSON, `profile_engine._call_gemini_text`
for prose) — no billable calls in CI. **Read failures — ours or the document's (AI-outage sprint, 2026-10-24):**
`read_errors.py` is the one classifier (`is_ai_service_error`, `is_ocr_service_error`, `model_rejected_document`,
`read_deferred`, `deferred_by_us`); `gemini.py` builds the cascade's error strings (`cascade_failure`,
`document_failure`); our failure is stored `review_manually` + `service_error` at the choke point in
`vision._run_field_extraction_impl` (`vision/field_extraction.py`). `check2_deferred.py` holds Check-2 doc requests while a read is deferred;
`services/read_retry.py` is the hourly sweep's re-read of deferred reads; `services/outage.py` holds the
Vision/Gemini outage detectors behind `alert_vision_outage`. **Student-facing help (v2.20.0):** `help_engine.py` ("Cikgu Gopal") —
`generate_document_help(doc_type, verdict, *, first_name, target_language)` phrases an already-decided document
verdict into a warm 2-3 sentence coach note (reuses `_call_gemini_text`); `verdict_for_document` maps a doc's
soft signals to the verdict, mirroring the FE chip precedence (since audit sprint A3.4 it hands the document to
`help_verdict.py`, one check per document type in `HELP_VERDICT_CHECKS`; import it from `help_engine`). Served by `DocumentHelpView`
(`GET …/documents/<pk>/help/`, own-doc scoped). **Structurally firewalled** — the engine receives only primitives,
never an application/profile/score object (signature-asserted); it is the inverse wall to the admin-only gap-spotter.

**Per-org branding seam (Sprint 5, 2026-07-24):** `branding.py` is the single read seam for every rendered
brand literal — programme name, team sign-off, coach persona, sender identity, display domain — used by
`emails.py` and `help_engine.py`. A `PLATFORM` block holds today's BrightPath constants verbatim (byte-identical
output, enforced by 113 golden snapshots in `tests/test_email_branding.py`); a tenant resolves per the D3
fallback chain `org.col(lang) → PLATFORM.default(lang) → PLATFORM.default('en')` against the `PartnerOrganisation`
branding columns (line above). Topical aliases (`interview@`/`sponsor@`) stay platform-domain-only (D4). An
AST brand-guard (`tests/test_branding_guard.py`) scans `emails.py`/`help_engine.py` string constants for the
platform brand literals, allowing only `branding.py` to hold them. Decisions D3/D4/D6:
`docs/decisions.md` ("Per-org branding seam", 2026-07-24); retrospective:
`docs/retrospectives/retrospective-2026-07-23-sprint5-branding-email.md`. Backend only — no migration, `halatuju-web/` untouched.
**Sprint 6 (2026-07-24) extended the seam with 3 visual accessors** (`brand_colour`/`logo_url`/
`org_short_name`, each with a platform default) and a public read endpoint
`GET /api/v1/branding/<slug:code>/` (`views_branding.py`, AllowAny + throttle, exact key-set
snapshot-pinned, unknown codes → the platform payload) — the one way the frontend learns a
non-platform org's identity.

**Per-org branding seam, frontend half (Sprint 6, 2026-07-24):** `halatuju-web/src/lib/branding.ts` is the
FE's mirror of the backend seam — a `PLATFORM` block (today's literals verbatim, the FE's one sanctioned
literal home, guard-allowlisted), `resolveBranding(config|null)`, `interpolateMessage()` (extracted from
`i18n.tsx`, function-replacer closes a `$`-in-replacement hazard), `brandRamp(hex)` (computed 50–900 ramp
for a tenant colour), and `AUTO_TOKENS` (the 5 tokens auto-injected into every `t()` call, beneath any
explicit params). `branding-context.tsx`'s `BrandingProvider` (mounted in `providers.tsx`, outside
`I18nProvider`) fetches the Sprint-6-backend endpoint only when `NEXT_PUBLIC_ORG_CODE` names a non-platform
org — BrightPath/platform mode never fetches. Theme colours are ten `--brand-N` CSS variables in
**RGB-channel form** (not hex), because Tailwind's opacity modifiers (`bg-brand-500/10`) require it;
`<BrandLogo>` (new) replaces the 14 hardcoded `/logo-icon.png` sites. 18 message keys ×3 locales (en/ms/ta)
+ the ta-only `authGate.applyReason` interpolate to `{programmeName}`/`{orgShortName}`/`{personaName}`/
`{supportEmail}`/`{displayDomain}`; the legal pages (`terms/page.tsx`, `privacy/page.tsx`) swap only the
brand-mention JSX token. Guarded by `brand-guard.test.ts` (forbidden brand literals scanned across message
values + comment-stripped `src/**`, with documented allowlists and self-checking floors) and
`placeholder-parity.test.ts` (every locale's placeholders ⊆ en's ∪ `AUTO_TOKENS`). Byte-identity for
BrightPath is pinned by a pre-edit consent-snapshot test + a leaf-map diff (en 18 / ms 18 / ta 19 values
changed, 0 keys added/removed). Decisions: `docs/decisions.md` ("Per-org branding — frontend seam",
2026-07-24); retrospective: `docs/retrospectives/retrospective-2026-07-24-sprint6-branding-frontend.md`.

**Requests space — org-fenced work-request tracker (Platform Sprint 15, 2026-07-24, LIVE behind
`REQUESTS_ENABLED=1`).** `models.py` gains **`OrgRequest`** (table `org_requests`, migrations
`0111`+`0112`): org FK `PartnerOrganisation` PROTECT, `submitted_by` FK `PartnerAdmin` PROTECT, an
8-status flow (`submitted → triaged → quoted → approved → deferred → scheduled → done →
declined`), a `clarifications` JSON thread, owner-only `ai_draft_*`/`triage_note`, hours-only quote
fields (`quote_hours`/`quote_margin_pct`), and three optional Bugzilla-style scoping fields
(`component`/`urgency`/`steps_to_reproduce`, migration `0112`). **`org_requests.py`** is the service
layer — a `TRANSITIONS` table (single source of truth for the flow) + every transition action +
`run_ai_review` (through the sanctioned `contracts._gemini_generate` seam only, defensive JSON
parse, auto-run best-effort capped at 3; AI clarifying questions go straight to the requestee, the
hours estimate stays owner-gated). **Endpoints** under `admin/scholarship/requests/…` via
`_OrgRequestsBase` (16 endpoints, all classified in `test_org_fence.py`, `OrgRequest` in WATCHED);
**two allowlist serializers** with an exact-key-set snapshot test — the org-visible payload (19
keys) never carries `ai_*`/`triage_*`. **Frontend:** `src/lib/requestStatus.ts` (pure
statuses/tones/labels + `requestActionsFor`), `app/admin/requests/page.tsx` (rate-card panel +
submit form + list) and `app/admin/requests/[id]/page.tsx` (Q&A thread + owner triage/quote
controls), an Administration hub card + badge (hidden while the count probe 404s), i18n
`admin.requests.*` en/ms/ta. Decisions: `docs/decisions.md` ("Requests space", Sprint 15,
2026-07-24); retrospective: `docs/retrospectives/retrospective-2026-07-24-sprint15-requests-space.md`.

**Requests v1.1 — role-correct components, B40 sub-components, attachments (Sprint 15.1,
2026-07-24, LIVE, additive to Sprint 15 above; resolves TD-172).** `component` choices now derive
from a single tree, **`models.REQUEST_COMPONENT_TREE`** — `org_requests.VALID_COMPONENTS` and the
model's own choices are both built off it, and a consistency test ties the FE mirror
(`requestStatus.REQUEST_COMPONENT_TREE`) and the en/ms/ta i18n keys to the same tree (no
hand-enumeration anywhere). Super-only surfaces `students`/`course_data` were removed from the
choice set (role-verified against the submitter's own nav + backend 403s). `applications` gains an
optional **second-level sub-component** — 8 `applications_*` values (`_student_details`,
`_documents`, `_ai_prediction`, `_queries`, `_interview`, `_decision`, `_agreement`,
`_student_profile`) stored in the SAME `component` varchar(30) column with an **underscore**
separator (a dot breaks the nested i18n lookup); migration `0113` is choices-only, no DDL. New
model **`OrgRequestAttachment`** (migration `0114`, table `org_request_attachments`, RLS enabled)
lets a submitter attach up to 5 images (≤8MB each) to a request. Reuses the Requests space's
signed-URL pattern under a **NEW namespace** rather than the scholarship applicant-document vault
— storage key `requests/<org_id>/<request_id>/<uuid>` (`storage.build_request_attachment_key`;
`resolve_org_for_path` extended to resolve the org off this scheme for the download fence). Bytes
go browser→Supabase directly (never through Django, Rule 5); three endpoints on
`_OrgRequestsBase` (sign-upload/record/delete, org-fenced, classified in `test_org_fence.py`) with
every invariant test-proven (foreign-path rejection, count cap at sign AND record, images-only —
no pdf, cross-org signed URL → None, cross-org delete 404, flag-off 404). Org-payload allowlist
snapshot widened 19 → 20 keys (`attachments`); `ai_*`/`triage_*` leak tests still green. FE:
dependent-select sub-component picker (PathwayPicker pattern) + staged attachment upload on the
submit form and add/remove on the detail page while non-terminal. Decisions: `docs/decisions.md`
("Requests v1.1", Sprint 15.1, 2026-07-24); retrospective:
`docs/retrospectives/retrospective-2026-07-24-sprint15-1-requests-v11.md`.

**Billing & usage v1 — per-tenant usage meter + org-facing usage screen (Sprint 13a, 2026-07-25,
meter LIVE / screen flag-dark til 1 Aug 2026).** New **`UsageEvent`** (table `usage_events`,
migration `0116`, additive, org FK `PartnerOrganisation` PROTECT null=platform-base work,
application FK SET_NULL, service/model/source/quantity/tokens, index (organisation, created_at)).
**`usage.py`** is the metering seam — `log_usage(...)` writes ONE best-effort row per billable
provider call, wired into the sanctioned call sites: Gemini (`vision._call_gemini_json`,
`profile_engine._call_gemini_text`, `contracts._gemini_generate`, `report_engine`), Cloud Vision
OCR, OpenAI fallback, every `emails._send*` primitive, and `whatsapp.send_whatsapp`. A
`usage_context` contextvar threads the org/application/source tag (`doc_extract`, `ic_fallback`,
`genuineness`, `gap_spotter`, `answer_relevance`, `doc_help`, `profile_draft`/`refine`,
`anon_blurb`, `verdict_summary`, `contract_quiz`, `docx_segment`, `requests_triage`, `report`,
email/whatsapp function tags) down to the log call without changing any seam's public signature.
**Metering-is-unconditional principle:** the meter runs from deploy with NO flag and is
absolutely best-effort — a failing `UsageEvent.create` can never break the user-facing call
(fault-injection-tested). `settings.BILLING_USAGE_ENABLED` (default OFF) gates ONLY the read
endpoint/UI, never the write path. **The screen:** `GET
/api/v1/admin/scholarship/billing/usage/?month=YYYY-MM` (`AdminBillingUsageView`, 404-first while
dark) — org_admin sees ONLY its own organisation (fenced by construction, no platform/other-org
row can appear); super sees every organisation plus a platform (NULL-org) reconciliation row.
Plain allowlist dict, units + tokens only, no prices in v1. Adds a live Supabase document-storage
snapshot per org. Classified in `test_org_fence.py`. **FE (dark):** `/admin/billing` — month
picker, per-org cards (+ platform section for super), stat tiles + service breakdown table,
storage, and a non-metered free-services footnote (Google Workspace + Cloudflare Turnstile).
Administration hub Billing card goes live for super + org_admin when the flag is on (same probe
as Requests); Finance stays "Coming soon". Decisions: `docs/decisions.md` ("Billing & usage v1",
Sprint 13a, 2026-07-25); retrospective: `docs/retrospectives/retrospective-2026-07-25-billing-usage-v1.md`.

**Billing — the COST side (`platform_cost.py`, 2026-07-26/27).** Read this before touching
anything priced. There are **two ledgers answering different questions**; summing them in one
place makes every total meaningless:
- **`usage_events`** (above) — "what did this ORGANISATION consume?" Per event, per tenant.
- **`platform_costs`** (`PlatformCost`, migrations `0129`+`0130`) — "what did the PLATFORM cost?"
  Per month × source × **SKU**, each row flagged `attributable` (moves with tenant activity) or
  not, plus `provenance` (`measured` = re-derivable from the provider's billing data; `entered` =
  typed from a PDF, because Supabase has no supported billing API). Foreign-currency invoices keep
  `currency`/`amount_original`/`fx_rate`; **`amount_myr` is nullable** so a held invoice is
  representable, and `month_totals` reports `is_complete: False` rather than understating a total.
- **`billing_rates` + `org_build_hours`** (migration `0131`) — owner design: **hours on the ORG
  side; conversion rate + per-category margins PLATFORM-side and editable**. Rates are
  **effective-dated**: `rate_in_force(category, kind, on_date)` asks what was true on THAT day, so
  changing a rate never re-prices a month already billed.
- **The one judgement is `classify_sku`** — matched on SKU, never on service name, because
  "Cloud Run" contains both tenant request-serving and our cron compute. Unrecognised SKUs default
  to **platform**: an unbilled tenant is a pricing conversation, an over-billed one is a refund.
- **`RateMissing` is raised, never swallowed.** No rate → no charge computed. Do NOT add a default
  or seed a placeholder to make a screen render — the refusal is the feature.
- Commands (owner-run, NOT on the service): `sync_gcp_costs` (BigQuery export, idempotent UPSERT,
  scoped to the HalaTuju project) and `record_platform_cost` (hand entry + monthly reconciliation).
  **`google-cloud-bigquery` is deliberately absent from `requirements.txt`.**
- Endpoints: `billing/rates/` (**super-only**, 403 for org_admin — the route's existence is not the
  secret, its contents are) and `billing/hours/<org_id>/` (org-fenced, cross-org 404).
- Decisions: `docs/decisions.md` 2026-07-26/27; retro
  `docs/retrospectives/retrospective-2026-07-27-billing-cost-ledger.md`.

**Verification verdict (the synthesis layer, branch `feature/verification-verdict`, S1–S2):** `verdict_engine.py`
(`build_verdict` → four facts Identity/Academic/Income/Pathway, each `{status, evidence[], unresolved[]}`; pure +
deterministic, **no LLM** — composes `_ic_identity_blockers`, `application_completeness`, the Vision matchers, doc-assist
verdicts and `detect_anomalies`; since audit sprint A3.4 the facts live beside it in `verdict_identity.py`,
`verdict_academic.py`, `verdict_pathway.py` (the offer-letter reading) and `verdict_income_str.py` (the declared STR
route), the flat genuineness cap in `verdict_caps.py`, each old name kept in `verdict_engine.py` as a seam; every
collaborator is still imported inside the function, so tests patch it where it lives) and `academic_engine.py` (S2 — `_SUBJECT_BM` mirrors `subjects.ts`; `read_slip` +
`compare_academics` = completeness + accuracy by normalised subject name). Surfaced via
`AdminApplicationDetailSerializer.verdict` as the "Verification verdict" scorecard above the Pre-interview flags.
S2 extended the results-slip doc-assist schema to `results: [{subject, grade}]` (grade read per subject).
**S3 — resolution tickets (the IBKR Action Centre backend):** `resolution.py` (`CODE_TO_TICKET` mapping +
idempotent, race-safe `sync_resolution_items` with auto-resolve + no-re-nag, `resolve_item`, `add_officer_item`;
`doc_match_verdict` picks one check per document type from `resolution_doc_match.DOC_MATCH_CHECKS`, A3.4) +
the `ResolutionItem` model (**migration `0036`**, table `resolution_items`, RLS deny-by-default; partial unique
`uniq_system_resolution_per_code`). Each unresolved verdict item → a discrete ticket closable by doc/explanation/
confirm; three codes deliberately excluded (`ic_service_down`/`grades_unverified`/`str_present_unverified`). Student
endpoints `scholarship/resolution-items[/<id>/resolve/]`; officer `…/<pk>/resolution-items/` +
`…/resolution-items/<id>/<action>/`; sync wired into doc upload/delete; `AdminApplicationDetailSerializer.resolution_items`
exposes the live open queue. S1–S2 reuse existing `vision_fields` (no migration); **S3 is the roadmap's first
migration**. **S4 — Student Action Centre (frontend):** `halatuju-web/src/components/ActionCentre.tsx` (the IBKR
queue at the top of `/application`, wired via `ScholarshipNextSteps`) + pure `src/lib/actionCentre.ts` (node-tested);
`getResolutionItems`/`resolveResolutionItem` + the `ResolutionItem` type in `lib/api.ts`; per-code student i18n
`scholarship.actionCentre.*`. doc=inline upload, explanation=reply, confirm=jump-to-tab; Cikgu-Gopal coach; all-done
state; additive/non-blocking. **S5 — Officer Review Cockpit (the roadmap's LAST sprint):** the admin
`/admin/scholarship/[id]` page becomes the two-stage hinge — verdict **tiles**, a **Caveats** panel (open
`resolution_items` + officer Ask/Resolve), a redesigned **Documents drawer** (grouped by fact; replaces the messy
flat list), and a sticky **Record-verdict** panel. Backend (additive, **migration `0037`**): 5 audit fields on
`ScholarshipApplication` (`ai_verdict_snapshot`, `officer_verdict`, `verdict_reason`, `verdict_decided_by`,
`verdict_decided_at`) + `AdminRecordVerdictView` (`…/<pk>/record-verdict/`; snapshots the AI verdict beside the
officer's, and optionally fires Phase-D `refine_sponsor_profile` for the final profile in one action) +
`AdminVerdictMetricsView` (`…/verdict-metrics/`) + pure `apps/scholarship/audit.py` (`compute_overrides`/
`override_metrics` = the AI override rate). FE pure `halatuju-web/src/lib/officerCockpit.ts`
(`groupDocumentsByFact`/`documentPill`, node-tested; the fact band moved to the server in F2 2026-11-21, `apps/scholarship/fact_bands.py`, served as `ai_fact_bands`) +
`recordVerdict`/`getVerdictMetrics`/`raiseResolutionItem`/`actionResolutionItem` + audit/`AdminResolutionItem`
types in `lib/admin-api.ts`; admin i18n `admin.scholarship.{recordVerdict,caveats,docsDrawer}.*`. **Roadmap S1–S5
COMPLETE; the whole branch deploys next** (migrate-first `0036` new-model + `0037` additive; TD-058 + RLS). Plan:
`docs/scholarship/verification-verdict-plan.md`.

**Phase E — sponsor marketplace (E1, v2.22.0):** **Note the naming split** — `Sponsor` (the *account*: a
self-registering, admin-vetted real user; model in `apps/scholarship/models.py`, table `sponsors`, migration
`scholarship/0031`) is **distinct** from `SponsorProfile` (the AI-drafted *student* write-up sponsors will eventually
read). Sponsor endpoints: `views_sponsor.py` (`SponsorMixin`, `/api/v1/sponsor/register/` + `/me/`, allowlist
`SponsorSerializer`) and admin vetting in `views_admin.py` (`/api/v1/admin/sponsors/` list + `<id>/review/`).
NRIC-gate middleware whitelists `/api/v1/sponsor/`. `Sponsor` also carries `phone`/`source`/`consent_at`/
`consent_version` (migration `0032`) captured at registration. **Frontend (E1c, v2.23.0) — isolated sponsor auth
stack, mirroring admin:** `lib/sponsor-supabase.ts` (own `storageKey 'halatuju_sponsor_session'`; email/password +
Google + reset), `lib/sponsor-auth-context.tsx` (`SponsorAuthProvider`/`useSponsorAuth`, fetches `/sponsor/me`),
`app/sponsor/layout.tsx` (wraps the provider), `app/sponsor/login` + `app/sponsor/register` (full fields, pure
helpers in `lib/sponsorAuth.ts`) + `app/sponsor/auth/callback`. The `/sponsor` portal (`app/sponsor/page.tsx`) shows
sign-in → complete-details (Google/email-confirm gap) → pending/approved/inactive. The shared logged-out cluster is
`components/AuthButtons.tsx` (Log in ▾ + Sign Up), used by `AppHeader` + the landing nav. **The E1 `KEY_SPONSOR_SIGNIN`
student-client sign-in was removed** — sponsors never touch the student `AuthGateReason`/NRIC flow. E1 holds **zero
student data**; anonymised browsing (E2) is lawyer-gated.

**Phase E2a — anonymised discovery pool (v2.24.0, backend, flag-gated).** `apps/scholarship/pool.py` =
eligibility/alias/academic-band (a student is poolable iff `SponsorProfile.anon_published` AND an active
`share_with_sponsors` `Consent`). The sponsor-facing **anonymous** profile is a *generated* (not scrubbed) blurb:
`profile_engine.generate_anonymous_profile` + `_build_anon_prompt` (a SEPARATE prompt from the named `_build_prompt` —
no name/school/referees), stored in new `SponsorProfile.anon_*` columns (migration `0033`); admin generate→publish
gates it. **The hard safety boundary is the allowlist serializers** `SponsorPoolCardSerializer` /
`SponsorPoolDetailSerializer` (`serializers.py`) — plain `Serializer`s with explicit derived fields and **zero model
passthrough**, so a new model field cannot leak; `test_sponsor_pool.py` asserts no name/NRIC/address/phone/email/school
appears in any sponsor payload. Browse: `SponsorPoolListView`/`SponsorPoolDetailView` (`views_sponsor.py`,
`/api/v1/sponsor/pool/[/<id>/]`) gated by **`settings.SPONSOR_POOL_ENABLED` (default OFF → 404)** AND
`require_approved_sponsor`. Admin: `AdminGenerateAnonProfileView`/`AdminPublishAnonProfileView` (reviewer-gated). **TD-074b:**
`AdminPublishAnonProfileView` runs `pool.scan_anon_for_identifiers(text, profile)` and **blocks publish** (`400
anon_identifier_leak`) if the generated blurb contains the student's own name/school/city/NRIC/phone/email tokens — a
structural backstop on the one soft (generated-text) surface.
The whole pool is dark until the lawyer signs off (flip the env flag).

**Phase E2b — pool frontend (v2.25.0, dark deploy).** Sponsor browse: `app/sponsor/page.tsx` approved state fetches
`getSponsorPool()` → an anonymised cards grid, or (on the flag-off 404 / any error) degrades to the "coming soon"
shell — so the same dark deploy is safe on the frontend too. `app/sponsor/pool/[id]/page.tsx` = detail (summary +
the generated anon blurb via `react-markdown`). Admin: a teal "Anonymous profile" card on
`app/admin/scholarship/[id]/page.tsx` (Generate AI → preview → Publish/Unpublish + badge), wired to
`generateAnonProfile`/`publishAnonProfile` (`lib/admin-api.ts`); `getSponsorPool`/`getSponsorPoolDetail` in
`lib/api.ts`. i18n `sponsorPool.*` + `admin.scholarship.anonProfile.*`.

**Phase E3a — sponsor wallet + match/consent (v2.26.0, backend, mocked money, flag-gated).** Money is a **ledger, not
custody**: `Donation` (sponsor donates into myNADI — final, no bank refund) + `Sponsorship` (allocation: offered →
active/lapsed/cancelled). `apps/scholarship/sponsorship/` (a package since A3.8) is the service layer — `sponsor_balance` = donations −
holding allocations; `is_fundable`/`fund_student` (1:1 full-or-nothing, DB partial-unique `uniq_holding_sponsorship_per_app`);
`respond_to_award` (accept/decline; minor → guardian gate, reuses `services.record_consent` with
`consent_type='consent_to_sponsorship'`); `lapse_expired_offers`. `ScholarshipApplication.award_amount` (admin-set,
gates fundability, on the pool card) + new `sponsored` status (excluded from the pool). **Anonymity both ways:**
`SponsorSponsorshipSerializer` shows the anon student card (no identity); `StudentAwardSerializer` has **no sponsor
field**; admin `_sponsorship_dict` (back office) sees both. Endpoints: sponsor wallet/donate(MOCK)/fund/sponsorships/
cancel (`views_sponsor.py`, flag+approved gated); student `scholarship/award/` (`views.py` `StudentAwardView`); admin
award-amount + `admin/sponsorships/` (`views_admin.py`). Migration `0034` (new `sponsor_donations`+`sponsorships`
tables + RLS, migrate-first). **Real toyyibPay + disbursement + tranches = TD-075 (later, lawyer+gateway-gated).**

**Conditional Bursary Award Agreement (Phase 1, 2026-06-26, backend, flag-gated DARK `BURSARY_AGREEMENT_ENABLED`).** The
award-acceptance becomes a binding tri-partite contract. `apps/scholarship/bursary.py` = the agreement layer — the EN+BM
clause template (DRAFT banner), `render_agreement_html`, `agreement_sha256`, `generate_pdf` (pure-python `xhtml2pdf` →
`b40-documents` bucket), `guarantor_identity_check` (reuses the `parent_ic` Vision-OCR gate), `sign_agreement` /
`countersign_foundation` / `record_witness`. New `BursaryAgreement` model (`bursary_agreements`, OneToOne→application):
snapshots `rendered_html`, frozen particulars + four-party signatures, `binds`/`is_executed`/`status` props. **Parties:
student + parent/guarantor (surety) ↔ the Foundation (signatory from `FOUNDATION_SIGNATORY_*`); partner org = non-blocking
witness; the donor is NEVER a party or named** (anonymity preserved in the rendered doc + PDF). Signing wired into
`sponsorship.respond_to_award` inside the cool-off transaction (flag OFF = byte-for-byte unchanged). Endpoints:
`BursaryAgreementView` (student GET + signed PDF), `AdminBursaryCountersignView` (super-only), `AdminBursaryWitnessView`
(referring-org admin). Migration `0072` (new table + RLS, migrate-first). **Go-live blocked on two Phase-0 gates
(TD-140); parent-phone link = TD-141; real disbursement = TD-142 / TD-075.**

**Post-award bank-details capture (S7, 2026-06-29).** An `awarded`/`active` student's payout account, captured in the
**Action Centre** via upload-THEN-confirm. New `BankAccount` model (`bank_accounts`, OneToOne→application, RLS — financial
PII in its own table) + the `bank_statement` doc type, which rides the existing **document-assist** pipeline: Gemini
field-extracts {bank_name, account_number, account_holder} (`vision._FIELD_SCHEMAS['bank_statement']`), and
`vision._bank_verdict` decides deterministically — `ok` only if all three are present AND the **holder is the student**
(matched against `names[0]` only, never a guardian). `resolution.sync_bank_details_item` raises/clears a
`bank_details_missing` task (always student-visible, independent of the Check-2 flag); the upload never auto-resolves it
(`resolve_doc_items_for_upload` skips `bank_statement`) — it resolves when the student saves. `BankAccountView`
(`GET/POST /scholarship/bank-account/`) re-checks the **hard holder gate** server-side on the *confirmed* value (refuses
`bank_holder_mismatch`); `help_engine` Gopal coaches `bank_holder_mismatch` / `bank_details_unclear`. `_current_application`
spans the funded states so the funded student reaches the upload/Action-Centre surface. Migration `0081` (new table + RLS,
migrate-first). **Stored only — no admin/officer surface yet** (payout view = TD-148, with TD-075). FE: `BankDetailsTask`
in `ActionCentre.tsx`.

**Three isolated Supabase clients + the PKCE invariant (v2.23.1):** student `getSupabase` (default storage key, mounted
globally via `app/providers.tsx`), `getAdminSupabase` (`halatuju_admin_session`, mounted under `/admin/*`), and
`getSponsorSupabase` (`halatuju_sponsor_session`, mounted under `/sponsor/*`). **All three set `flowType: 'pkce'` — this
is load-bearing for session isolation.** With the supabase-js default (`implicit`), OAuth returns the session in the URL
hash and the globally-mounted student client reads admin/sponsor Google logins off `/admin/auth/callback` +
`/sponsor/auth/callback` into the student storage key (a real cross-scope bleed, fixed 2026-05-31). PKCE means the
session comes back as `?code=` exchangeable only with the verifier under the *initiating* client's key, so a
non-initiating client can't claim it. **Any new auth client must also use PKCE.** (One Google account = one Supabase
identity; "roles" are app-level rows — `StudentProfile`/`PartnerAdmin`/`Sponsor` — keyed by `supabase_user_id`.)

**Frontend (Sprint 2):** `halatuju-web/src/app/scholarship/apply/page.tsx` (single front-door
application form), `src/lib/scholarship.ts` (pure form helpers, node-tested in
`src/lib/__tests__/scholarship.test.ts`), `submit/getMyScholarshipApplications` in `lib/api.ts`,
and a new `'apply'` `AuthGateReason` in `lib/auth-context.tsx` + `components/AuthGateModal.tsx`.
Sprint 4b added `components/ScholarshipNextSteps.tsx` (post-shortlist 3-step checklist + funding/
deeper-info form), funding/details helpers in `lib/scholarship.ts`, and `updateScholarshipDetails`
in `lib/api.ts`. Sprint 5b added `components/Scholarship{Documents,Referee,Consent}.tsx` (signed-URL
upload + referee + consent flow with guardian fields for minors) as next-steps steps 4–6, plus the
document/referee/consent client functions in `lib/api.ts`.

**Apply gift clarity (2026-10-05) — which gift, and which application.** `src/lib/useApplyGift.ts`
(the apply form's gift: reads `?p=`, re-asks `intake/` when it changes, submits the SERVED
`programme_code`, chooser pick / "Change" via `router.replace`); `src/lib/applyProgramme.ts`
(`enterApplyPage` — a bare arrival forgets the stored code — `setApplyProgramme`,
`clearApplyProgramme`, `needsProgrammeChoice`, moved out of `scholarship.ts`);
`src/lib/applyPagePath.ts` (the way back to the form WITH `?p=`, for the My Results detour, the sign-in
gate and `/auth/callback`); `src/lib/applicationScreen.ts` (`applicationScreen`: one / finished /
several / none — what `/scholarship/application` shows). Components in `components/scholarship/`:
`ApplyingTo` (the gift line), `GiftChooser` behind `LazyGiftChooser`, and the lazy boundaries
`LazyAliranPicker` and `LazyMatricCollegePicker`.

**My Plans redesign (2026-10-30) — offer question, institution first, unfiltered.** One Plans picker for
`/scholarship/apply` and `/profile`: `components/PathwayPicker.tsx` (behind `components/scholarship/LazyPathwayPicker.tsx`
on the apply page) with `components/scholarship/InstitutionCoursePicker.tsx` (State → Campus → Course, or University →
Course). Rules in the pure leaf `src/lib/planPicker.ts`; the opt-in "Eligible only" switch in `src/lib/planEligibility.ts`
(the ONLY door to the eligibility endpoints on the scholarship side, loaded by `import()`; guarded by
`src/lib/planPicker.scope.test.ts`); catalogue client `src/lib/api/offerings.ts`. Server: `apps/courses/views_offerings.py`
(`/api/v1/courses/offerings/`). `chosen_programme.institution` / `institution_id` are written only through
`apps/scholarship/card_display.with_institution`.

**One application in play (2026-10-05, TD-337; one ANYWHERE until M2) — the server decides.**
`apps/scholarship/services/apply_gate.py` (the rule: `apply_verdict` for the submit,
`verdict_for_visit` for the apply page — in play answers in progress on every visit —
`verdict_over_rounds`, `in_play_application` (her CURRENT application, read by
`BursaryAgreementView`), `IN_PLAY_STATUSES` / `FINISHED_STATUSES`); `apps/scholarship/student_status.py`
(`student_facing_status`, the embargo/`recommended` masking, shared by `ApplicationReadSerializer`
and the gate); `apps/scholarship/views_apply_gate.py` (`ApplyGateView`,
`GET /api/v1/scholarship/apply-gate/`). Web: `src/lib/useApplyGate.ts` (asks and obeys; `applyPageExit` is the ONE redirect decision; the old
`src/lib/applyGate.ts` is deleted) and `components/scholarship/AlreadyApplied.tsx`.

**Vircle spending (sponsor spending reporting, S1 2026-09-10).**
`apps/scholarship/spending_import.py` reads a Vircle "Bursary Usage Report" and stores it as
`BursarySpendTxn` rows joined to a student by `wallet_id → ScholarshipApplication.vircle_id`;
`MerchantCategory` remembers one shop's category so it is decided once and never re-asked.
Driven by `manage.py ingest_spending --file/--dir [--apply]` — **report-only unless `--apply`**.
⚠ **`rows_from_values(header, value_rows, source)` IS THE ONE PARSER** and takes plain lists: the
local `.xlsx` adapter and the Drive/Sheets path (S2) both feed it, so the five measured drift rules
(two merchant column names, two student column shapes, two amount formats, two date formats, and
"the filename is NOT the coverage window") exist in exactly one place. openpyxl is imported lazily
and is **not** a service dependency — the service will read the Sheets API.
⚠ A missing REQUIRED column refuses that file; an unknown EXTRA column is only reported. Every
unparseable value is counted and named, never skipped. "Sent to a person" comes from `duitnow_type`,
never from a merchant name that looks like a person's.
Plan: `docs/plans/archive/2026-09-10-sponsor-spending-roadmap.md`.
**S2 (2026-09-10) added the Drive half.** `sheets.spending_reports_in` / `read_spending_report` list and fetch the exports; `spending_import.drive_sources` adapts them onto the SAME parser; cron `spending-ingest` runs DAILY.
⚠ **A NEW FILE is the trigger, never the calendar** — the officer uploads by hand and not on a fixed day. Which files to fetch is **new-or-changed**, compared from Drive's `modifiedTime` against our own `imported_at`, with **no state of our own**.
⚠ `emails.send_spending_alert_email` fires ONLY when a human is needed — never an all-clear — and names wallets and application ids, never a student. A staleness nudge fires on day 14 and every multiple, derived, never stored.
⚠ `CronRunView.JOBS` now also accepts a `(name, args)` TUPLE; `_registered_commands()` in `test_repair_commands_have_a_door.py` is the reader that unwraps it.
**S3 (2026-09-10) added the sorter.** `apps/scholarship/spend_category.py` is the FOUR-RUNG LADDER, and every rule, threshold and prompt lives there and nowhere else: 1 `duitnow_type` → `transfer`; 2 whole-word keyword rules on the merchant name (126 of 288 real merchants); 3 the spend pattern (>=3 visits, median <= RM8) → `food`, **per TRANSACTION**; 4 Gemini on the rest. `manage.py sort_spending [--apply] [--all] [--no-ai]`; `ingest_spending --apply` calls the same ladder so the daily job stays ONE Scheduler entry; cron `spending-sort` is a DOOR, not a schedule.
⚠⚠ **THE RM20 PER-ROW CEILING IS LOAD-BEARING.** Rung 3 stores a merchant-level verdict (so rung 4 never pays to ask) but applies the ceiling per ROW. Six real payments across four genuinely-cheap food stalls sit above it — RM424 a merchant-level verdict would have filed as campus meals. `AL HUDHA ENTERPRISE` RM200 and `TEGUH ENIGMA (MATRIK 1)` RM97.70 are pinned by name against the real corpus.
⚠ **`ask_model(names)` TAKES MERCHANT NAME STRINGS AND NOTHING ELSE** — no amount, no student, no wallet, no date — through `vision._call_gemini_json`, the one Gemini seam. A signature test asserts the parameter list; the ten-code vocabulary is enforced in Python AFTER the answer returns. `transfer` is absent from the model vocabulary and from every keyword rule.
⚠ `category=''` (never sorted) and `category='unsorted'` (sorted, unplaceable) are DIFFERENT states. An unplaced row keeps `decided_by=''` so the next run reconsiders it for free. `decided_by='owner'` outranks all four rungs, at row and merchant level, and survives `--all`.
**S4a (2026-09-10) added the officer's screen.** `/admin/spending` (console, beside Payments) + `apps/scholarship/spend_report.py` (the read model AND the one write) + `AdminSpendingView` / `AdminSpendingCategoryView`. One row per **SHOP**, not per payment: four computed figures, the merchant table with a category control, per-student, what the model decided in the last fortnight, and the wallet gaps. en/ms/ta. No migration.
⚠⚠ **A CORRECTION WRITES AN `owner` VERDICT AGAINST THE SHOP AS WELL AS EVERY EXISTING ROW**, and the shop half is the one that matters: without it, next week's payment at that shop lands undecided and the ladder re-decides it, so the correction quietly stops applying. Found by a bite-check that came back SILENT — every test until then watched only the rows.
⚠ **THE FENCE IS ON THE QUERY** (`spend_report._txns`, `application__owning_organisation`), because this is a ROW question and an allowlist protects only a column (TD-201). `_SpendingBase` resolves the organisation once and refuses `no_org` rather than running unfenced. ⚠ A merchant VERDICT is global (a shop's category is a fact about the shop); the LIST is fenced, and so is who may SET it.
⚠ **`finance` IS REFUSED HERE THOUGH PAYMENTS ADMITS IT** — `_b40_scope` promises finance sees no student data beyond the Payments allowlist, and this screen carries names beside purchases. Backend, nav registry and page all refuse it.
⚠ **THE CATEGORY CONTROL IS A NATIVE `<select>`** — `TableFrame` clips, so a custom absolute panel in a cell is sliced off (the Intake years defect). The test asserts the ELEMENT. ⚠ **NO TIME OF DAY ANYWHERE** — a test asserts no `HH:MM` renders.
⚠ **`TestOrgFenceStaticGuard` NOW SCANS FOUR FILES** (`views_admin`, `spend_report`, `spend_category`, `spending_import`) with two FLOOR tests, because a name-scoped scan is blind to code moved one file sideways. `views_sponsor.py` has never been scanned — **TD-240**, named in `NOT_YET_SCANNED` with its reason. ⚠ A pragma must be the LAST line before its query; the guard reads 200 characters.
**Request #28 follow-up (2026-10-06) — "Checked – still unknown" and a per-organisation flag.** The category select offers a UI-only "Checked – still unknown" on unsorted rows (sentinel `unsorted:checked`, mapped to `unsorted` before the correction is sent — a native select fires no change for the value it already shows). A shop can be **flagged for review**: `MerchantFlag` / `MerchantFlagNote` (`models/merchant_flags.py`, tables `merchant_flags` / `merchant_flag_notes`, migration 0167), rules in `apps/scholarship/merchant_flags.py`, door `views_admin/spending_flags.py` (`GET|POST admin/scholarship/spending/flag/`), web `components/admin/MerchantFlagDialog.tsx` (lazy, via `LazyMerchantFlagDialog`).
⚠⚠ **A CATEGORY IS EVERYBODY'S; A FLAG IS ONE ORGANISATION'S.** Unique on (organisation, merchant); every flag query filters `organisation_id`; `flag_organisation` turns the spending scope into ONE organisation (a super's = the named gift's; no gift → `programme_required`). Another organisation's flag reads exactly like none, and the merchant payload's `flagged` is the caller's only (one query per page). A flag never moves a category or a total; nothing is deleted (close → reopen continues the same log); a note is required to open, add and clear.
**S4b (2026-09-10) files the summary back to Drive.** `apps/scholarship/spend_summary.py` computes every figure of an import, asks Gemini for two or three sentences AROUND them, and writes Markdown into `…/06 Student Spending/Summaries` (`VIRCLE_SPENDING_SUMMARY_FOLDER`). Rides `ingest_spending --apply`; `--no-summary` opts out. No migration, no new schedule.
⚠⚠ **`_numbers_agree` IS THE GUARD, NOT THE PROMPT.** Prose containing any number that was not in the computed facts is DISCARDED and the figures are filed alone. ⚠⚠ **TWO LOCKS AGAINST READING OUR OWN OUTPUT:** a SUBFOLDER, and a filename that cannot match `sheets._SPENDING_FILENAME_RE` — asserted against the reader's own regex, imported, never a copy.
⚠ The prompt is told TODAY'S DATE and the prompt version is stamped into the DOCUMENT. The summary is INTERNAL: it names shops, names NO student, and no part of it reaches a sponsor. ⚠ Best-effort and LAST in the run — a Drive hiccup costs a document and nothing else, and the failure is printed rather than swallowed.
⚠ **`sheets.file_text_to_folder` IS NOW THE ONE DRIVE TEXT-WRITE PATH**; `file_csv_to_folder` delegates to it. `_find_or_create_folder` creates **only the last segment** of an output path we own — every earlier segment must exist, so a mistyped parent stays a loud failure.
**S5 (2026-09-10) added the sponsor card — THE ONLY SPONSOR-VISIBLE PART OF THE ARC.** `apps/scholarship/spend_sponsor.py` + a `spending` field on `SponsorMyStudentDetailSerializer` + `components/sponsor/SpendingCard.tsx`, filling the reserved panel on `sponsor/(portal)/my-students/[id]`. en/ms/ta. No migration.
⚠⚠ **`spend_sponsor.py` SHARES NOTHING WITH `spend_report.py` ON PURPOSE.** That one names merchants and students deliberately (the officer must correct them); this one serves an outsider. A merchant, a transaction id, a wallet and a purchase DATE are planted and asserted absent — at the function AND through the real endpoint. The payload is built one aggregate at a time, so a new `BursarySpendTxn` field cannot reach a sponsor unless somebody writes a line.
⚠ **`transfer` and `unsorted` are NEVER folded into "Other"** (owner) — the two honest categories. ⚠ **The "as at" stamp is the last IMPORT, not the last purchase** — the newest `txn_date` is the day the student last bought something. ⚠ **No card at all rather than an empty one**: four zeroes would claim they have spent nothing. ⚠ **Money crosses as a STRING** — a bare `Decimal` in a plain dict is rendered by DRF as a FLOAT.
⚠ The donut is hand-drawn SVG on the `category-N` swatches — **no chart library and no raw hex** (`theme.test.ts` reads SVG fills). The retired "coming soon" copy is gone from all three locales.

### Backend Root Files

```
halatuju_api/
├── CLAUDE.md                      # Backend architecture + deploy guide
├── DEPLOY.md                      # Cloud Run deployment steps
├── Dockerfile                     # Python 3.11-slim, gunicorn, collectstatic
├── requirements.txt               # Django 5, DRF, psycopg2, pandas, numpy, PyJWT, google-genai, sentry-sdk
├── pytest.ini                     # DJANGO_SETTINGS_MODULE=halatuju.settings.development
├── .env.example                   # DATABASE_URL, SECRET_KEY, SUPABASE_JWT_SECRET, GEMINI_API_KEY
├── .gcloudignore                  # Cloud Build ignores
├── manage.py                      # Django CLI
├── db.sqlite3                     # Local dev database (not committed)
└── scripts/
    └── school_town_names.py       # School town-name helper (offline migration scripts retired, A3.10)
```

---

## Frontend — halatuju-web/

### Design Principle: Thin Client

All calculation logic (merit, CGPA, pathway eligibility) lives on the backend. The frontend calls `/calculate/*` endpoints and renders results. No eligibility or scoring formulas exist in the frontend.

### Pages (Next.js App Router)

```
src/app/
├── layout.tsx                     # Root layout (Lexend font, Providers wrapper)
├── providers.tsx                  # Client providers: QueryClient, I18n, Auth, AuthGateModal
├── page.tsx                       # Landing page (hero, features, stats, CTAs)
│
├── login/page.tsx                 # Phone OTP + Google sign-in
├── auth/callback/page.tsx         # Google OAuth callback handler
│
├── onboarding/
│   ├── exam-type/page.tsx         # Select SPM or STPM qualification
│   ├── grades/page.tsx            # Enter SPM grades + co-curricular score (calls /calculate/merit/)
│   ├── stpm-grades/page.tsx       # STPM: stream, PA + 4 subjects, MUET, SPM prereqs (calls /calculate/cgpa/)
│   └── profile/page.tsx           # Demographics (gender, nationality, state, etc.)
│
├── dashboard/page.tsx             # Main dashboard — course cards, merit lights, exam_type branching
├── quiz/page.tsx                  # 6-question career interest quiz
├── search/page.tsx                # Unified course search + filters (field, level, pathway, state, qualification)
├── course/[id]/page.tsx           # SPM course detail (requirements, institutions, save/apply)
│
├── stpm/
│   ├── [id]/page.tsx              # STPM course detail (stream badge, subjects, requirements)
│   └── search/page.tsx            # Redirects to /search?qualification=STPM
│
├── pathway/
│   ├── matric/page.tsx            # Matriculation eligibility by track + college listings (calls /calculate/pathways/)
│   └── stpm/page.tsx              # STPM (Form 6) pathway detail (calls /calculate/pathways/)
│
├── saved/page.tsx                 # Saved courses list
├── profile/page.tsx               # Student profile view/edit
├── settings/page.tsx              # Account settings (stub)
├── outcomes/page.tsx              # Admission outcomes tracker
├── report/[id]/page.tsx           # AI counselor report (markdown rendering)
│
├── about/page.tsx                 # About HalaTuju
├── contact/page.tsx               # Contact/feedback form
├── privacy/page.tsx               # Privacy policy
├── terms/page.tsx                 # Terms of service
└── cookies/page.tsx               # Cookie policy
```

**25 page files total. No error.tsx, loading.tsx, or not-found.tsx (using Next.js defaults).**

### Components

```
src/components/
├── AppHeader.tsx                  # Top nav: logo, links, profile dropdown, language selector, sign out
├── AppFooter.tsx                  # Footer: logo, tagline, quick links, legal, social
├── AuthGateModal.tsx              # Modal on auth-required actions (quiz, save, report)
├── CourseCard.tsx                 # Course card: name, institution, merit indicator (green/amber/red), field image
├── FilterPill.tsx                 # Dropdown filter for search page
├── LanguageSelector.tsx           # EN/BM/TA language switcher dropdown
├── PathwayCards.tsx               # Pathway filter buttons (Asasi, PISMP, Polytechnic, etc.)
├── PathwayTrackCard.tsx           # Track card for matric/STPM (images, stats)
├── ProgressStepper.tsx            # Onboarding step indicator (Step X of Y)
└── RequirementsCard.tsx           # Course requirements display (general, special, OR groups)
```

**10 components.**

### Libraries

```
src/lib/
├── api.ts                         # HTTP client for Django backend (all endpoint wrappers incl. calculateMerit/Cgpa/Pathways)
├── supabase.ts                    # Supabase client init (auth, Google OAuth, OTP)
├── auth-context.tsx               # Auth React Context (session, token, profile hydration, localStorage)
├── i18n.tsx                       # Custom i18n context: t() function, locale switcher, localStorage; TD-360: re-renders on a slice arriving, an ABSENT namespace answers in English
├── messages.ts                    # Catalogue registry: English core static; per-locale slices (core, admin) merged into one object; loadCatalogue waits for every REQUIRED slice
├── messageChunks.ts               # TD-360: the four literal lazy imports (ms/ta × core/admin) — the network edge tests mock
├── messagesAdmin.ts               # TD-360: English admin slice + marks `admin` required; imported ONLY by app/admin/layout.tsx and the sandbox layout
├── superRole.ts                   # TD-360: isSuperRole leaf (sessionPolicy uses it, so the admin route registry stays off every page)
├── staffPermissions.ts            # #39: the 8 permission keys + hasPerm(role, key) over the SERVED list (no presets mirrored; drift test both ways); S3: TEAM_ROLES + admitsRow (the registry rows' perms predicate)
└── subjects.ts                    # Subject code → name mapping (60+ SPM + STPM codes)
```

**5 lib files. All calculation logic is server-side — no merit.ts, stpm.ts, or pathways.ts.**

### Static Data

```
src/data/
├── matric-colleges.ts             # 15 matriculation colleges (state, tracks, phone, website)
├── stpm-schools.json              # 6,639-line JSON: STPM schools with code, state, PPD, streams, subjects
└── stpm-schools.ts                # TypeScript interface wrapper for stpm-schools.json
```

### Content Modules (role-aware admin manual)

```
src/content/manual/                 # The /admin/guide (manual) + /admin/faq content, as typed
│                                     modules (one ManualChapter per file, stable deep-link anchors).
├── types.ts, index.ts             # Types + registry + PURE helpers (visibleChapters / defaultChapterSlug /
│                                     resolveTarget / manualRole) — role→content visibility, unit-tested
├── basics-*.tsx (×4)              # Shared Basics chapters (all roles)
├── role-*.tsx (×4)                # reviewer / qc / org-admin / general-admin (visibility per role;
│                                     org_admin + super see all role chapters)
├── help.tsx                       # Help group
└── faq.tsx                        # Audience-grouped Q&As + faq filter helpers
```

**Every capability claim traces to `docs/scholarship/role-matrix.md` (currency rule: a role-power
change updates its chapter + FAQ in the same commit). English only; shaped for ms/ta siblings.**

### i18n Translations

```
src/messages/
├── en.json                        # English (459 keys)
├── ms.json                        # Bahasa Melayu (459 keys)
└── ta.json                        # Tamil (459 keys)
```

Validated by `scripts/check-i18n.js` (ensures identical key structure across all 3 files). (The key
counts above are historical; the files hold ~5,400 keys each in 2026-10.)

**Delivery by slice (TD-360 Sprint 1, 2026-10-21).** The three files stay whole and are the source of
truth (Sol, `check-i18n.js`, backend and jest tests read them by path). At BUILD time
`scripts/messages-slice-loader.js` (wired in `next.config.js`, `resourceQuery: /slice=/`) answers
`@/messages/xx.json?slice=core|admin`: `admin` = the `admin` namespace, `core` = every other one (a new
namespace defaults to core). English core is static (`lib/messages.ts`); English admin rides in the admin
layout chunk (`lib/messagesAdmin.ts`); ms/ta slices are lazy chunks (`lib/messageChunks.ts`). jest maps
`?slice=` to the whole file. Guards: `messagesSlice.test.ts` (the cut), `sliceReach.test.ts` (no route
outside `/admin` reaches an `admin.*` key), `oneLocalePerVisitor.test.ts` (who may import what),
`messagesRegistry.test.ts` + `localeSlices.test.tsx` (slice timing). An `admin.*` string moves no budgeted
first-load line; any other string still moves every route.

### Frontend Root Files

```
halatuju-web/
├── Dockerfile                     # Multi-stage Node 24 Alpine build (standalone output)
├── next.config.js                 # React strict mode, standalone output, NEXT_PUBLIC_API_URL
├── tailwind.config.ts             # Brand colours (primary: #137fec), Lexend font, 8px radius
├── tsconfig.json                  # Strict mode, path alias @/* → ./src/*
├── postcss.config.js              # Tailwind + Autoprefixer
├── package.json                   # Next.js 15.5, React 19.2, Supabase 2.39, React Query 5.17, react-markdown 10.1
├── .env.example                   # NEXT_PUBLIC_API_URL, NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_ANON_KEY
├── .env.local                     # Local dev env
├── .env.production                # Production public keys + API URL
├── .gcloudignore                  # Cloud Run deploy ignores
├── scripts/
│   └── check-i18n.js             # Translation completeness checker
└── public/
    └── logo-icon.png              # HalaTuju logo
```

**No frontend tests exist.**

---

## Documentation — docs/

```
docs/
├── README.md                      # Docs index with status badges, management rules
├── roadmap.md                     # Master roadmap (STPM ✓, WhatsApp OTP active, admin dashboard future)
├── decisions.md                   # Architectural decisions log
├── lessons.md                     # Cross-cutting engineering lessons
├── technical-debt.md              # Living doc: 52 items catalogued, 9 resolved (TD-001/002/007/015/017/018/019/020/050)
├── releases/                      # Release notes (v1.33.0, v2.0-rc, v3.0.0) + migration lists
├── Course Detail Page.pdf         # UI design spec
│
├── retrospectives/                # every sprint retrospective (494 at v3.0.0), e.g.:
│   ├── retrospective-sprint{1-20}.md          # SPM flow sprints (18 files)
│   ├── retrospective-stpm-sprint{1-8}.md      # STPM entrance sprints
│   ├── retrospective-v1.{25-33}.0.md          # Release retrospectives
│   ├── retrospective-post-s20-*.md            # Post-Sprint 20 polish
│   ├── retrospective-preu-courses.md          # Pre-U integration
│   ├── retrospective-visual-quiz.md           # Quiz redesign
│   ├── retrospective-ui-polish.md             # UI polish release
│   ├── retrospective-data-integrity.md        # Data integrity sprint
│   ├── retrospective-tech-debt-sprint4.md     # Tech debt sprint 4
│   └── retrospective-description-sprint.md    # Description sprint
│
├── plans/                         # Plans and roadmaps; each file has a Status line (checked 2026-11-05)
│   ├── 2026-11-05-audit-fix-roadmap.md                            # IN PROGRESS — the plan of record
│   ├── (+ 5 more in-progress and 1 parked plan)
│   └── archive/                                                   # Done and superseded plans (88 files)
│
└── archive/                       # Historical documentation
    ├── 2026-02-completed/         # 9 files: consolidation, institution sync, merit integration, etc.
    ├── audits/                    # 8 files: data audits, subject analysis, integration plans
    ├── ranking_logic.md           # Live reference — v1.5 ranking algorithm
    └── (+ quiz redesign iterations, old roadmaps, deferred plans)
```

---

## _archive/streamlit/ (Legacy)

Previous Streamlit prototype. **246 files, not actively developed.** Preserved for reference on data structures, original ranking logic, and historical decisions.

---

## Database — Supabase

**Project**: `pbrrlyoyyiftckqvzvvo` (Singapore region)

| Table | Rows | Purpose |
|-------|------|---------|
| `courses` | 396 | Master catalogue (390 SPM + 6 pre-U) |
| `course_requirements` | 396 | Eligibility rules (70+ boolean fields per course) |
| `institutions` | 838 | Training providers (212 original + 27 IPG + 15 matric + 584 STPM schools) |
| `course_institutions` | ~800 | Course ↔ Institution offerings (fees, duration, intake) |
| `course_tags` | ~389 | Personality profiles per course |
| `student_profiles` | dynamic | User eligibility data (grades, demographics, STPM fields) |
| `saved_courses` | dynamic | User bookmarks with interest_status |
| `admission_outcomes` | dynamic | Application result tracking |
| `masco_occupations` | 274 | Career occupation codes |
| `course_masco_link` | ~500 | Course ↔ Occupation M2M |
| `reports` | dynamic | AI-generated counselor reports |
| `stpm_courses` | 1,113 | STPM degree programmes (162 bumiputera-only excluded at runtime) |
| `stpm_requirements` | 1,113 | STPM eligibility rules |

- RLS enabled on all tables, 0 security errors
- Course `#` suffix = "typically has interview" (data marker, not display)

---

## Deployment Architecture

```
┌──────────────────────────────────┐
│  halatuju-web (Cloud Run)        │
│  Next.js 15 — standalone Docker  │
│  Region: asia-southeast1         │
│  Thin client — no calculations   │
└──────────────┬───────────────────┘
               │ /api/v1/* (all API calls)
               ▼
┌──────────────────────────────────┐
│  halatuju-api (Cloud Run)        │
│  Django 5 — gunicorn Docker      │
│  Region: asia-southeast1         │
│                                  │
│  Startup: Course+Req → DataFrame │
│  /calculate/* → merit/CGPA/paths │
│  Gemini API → report generation  │
└──────────────┬───────────────────┘
               │ ORM / psycopg2
               ▼
┌──────────────────────────────────┐
│  Supabase PostgreSQL             │
│  pbrrlyoyyiftckqvzvvo (Singapore)│
│  13 tables + RLS policies        │
└──────────────────────────────────┘
```

**GCP Project**: `gen-lang-client-0871147736` (account: `tamiliam@gmail.com`)

---

## Data Flow

### SPM Flow
```
Student enters SPM grades
  → Frontend calls /calculate/merit/ → backend returns student_merit
  → Serializer maps keys (BM→bm, BI→eng, etc.)
  → engine.py checks DataFrame (grade classification, merit calc, subject matching)
  → merit_type branching (standard / matric / stpm_mata_gred)
  → PISMP deduplication
  → Sort by merit tier → credential → pathway → cutoff
  → ranking_engine.py adds fit scores from quiz signals
  → insights_engine.py generates summary
  → Response: eligible_courses[] + pathway_stats{} + insights{}
```

### STPM Flow
```
Student enters STPM grades (PA + 4 subjects + MUET + SPM prereqs)
  → Frontend calls /calculate/cgpa/ → backend returns CGPA
  → stpm_engine.py checks eligibility (CGPA threshold, subjects, MUET band, mata gred)
  → stpm_ranking.py adds fit scores (base + CGPA margin + field interest - interview penalty)
  → Response: eligible_courses[] + ranked[]
```

### Pathway Flow
```
Student clicks pathway (Matric/STPM)
  → Frontend calls /calculate/pathways/ with grades + quiz signals
  → Backend calculates track eligibility + fit scores
  → Response: tracks[] with eligible flag + fit_score per track
```

### Quiz Flow
```
6 questions (BM/EN/TA) → quiz_engine.py accumulates signals
  → Multi-select weight splitting, conditional Q2.5
  → student_signals JSON stored in StudentProfile
  → Used by ranking_engine.py for fit score calculation
```

---

## Test Summary

| Category | Files | Tests | Notes |
|----------|-------|-------|-------|
| Golden Masters | 2 | 2 | SPM: 8,283 cases, STPM: 1,811 cases — run before any engine change |
| API Endpoints | 3 | 80 | Eligibility, ranking, search, calculate, STPM integration |
| Engine Logic | 3 | 88 | Ranking, STPM engine, STPM ranking |
| Pathways | 1 | 37 | Matric tracks, STPM bidangs, fit scores |
| Data Loading | 3 | 39 | CSV loaders, STPM data, pre-U courses |
| Quiz | 1 | 24 | Endpoints, engine, multi-select |
| Serializers | 1 | 27 | Grade mapping, normalisation |
| User Features | 4 | 47 | Auth (pre-existing failures), profile, saved courses, outcomes |
| Reports | 2 | 16 | Engine + views |
| Insights | 1 | 8 | Insights generation |
| **Total** | **21** | **387** | **Pre-existing auth test failures in test_auth.py** |

**Frontend: 0 tests.**

---

## The admin console shell (nav/IA arc N1→N4, 2026-07-27/28)

Four sprints replaced a hardcoded top bar with a data-driven shell. Two files carry the rules, and
**both will fail a build for an agent who does not know they exist**:

- **`halatuju-web/src/lib/navigation.ts`** — the route registry: every admin route grouped by scope
  (platform / organisation / programme / utility) with its i18n key, role set, dark-ship gate and
  keyboard chord. Pure and node-testable. **⚠ IT IS NOT THE SECURITY FENCE** and its docstring says
  so at length — the fence is `_AdminBase._org_scoped` / `_org_allows` in `views_admin.py`.
  (#39 S3: the palette ranking and chord jump moved verbatim to `navigationJump.ts`, re-exported;
  rows may carry `perms`, which a TEAM member's served permissions answer via `admitsRow`.)
  - **A drift test reads the app router off disk**: a new TOP-LEVEL `src/app/admin/<x>/page.tsx`
    with no registry entry FAILS the build, deliberately (it is what stopped a seventh orphaned
    route). Nested dynamic routes (`sponsors/[id]`) need nothing.
  - `activeItem()` is longest-prefix with `exact: true` on routes that are pages rather than
    sections — `/admin`, `/admin/organisation` and `/admin/programme` all need it.
  - Chords are optional; a test asserts they are unique across the whole registry.
  - **⚠ THE PROGRAMME SCOPE IS TWO ROWS** (`programmeConfig`, `applications`) and a third means
    somebody has promoted a TAB back into a page. Four reserved slots were deleted on 2026-09-03
    because three of them guessed the shape of unscoped work wrongly; `billingRates` is the only
    one left, and it survives because its ENDPOINT shipped. A test pins that population literally.
- **`halatuju-web/src/lib/programmeScope.tsx`** — WHICH GIFT the Programme-scope pages are about.
  Held by the shell, shown by the breadcrumb (`ScopeSwitcher` / `BreadcrumbScopes`), read by every
  tab, and handed to each endpoint as an explicit `?programme=<code>` the server re-fences.
  **⚠ STILL NOT AN AUTH CONTEXT** — never a header, cookie or middleware rewrite (that relocates
  the org fence into the client). **⚠ It never picks silently, and a pick it does not recognise
  resolves to NOTHING rather than to a different gift** — that substitution was a live defect on
  2026-09-03. Not persisted. `lib/useSelectedProgramme.ts` joins the chosen CODE to the full
  programme record the intake-year endpoints need.
- **`halatuju-web/src/components/admin/`** — `AppShell` (owns probe + badge state, the ⌘K palette
  and the `G`-then-letter listener), `Sidebar` (the 48px rail; opens on hover/focus, overlays),
  `Topbar` (breadcrumb + rail pin + search/help/bell/account), `Menu` (ONE dropdown primitive, used
  3×), `CommandPalette`, `icons` (~27 single-colour stroke paths in `currentColor` — **no emoji in
  the shell**, owner decision), `StaffAdmin` (shared by the four organisation pages).
  - **⚠ Every component in `StaffAdmin.tsx` must stay at MODULE scope.** One declared inside its
    parent remounts the subtree and steals focus from the invite inputs each keystroke.
  - **`IntakeYearTab` — a round has FOUR states, and the badge is the control (2026-09-08).**
    `draft · open · closed · finished`, **served** by `views_admin.round_state` (never derived here,
    the `lifecycle` rule). **⚠⚠ CLOSED AND FINISHED ARE DIFFERENT THINGS AND MUST NOT BE COLLAPSED:**
    closing a round stops NEW applications only — the intake gate is on `ApplicationCreateView`, so
    anyone already started may still submit. The 2026 intake ran on exactly that between 1 and 7
    July 2026, thirty students deep. `finished_at` ends the grace period, is refused in
    `services.confirm_profile`, and is **TERMINAL** (owner ruling) — the reopen refusal is on the
    ENDPOINT, and finishing takes a typed confirmation plus a count of who it shuts out.
    ⚠ `ScholarshipApplication.submitted_at` is `auto_now_add` and never null; `shortlisted` is the
    not-yet-submitted status.
  - **`SaveBar` — the ONE save bar (2026-09-07).** Sticky grey bar, status left, buttons **right**,
    `SAVE_BAR_PRIMARY` / `SAVE_BAR_SECONDARY` for the buttons, and **idle renders nothing**. Used
    by all four configuration tabs (Rules · What we ask for · Organisation Configuration ·
    Colours). Before it there were three layouts and four different idle sentences while eleven
    other save controls in the console carried that fact as a hover `title` on a greyed button.
    **⚠ It does NOT own whether the button sleeps** — each tab keeps its own `dirty` and its own
    closed outcome union, because a Save wrongly ASLEEP strands real work (request #6) and one
    shared dirtiness rule over four shapes of state is how that starts.
  - `admin/layout.tsx` is a guard and nothing else (220 → 60 lines).

Reserved nav slots render disabled with a "soon" pill; a test enforces both directions — a slot has
no page, and building the page forces the flag off. Six remain.

## The source console — web (source sign-in S2–S4, 2026-10-30)

A signed-in SOURCE user (`role='source_partner'`, not staff) uses the SAME admin shell and the SAME
Programme hrefs as a reviewer, but every screen it sees is its own component calling `admin/source/…`
only (the API: "SOURCE CONSOLE API" and "A SOURCE WITNESSES THE CONTRACT FROM ITS CONSOLE" above).

- **Menu and landing** (`lib/navigation.ts`): Programme → Overview, Applications, Scholars + Profile;
  no Guide / FAQ; `defaultRoute` → `/admin/programme/overview`; the Programme group never folds (no
  gift door). Header role line "<source> · Source" (`AppShell`, `source_name` from `/admin/role/`);
  the shell's two staff probes and the badge counts never fire for the role.
- **The guard** (`admin/layout.tsx` + `lib/adminLanding.sourceMustLeave`): a source user on any path
  `canAccess` refuses is `router.replace(adminLanding(role))`-ed BEFORE the page or the shell mounts,
  so no staff fetch goes out (`app/admin/layout.source.test.tsx` walks the staff routes).
- **Role branching** — each shared page's default export reads the role FIRST and renders either the
  staff body (unchanged, renamed `Staff…`) or the source screen, so no staff hook runs for a source:
  `programme/overview` → `SourceOverview`, `scholarship` → `SourceApplications`, `scholarship/[id]` →
  `SourceStudent` (its witness step is IN the page, `?step=witness` — the witness email's
  `/admin/scholarship/<id>` lands here; no separate route, which would move the bundle median),
  `scholars` / `scholars/[id]` → `SourceScholars` / `SourceScholar`, `profile` → `SourceProfile`.
  `components/source/noStaffCalls.test.tsx` renders all of them as a source user against the whole
  mocked admin API and fails on any non-`sourceConsole` call or raw fetch.
- **`components/source/LazySource.tsx` (`lazySource(load)`)** — each source screen is its own chunk,
  loaded by a one-line literal `import()` in the page (and the Invitations Source tab's form and
  roster likewise): imported statically they put the first-load median over its 148 kB line.
- **Client and vocabulary**: `lib/admin-api/sourceConsole.ts` (the only module a source screen
  imports from the API); `lib/sourceConsole.ts` (stage / level / part / scholar-status words,
  refusal-code keys; `sourceConsoleDrift.test.ts` reads `STAGE_LINES`, `PARTS`, the views' refusal
  codes and `BursaryAgreement.status` off the api). Lists keep page and reply WITH their gift
  (`useGiftList` in `components/source/shared.tsx`), so a crumb change is page 1 with no stale rows.
- **Organisation side**: Invitations → Source (`components/sources/SourceInvite.tsx`: invite for an
  existing or a new source, roster with Resend / Cancel / Remove; super + org_admin act) and the
  Sources page (no Add — "Invite a source →"; Sign-in badge; Edit locks once joined, 409
  `managed_by_source`).

## The common Profile page — web (common profile S1–S5, 2026-10-31)

One page for every admin-platform person (`app/admin/profile/page.tsx`), built from ONE card registry
(`lib/profileCards.ts`: id, order, `show(ctx)`; `profileCards.test.ts` holds the role matrix). The cards live in
`components/adminProfile/` and load as ONE lazy chunk (`cards.tsx`, via `lazySource`). The page owns the data and
the one Save; two cards call the API themselves: Sign-in (`admin/me/password/`) and My activity.

- **My activity (S5)** — `components/adminProfile/ActivityCard.tsx`, card id `activity`, everyone's, drawn in the
  page's right-hand column from `xl` (`SIDE_CARDS`; `/admin/profile` is a wide route). Reads
  `GET admin/me/activity/?kind=&cursor=` (`lib/admin-api/profiles.getMyActivity`; reader
  `apps/scholarship/staff_activity_read.py`), own rows only, opted in for source users and mentors. Chips per
  person (`activityFilters`); day groups, sentences, neutral subject words, links and the second line in
  `lib/profileActivity.ts`; words under `admin.myProfile.activity` (en / ms / ta).
- **Drift test** `lib/__tests__/profileActivityDrift.test.ts` reads `models/staff_activity.py`
  (`StaffActivityVerb`, `StaffActivitySubject`) and `staff_activity_read.py` (`FILTERS`, `NEUTRAL`): every verb
  has a sentence in all three languages (`{subject}` exactly when it names somebody), every subject type its
  hidden / removed words.
- **Source users (D3):** `components/source/noStaffCalls.test.tsx` mounts every card a source sees, My activity
  included, and allows only the `admin/me/...` and `admin/source/` calls.

## Partner-organisation comms (2026-07-26)

Weekly + milestone emails to the REFERRAL organisations that run the bursary alongside us — distinct
from sponsor comms (`sponsor_notifications.py`) and from the officer surfaces.

| Module | Role |
|---|---|
| `apps/scholarship/partner_comms.py` | **The one seam.** Who qualifies, whose students are whose, the stage counts + fingerprint, the chase rows, the recipient, the switches, the placeholder + copy-voice guards, and `render()` (template → subject/text/html). Talks to no email code. |
| `apps/scholarship/partner_notify.py` | The send orchestration (mirrors `sponsor_notifications.py`): `send_partner_digests` / `send_partner_milestones` / `notify_partner_assigned`. Writes `PartnerEmailLog`. |
| `emails.send_partner_email` | Envelope only — the shared `_html_email_shell`, programme sender identity, reply-to. |
| `partner_email_templates` | Five rows, one per kind. **`enabled` lives HERE** — a partner email is on for every qualifying organisation or off for all of them; there is no per-organisation setting. |
| `partner_email_log` | Every attempt incl. skips; also the source of the "last sent" line AND the fingerprint the weekly skip compares against (send state has one home). |

Three non-obvious rules a future reader would otherwise reverse-engineer:

* **Attribution is the referral CHIP, never `referred_by_org`** — see TD-179 for why both signals exist.
* **Recipients are `PartnerOrganisation.contact_email` only.** A `PartnerAdmin` row is never consulted:
  the `partner`-role logins belong to the HalaTuju course selector, a different product relationship.
* **Milestones are an hourly SWEEP, not an inline call at the transition** — the sweep re-checks current
  status, so a reverted transition produces no email.

Two independent gates: `PARTNER_COMMS_ENABLED` and each template's own `enabled`.

> ⚠ The rest of this file's headline numbers (test counts, "52 debt items", "Frontend: 0 tests") date
> from the March 2026 audit and are stale. Trust `halatuju_api/CLAUDE.md` + `docs/technical-debt.md`
> for current state. Not rewritten here — that is its own pass, not a partner-comms change.

---

## Technical Debt

Tracked in `docs/technical-debt.md` — a living document with 52 items catalogued.

**Resolved (9):** TD-001 (STPM prereqs), TD-002 (frontend duplication), TD-007 (quiz lang bug), TD-015 (merit.ts), TD-017 (pathways.ts), TD-018 (bare except), TD-019 (duplicate imports), TD-020 (duplicate i18n keys), TD-050 (hardcoded debug)

**Remaining (43):** See `docs/technical-debt.md` for full list with priorities and dependencies.

**Top 3 remaining risks:**
1. TD-003: Zero frontend tests
2. TD-005: No standard API error response envelope
3. Auth test failures (15 tests, pre-existing JWT issues)
