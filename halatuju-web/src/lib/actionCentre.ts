/**
 * Pure logic for the Student Action Centre (Sprint 4).
 *
 * Keeps the maths and the code→i18n-key mapping out of the component so they can
 * be unit-tested in a plain node env (no jsdom/RTL). The component reads these
 * helpers; it never re-implements them.
 */

import type { ResolutionItem, ApplicantDocument } from '@/lib/api'
import { tOr } from '@/lib/i18n'

// ── Income cluster coach wiring (V6 / audit #15) ──────────────────────────────

// The income "cluster" doc types: their coherence is voiced by the single per-earner
// IncomeClusterCoach (the earner's IC + STR / payslip + relationship doc), not the per-document
// coach — which returns null for them (the audit #15 dead-end). In the Action Centre we mount the
// cluster coach for these, keyed on the task's member.
export const INCOME_CLUSTER_DOCS = new Set([
  'parent_ic', 'str', 'salary_slip', 'epf', 'birth_certificate', 'guardianship_letter',
])
const CLUSTER_MEMBERS = new Set(['father', 'mother', 'guardian', 'brother', 'sister'])

/** The household member an income doc-task belongs to (its cluster coach key), or '' when the
 *  task is not an income cluster doc. Salary route → the per-person request tag; STR route → the
 *  single declared earner. */
export function clusterMemberOf(
  item: ResolutionItem, incomeRoute: string, incomeEarner: string,
): string {
  if (item.kind !== 'doc' || !INCOME_CLUSTER_DOCS.has(item.doc_type)) return ''
  const memberParam = typeof item.params?.household_member === 'string' ? item.params.household_member : ''
  const m = memberParam || (incomeRoute === 'str' ? incomeEarner : '')
  return CLUSTER_MEMBERS.has(m) ? m : ''
}

/** The most recently uploaded document of a given type (by uploaded_at, then the greater id on
 *  an exact tie — the api's `SNAPSHOT_ORDER`, TD-292), or null. Re-surfaces Gopal's advice on a
 *  held task after a page reload (audit #15a), from the fetched documents rather than in-session
 *  upload state. */
export function latestDocFor(docs: ApplicantDocument[], docType: string): ApplicantDocument | null {
  const matches = docs.filter((d) => d.doc_type === docType)
  if (matches.length === 0) return null
  return matches.reduce((a, b) => {
    const ta = a.uploaded_at || '', tb = b.uploaded_at || ''
    return tb > ta || (tb === ta && b.id > a.id) ? b : a
  })
}

// The icon family a ticket renders, derived purely from its `kind`.
//   doc         → a document icon (upload something)
//   confirm     → a checklist icon (review / re-check a fact)
//   explanation → a chat icon (type a short reply)
export type ActionIcon = 'document' | 'checklist' | 'chat'

/** Map a ticket kind to its icon family. */
export function iconFor(kind: ResolutionItem['kind']): ActionIcon {
  switch (kind) {
    case 'doc':
      return 'document'
    case 'explanation':
    case 'clarify': // Check 2: a one-line answer, same as an explanation
      return 'chat'
    case 'confirm':
    default:
      return 'checklist'
  }
}

// Action-Centre ordering by WEIGHT, not recency. Income S2 (owner-approved tier table, 2 Dec 2026):
// the server's tier first, so every Important item (including Important questions) sits above every
// Useful one (an optional bill or EPF ask); then the kind: a hard blocker (a missing document that
// stops verification — birth cert, IC, results slip, offer) above a soft clarify question (device /
// transport / sibling), so the student tackles the make-or-break item first.

/** True for an item the approved table marks Useful (light tone, folded, not in the progress bar).
 *  A missing field (an older payload) reads as Important. */
export function isUseful(item: { weight?: string }): boolean {
  return item.weight === 'useful'
}

const _KIND_WEIGHT: Record<string, number> = {
  doc: 0,          // upload a blocking document — highest priority
  confirm: 1,      // review / correct a fact
  explanation: 1,  // type a short reply
  clarify: 2,      // soft Check-2 question — lowest priority
  human: 3,        // reviewer-only (never shown to a student, ordered last if present)
}

