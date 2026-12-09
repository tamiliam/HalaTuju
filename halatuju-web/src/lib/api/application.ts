/**
 * The bursary application itself: what it needs, what state it is in, and the intake (with
 * its per-gift apply copy) that it is made against.
 *
 * ⚠ TWO SPANS of the old `api.ts` (1472-1667 and 1744-1792). The interview calls sat in the
 * middle of the application's own functions; they are now `./interview`.
 */
import type { Qualification } from '@/lib/qualification'
import type { Locale } from '@/lib/branding'
import type { IncomeShownMap } from '@/lib/incomeShown'
import type { ReferralSource } from '@/lib/referralSources'

import { apiRequest } from './client'
import type { ApiOptions } from './client'

// ── Scholarship (BrightPath Bursary Programme) ──────────────────────────────

export interface FundingNeed {
  // "How you'd use the support" — the S3 reframe (RM3,000 cap; tick-only categories
  // plus an open note plus rough programme length). The legacy per-line-item amount
  // fields were dropped in TD-059 cleanup.
  categories: string[]
  funding_note: string
  programme_months: number | null
}

export interface ApplicationCompleteness {
  quiz_done: boolean
  details_done: boolean
  funding_done: boolean
  documents_done: boolean
  consent_done: boolean
  address_done: boolean
  family_done: boolean
  complete: boolean
}

/**
 * What the programme asks this applicant for — resolved SERVER-SIDE (Layer 0, Sprint 3b).
 *
 * The codes are `ApplicantDocument.DOC_TYPES` values, with one deliberate exception:
 * `income_proof` is an AGGREGATE standing for the whole household-income route (STR vs salary,
 * per-member evidence). It is a switch over that engine, not a card — the engine itself stays on
 * the server and is never configurable document-by-document.
 *
 * Read this as data, never as a rule to re-derive. The front end used to keep its own list of
 * which documents were compulsory, and it disagreed with the submission gate in production.
 */
export interface ApplicationRequirements {
  documents: { required: string[]; optional: string[] }
  // Sprint 4 (2026-08-30): which QUESTIONS this programme asks — the story/funding/address
  // parts of the Step-4 wizard render from it. Optional for the same reason as the whole
  // block: a cached pre-Sprint-4 payload has no such key, and `questionRequirement()` in
  // `lib/scholarship.ts` decides the absent case once ('optional' — draw everything, assert
  // nothing compulsory). Go through that helper, never read this directly.
  questions?: { required: string[]; optional: string[] }
}

