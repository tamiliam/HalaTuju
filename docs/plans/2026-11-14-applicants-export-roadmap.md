# Applicants export (Excel) — roadmap (2026-11-14)

## Sprint IDs (standard of 17 Dec 2026)

Plan code `APX` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| APX-01 | Applicants export (Excel): new key `students.export`, background build, private Download link | planned; build from the 14 Dec 49-column file; after v3.2.0 and the contract and lifecycle work (owner, 17 Dec 2026) |  |

Old name -> new ID: the one sprint (section 4) -> APX-01.

**Status (17 Dec 2026):** PLAN, UPDATED by the owner's rulings and the review of 17 Dec. Not built, not replaced (no applicants spreadsheet exists for org admins; `PartnerStudentExportView` is super and referral partner only). The 14 Nov freeze wait is over; the new timing is §5.

**Owner rulings, 17 Dec 2026 (station session):** (1) build from the **14 Dec 49-column file** (one gift per file; not the 14 Nov file); (2) deliver it as a **private Download link on the page**, never by e-mail (the file is personal data). Both are recorded in `docs/decisions.md`.

**Why.** The owner made a one-off Excel of every applicant to `bpb-sabah-2026` (BrightPath) for its org admin
on 2026-11-14 (a read-only script, then deleted; the file sits in the gitignored `docs/scholarship/`). The owner
wants the same file from a button, so no one has to run a script again.

**Scope line.** One "Export (Excel)" button on the admin Applications page, at the top right, in line with the
gift name. It downloads every applicant to the gift that is open, in all statuses, with income both as DECLARED
and as worked out by the AI from the documents. Nothing about an application changes: no model, no transition, no
e-mail. There IS a migration: a new permission key needs a data migration (§3).

## 0. Decisions (owner)

| Question | Answer | Date |
|---|---|---|
| Who may press the button? | **People given the Export switch.** The power is a PERMISSION KEY, set on the Permissions tab like every other staff power (owner, 2026-11-14: "The permission is set in the permissions tab"). Reviewers do not hold it by default. (The old words "org admin only" are stale: since TD-965 the key is givable.) | 2026-11-14 |
| Which file? | The **14 Dec file**: 49 columns, with "Assigned to" after Status, Blockers for shortlisted applicants and a Blockers sheet; one gift per file. | 17 Dec 2026 |
| How is it delivered? | A **private Download link** on the page, not e-mail. | 17 Dec 2026 |
| Which applicants? | All statuses (the one-off file did this; the owner did not narrow it). | 2026-11-14 |

## 1. What exists (read 2026-11-14)

| Thing | Where | Today |
|---|---|---|
| Permissions | v2 keys in `apps/courses/staff_permissions_v2.py` (`TIERS`, `IMPLIES`, `_page_view`; `ORG_ADMIN_V2` is stored on the rows by migration 0098); read through `admin.has_perm(key)`; editor on the Permissions tab. The old v1 names (`export_applicants`, `see_all`, `DEPENDS_ON`) in the first draft are gone. | No export key and no export tier today. Precedents: TD-921 `students.manage`, TD-965 `platform_approve`; courses migrations 0106 and 0107. |
| Gift heading | `halatuju-web/src/app/admin/scholarship/page.tsx:329` (all-gifts heading `titleAll`, line 329-330) | `<h1>` with `admin.scholarship.title` ('{programmeName} Applicants'). The button goes on this row, right-aligned, and is HIDDEN on the all-gifts heading (one gift per file). |
| List endpoint | `AdminApplicationListView` (`apps/scholarship/views_admin/applications.py:42`) | JSON only; supports `?programme=<code>`. Its org fence is the one the export must reuse. |
| Other CSV | `PartnerStudentExportView` (`apps/courses/views_admin.py:480`) | Profiles CSV. Pattern for a file response; not reused for the data. |
| Gift filter | — | `Q(programme=p) \| Q(cohort__programme=p)`. |
| AI income | `apps/scholarship/income_engine/` | Not stored; worked out live. `earner_monthly_income`, `income_per_capita`, `income_headroom`; members = `[income_earner] + effective_working_members(app, any_route=True)`. `has_valid_str`. |
| Income verdict label | `build_verdict(app)` (list of facts, key `fact`) → `verdict_narrative._fact_band` | Same Certain / Probable / Unsure / Can't verify as the cockpit tile. |
| Birth state | `birth_state_from_nric` | Returns a `BirthState` object; write `.state` as text. |

## 2. The file (the 14 Dec 49-column file)

Sheet "Applicants": ref, name, NRIC, gender, birth state, phone, e-mail, address, postcode, city, school, SPM and
STPM grades, STPM CGPA, chosen course and institution, status, **Assigned to** (after Status), submitted date,
award; DECLARED household income, household size, STR, JKM, income route, main earner, declared amount per member;
AI amount and source per member (father, mother, guardian, brother, sister), AI household gross, AI per capita,
all incomes read, AI B40 band, AI income verdict, valid STR document; **Blockers** (for shortlisted applicants);
notes. A second sheet lists the Blockers. Yellow header = declared, blue header = AI. Frozen at C2, auto-filter.
Sheet "Read me": what the colours and labels mean, and "personal data — for people given the Export switch only".