/** Stable sort of open tickets: Important before Useful, then by kind (blockers first), preserving
 *  the server's within-group order. Pure — the component calls this before rendering. */
export function sortByWeight<T extends { kind: string; weight?: string }>(items: T[]): T[] {
  const rank = (x: T) => (isUseful(x) ? 10 : 0) + (_KIND_WEIGHT[x.kind] ?? 1)
  return items
    .map((item, i) => ({ item, i }))
    .sort((a, b) => (rank(a.item) - rank(b.item)) || (a.i - b.i))
    .map(({ item }) => item)
}

export interface Progress {
  done: number
  total: number
  pct: number
}

/** A typed answer the student has sent: it is with the reviewer, nobody has checked it, so it is
 *  "sent", not "done". A one-tap confirm ("confirmed") is a settled fact and stays done. */
export function isTypedAnswer(item: Pick<ResolutionItem, 'kind' | 'resolution_text'>): boolean {
  if (item.kind === 'explanation' || item.kind === 'clarify') return true
  return item.kind === 'confirm' && !!item.resolution_text && item.resolution_text !== 'confirmed'
}

/**
 * Overall completion across all tickets ever raised for this student, as it truly stands (H5, owner
 * 15 Nov: a returned document goes back to "Needs you", the bar goes down with it). `done` = resolved
 * tickets that were checked (a sent typed answer is not yet), `total` = open + resolved. `pct` is an
 * integer 0-100. When nothing has ever been raised we treat the student as 100% done (there is
 * genuinely nothing to finish), which keeps the bar full and avoids a divide-by-zero.
 * Income S2 (owner-approved): Useful items are left out of BOTH done and total, so an unanswered
 * optional bill or EPF ask never lowers the bar, and answering one never raises it.
 */
export function computeProgress(
  open: ResolutionItem[],
  resolved: ResolutionItem[],
): Progress {
  const o = open.filter((i) => !isUseful(i))
  const r = resolved.filter((i) => !isUseful(i))
  const done = r.filter((i) => !isTypedAnswer(i)).length
  const total = o.length + r.length
  const pct = total === 0 ? 100 : Math.round((done / total) * 100)
  return { done, total, pct }
}

/** What a "Sent, we are checking" card shows: a typed answer with the reviewer, or a
 *  request handed to a person (the circuit-breaker). */
export type SentKind = 'answer' | 'officer'
export interface SentEntry { item: ResolutionItem; kind: SentKind }
export interface Sections {
  needs: ResolutionItem[]; useful: ResolutionItem[]; sent: SentEntry[]; done: ResolutionItem[]
}

/** The Action Centre sections (H5 + income S2). Open items are "Needs you" (Important) or "Useful"
 *  (the folded optional group) unless the student has already done their part (a document still
 *  being read, or a request now with a person); resolved typed answers are "Sent"; every other
 *  resolved item is "Done". */
export function splitSections(
  open: ResolutionItem[], resolved: ResolutionItem[],
): Sections {
  const needs: ResolutionItem[] = []
  const useful: ResolutionItem[] = []
  const sent: SentEntry[] = []
  for (const item of sortByWeight(open)) {
    if (needsOfficerEye(item)) sent.push({ item, kind: 'officer' })
    else (isUseful(item) ? useful : needs).push(item)
  }
  const done: ResolutionItem[] = []
  for (const item of resolved) {
    if (isTypedAnswer(item)) sent.push({ item, kind: 'answer' })
    else done.push(item)
  }
  return { needs, useful, sent, done }
}

/** Why we ask, per document type (the i18n key suffix). Types without a line fall back to the
 *  generic "so your reviewer can finish checking your application". */
