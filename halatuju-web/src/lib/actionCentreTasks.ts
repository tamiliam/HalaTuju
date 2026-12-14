/**
 * Pure logic only the student's Action Centre uses: the order and sections of the tasks, the progress
 * bar, why we ask, and where a card sends her. Moved out of `./actionCentre` unchanged (first-load
 * trim, 14 Dec 2026), so the staff case page, which needs only a ticket's words, does not load it.
 */

import type { ResolutionItem, ApplicantDocument } from '@/lib/api'
import { isOfficerItem, isUseful } from './actionCentre'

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

/** Who raised this task, for the "From …" attribution line.
 *  - 'reviewer'  → a human reviewer raised it (free-text officer tickets)
 *  - 'assistant' → the system / Check-2 "review assistant" raised it (known codes:
 *                  the AI clarify questions, the pathway confirm, and the
 *                  missing-compulsory-document upload requests). */
export function attributionFor(item: Pick<ResolutionItem, 'source' | 'code'>): 'reviewer' | 'assistant' {
  return isOfficerItem(item) ? 'reviewer' : 'assistant'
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
