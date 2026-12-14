/**
 * The officer's verdict and everything that judges it: the anomalies, the ledger, the facts,
 * the funding estimate, the query SLA, the QC gate, reopening, and the metrics.
 *
 * ⚠ FIVE SPANS of the old `admin-api.ts` (1276-1287, 1437-1461, 1466-1479, 1632-1708,
 * 1807-1853). `getScholarshipApplication` sat between the reopen calls and the case summary,
 * and belongs with the rest of the application reads in `./applications`.
 */
import { adminFetch, adminMutate } from './client'
import type { ApiOptions } from './client'
import type { AdminScholarshipDetail } from './applications'
import type { CardNote } from '@/lib/api'

/** Request #90 P2c: one row under the Identity / Academic / Pathway cards on the officer detail
 *  (`ai_card_notes`). The SAME shape the consent GET serves the student (`card_notes`). */
export type AiCardNote = CardNote

/** The old override roll-up `verdictReliability` reads (no endpoint has served it since F4). */
export interface OverrideSummary {
  applications: number
  fact_decisions: number
  overrides: number
  override_rate: number
  per_fact: Record<string, { decided: number; overrides: number }>
  /** Which verdict_engine generations this roll-up averaged, {version: applications}. */
  engine_versions?: Record<string, number>
}

/** F4: the five outcomes a marked fact lands in (`ai_score.OUTCOMES`). */
export type AiOutcome = 'right_sure' | 'right_leaning' | 'unsure' | 'wrong_leaning' | 'wrong_sure'

/** F4: one block of marks (the whole set, one fact, or one engine version). `score_pct` is the
 *  served whole percent (points / best; may be below 0), null when no fact was marked. */
export interface ScoreBlock extends Record<AiOutcome, number> {
  facts: number
  points: number
  best: number
  lost: number
  score_pct: number | null
}

/** F4: where a fact lost points. `key` is `fail:<reason code>` / `fail:not_given` (the reviewer
 *  failed it) or `pass:<band>` (the reviewer passed what the AI doubted). `points` is negative. */
export interface ScoreReason { key: string; points: number }

export interface FactScore extends ScoreBlock { top_reasons: ScoreReason[] }

/** E13: one month of the line graph, served oldest first (at most 12). A month with no decided
 *  application is ABSENT (a gap). `score_pct` may be below 0; `lost` is negative or 0. */
export interface MonthScore {
  month: string
  applications: number
  points: number
  best: number
  lost: number
  score_pct: number | null
}

export interface AiScore extends ScoreBlock {
  /** E13: absent on an old server: read it as an empty list. */
  by_month?: MonthScore[]
  /** Decided facts with no band in the stored snapshot: never marked. */
  not_scored: number
  most_lost: { fact: string; points: number } | null
  by_fact: Record<string, FactScore>
}

export interface VersionScore extends ScoreBlock { version: string }

/** Verdict metrics returned by GET /verdict-metrics/ (F4 shape). Every figure is counted and
 *  rounded by the server; the browser only prints them. An ABSENT key = this reader may not see it. */
export interface VerdictMetrics {
  /** Decided applications counted. */
  applications: number
  score: AiScore
  /** Leads only: ABSENT (not empty) for everyone else. */
  by_reviewer?: ReviewerRow[]
  /** "For the AI team": a super's only, ABSENT for everyone else. */
  ai_team?: { doubt_codes: DoubtRow[]; by_version: VersionScore[] }
}

/** One block of the scoreboard. "Green" = the AI was sure; "unsure" = the AI was in doubt.
 *  Rates are 0..1 (4 places). A `few_*` flag means too few cases to quote a percent. */
export interface PredictionCounts {
  green: number
  green_failed: number
  green_agreed: number
  green_agree_rate: number
  green_fail_rate: number
  unsure: number
  unsure_passed: number
  unsure_pass_rate: number
  few_green: boolean
  few_unsure: boolean
  few: boolean
}

export interface DoubtRow {
  fact: string
  code: string
  passed: number
  failed: number
  total: number
  fail_rate: number
  pass_rate: number
  few: boolean
}

export interface ReviewerRow extends PredictionCounts {
  id: number | null
  name: string
  /** null = a named reviewer; otherwise a neutral label to translate instead of `name`. */
  label_key: 'unmatched_reviewer' | 'unnamed_reviewer' | null
  applications: number
  /** F4: still sent, no longer read (E10 replaced these counts with the two scores below). */
  qc_accepted: number
  qc_sent_back: number
  /** E10: the AI's marks against this reviewer's calls (whole percent, may be below 0), null when none. */
  reviewer_score_pct?: number | null
  /** E10: the same marks against the FINAL call after a QC accept; null = no QC second look yet. */
  qc_score_pct?: number | null
}