const WHY_DOC_TYPES = new Set([
  'ic', 'results_slip', 'higher_results', 'photo', 'epf', 'str', 'statement_of_intent', 'reference_letter',
  'salary_slip', 'income_support_doc', 'water_bill', 'electricity_bill', 'offer_letter', 'parent_ic',
  'guardianship_letter', 'birth_certificate', 'bank_statement', 'school_leaving_cert', 'semester_result',
])
export function whyKeyFor(item: Pick<ResolutionItem, 'kind' | 'doc_type'>): string {
  if (item.kind === 'doc') {
    return WHY_DOC_TYPES.has(item.doc_type) ? `documentsTab.actionCentre.why.${item.doc_type}` : 'documentsTab.actionCentre.why.doc'
  }
  return item.kind === 'confirm' ? 'documentsTab.actionCentre.why.confirm' : 'documentsTab.actionCentre.why.answer'
}

// System codes the Action Centre knows how to title/describe from i18n. Officer
// tickets (code like "officer_1") are NOT in this set — they carry their own
// `prompt`, which the component renders verbatim as the title.
export const KNOWN_CODES = [
  'ic_missing',
  'ic_unreadable',
  // Audit fix 1.2: the words `titleSourceFor` swaps in for an IC PDF that could not be opened (never a server code).
  'ic_pdf_locked',
  'ic_pdf_refused',
  'ic_pdf_busy',
  'earner_ic_pdf_locked',
  'earner_ic_pdf_refused',
  'earner_ic_pdf_busy',
  'nric_mismatch',
  'name_mismatch',
  'address_state_mismatch',
  'results_slip_missing',
  'results_slip_unreadable',
  'results_slip_name_mismatch',
  // Third results route S3a — the higher-results upload's tickets (`higher_results.TICKETS`).
  'higher_results_missing',
  'higher_results_unreadable',
  'higher_results_name_mismatch',
  // #388 (2026-10-27) — Check 2 asks a student submitted before S3a for the higher results she
  // holds ("Please upload your STPM results"; `higher_owed.ASK_CODE`, params.results_kind).
  'higher_results_requested',
  // 2026-11-07 — a degree-bound student who declared NO higher results: enter them (the onboarding
  // results page, `onboardingAskFor`) AND upload the document (`higher_owed.DECLARE_ASK_CODE`).
  'higher_results_declare_requested',
  'academic_missing_subjects',
  // Request #62 — an entered subject the slip does not show (please check, never a block).
  'academic_extra_subjects',
  'academic_grade_mismatch',
  // #71 — the slip's letter AND Malay band agree but differ from the typed grade (a confident,
  // by-eye-unnecessary mismatch → a confirm ticket).
  'academic_grade_band_mismatch',
  'income_proof_missing',
  // Income Check-1 (item 3: earner identity + relationship). The officer-only
  // `income_unverified_needs_interview` is NOT here — it's an interview flag, not a to-do.
  'income_earner_undeclared',
  'earner_ic_missing',
  'earner_ic_unreadable',
  'birth_cert_missing',
  'birth_cert_mismatch',
  // #27 — the relationship doc is the wrong type / cropped (not a usable BC / guardianship letter)
  // → a re-upload request for the full, uncropped document.
  'birth_cert_not_genuine',
  'guardianship_letter_not_genuine',
  // #23 — the right kind of document, but NOTHING could be read off it. A separate code from
  // *_not_genuine on purpose: telling a family with a poor scan that their certificate is not
  // genuine is a different (and wrong) message from asking for a clearer copy.
  'birth_cert_unreadable',
  'guardianship_letter_unreadable',
  'father_patronymic_mismatch',
  'guardianship_letter_missing',
  'str_not_current',
  'str_recipient_mismatch',
  'offer_letter_missing',
  'offer_not_official',
  'offer_unreadable',
  'offer_no_identity',
  'offer_name_mismatch',
  'pathway_undeclared',
  'pathway_confirm',
  // TD-161 — the offer is a different pathway TYPE than declared (STPM → PISMP, #43): a one-tap
  // confirm of the switch (PISMP routes to the profile picker to pin the exact aliran/bidang).
  'pathway_type_switch',
  // Check 2 STEP 2 — AI clarify queries (kind='clarify', source='check2').
  'course_unspecified',
  'sibling_level_unknown',
  'device_status_unknown',
  'transport_cost_unknown',
  // #8 — utility-bill consistency clarify queries (dark until CHECK2_STUDENT_QUERIES_ENABLED).
  'utility_holder_unknown',
  'utility_address_mismatch',
  // Full-household-income completeness (reviewer-query automation S1): a parent's income
  // proof (kind='doc') or their work/status when the slot is blank (kind='clarify').
  'father_income_proof_missing',
  'mother_income_proof_missing',
  // Phase 2C (P2) — proof requests generalised to non-parent roster earners.
  'guardian_income_proof_missing',
  'brother_income_proof_missing',
  'sister_income_proof_missing',
  'father_status_unknown',
  'mother_status_unknown',
  // S2 — stale salary slip (doc) + sibling-in-tertiary funding (clarify).
  'income_doc_stale',
  // H3b — the offer / confirmation letter on file is older than the organisation's window → a
  // soft request for a recent confirmation letter (doc; never blocks).
  'recent_letter_needed',
  'sibling_tertiary_funding',
  // Owner 2026-07-08 — a sibling still in school (clarify) + an informal earner's ask-first
  // "payslip/EPF? rough monthly?" (clarify), so neither shows as a raw code / blank title.
  'sibling_school_detail',
  'informal_income_detail',
  // #117 — a retired/unable parent's pension: ask-first (clarify) then, on a "yes", ask for the
  // statement (doc, reuses the salary_slip slot).
  'pension_amount_unknown',
  'father_pension_proof_missing',
  'mother_pension_proof_missing',
  // #12 — the results slip carries no readable exam YEAR → ask which year they sat SPM (clarify).
  // The rest of that request reads the slip; this is the one case the slip cannot settle.
  'spm_year_unknown',
  // S3 — offer carries no readable reporting date → ask when/where to report (clarify).
  'reporting_date_unknown',
  // Phase 2A — a declared informal income needs a flexible supporting doc (kind='doc').
  'declared_income_evidence_missing',
  // Phase 2B — unemployment detail (clarify) + optional EPF corroboration (doc).
  'unemployment_detail_unknown',
  'unemployment_epf_missing',
  // V4 — the nine promoted human ask-themes (audit §E). Doc-requests:
  'school_leaving_cert_missing',
  'semester_result_missing',
  // STPM CGPA C4 — the STPM results are incomplete (fewer than PA + three) / the co-curriculum score
  // needs confirming. Answered on the onboarding STPM page (`onboardingAskFor`), never typed.
  'stpm_grades_incomplete',
  'stpm_koko_confirm',
  'epf_statement_missing',
  // Per-member EPF requests (replace the memberless epf_statement_missing; tagged to the person).
  'father_epf_missing',
  'mother_epf_missing',
  'guardian_epf_missing',
  'brother_epf_missing',
  'sister_epf_missing',
  // TD-285, owner's F1 ruling (2026-09-29): the STR names nobody whose IC is on file and this
  // member has none — "we cannot judge" is not "stranger", so ask for THEIR IC (tagged doc request).
  'father_ic_for_str_missing',
  'mother_ic_for_str_missing',
  'guardian_ic_for_str_missing',
  'brother_ic_for_str_missing',
  'sister_ic_for_str_missing',
  // …and when that member's IC IS on file but the field needed did not read (review F-C).
  'father_ic_for_str_unreadable',
  'mother_ic_for_str_unreadable',
  'guardian_ic_for_str_unreadable',
  'brother_ic_for_str_unreadable',
  'sister_ic_for_str_unreadable',
  'str_needs_recipient_ic', // TD-409 — post-submission ask for a near-miss STR's IC-number page
  'utility_bill_missing',
  // Owner 2026-07-08 — per-bill utility re-upload (missing / stale / unreadable), replacing the
  // either-or utility_bill_missing.
  'water_bill_recheck',
  'electricity_bill_recheck',
  // V4 — clarifies:
  'deceased_parent_detail',
  'informal_work_detail',
  'household_roster_undercount',
  'household_size_confirm',
  'other_scholarships_followup',
  'high_utility_expense',
  // TD-306 — the same ask when no household income is on file (no "RM {income}" to quote).
  'high_utility_expense_noincome',
  // Owner 2026-07-08 — the STR variant of the point-blank high-usage query.
  'high_utility_expense_str',
  // Post-award payout — the bank-details task. The OPEN state renders via the dedicated
  // BankDetailsTask component (special-cased in ActionCentre), but the RESOLVED state falls
  // through to the generic Done card, so it must be a KNOWN code — otherwise it's mistaken
  // for a free-text officer ticket ("From your reviewer" + a blank title).
  'bank_details_missing',
  // Post-award Vircle eWallet setup. Same shape as the bank task: the OPEN state renders via the
  // dedicated VircleTask component, but the RESOLVED state falls through to the generic Done
  // card, so it must be a KNOWN code or it reads as a blank-titled officer ticket.
  'vircle_setup_pending',
] as const