- **Blockers come from `services.consent_blockers`** (`services/consent_blockers.py:24`), the same read-only source as `stuck_report`: one rule in one home, no new blocker logic.
- **One allow-list of columns, with a test that fails on any column not on it.**
- **NRIC: the full number is kept, as a STATED choice.** No masking rule exists anywhere in the docs; every one-off file so far carried it, and the same people see it in the cockpit. It never goes in a log line or a file name.
- **No Bumi column, no religion.** Out by the 28 Oct ruling (`decisions.md`, Bumi coverage); the owner said "out for now" on 2 Dec. A change needs a new decisions.md entry, not just a code change.
- **Text cells are written as explicit plain-text strings, not with the TD-515 apostrophe** (`csv_safe.csv_cell` adds a visible apostrophe; in a workbook it would show on every "+60..." number and hyphen-led name). Tests: `=1+1`, `+60...`, `-x`, `@x`. Check in the sprint against the openpyxl docs which leading characters become formulas.

## 3. The permission key (a migration, an Opus part)

- New v2 key **`students.export`**: a new export tier in `TIERS`, an extra switch UNDER the Applications row (owner ruling 12 Dec 2026, decisions.md: any further power is its own switch under the row). Lead-only flag, no preset, givable, under the ceiling (`not_held`). Reusing `students.manage` is wrong (manage means close and reopen, TD-921).
- **IMPLIES goes the right way:** `students.export` BRINGS `students.view` (every tier above view implies its page's view, `staff_permissions_v2.py:127-136`). It does NOT mean "view implies export". So giving Export opens the whole Applications list, and the switch's help text must say so.
- **Data migration, courses 0109** (next free number; checked 17 Dec on this branch, origin/main and origin/side/laptop: the last is 0108; re-read on the day): adds the key to every stored organisation-admin list (they are stored on the rows by 0098), with a `staff_permission_changes` audit row per changed row, a counts-only pre-check and the owner's yes. As 0106 and 0107 did. Migrate-first or by hand. Tests in the `test_m3_migration_0098` style with frozen constants. `Migration:` trailer in the commit.
- A super passes it (as every key). A referral partner never holds it.
- Permissions tab: the new row with label and help text in en / ms / ta.

## 4. Build (one sprint: APX-01, about 16 to 20 files)

Files: tier and key, data migration, editor words (en / ms / ta), workbook module, background build, view, urls (a new urls file is tidier; `urls.py` is 544 lines), web button and Download link, tests, decision entries, `requirements.txt` and `requirements.lock`.

1. **Claude Design** prototype first (the heading row with the button, the "building" state and the Download link; desktop and phone). The click-then-wait design must be settled before step 2. Owner approves the picture.
2. **API, in the background.** The one-off export took about 12 minutes for 590 rows; Cloud Run's request limit is 300 s and gunicorn's timeout is 120 s, so a download inside the request is NOT the default. The build runs as a **background job**; the file is **kept private** for the person who asked and **removed after a set time**; a **private Download link** appears on the page for them when it is ready. A file link never goes out by e-mail. (Only a measured run under about 60 s on the live service would allow an in-request download.)
   - Logic in a new module `apps/scholarship/exports/applicants_xlsx.py` (pure: queryset in, workbook out). Keep it out of `views_admin/applications.py` (599 lines).
   - Permission: `has_perm('students.export')` AND the gift is in the person's organisation (or super). No key → 403. Other org's gift → 404 (no leak). Only the person who asked can fetch the file.
   - One AI-income error marks that row's note; it never stops the file.
   - **Audit:** a line in the TD-515 pattern, `AUDIT applicants_export admin=<pk> org=<pk> programme=<pk> rows=<n>` (ids and counts only), plus a log metric and a **new alert** on it. The existing `applicant_record_reads` alert (more than 30 reads by one account in 10 minutes) does not see an export, which reads about 590 records. The alert is a gcloud change and needs the owner's yes.
   - Read only: no write on any application path (a test asserts it).
3. **Dependency.** `openpyxl` (and `et_xmlfile`) go into `requirements.txt` AND `requirements.lock` (the image installs the lock, `Dockerfile:19-20`). This reverses "openpyxl stays off the service" (`decisions.md`), so it needs a new decision entry.
4. **Web.** Button on the heading row; shown only to people who hold `students.export`; hidden on the all-gifts heading; then the "building" state and the Download link. Dated file name, `<gift-code>_applicants_<YYYY-MM-DD>.xlsx`. British English copy in en / ms / ta.
5. **Tests.** Permission matrix (incl. the access-matrix test `apps/scholarship/tests/test_team_tables_matrix.py`), org fence, columns and order against the allow-list, Bumi and religion absent, text-cell cases, error row, query budget, link privacy and expiry, web button visibility. Check whether a new `build_verdict` caller re-records the UNT-01 parity golden (CK2 plan, about line 1304).
6. **Review and phone check.** Adversarial review (identity / PII rule) before the push, by a fresh agent. **Opus builds the permission part** (key, tier, migration, gate); Sonnet may build the workbook and the web parts. The owner does a **phone check** before it goes live.
7. **Release train.** A window (11:00 / 16:00 / 21:00 MYT), owner's yes, via `live`. The work enters through a request with an hours analysis.

## 5. Timing

After v3.2.0 (about 21 Dec 2026), and after the contract and lifecycle work lands (owner, 15 Dec). No "after CK2" ordering: no CK2 sprint changes the income fields the file shows (CK2 says a household answer never adds an earner), so nothing needs redoing. The INC plan (INC-05 to INC-15) is the income plan that could move the columns; read it before the build. The one-off script route still works until then (ask Claude; read-only, file in `docs/scholarship/`).

## 6. Risks

- **Speed.** Settled by §4 step 2: a background build, not an in-request download.
- **PII in a file.** Once downloaded, we cannot pull it back. The file stays private, expires, never travels by e-mail; the Read me sheet says so; the audit line and its alert record it.
- **Two numbers.** Declared and AI income will differ. The colours and the Read me sheet must make that plain.