export interface ScholarshipApplication {
  id: number
  cohort_code: string
  cohort_name: string
  profile_id: string | null
  // Academic + financial fields are derived live from the canonical profile.
  /** The results we HOLD (server `exam_questions.results_held`, TD-218) — NOT the exam the
   *  student declared, which a card tap sets with no results behind it. */
  exam_type?: Qualification
  spm_a_count: number | null
  stpm_pngk: number | null
  household_income: number | null
  household_size: number | null
  receives_str: boolean
  receives_jkm: boolean
  intended_pathway: string
  intends_tertiary_2026: boolean
  consent_to_contact: boolean
  status: string
  bucket: string
  /** Maintenance S1 (review L5): the COARSE answer "is my support paused?" (`maintenance.is_on_hold`).
   *  The raw sub-state is not served to the student — probation is a staff flag. */
  support_paused?: boolean
  /** Post-award S6: closure bucket — '' unless status='closed'. */
  closure_reason: '' | 'graduated' | 'completed' | 'withdrawn' | 'lapsed' | 'terminated' | 'stalled'
  /** When the award became active (funded); null if never. TD-352: a closed case is in-programme only with it. */
  active_at?: string | null
  /** Student maintenance S1: the SERVER's answer to "in maintenance" (awarded + live wallet, active,
   *  maintenance — `maintenance_scope.py`). The results form shows only when true. */
  in_maintenance?: boolean
  /** In maintenance, or closed after it (read-only). Decides who reaches the in-programme page. */
  has_file?: boolean
  /** May she record a semester result? active / maintenance only until Sprint 4 (review M2). */
  can_record_results?: boolean
  acknowledged_at: string | null
  submitted_at: string
  updated_at: string
  // Phase C: explicit confirm-submit timestamp + the admin's request-more-docs note
  profile_completed_at: string | null
  info_request_note: string
  info_requested_at: string | null
  aspirations: string
  plans: string
  fears: string
  justification: string
  // "Your story" guided narrative fields (S2 redesign)
  first_in_family: boolean
  parents_occupation: string
  // TD-061: the legacy siblings_studying boolean is gone; only the count remains.
  siblings_studying_count: number | null
  family_context: string
  daily_life: string
  // Structured family roster (redesign 2026-06) — the new inputs. first_in_family
  // + parents_occupation above are now DERIVED from these on the backend.
  father_name: string
  father_occupation: string
  father_occupation_other: string
  mother_name: string
  mother_occupation: string
  mother_occupation_other: string
  other_family_members: Array<{ role: 'brother' | 'sister' | 'guardian'; occupation: string; occupation_other?: string; name?: string }>
  // Income Check-1 wizard answers (Documents → Household income).
  income_route: '' | 'str' | 'salary'
  income_earner: '' | 'father' | 'mother' | 'guardian' // STR route (single earner)
  // Salary route: the working household members (multi-select). Replaces the single
  // earner + work-status + other-earner for that route.
  income_working_members: Array<'father' | 'mother' | 'guardian' | 'brother' | 'sister'>
  // Phase 2A: declared informal income per working member ({member: RM/month}) — for a member
  // with no payslip; accepted with a valid STR, else needs an income_support_doc.
  income_declared?: Partial<Record<'father' | 'mother' | 'guardian' | 'brother' | 'sister', number>>
  // Phase 2B: unemployment detail per 'unemployed' roster member, {member: {reason, since}}.
  income_nonearning?: Partial<Record<'father' | 'mother' | 'guardian' | 'brother' | 'sister',
    { reason?: string; since?: string }>>
  siblings_in_school: number | null
  siblings_in_tertiary: number | null
  // Family list P1: "in college now" is siblings_in_tertiary on version 2 rows; null = not answered yet.
  siblings_finished_tertiary?: number | null
  siblings_finished_away?: number | null
  family_roster_version?: number | null
  // Address pre-fill from the profile (S14) — round-trips through the details
  // PATCH, but stored on the profile (state already came from /apply).
  address: string
  postal_code: string
  city: string
  preferred_state: string
  // Decided study (from /apply) — shown read-only on the Funding step so the
  // student sees what they're funding. Empty/uncertain when still exploring.
  pathway_certainty?: string
  chosen_pathway?: string
  chosen_programme?: { course_id?: string; course_name?: string; field_key?: string; institution?: string; institution_id?: string } | null
  pre_u_track?: string
  uncertainty_reasons?: string[]
  uncertainty_note?: string
  pre_u_institution?: string
  funding_need: FundingNeed | null
  completeness: ApplicationCompleteness
  /**
   * Layer 0 — what THIS programme asks for, resolved by the server.
   *
   * Optional on the type because a cached or partial payload from before Sprint 3b has no such
   * key; `documentRequirement()` in `lib/scholarship.ts` treats an absent block as "ask for
   * everything", never as "ask for nothing". Do NOT make it required and do NOT read it
   * directly — go through that helper, which is where the absent case is decided once.
   */
  requirements?: ApplicationRequirements
  notify_email?: string   // where decision/comms emails are sent (resolved at submit)
  contact_phone?: string  // profile phone — pre-fills the Vircle setup task's mobile field
  form_data: Record<string, unknown>
  intake_snapshot?: Record<string, unknown>   // frozen audit copy of what was declared at submit
  // F8b: set once the student finishes post-award onboarding (null until then).
  onboarded_at?: string | null
  /**
   * The served per-earner "has this earner's income been SHOWN?" answer (TD-262 chunks 2+3),
   * from `apps/scholarship/income_shown.py` — the same function the submission gate, the
   * officer's chase list and the AI verdict read.
   *
   * OPTIONAL because the two services deploy together but not atomically: an older payload has
   * no such key, and every read goes through `answerFor`, which answers `null` for anything it
   * does not recognise. Absent means "no served answer", never "nothing is shown".
   */
  income_shown?: IncomeShownMap | null
  /** Family list: the people in "Your story" who work or get a pension, one entry per person (a
   *  role can repeat). null = not worked out (the STR route, or an older api). Optional: an older
   *  api revision does not send it. Request #84's tick check is gone; its keys are not read. */
  household_earners?: HouseholdEarner[] | null
  /** Family list: people who are no longer earners in "Your story". Their papers are kept, not used. */
  archived_earners?: ArchivedEarner[] | null
}

export type WorkingMemberRole = 'father' | 'mother' | 'guardian' | 'brother' | 'sister'
/** `kept_label` (job-list split, review round 1): set only for a plain retired / unable member of a
 * case sent before go-live whose old earner tick was kept. A 'pension' entry with it shows the old
 * "Retired / pensioner" words, as on live; absent for everyone else. */
export type HouseholdEarner = { role: WorkingMemberRole; name: string; kind: 'work' | 'pension'; kept_label?: boolean }
export type ArchivedEarner = { role: WorkingMemberRole; name: string; document_ids: number[] }

export async function submitScholarshipApplication(
  payload: Record<string, unknown>,
  lang: string = 'en',
  options?: ApiOptions
): Promise<ScholarshipApplication> {
  return apiRequest('/api/v1/scholarship/applications/', {
    method: 'POST',
    body: JSON.stringify({ ...payload, lang }),
    ...options,
  })
}

export async function getMyScholarshipApplications(
  options?: ApiOptions
): Promise<{ total_count: number; applications: ScholarshipApplication[] }> {
  return apiRequest('/api/v1/scholarship/applications/', options)
}

/** One open round a student may choose between. `code` is the PROGRAMME code — what `?p=` carries
 *  and what the server routes on. A cohort code is year-specific and would rot every intake. */
export interface IntakeChoice {
  code: string
  name: string
}