/** LL2b: a fact the reviewer and the AI did not agree on, as the server decided it. */
export interface SecondLookFact {
  fact: string
  ai_status: string | null
  ai_green: boolean
  reviewer: 'fail'
  /** An LL2 reason code, or null. */
  reason: string | null
  groups: Array<'ai_green_reviewer_fail' | 'failed_but_accepted'>
}

/** LL2b: the QC's second look on the admin detail. `answers` null = never checked by the QC. */
export interface SecondLook {
  in_doubt: SecondLookFact[]
  answers: Record<string, 'agreed' | 'disagreed'> | null
}

/** F2 (fix plan): served on the case detail from the same verdict as `verdict` (`fact_bands.py`).
 *  Optional only for an older API during a deploy; the page then reads 'unsure' / the gap list. */
export interface ServedFactBands {
  /** The AI Prediction band per fact (`FactBand` keys; read them with `factBandOf`). */
  ai_fact_bands?: Record<string, string>
  /** The facts that stop a QC accept of a Recommend: 'gap' or Rule not met (I-10). */
  qc_floor_facts?: string[]
  /** Request #90 P2c: the rows under the Identity, Academic and Pathway cards, from the same verdict
   *  (a Certain card has none). Optional for an older API: the page then shows no rows. */
  ai_card_notes?: AiCardNote[]
}

export interface QcDecisionPayload {
  decision: 'accept' | 'reopen' | 'reject'
  comments?: string
  override_reason?: string
  /** LL2b: only the facts the QC answered: "disagreed" = Pass (the QC disagrees with the reviewer's
   *  Fail), "agreed" = Fail. Left out when no fact was answered (the request as before LL2b). */
  fact_checks?: Record<string, 'agreed' | 'disagreed'>
}

/** Reverse a recorded decision (needs Manage applications): holds the sponsor profile from the pool
 *  and unlocks the decision panel. `reason` is required (a reopen asserts a reviewer error). */
export async function reopenDecision(id: number, reason: string, options?: ApiOptions) {
  return adminMutate<AdminScholarshipDetail>(
    `/api/v1/admin/scholarship/applications/${id}/reopen-decision/`, 'POST', { reason }, options)
}

/** Close a reopen with NO change — restore the profile to its prior published state. */
export async function cancelReopen(id: number, options?: ApiOptions) {
  return adminMutate<AdminScholarshipDetail>(
    `/api/v1/admin/scholarship/applications/${id}/cancel-reopen/`, 'POST', {}, options)
}

/** QC gate on an AWAITING-QC ('interviewed') case: accept → recommended, or reopen → back to
 *  the reviewer at 'interviewing' (comments emailed to the assigned reviewer).
 *  override_reason: super-only pass of the V5 verdict gap floor — recorded server-side. */
export async function recordQcDecision(
  id: number,
  payload: QcDecisionPayload,
  options?: ApiOptions,
) {
  return adminMutate<AdminScholarshipDetail>(
    `/api/v1/admin/scholarship/applications/${id}/qc-decision/`, 'POST', payload, options)
}

/** Check-2 case summary — the LLM briefing above the verdict checklist. `enabled:false` when the
 *  feature flag is off (dark); `summary:''` when every fact is Certain (nothing to brief). */
export interface VerdictCaseSummary {
  enabled: boolean
  summary?: string
  cached?: boolean
  model?: string
  error?: string
}
export async function getVerdictCaseSummary(id: number, options?: ApiOptions) {
  return adminFetch<VerdictCaseSummary>(
    `/api/v1/admin/scholarship/applications/${id}/verdict-summary/`, options)
}

/** S16 Phase A: deterministic pre-interview flag (anomaly engine). The `code`
 *  resolves to two i18n keys: `scholarship.admin.anomaly.{code}.fact` (the
 *  observed inconsistency, with `params` interpolated) and `.question` (the
 *  suggested interview question). */
export interface AdminAnomaly {
  code: string
  params: Record<string, string | number>
}

/** V3 (#9): a folded interview-agenda entry. kind: anomaly (pre-interview flag) ·
 *  open_query (a carried-over unanswered query, ask verbally) · needs_interview (a verdict
 *  amber that says "confirm at interview") · motivation (the standing Motivation & grit
 *  section; params.seeded=true when the statement of intent is thin). */
export interface AdminAgendaEntry {
  code: string
  kind: 'anomaly' | 'open_query' | 'needs_interview' | 'motivation'
  params: Record<string, string | number | boolean>
}