export type KnownCode = (typeof KNOWN_CODES)[number]

/** True when a ticket was raised by an officer (free-text) rather than the
 *  system. Officer tickets render `prompt` as their title. We treat anything
 *  with source==='officer', OR a code we don't recognise, as officer-style so a
 *  new/unknown system code still shows something useful instead of a raw key. */
export function isOfficerItem(item: Pick<ResolutionItem, 'source' | 'code'>): boolean {
  if (item.source === 'officer') return true
  return !(KNOWN_CODES as readonly string[]).includes(item.code)
}

/** Who raised this task, for the "From …" attribution line.
 *  - 'reviewer'  → a human reviewer raised it (free-text officer tickets)
 *  - 'assistant' → the system / Check-2 "review assistant" raised it (known codes:
 *                  the AI clarify questions, the pathway confirm, and the
 *                  missing-compulsory-document upload requests). */
export function attributionFor(item: Pick<ResolutionItem, 'source' | 'code'>): 'reviewer' | 'assistant' {
  return isOfficerItem(item) ? 'reviewer' : 'assistant'
}

/** The i18n key prefix for a system code's title/desc copy. */
export function i18nKeyFor(code: string): string {
  return `scholarship.actionCentre.item.${code}`
}

/** Audit fix 1.2: why an IC PDF could not be opened (the server's `vision_error`). Every other error is not one of these. */
export type IcPdfCode = 'pdf_password' | 'pdf_gate_refused' | 'pdf_render_busy'
const IC_PDF_WORD: Record<IcPdfCode, string> = { pdf_password: 'locked', pdf_gate_refused: 'refused', pdf_render_busy: 'busy' }
export function icPdfCodeOf(error: string | null | undefined): IcPdfCode | undefined {
  return error && error in IC_PDF_WORD ? (error as IcPdfCode) : undefined
}
/** A document as the student page and the staff page serve it (only the fields the IC reason reads). */
type IcReasonDoc = { id?: number; doc_type: string; household_member?: string; vision_error?: string | null; uploaded_at?: string; superseded_at?: string | null }
function latestLive(docs: ReadonlyArray<IcReasonDoc>, docType: string, member: string): IcReasonDoc | null {
  const live = docs.filter((d) => d.doc_type === docType && !d.superseded_at && (d.household_member || '') === member)
  return live.length === 0 ? null : live.reduce((a, b) => {
    const ta = a.uploaded_at || '', tb = b.uploaded_at || ''
    return tb > ta || (tb === ta && (b.id ?? 0) > (a.id ?? 0)) ? b : a
  })
}
/** The true reason for an IC ticket, read off the live IC document of the person the ticket names (a file fault wins over a busy wait).
 *  A ticket naming two people with different reasons gets the general words; a document with no member never speaks for a named one. */
