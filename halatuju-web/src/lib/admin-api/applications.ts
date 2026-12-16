/**
 * The bursary application as the cockpit sees it: the list row, the whole detail payload,
 * assignment, asking for more information, and who may be assigned.
 *
 * ⚠ `AdminScholarshipDetail` is the widest type in the app and is read by the whole cockpit.
 * It is NOT split further: every field on it comes from one serializer, and a type whose
 * halves live in two files is a type nobody can read in one go.
 *
 * ⚠ FOUR SPANS of the old `admin-api.ts` (863-1191, 1315-1371, 1398-1425, 1462-1465).
 */
import type { BursaryAgreement } from '@/lib/api'
import type { IncomeShownMap } from '@/lib/incomeShown'
import { adminFetch, adminMutate, type ApiOptions } from './client'
import { DEFAULT_ADMIN_PAGE_SIZE } from './partners'
import type { InterviewSchedule } from './interviews'
import type {
  AdminAgendaEntry, AdminAnomaly, AdminFundingEstimate, AdminQuerySla, AdminSubmissionReview,
  AdminVerdictFact, SecondLook, ServedFactBands,
} from './verdict'
import type { NewNoteListFields } from './reviewerNotes'
import type { AdminApplicantDocument, AdminReferee } from './documents'
import type { AdminResolutionItem } from './resolution'
import type { AdminDisbursement, MaintenanceSubstate } from './lifecycle'
import type { AwardWithdrawalRequest } from './awardWithdrawal'
import type { PreInterviewDetailFields, PreInterviewListFields } from './preInterview'   // request #75

// ── Scholarship (BrightPath Bursary Programme) ──────────────────────────────

export interface AdminScholarshipListItem extends PreInterviewListFields, NewNoteListFields {
  id: number
  name: string
  profile_id: string | null
  cohort_code: string
  qualification: string
  spm_a_count: number | null
  stpm_pngk: number | null
  /** The overall CGPA of the held tertiary results (STPM or the third route; server `overall_cgpa`). */
  overall_cgpa?: number | null
  referral_source: string | null   // the referring org chosen at apply (Source column)
  merit_score: number | null       // ONE 0-100 merit on every route (api `merit_100`; STPM = CGPA/4x100), computed live; null = absent
  call_language: string            // student's preferred call language: en/ms/ta/mixed/'' — for reviewer matching
  status: string
  bucket: string
  shortlist_reason: string
  submitted_at: string
  profile_completed_at: string | null
  assigned_to_id: number | null
  assigned_to_name: string | null
  // Server-computed: may this case change hands at all right now (Completed / interviewing only)?
  // The dropdown is disabled when false — the server refuses anyway, and an action that will be
  // refused should not look available.
  assignable: boolean
  // TD-613, served: `services.needs_new_holder` / `may_unassign` (the picker greys Unassigned by it).
  needs_new_holder?: boolean
  may_unassign?: boolean
  // Server-computed first-assign readiness (services.is_ready_for_assignment): all student tasks
  // done OR the 5-day window lapsed. The dropdown disables a FIRST assignment while false, so the
  // list cannot offer an assign the server refuses.
  // NOT a copied rule: this is the SERVED answer, and the detail cockpit reads the same field on
  // its own payload (`firstAssignBlocked = !assigned_to_id && !ready_for_assignment`). Neither
  // screen re-derives readiness, which is why there is nothing here for a drift test to hold.
  ready_for_assignment: boolean; ready_on?: string | null   // F1 / I-13: ready_on = when the window ends
  gift_ids?: number[]   // T1-e: the case's gifts; the dropdown hides a Reviewer of another gift
  decision_reopened_at: string | null   // when set, the pill shows "Reopened" (overrides accepted/rejected)
}

export interface AdminCompleteness {
  quiz_done: boolean
  details_done: boolean
  funding_done: boolean
  documents_done: boolean
  consent_done: boolean
  address_done: boolean
  guardian_docs_done: boolean
  family_done: boolean
  complete: boolean
}