/** S1 verification verdict. One of four facts the coordinator AUDITS (does not
 *  assemble). Each evidence/unresolved item's `code` resolves to
 *  `admin.scholarship.verdict.item.{code}` in i18n (params interpolate).
 *  status: verified (green, AI asserts) · review (amber, confirm) ·
 *  recommend (blue, a human places the verdict) · gap (red, action needed). */
export interface AdminVerdictItem {
  // string[] supports the income reason codes' `members` list (e.g. ['father','brother']).
  code: string
  params: Record<string, string | number | string[]>
}
export interface AdminVerdictFact {
  fact: 'identity' | 'academic' | 'income' | 'pathway'
  status: 'verified' | 'review' | 'recommend' | 'gap'
  evidence: AdminVerdictItem[]
  unresolved: AdminVerdictItem[]
  /** Request #90 P2b2: the card points' band and Waiting flag (Identity, Academic and Pathway; absent on
   *  Income and on a verdict built before the switch). `waiting` is display only, never a band. The points
   *  themselves are internal and never served (owner ruling). */
  band?: string
  waiting?: boolean
}

/** Check 2 STEP 1 — the deterministic submission review. */
export interface AdminLedgerRow {
  claim: string
  value: string
  source: string
  // verified (assert as fact) · reported (self-reported / under review) ·
  // student_words (their voice) · unverified (omit or hedge).
  verification: 'verified' | 'reported' | 'student_words' | 'unverified'
}
export interface AdminSubmissionReview {
  ledger: AdminLedgerRow[]
  completeness: Array<{ code: string }>
  consistency: AdminAnomaly[]
}

/** Check 2 — per-pathway funding-need estimate (RM [low, high]). */
export interface AdminFundingEstimate {
  // 'stpm' | 'matric' | 'asasi' | 'poly' | 'university' | 'pismp' | 'degree' | 'mara_diploma' |
  // 'ilkbs' | 'iljtm' | 'kkom' | 'mara_cert' | 'tvet' | 'unknown'
  pathway: string
  known: boolean             // false for an un-estimated/unknown pathway → fall back to self-report
  monthly: number            // est. RM monthly shortfall after govt allowance + PTPTN
  months: number | null      // typical (or student-stated) programme length
  total: number              // monthly × months, rounded to RM100 — the whole-programme need
  variable: boolean          // cost varies a lot by institution/field → show a caveat
  practical: boolean         // has an internship/practical term that may add travel
  study_months?: boolean     // degree only: `months` are STUDY months (10 a year)
  continuing?: boolean       // degree only: started before the cohort year → years left only
}

/** Check 2 STEP 2/3 — the query SLA clock for the cockpit. */
export interface AdminQuerySla {
  deadline: string | null
  lapsed: boolean
  open_count: number
  days_left: number | null
  ready_for_assignment: boolean
  // true when the app is proceeding to assignment WITH clarify queries still open
  // (the SLA lapsed) — the 'ready-with-open-queries' reviewer flag.
  proceeding_with_open_queries: boolean
  // V3 (#7): higher-priority clarify gaps crowded out by the cap right now (0 = none) — the
  // cockpit shows "N more queries waiting" so a capped-out query stays visible to the officer.
  clarify_overflow: number
}

// ── Sprint 5: Officer verdict + caveats ─────────────────────────────────────

export interface RecordVerdictPayload {
  officer_verdict: {
    identity?: string
    academic?: string
    income?: string
    pathway?: string
    overall?: string
  }
  /** LL2: {fact: code} for a fact the engine showed green and the reviewer failed. */
  fail_reasons?: Record<string, string>
  reason?: string
  finalise?: boolean
  language?: string
}

export interface RecordVerdictResult extends AdminScholarshipDetail {
  // A2.1: `pending` = the final profile is queued; the `finalise-profiles` cron writes it.
  finalise_result: { ok: boolean; code?: string; pending?: boolean } | null
}

/** Record the coordinator's verdict. May also trigger a final-profile
 *  generation when `finalise: true` is passed. */
export async function recordVerdict(
  id: number,
  payload: RecordVerdictPayload,
  options?: ApiOptions,
): Promise<RecordVerdictResult> {
  return adminMutate<RecordVerdictResult>(
    `/api/v1/admin/scholarship/applications/${id}/record-verdict/`,
    'POST',
    payload,
    options,
  )
}

/** Aggregate override-rate metrics for the verdict engine.
 *  `cohort` is optional; omit to get the cross-cohort totals. */
export async function getVerdictMetrics(
  options?: ApiOptions,
  cohort?: string,
): Promise<VerdictMetrics> {
  const qs = cohort ? `?cohort=${encodeURIComponent(cohort)}` : ''
  return adminFetch<VerdictMetrics>(
    `/api/v1/admin/scholarship/verdict-metrics/${qs}`,
    options,
  )
}