export function icPdfCodeFor(
  code: string, docs: ReadonlyArray<IcReasonDoc>, params?: Record<string, unknown> | null,
): IcPdfCode | undefined {
  if (code !== 'ic_unreadable' && code !== 'earner_ic_unreadable') return undefined
  const docType = code === 'ic_unreadable' ? 'ic' : 'parent_ic'
  const named = code === 'earner_ic_unreadable' && Array.isArray(params?.members)
    ? (params!.members as unknown[]).filter((m): m is string => typeof m === 'string' && m !== '') : []
  const members = named.length > 0 ? named
    : [...new Set(docs.filter((d) => d.doc_type === docType && !d.superseded_at).map((d) => d.household_member || ''))]
  const found = members.map((m) => icPdfCodeOf(latestLive(docs, docType, m)?.vision_error))
  if (named.length > 0) return found.every((c) => c === found[0]) ? found[0] : undefined
  return found.find((c) => c && c !== 'pdf_render_busy') ?? found.find(Boolean)
}

/**
 * Resolve the display title for a ticket. Officer tickets (and unknown codes)
 * use their own `prompt`; known system codes return the i18n key for the title
 * (the component runs it through `t()` with the ticket params). Returns a
 * discriminated result so the component knows whether to translate or render
 * raw text.
 */