export interface AdminInterviewSession {
  id: number
  status: 'draft' | 'submitted'
  findings: Record<string, { verdict: string; rationale: string }>
  rubric: Record<string, number>
  overall_note: string
  interviewer_name: string | null
  started_at: string | null
  submitted_at: string | null
  updated_at: string
}

export interface AdminSponsorProfile {
  draft_markdown: string
  edited_markdown: string
  current_markdown: string
  status: string
  model_used: string
  generated_at: string | null
  published_at: string | null
  updated_at: string
  // Phase D — the "v2" profile refined with interview findings (admin-facing for now).
  final_markdown: string
  final_model_used: string
  finalised_at: string | null
  // A2.1: '' none, 'pending' being written in the background, 'failed' after the retries.
  // A2.3b: 'drafting' = the first-assign draft is being written in the background (no text yet).
  // Optional: an older API image does not send it.
  finalise_state?: '' | 'pending' | 'failed' | 'drafting'
  // Phase E2 — the ANONYMOUS, sponsor-pool-facing profile (generate -> publish).
  anon_markdown: string
  anon_model_used: string
  anon_generated_at: string | null
  anon_published: boolean
  anon_published_at: string | null
}

/** The "you haven't submitted yet" nudge state (server-computed). `applicable` = the student is
 *  shortlisted + consented + unsubmitted; `available` = a manual reminder may be sent right now;
 *  `available_at` = when it next becomes available (auto-due time, or cooldown end). */
export interface AdminNudge {
  applicable: boolean
  sent_at: string | null
  available: boolean
  available_at: string | null
}

/** STPM CGPA C3: one STPM grade / the CGPA against the STPM results document. A subject absent from
 *  `grades` has no mark (no read document, or not on it). */
export interface StpmMarks {
  grades: Record<string, { status: 'match' | 'differ'; doc: string }>
  cgpa: 'match' | 'differ' | 'not_calculated' | null
  cgpa_doc: number | null
  /** The whole slip against what she entered: 'match' only when every printed subject was entered
   * and every grade agrees (owner 2026-11-06). The cockpit's ONE STPM tick needs it. */
  all_subjects?: 'match' | 'mismatch' | 'pending' | ''
}

/** A2.8a (TD-378): the verifier's ticks, `verified_ic` (a digest of the NRIC + name verified) and
 *  `relock` (a QC's re-lock record when the earlier stamp was kept). */
export type VerifyChecklist = Record<string, boolean | string | VerifyRelock | undefined> & {
  verified_ic?: string
  relock?: VerifyRelock
}
export interface VerifyRelock { by: string; at: string; checklist: Record<string, boolean> }

