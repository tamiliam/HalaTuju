# HalaTuju DB tables review (read-only, 2026-12-16)
Sources: models under halatuju_api/apps; live Supabase project pbrrlyoyyiftckqvzvvo (metadata + pg_class only). No row contents read.

## Counts
- Apps: 3 (courses 22 models, scholarship 105 models, reports 1) = 128 models, all with explicit db_table. No abstract or proxy models. One alias: StaffProfile = ReviewerProfile (scholarship/models/review.py:211, same class).
- Live public tables: 140 = 128 model tables + 3 implicit many-to-many tables (courses_career_occupations, courses_course_career_occupations, stpm_courses_career_occupations) + django_migrations + django_cache + 2 orphans + 5 backups.
- Every live table has RLS on. Row estimates are stale for some tables (courses/course_requirements show 0 in list_tables but pg_class says course_requirements ~732; treat 0 rows as unproven unless pg_class agrees).

## courses (22): catalogue + staff + students
catalogue.py: field_taxonomy, courses, masco_occupations, course_requirements (58 cols), institutions, course_institutions. models_stpm.py: stpm_courses, stpm_requirements. models_course_tag.py: course_tags.
organisations.py: partner_organisations, organisation_themes, organisation_configurations. outcomes.py: saved_courses, admission_outcomes, course_data_status. student.py: api_student_profiles (73 cols), email_verifications. models_claim.py: profile_claim_events, profile_login_aliases. models_staff.py: partner_admins, reviewer_gifts, team_role_memberships.
reports (1): generated_reports.

## scholarship (105) by file (module = job)
programmes (3), applications (1: scholarship_applications, 162 cols), funding_need, documents (7), interviews (5), sponsors (2), funding (6), review (6 + alias), items (5), sources (1), billing (10), invoices (5), comms_templates (11), agreements (4), tenant_requests (4), surveys (5), development (5), mentors (4), announcements (3), content (3: trust_content, standing_gifts, whatsapp_messages), letters (2), merchant_flags (2), spending (2), activity/staff_activity/staff_notifications/staff_permission_changes/system_health/guardian/results/reviewer_notes/withdrawals (1 each).

## Live vs code
Orphans (table, no model): field_images (0 rows; only in old changelog), contact_submissions (10 rows; written by a Supabase Edge Function, not Django - legitimate but outside Django), django_cache (287, Django cache table, expected).
Backups left behind: referral_link_backup_20261009, partner_org_programme_backup_td379, referral_chip_backup_20261019, student_profile_source_backup_sources_d, partner_org_show_in_apply_backup_sources_d (all est. 0 rows).
Models with no table: none found (140 live tables cover all 128 models).
Unused-looking models (est. 0 rows, low code references; verify with pg_class before dropping): ProgrammeApplicationItem/ApplicationItem (0 rows; used by seed command + requirements.py), Referee, OnboardingResponse, TrustContent (1 file), AdmissionOutcome (1 file), StandingGift, MentorGift, InvitationGift, mentors/mentoring_sessions/surveys/development/announcements/letters families (all built, 0 rows - features not yet launched, not dead).

## Findings
### High (two answers for one fact)
H1. Programme/cohort split is half-done: ScholarshipCohort (scholarship_cohorts, 31 cols) still holds the programme-level rules and tenant ownership beside Programme (programmes.py:185 note: "historically did TWO jobs"; tunables not yet moved up). Two places to ask "who owns this programme / what are its thresholds". Fix: finish the planned move or document one as truth; M-L. Touches eligibility - owner phone check.
H2. Referral source kept in several places: PartnerOrganisation (old single programme FK, "deprecated, no longer read or written", items.py:131 docstring), ReferralSource (referral_sources, the new truth), ProgrammeReferralSource (links), StudentProfile.referral_source/referred_by_org (student.py:254-264), ScholarshipApplication.referral_code. Fix: drop the deprecated FK column and the 5 backup tables after confirming no reader; S-M. Attribution only, not money; still confirm.
H3. Student facts on both profile and application: api_student_profiles (73 cols) and scholarship_applications (162 cols) both carry personal/financial detail ("canonical source for the B40 programme" comment at student.py:91). Copy-at-submit may be deliberate, but is two-answers risk. Fix: list the duplicated fields and mark which is truth per field; M. Identity/eligibility - owner phone check.
### Medium
M1. scholarship app is a catch-all: 105 of 128 models; billing, invoicing, mentoring, surveys, announcements, learning modules, email templates, tenant requests (platform/org features) share it with the bursary flow. Fix: no table rename needed; split into apps via SeparateDatabaseAndState or just keep modules and group in docs; L, risky, low value.
M2. Staff identity lives in two apps: PartnerAdmin (courses/models_staff.py:43) + ReviewerGift/TeamRoleMembership there, while ReviewerProfile (OneToOne to PartnerAdmin, scholarship review.py:110) holds the personal side. Name says "reviewer" but holds every staff member; alias StaffProfile exists (review.py:211) so two names for one model. Fix: finish rename with RenameModel migration, or leave alias and document; S-M.
M3. Wide tables mixing jobs: scholarship_applications 162 cols (identity, finances, documents status, decision, referral, endings), api_student_profiles 73, course_requirements 58, bursary_agreements 42, contract_templates 34, org_requests 34. Fix: carve out side tables (FundingNeed was already done); L per table, eligibility/money data.
M4. Gift-style look-alikes: reviewer_gifts, mentor_gifts, invitation_gifts, standing_gifts - four per-role gift join tables with similar shape. Fix: confirm they are intentional (per-role permissions) and name consistently; S.
M5. Email/log families repeated per audience: partner_/sponsor_/student_ email_templates and _log (+ announcement_emails, survey_emails, module_emails). Fix: one template+log model with an audience column; L, low urgency.
M6. Table naming inconsistent: api_student_profiles (only api_ prefix), sponsor_donations (model Donation), contract_payment_schedule_rows (model PaymentScheduleRow), scholarship_programmes (model Programme), module_lesson_reads (LessonRead); courses/ stpm_ look-alikes (courses vs stpm_courses). Fix: document only; renames need migrations + deploy, not worth it.
### Low
L1. Three implicit M2M tables for MASCO careers are fine but ingest_tvet_courses.py:151 truncates by raw table name.
L2. field_images orphan: drop (0 rows); S, needs migration-free manual DROP by owner.
L3. contact_submissions: no Django model; fine if intentional, add a note in schema docs; XS.
L4. 5 backup_* tables: drop once owner agrees; XS each; destructive so owner decides.
L5. Many empty tables (about 60 of 140 show 0 rows) are shipped-but-unlaunched features, not dead.

## Notes
Renaming live tables needs a migration plus a deploy (RenameModel / AlterModelTable) and risks anything reading by raw name; prefer documentation over renames. H1, H3 and any change to scholarship_applications, api_student_profiles, funding/billing touch identity/money/eligibility and need the owner's phone check before going live.