export function titleSourceFor(
  item: Pick<ResolutionItem, 'source' | 'code' | 'prompt'> & Partial<Pick<ResolutionItem, 'params'>>,
  pdfCode?: IcPdfCode,
):
  | { kind: 'raw'; text: string }
  | { kind: 'i18n'; titleKey: string; descKey: string } {
  // The bank-details task has no `item.<code>` copy block (its OPEN card is the dedicated
  // BankDetailsTask component); reuse the bank card's own title so the RESOLVED Done card
  // reads "Add your bank account for payment" (struck-through) instead of a blank line.
  if (item.code === 'bank_details_missing') {
    return {
      kind: 'i18n',
      titleKey: 'scholarship.actionCentre.bank.title',
      descKey: 'scholarship.actionCentre.bank.intro',
    }
  }
  if (isOfficerItem(item)) {
    // An unknown code with no prompt would paint a blank card: use a generic title instead.
    if (!item.prompt) {
      return {
        kind: 'i18n',
        titleKey: 'scholarship.actionCentre.generic.title',
        descKey: 'scholarship.actionCentre.generic.desc',
      }
    }
    return { kind: 'raw', text: item.prompt }
  }
  // 2026-11-07 (app 278): her higher-results document is already on file (the server's
  // `params.doc_on_file`, kept current by every Check-2 sync), so the ask is only to ENTER them.
  const pdfWord = pdfCode && (item.code === 'ic_unreadable' || item.code === 'earner_ic_unreadable')
    ? item.code.replace('_unreadable', `_pdf_${IC_PDF_WORD[pdfCode]}`) : ''
  const base = pdfWord ? i18nKeyFor(pdfWord)
    : item.code === 'higher_results_declare_requested' && item.params?.doc_on_file === true
    ? `${i18nKeyFor(item.code)}.onFile` : i18nKeyFor(item.code)
  return {
    kind: 'i18n',
    titleKey: `${base}.title`,
    descKey: `${base}.desc`,
  }
}

// Where a `confirm`-kind ticket sends the student to fix the underlying fact.
// 'grades'    → the onboarding grades editor (entered subjects/grades — there is no
//               grades surface in /application, so academic fixes deep-link there)
// 'documents' → the Documents tab (identity, income proof, the results SLIP)
// 'story'     → "Your story" (pathway / narrative)
export type ConfirmTarget = 'grades' | 'documents' | 'story'

/**
 * Map a ticket's `fact` to the section a `confirm` ticket should scroll/switch
 * to. Falls back to the Documents tab — most verification facts are document
 * grounded, so it's the safest default.
 */