export interface AdminScholarshipDetail extends PreInterviewDetailFields, ServedFactBands {
  id: number
  name: string
  school: string
  nric: string
  nric_verified: boolean
  /** Request #31: the IC's place of birth, read on the server. `label`, `warning` and `name` (the state
   *  alone, '' if none: the header's "Born: Perak", owner 2026-11-23) are served in English (TD-360), never
   *  re-derived. `meets_rule` is re-read every load: null = no rule; false = the QC accept floor holds it. */
  birth_state: {
    kind: 'state' | 'abroad' | 'unknown' | 'unreadable'
    state: string | null
    code: string
    label: string
    name?: string
    meets_rule: boolean | null
    warning: string
  }
  mentoring_candidate: boolean
  verified_at: string | null
  verified_by: string
  verify_checklist: VerifyChecklist
  profile_id: string | null
  // S13: typed-name signature captured at submit (used as a comparison against Vision-read IC name)
  declaration_name: string
  qualification: string
  spm_a_count: number | null
  merit_score: number | null
  stpm_pngk: number | null
  household_income: number | null
  household_size: number | null
  receives_str: boolean
  // Income wizard answers — drive the cockpit's route-aware income document panel.
  income_route?: string | null
  income_earner?: string | null
  income_working_members?: string[] | null
  /** TD-939: the served earner list (role and name per person); null on a case not worked out. */
  household_earners?: Array<{ role: string; name?: string; kind?: string }> | null
  /** TD-262: the per-earner "income SHOWN?" answer, served — see `@/lib/incomeShown`. Optional
   *  because the cockpit must keep working against an api revision that predates it. */
  income_shown?: IncomeShownMap | null
  receives_jkm: boolean
  intended_pathway: string
  intends_tertiary_2026: boolean
  aspirations: string
  plans: string
  fears: string
  justification: string
  // Profile-derived address (post-S14) — used by the admin Vision card to
  // cross-check what the student typed against the MyKad-read vision_address.
  address: string
  // Complete-profile view: contact + family + academic detail (profile-sourced)
  postal_code: string
  city: string
  preferred_state: string
  contact_phone: string
  contact_email: string
  notify_email: string
  verified_email: string
  preferred_call_language: string
  referral_source: string | null   // THIS application's answer, kept at submit (sources Sprint C)
  // THIS application's source (sources Sprint C) + the witness-org override; source null =
  // sourceless (the cockpit then offers the witness dropdown). The old `referred_by_org` key for
  // the same value was served one release and left in sources Sprint D.
  source: { id: number; code: string; name: string } | null
  witness_org: { id: number; code: string; name: string } | null
  guardians: Array<{ name?: string; phone?: string; relationship?: string }>
  /** Request #26: the parent phone is the student's own and no consenting call cleared this number. */
  guardian_needs_call?: boolean
  muet_band: number | null
  coq_score: number | null
  grades: Record<string, string>
  stpm_grades: Record<string, string>
  spm_prereq_grades: Record<string, string>
  /** STPM CGPA C3 (served, `stpm_marks.py`): the STPM grades and CGPA counter-checked against the
   *  uploaded STPM results. null/absent for a non-STPM student (or an older api revision). */
  stpm_marks?: StpmMarks | null
  /** Third results route (S2a, served): the overall CGPA (server-computed), the CGPA as printed,
   *  the co-curriculum score (null for a Diploma) and where a Diploma is from (D5). */
  overall_cgpa?: number | null
  higher_cgpa?: number | null
  higher_koko?: number | null
  higher_institution_type?: string
  /** Third results route S3b (D13, review fix 3): results changes the student made before submitting
   *  — "SPM results only" or an SPM slip moved out of the higher-results card; S4 (D15): a higher
   *  result she moved out of the SPM card ('refiled_higher'). The team's own notes (its refiles,
   *  `team_split`) are stored but not served (owner 2026-11-06, `results_route.cockpit_notes`). */
  results_change_notes?: { at: string; kind: 'only_spm' | 'refiled_spm' | 'refiled_higher'; submitted?: boolean;
    cleared?: string; cgpa?: number | null; by?: string; document_id?: number
    /** S4 (D15): the kind a higher result moved out of the SPM card was filed as. */
    results_kind?: string }[]
  // "Your story" narrative (S2) + support + declaration
  first_in_family: boolean
  parents_occupation: string
  siblings_studying_count: number | null
  // P2 (Check 2): the school/tertiary split — the family-burden breakdown
  siblings_in_school: number | null
  siblings_in_tertiary: number | null; siblings_finished_tertiary?: number | null; siblings_finished_away?: number | null
  // The student's "About your family" roster (served since 2026-06; typed for request #45).
  father_name?: string
  father_occupation?: string
  father_occupation_other?: string
  mother_name?: string
  mother_occupation?: string
  mother_occupation_other?: string
  other_family_members?: Array<{ role?: string; occupation?: string; occupation_other?: string; name?: string }> | null
  /** Request #45: declared average monthly wage per member (RM) and, for a member not working,
   *  why and since when ('YYYY-MM'). Optional: an api revision before #45 does not send them. */
  income_declared?: Record<string, number> | null
  income_nonearning?: Record<string, { reason?: string; since?: string }> | null
  /** Request #45: ids of the live parent/guardian ICs whose READ name matches `guardians[0].name`
   *  — matched on the server (`vision.name_match`). Absent/empty = no match → no tick. */
  guardian_ic_name_match?: number[] | null
  family_old_words?: boolean | null   // owner ruling S4 = A: an old case shows the OLD job words
  family_context: string
  daily_life: string
  consent_to_contact: boolean
  declared_at: string | null
  // My Plans + My Support intake (were exposed by the serializer; now typed)
  pathway_certainty: string
  chosen_pathway: string
  chosen_programme: Record<string, unknown> | null
  // Display split (card_display.programme_split): PISMP shows the constant degree as `title` +
  // the bidang as `stream`; STPM/Matric carry the track in `stream`; else `stream` is ''.
  chosen_programme_display?: { title: string; stream: string }
  pre_u_track: string
  /**
   * The Malay pre-U track/stream label for `pre_u_track` — "Sains Sosial", "Perakaunan",
   * "Belum pasti" — or null when the stored code has no label.
   *
   * ⚠ **SERVED, NOT MIRRORED (TD-280, code health H18).** Until H18 the cockpit computed this in
   * the browser, from a static `import ms from '@/messages/ms.json'` in `lib/preUPlan.ts`: the
   * whole 393 kB Malay catalogue, **130 kB of first-load JS on this one route**, for sixteen
   * words shown to an officer who is usually reading English. The api already held the same map
   * (`card_display._COCKPIT_TRACK_LABEL`), so the browser copy bought nothing but bytes. Render
   * what the server sends; never look the code up here again.
   *
   * ⚠ **OPTIONAL, AND THE `?` IS LOAD-BEARING (audit 2026-09-21).** `null` is the api SAYING
   * there is no label for this code. `undefined` is a different fact: the field was not sent at
   * all — an api revision that predates TD-280, or a payload cached in the browser from before
   * it. The two services deploy together but not atomically, so that window is real, and a
   * required field made `undefined` invisible to `tsc` — which is a deploy gate here.
   *
   * Both answers render the SAME thing: no suffix. There is deliberately no fallback, because
   * the only one available would be to look the code up in the browser again, and that is TD-280
   * (130 kB of Malay catalogue on this one route) arriving a second time. Better one deploy's
   * worth of missing suffix than a permanent megabyte. `view.preUTrack.test.tsx` holds both.
   */
  pre_u_track_label?: string | null
  pre_u_institution: string; pre_u_studied_at?: string   // pre-U sprint: where they COMPLETED it (profile)
  uncertainty_reasons: string[]
  uncertainty_note: string
  pathways_considered: string[]
  top_choices: Array<{ rank: number; course_id: string; course_name: string; institution: string }>
  upu_status: string
  field_of_study: string
  other_scholarships: string[]
  other_scholarships_text: string
  help_university: string
  help_scholarship: string
  anything_else: string
  status: string
  bucket: string
  shortlist_reason: string
  // Rejection bucket: '' | 'merit' | 'need' | 'ineligible' | 'interview' | 'contractual' | 'incomplete'
  rejection_category: string
  rejected_at: string | null
  rejected_by: string
  // The decliner's verbatim reason ('incomplete', and `/reject/` since TD-227). Internal — never emailed.
  rejection_comments: string
  // TD-227: a `/reject/` decline made by someone other than the assignee (null = the record cannot say).
  rejected_by_unassigned?: boolean | null
  // TD-483 / S1: the doors' answers for THIS viewer, on the detail read and every write reply carrying the
  // case (`_detail_payload`). qc_refusal: the QC door's refusal code (null = may decide, or not a QC case).
  qc_refusal?: string | null; can_qc?: boolean; can_close_pre_award?: boolean; can_reopen_decision?: boolean; can_grant_uploads?: boolean
  can_write?: boolean; can_cancel_decline?: boolean; can_tranche?: boolean; case_stage?: 'open' | 'past_award' | 'pre_award_end'
  // A1.13b: the case's latest award-withdrawal request and this viewer's step (`award_withdrawal_chain.
  // payload_for`). Null (or absent) unless the case is awarded or recommended and there is something to show.
  withdrawal_request?: AwardWithdrawalRequest | null
  // The stored reporting date (ISO). Read the COLUMN, not the offer document's raw string —
  // the two used to be able to disagree, which is how a case displayed a ticked date while the
  // field driving its bursary was empty. Null when neither the letter nor an officer supplied it.
  reporting_date: string | null; shows_reporting_date_box?: boolean | null   // F3 fix: the box (reportingDateBoxShown)
  // Closure bucket: '' | 'graduated' | 'completed' | 'withdrawn' | 'lapsed' | 'terminated'
  closure_reason: string
  // Cool-off (#13/#14): a scheduled-but-unrevealed decline / award confirmation + its reveal date.
  // TD-358: '' (told, or owed no email) | 'no_address' | 'unsent' — her decision email has not gone.
  decision_mail?: '' | 'no_address' | 'unsent'
  pending_rejection_category: string
  decline_due_at: string | null
  award_due_at: string | null
  submitted_at: string
  funding_need: { categories: string[]; funding_note: string; programme_months: number | null } | null
  // S16 Phase A: deterministic pre-interview flag list. {code, params}; the
  // frontend resolves human copy from its i18n bundle (no server-side copy).
  anomalies: AdminAnomaly[]
  // V3 (#9): the interviewer's folded agenda (anomalies + open queries + needs-interview ambers
  // + a standing Motivation & grit section) so nothing raised at Check 1/2 evaporates at Check 3.
  interview_agenda: AdminAgendaEntry[]
  // S1 verification verdict: the four-fact rollup the coordinator audits.
  verdict: AdminVerdictFact[]
  // Check 2 STEP 1: the deterministic submission review — the facts ledger (claims +
  // how well each is backed), fundable-profile gaps, and consistency flags. Pure rules.
  submission_review: AdminSubmissionReview
  // Check 2 STEP 2/3: the query SLA clock + assignment readiness.
  query_sla: AdminQuerySla
  // Check 2: per-pathway funding-need estimate (the gap after govt coverage) for award sizing.
  funding_estimate: AdminFundingEstimate
  // Phase B: Gemini-suggested interview gaps. Carry their OWN dynamic text
  // (unlike anomalies which i18n by code). Empty until the admin generates them.
  interview_gaps: Array<{ code: string; question: string; why: string }>
  interview_gaps_run_at: string | null
  // Cockpit "verified value" reconciliation (2026-07-15): does the DOCUMENT-derived household
  // income / itemised roster corroborate the student's stated income + size? Drives the income /
  // household-size verified ticks. Non-mutating — a mismatch is flagged, never auto-applied.
  household_check?: {
    income: { documented_total: number | null; all_known: boolean; genuine?: boolean; stated: number | null; matches: boolean
      // Request #54: the total READ so far, the earners holding it back, and whether any income doc is on file.
      read_total?: number | null; unchecked?: Array<{ member: string; reason: 'unverified' | 'unread' }>; has_documents?: boolean }
    // `confirmed`: the household_size_confirm query was accepted (student Yes or officer resolve, not waive)
    // on today's numbers: the cockpit shows `described` with a tick + "Declared: {stated}" for per-capita.
    size: { described: number; stated: number | null; accounted: boolean; overcount: boolean; confirmed?: boolean }
  }
  documents: AdminApplicantDocument[]
  referees: AdminReferee[]
  consents: Array<{ id: number; consent_type: string; version: string; granted_by: string; guardian_name: string; guardian_relationship: string; is_active: boolean; granted_at: string }>
  sponsor_profile: AdminSponsorProfile | null
  // Phase C
  profile_completed_at: string | null
  completeness: AdminCompleteness
  handoff?: { ready: boolean; missing: string[] }   // owner 28 Nov: the QC hand-off's own answer; see lib/handoff.ts
  // The exact consent gate (services.consent_blockers) — the SAME list the student's submission
  // enforces, so the officer's Blockers card and the student can never disagree. Income codes are
  // member-qualified ("parent_ic_missing:mother"). Empty = nothing outstanding.
  consent_blockers: string[]
  // The "you haven't submitted yet" reminder state (server-computed — see nudge.nudge_state).
  // Drives the Blockers-box reminder button; null-safe.
  nudge: AdminNudge
  interview_session: AdminInterviewSession | null
  assigned_to_id: number | null
  assigned_to_name: string | null
  assigned_at: string | null
  // TD-613, served (never from a role): `services.is_assignable` / `needs_new_holder` / `may_unassign`.
  assignable?: boolean
  needs_new_holder?: boolean
  may_unassign?: boolean
  info_request_note: string
  info_requested_at: string | null
  // Sprint 5 — Verification verdict cockpit fields
  ai_verdict_snapshot: AdminVerdictFact[]
  officer_verdict: {
    identity?: string; academic?: string; income?: string; pathway?: string; overall?: string
    /** LL2: absent on rows from before the reason tap. */
    fail_reasons?: Record<string, string>
  }
  second_look?: SecondLook   // LL2b: the QC's second look; absent on old cached data (no block)
  verdict_reason: string
  verdict_decided_by: string
  verdict_decided_at: string | null
  /** Email of the QC (super/qc) who QC-Accepted → 'recommended'. Empty for cases recommended
   *  before this was captured (2026-07-08); the UI falls back to the reviewer accept stamp. */
  recommended_by: string
  /** Full names resolved from the stored reviewer emails (fall back to email in the UI). */
  verified_by_name: string
  verdict_decided_by_name: string
  recommended_by_name: string
  // The QC floor override: a super accepted this case over a RED fact, with a written reason.
  // Stored since the V5 gate shipped and surfaced nowhere until 2026-07-30.
  qc_override_by?: string
  qc_override_by_name?: string
  qc_override_at?: string | null
  qc_override_reason?: string
  rejected_by_name: string
  resolution_items: AdminResolutionItem[]
  /**
   * Request #40: may a reviewer raise a query / request a document now? Served from the
   * endpoint's own rule (`services.officer_requests_state`). 'documents_step' = the student has
   * not finished their Documents step. Optional: a build that predates it keeps the form.
   */
  officer_requests?: 'open' | 'documents_step' | 'closed'
  /** Recommended assistance amount (RM, Decimal serialised as string) or null. */
  award_amount: string | null
  /** Standardised pathway-derived assistance (RM3,000 STPM / RM2,000 otherwise), auto-applied
   *  on approve. NULL when the verdict confidently disqualifies (see award_disqualifier);
   *  award_amount is the persisted (super-overridable) value. */
  proposed_award_amount: string | null
  /** When non-null, the confident-disqualifier verdict code that zeroed the proposal
   *  ('offer_not_official' | 'income_above_b40_line') — drives the cockpit "no amount" reason. */
  award_disqualifier: string | null
  /** Interview scheduling: booking state + proposed slots (dark behind the flag). */
  interview_schedule: InterviewSchedule
  /** Decision-reopen state: when set, the decision panel is editable + the reviewer
   *  dropdown unlocks + a "held from sponsors" banner shows; the reason drives the banner. */
  decision_reopened_at: string | null
  decision_reopen_reason: string
  /** The most recent reopen (open OR closed) — the audit anchor for the decision-history
   *  trail on a decided case (recommended by → reopened by, with reason → decided). Null when
   *  the case was never reopened. `reviewer_name` is the reviewer the reopen is attributed to
   *  (the original recommender). */
  last_decision_reopen: {
    reopened_by: string
    reopened_by_name: string
    reviewer_name: string
    reason: string
    created_at: string
    resulted_in_change: boolean
  } | null
  /** Internal-only corrections tally for the assigned reviewer (reopened decisions
   *  that led to a real change). Never shown on a sponsor/student surface. */
  assigned_to_corrections: number
  /** WHICH GIFT funds this case. The assignee picker uses it to hide a reviewer scoped to a
   *  different gift. ⚠ Not a fence — the org fence is server-side; a blank on either side
   *  hides nobody (see `assignOptions.listAssignees`). */
  programme_id?: number | null
  /** The GIFT itself (2026-09-28) — the same row as `programme_id`, with the code the breadcrumb
   *  speaks. ⚠ NOT `chosen_programme`, which is the student's COURSE. The cockpit pins the crumb
   *  to this (`usePinProgramme`); `null` when the application has no gift. */
  programme?: { id: number; code: string; name: string } | null
  /** Whether the dark-by-default Conditional Bursary Agreement feature is live; the cockpit
   *  only renders the agreement panel when true. */
  bursary_agreement_enabled?: boolean
  /** TD-144: the real loaded agreement (signature timestamps + status + PDF URL) so the
   *  cockpit shows accurate four-party ticks. Null when off / no agreement yet. No donor. */
  bursary_agreement?: BursaryAgreement | null
  /** Post-award S4: the money-out tranche ledger (oldest sequence first). */
  disbursements: AdminDisbursement[]
  /** Post-award S5: operational sub-state within status='maintenance'. */
  maintenance_substate: MaintenanceSubstate
  /** Maintenance S2: the server's "has a scholar file" (in maintenance, or closed after it). */
  has_file?: boolean
  /** S3 review M1: for a payable student with NO file (held from the cockpit). `can_hold` is the
   *  viewer's payments right, null when the response carried no viewer. */
  maintenance_controls?: { can_set_substate: boolean; can_hold: boolean | null }
  /** Post-award S6: manual-close audit (set when status='closed'). */
  closed_at: string | null
  closed_by: string
  /** Lifecycle transition stamps — the date the app FIRST reached each milestone
   *  (null until then). Drive the cockpit header timeline. */
  recommended_at: string | null
  awarded_at: string | null
  active_at: string | null
  maintenance_at: string | null
}