/** The intake's `results_routes` (TD-773): 'spm' = all on SPM grades; 'post_spm' = post-SPM results
 *  needed; 'both' = each on their own results; 'either' = either passes; null = no results rule. */
export type ResultsRoutes = 'spm' | 'post_spm' | 'both' | 'either' | null

/** PUBLIC — whether NEW applications are open (drives the landing Apply button + the
 *  apply page). Existing applicants continue via their own application regardless.
 *
 *  ⚠ `choices` IS POPULATED ONLY WHEN THE SERVER CANNOT SAY WHICH ROUND — several are open and
 *  nothing named one. It is how the apply page ASKS before the form instead of letting the
 *  student discover the refusal at submit. Empty in every other case, including today's. */
/** One gift's own apply-page copy, per locale. Absent/empty = use the platform default. */
export interface ApplyCopyBlock {
  title: string
  intro: string
  criteria: string[]
}

export async function getScholarshipIntake(programme?: string): Promise<{
  open: boolean
  cohort_name: string
  /** The canonical programme code of the round `cohort_name` names ('' when none can be named).
   *  Optional: an older api does not send it. Submit sends THIS, so it files what was shown. */
  programme_code?: string
  choices?: IntakeChoice[]
  apply_copy?: Partial<Record<Locale, ApplyCopyBlock>>
  /** "Who referred you?" — THIS gift's sources, `{code, name}` only ([] when no gift can be named;
   *  absent from an older api). The form adds the three fixed choices (`lib/referralSources`). */
  sources?: ReferralSource[]
  /** The fixed choices THIS gift offers, in form order (request #44) — `other` always. Absent from
   *  an older api: the form then offers all three (`offeredFixedCodes`). */
  fixed_sources?: string[]
  /** TD-773: which results the round lets through, read from its criteria tree (display only;
   *  null when closed, ambiguous or there is no results rule; absent from an older api). */
  results_routes?: ResultsRoutes
}> {
  // ⚠ THE PROGRAMME CODE IS NOT OPTIONAL IN PRACTICE — pass it whenever the URL carries one.
  // Without it this asks "is anything open ANYWHERE?", which is a different question: with one
  // gift open and another closed, a student on the closed gift's own link was shown the whole
  // form and refused at submit. Sabah makes that reachable (2026-09-09).
  const code = (programme || '').trim()
  const qs = code ? `?programme=${encodeURIComponent(code)}` : ''
  return apiRequest(`/api/v1/scholarship/intake/${qs}`)
}

/** The server's answer to "may she start an application here?" (TD-337: one application in play
 *  per organisation, and never the same round twice). The web keeps no copy of the rule. */
export interface ApplyGateAnswer {
  allowed: boolean
  reason: '' | 'application_in_progress' | 'already_applied'
  /** Her OWN application that blocks, or null. */
  application_id: number | null
  /** "Who referred you?" pre-fill: her own earlier answer to THIS organisation, never a `?ref=`
   *  code (sources Sprint C). '' when none; absent from an api not yet redeployed. */
  referral?: string
}

/** SIGNED-IN — asked before the form. `programme` is the code the URL names ('' = a bare visit,
 *  which the server answers for the one open round, or for every open round when there are several). */
export async function getApplyGate(programme: string, options?: ApiOptions): Promise<ApplyGateAnswer> {
  const code = programme.trim()
  return apiRequest(`/api/v1/scholarship/apply-gate/${code ? `?programme=${encodeURIComponent(code)}` : ''}`, options)
}

/** Fetch a single application (status + completeness + fields). Used to refresh
 *  page state after a document/consent change without losing in-progress edits. */
export async function getScholarshipApplication(
  id: number,
  options?: ApiOptions
): Promise<ScholarshipApplication> {
  return apiRequest(`/api/v1/scholarship/applications/${id}/`, { ...options })
}

export async function updateScholarshipDetails(
  id: number,
  payload: Record<string, unknown>,
  options?: ApiOptions
): Promise<ScholarshipApplication> {
  return apiRequest(`/api/v1/scholarship/applications/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
    ...options,
  })
}

/** Student self-serve income route switch (post-submit Action Centre). Flips the
 *  income route (STR ↔ salary), recomputes the document tasks, and returns the new
 *  route + its requirements. Never re-blocks the submission. */
export async function switchIncomeRoute(
  id: number,
  body: { income_route: 'str' | 'salary'; income_earner?: string; income_working_members?: string[] },
  options?: ApiOptions
): Promise<{ income_route: string; requirements: { route: string; members: unknown[]; compulsory: string[]; optional: string[] } }> {
  return apiRequest(`/api/v1/scholarship/applications/${id}/income-route/`, {
    method: 'POST',
    body: JSON.stringify(body),
    ...options,
  })
}

/** Phase C: the student's explicit "Confirm & submit" action. Resolves to the
 *  updated application (status → profile_complete). Throws on 400
 *  incomplete_profile (the error carries the completeness breakdown). */
export async function confirmScholarshipApplication(
  id: number,
  options?: ApiOptions
): Promise<ScholarshipApplication> {
  return apiRequest(`/api/v1/scholarship/applications/${id}/confirm/`, {
    method: 'POST',
    ...options,
  })
}