export function confirmTargetFor(fact: string): ConfirmTarget {
  const f = (fact || '').toLowerCase()
  // The results SLIP is an uploaded document → re-upload it in the Documents tab.
  if (f.includes('slip')) return 'documents'
  // The student's entered subjects/grades live in the onboarding grades editor —
  // there is no grades surface in /application — so academic_* facts go there.
  if (f.includes('academic') || f.includes('grade')) return 'grades'
  if (f.includes('pathway') || f.includes('story') || f.includes('aspiration')) {
    return 'story'
  }
  // identity, income, address, nric, name, etc. all live behind Documents.
  return 'documents'
}

/** The profile-picker href for a pathway hand-off (pathway_undeclared / a PISMP type-switch): carries
 *  the inferred aliran as ?aliran when present, so the profile Aliran/Bidang picker pre-selects the
 *  student's likely school type (TD-161). Falls back to bare /profile with no hint. */
export function profilePickerHref(item: Pick<ResolutionItem, 'params'>): string {
  const hint = typeof item.params?.aliran_hint === 'string' ? item.params.aliran_hint : ''
  // Income S2b (owner item B): `#pathway` opens the profile section holding the picker (useProfileEditor).
  return hint ? `/profile?aliran=${encodeURIComponent(hint)}#pathway` : '/profile#pathway'
}

/** Income S2b (owner item B): the household-size card says "update it on your profile", so it links to
 *  the profile's household (family) section, opened for editing. */
export const HOUSEHOLD_PROFILE_HREF = '/profile#household'

/** STPM CGPA C4: the Check-2 asks a student answers on an ONBOARDING page, not by typing — the page
 *  and the button's i18n key. The card shows that button instead of a reply box; the page's own
 *  save (then "Save & return") closes the ask server-side. null for every other code. */
const ONBOARDING_ASKS: Record<string, { path: string; buttonKey: string }> = {
  stpm_grades_incomplete: { path: '/onboarding/stpm-grades', buttonKey: 'scholarship.actionCentre.addStpmSubjects' },
  stpm_koko_confirm: { path: '/onboarding/stpm-grades', buttonKey: 'scholarship.actionCentre.confirmStpmKoko' },
  // 2026-11-07: a DOC ask with a button too — she picks her qualification on the exam-type page
  // (the same door as the higher-results card's "update results" link); the upload is on the card.
  higher_results_declare_requested: { path: '/onboarding/exam-type', buttonKey: 'scholarship.actionCentre.enterHigherResults' },
}
/** The two higher-results asks the server may raise or keep open after the interview
 *  (`higher_owed.LATE_ASK_STATUSES`): the cockpit's "querying closed" line must not deny them. */
export const LATE_HIGHER_ASKS: ReadonlySet<string> = new Set(['higher_results_requested', 'higher_results_declare_requested'])
export function onboardingAskFor(code: string): { path: string; buttonKey: string } | null {
  return ONBOARDING_ASKS[code] ?? null
}

/** True when the circuit-breaker (Phase 2) escalated this doc-request to a human after repeated
 *  not-usable re-uploads: the loop is stopped, the best copy is kept live, and the student should
 *  see a calm "we're reviewing this" state instead of the upload prompt. Stamped in `params` by
 *  `views._flag_needs_officer_eye`. */
export function needsOfficerEye(item: Pick<ResolutionItem, 'params'>): boolean {
  return item.params?.needs_officer_eye === true
}

/**
 * TD-306 — a ticket's title/description, never with a raw `{placeholder}` in it.
 *
 * `interpolateMessage` (under `t()`) leaves a placeholder it has no value for UNTOUCHED, on purpose:
 * a dozen pages call `t(key).replace('{n}', …)` afterwards and rely on it. A ticket's copy has no
 * second pass, so an unfilled placeholder here would reach the student literally ("RM {income}").
 * So (review F3): a DESCRIPTION with an unfilled placeholder is dropped whole — the card shows its
 * title alone, never a sentence with a hole in it ("you were taking , … for ( at )"). A TITLE
 * with one loses just the placeholder (rare: the member-tagged titles always carry their member).
 * Either warns outside production so the missing param is seen. Filled copy comes back exactly as
 * `t()` gave it. Kept small on purpose: it is on `/scholarship/application`'s first load, which
 * sits on its budget.
 */