export interface AdminScholarshipListData {
  count: number
  total_count: number
  total_pages: number
  page: number
  page_size: number
  next: string | null
  previous: string | null
  applications: AdminScholarshipListItem[]
}

export async function getScholarshipApplications(
  filters: {
    status?: string
    bucket?: string
    source?: string
    assigned?: string
    /** Overview card links: only students ready to assign / in the overdue or due-soon band. */
    ready?: boolean
    band?: 'overdue' | 'due_soon' | 'open'
    /** A1.13b, the Overview's award-withdrawals card: only cases with a live (unexpired) pending request. */
    withdrawal?: 'pending'
    q?: string
    page?: number
    pageSize?: number
    sort?: string
    dir?: string
    /** The gift the breadcrumb switcher is on. Omitted = every gift this caller may see —
     *  a real answer, not a missing one. The server re-fences the code on the caller's own
     *  organisation and 404s an unknown one; it is a narrowing, never a fence. */
    programme?: string
    /** Request #26: `'needed'` lists only students whose parent phone needs a call. Super +
     *  org_admin only (the server 403s anyone else). */
    parentCall?: 'needed'
  } = {},
  options?: ApiOptions
) {
  const q = new URLSearchParams()
  if (filters.programme) q.set('programme', filters.programme)
  if (filters.parentCall) q.set('parent_call', filters.parentCall)
  if (filters.status) q.set('status', filters.status)
  if (filters.bucket) q.set('bucket', filters.bucket)
  if (filters.source) q.set('source', filters.source)
  if (filters.assigned) q.set('assigned', filters.assigned)
  if (filters.ready) q.set('ready', '1')
  if (filters.band) q.set('band', filters.band)
  if (filters.withdrawal) q.set('withdrawal', filters.withdrawal)
  // The search term goes in the X-Search-Term header, never the URL (TD-421; adminFetch).
  if (filters.sort) { q.set('sort', filters.sort); q.set('dir', filters.dir || 'asc') }
  if (filters.page && filters.page > 1) q.set('page', String(filters.page))
  if (filters.pageSize && filters.pageSize !== DEFAULT_ADMIN_PAGE_SIZE) {
    q.set('page_size', String(filters.pageSize))
  }
  const qs = q.toString()
  return adminFetch<AdminScholarshipListData>(
    `/api/v1/admin/scholarship/applications/${qs ? `?${qs}` : ''}`, options, filters.q
  )
}

// ── Phase C: assignment, interview capture, request-more-docs ───────────────

/** The assign reply (A2.3, TD-519): who holds the case now, not the whole case. A page that shows
 *  the case reloads it (`getScholarshipApplication`). */
export interface AssignResult {
  id: number
  status: string
  assigned_to_id: number | null
  assigned_to_name: string | null
  assigned_at: string | null
}

/** Assign (or unassign with null) a reviewer to an application. F7: super-only,
 *  audited, gated on readiness for the first assignment. Throws with the server's
 *  `code` (not_ready / not_reviewer / bad_assignee) on a 400. */
export async function assignApplication(id: number, adminId: number | null, options?: ApiOptions) {
  return adminMutate<AssignResult>(
    `/api/v1/admin/scholarship/applications/${id}/assign/`, 'POST', { reviewer_id: adminId }, options)
}

export async function requestMoreInfo(id: number, note: string, options?: ApiOptions) {
  return adminMutate<AdminScholarshipDetail>(
    `/api/v1/admin/scholarship/applications/${id}/request-info/`, 'POST', { note }, options)
}

/** Active admins (for the assignment dropdown). With `application` (TD-634), `assignable` asks that case's organisation.
 *  `languages` = the codes (en/ms/ta) the reviewer is conversational+ in, for matching.
 *  `past_assignees` = anyone still on record as an application's assignee (org-fenced,
 *  independent of is_active/role) — the list filter's "Past reviewers" group. */