export function itemCopy(
  t: (key: string, params?: Record<string, string>) => string,
  src: { titleKey: string; descKey: string },
  params?: Record<string, string>,
): { title: string; desc: string } {
  const title = t(src.titleKey, params)
  const desc = t(src.descKey, params)
  const gap = /\{\w+\}/
  if (gap.test(title + desc) && process.env.NODE_ENV !== 'production') {
    console.warn(`[actionCentre] unfilled placeholder in ${src.titleKey}: ${title} / ${desc}`)
  }
  return { title: title.replace(/\{\w+\}/g, ''), desc: gap.test(desc) ? '' : desc }
}

/** Convert ticket params (string|number values) to the string map `t()` wants. */
export function paramsToStrings(
  params: Record<string, string | number | boolean> | undefined | null,
): Record<string, string> {
  const out: Record<string, string> = {}
  if (!params) return out
  for (const [k, v] of Object.entries(params)) out[k] = String(v)
  return out
}

/**
 * Like `paramsToStrings`, but t-aware so the income reason codes' `members` list
 * (e.g. ['father','brother']) renders as localized, joined labels ("Father, Elder
 * brother") instead of raw codes. Used by both the student Action Centre and the
 * officer verdict tile so a member-tagged income gap reads naturally in en/ms/ta.
 */
export function localiseParams(
  params: Record<string, string | number | boolean | string[]> | undefined | null,
  t: (key: string) => string,
): Record<string, string> {
  const out: Record<string, string> = {}
  if (!params) return out
  for (const [k, v] of Object.entries(params)) {
    if (k === 'members' && Array.isArray(v)) {
      out[k] = v.map((m) => t(`scholarship.docs.income.wizard.member.${m}`)).join(', ')
    } else if ((k === 'declared_pathway' || k === 'offer_pathway') && typeof v === 'string' && v) {
      // TD-161: render the pathway CODE (stpm/pismp/…) as its display label ("STPM"/"PISMP") so the
      // pathway_type_switch card reads naturally; fall back to the raw code for an unmapped value.
      // ⚠ TD-259: this was `t(…) || String(v)`, which NEVER falls back — `t` returns the key
      // itself when it cannot resolve one, and a key is a truthy string. `tOr` knows that.
      out[k] = tOr(t, `scholarship.actionCentre.pathwayName.${v}`, String(v))
    } else if (k === 'results_kind' && typeof v === 'string' && v) {
      // #388: the held kind (stpm/matric/…) as its word, for "Please upload your {kind} results".
      out.kind = tOr(t, `documentsTab.higher.kind.${v}`, String(v))
      out[k] = String(v)
    } else if (k === 'programme' && typeof v === 'string' && params?.offer_pathway === 'pismp') {
      // PISMP: the generic "Program Ijazah…(PISMP)" isn't useful — the letter states the BIDANG. Show
      // the resolved course name (or the raw bidang) so the card names the actual specialisation.
      const cn = typeof params.course_name === 'string' ? params.course_name : ''
      const bd = typeof params.bidang === 'string' ? params.bidang : ''
      out[k] = cn || bd || String(v)
    } else {
      out[k] = String(v)
    }
  }
  return out
}

// Code-health S3 #9: the API refuses an account number with fewer than 5 digits
// (a fat-finger / truncated-OCR fragment must never become a payout target). The
// form mirrors that floor client-side so the student sees WHICH field is wrong
// inline, before the round-trip.
// The FLOOR matches, and since TD-264 (owner ruling 2026-09-19) so does the word
// DIGIT: the api was narrowed to ASCII `0-9`, which is what `\d` means here. A
// digit-LIKE character (a superscript, an Arabic-Indic numeral) is not counted on
// either side, and is not a separate error — it just fails to reach the floor.
// drift-test: halatuju-web/src/lib/__tests__/payoutAccountDrift.test.ts
export function countDigits(s: string): number {
  return (s.match(/\d/g) || []).length
}