export async function getAssignableAdmins(options?: ApiOptions, application?: number) {
  return adminFetch<{
    /** ⚠ A PAUSED reviewer is in this list, flagged — never filtered out here. The pickers
     *  (`listAssignees`) keep a paused HOLDER (else their case reads "Unassigned", bug #66) and hide a
     *  paused non-holder. */
    admins: Array<{
      id: number; name: string; email: string; role: string
      languages: string[]; other_language?: string; corrections: number; paused: boolean
      assignable?: boolean   // #39 S3: may THIS caller hand them a case (`may_assign_to`)
      /** Which gifts they cover (multi-gift, 2026-11-06). **`[]` = every gift** — the permissive
       *  default all org-scoped staff still carry, so an empty list must never hide anybody.
       *  The pickers hide a non-holder who does not cover the case's gift (`listAssignees`). */
      gifts: Array<{ id: number; code: string; name: string }>
    }>
    past_assignees?: Array<{ id: number; name: string }>
  }>(
    `/api/v1/admin/scholarship/assignable-admins/${application ? `?application=${application}` : ''}`, options)
}

export async function getScholarshipApplication(id: number, options?: ApiOptions) {
  return adminFetch<AdminScholarshipDetail>(`/api/v1/admin/scholarship/applications/${id}/`, options)
}

// Request #26 guardian-contact calls live in ./guardianContactCalls (kept under the 600-line file rule);
// re-exported here so every import path stays the same.
export * from './guardianContactCalls'
