'use client'

/**
 * THE PER-DOCUMENT CHECKLISTS a student reads under an upload card — identity, the income
 * evidence, the utility bill, the STR, the relationship documents and the results slip.
 *
 * ⚠ MOVED OUT OF `ScholarshipDocuments.tsx` WHOLE at code health H14, and nothing else happened
 * to them. Every one is `(doc, t) => JSX` with no state of its own, which is why they were the
 * first thing to leave a 1,914-line file. The component that draws the card around them is
 * `./cards.tsx`; the tab itself is still `../ScholarshipDocuments.tsx`.
 */
import type { ReactNode } from 'react'
import type { ApplicantDocument } from '@/lib/api'
import { formatNric } from '@/lib/scholarship'
import { DocChip } from '@/components/DocChip'
import { kindToState, servedChip, type ChipState, type DocChipData } from '@/lib/docChips'
import { factStatus, strFact } from '@/lib/cockpitDocFacts'
import { incomeActionKey, incomeProofChips } from '@/lib/incomeStudentChips'
import { relationshipChips } from '@/lib/relationshipChips'

// ── Vision OCR chip (S13 — soft signal under the IC upload) ──────────────

export type ICCheckKind = 'match' | 'partial' | 'mismatch' | 'unreadable' | 'none'

function icVerdictKind(verdict: string): ICCheckKind {
  if (verdict === 'match') return 'match'
  if (verdict === 'partial') return 'partial'
  if (verdict === 'mismatch') return 'mismatch'
  if (verdict === 'unreadable') return 'unreadable'
  return 'none'
}

/** Per-item IC checklist (replaces the old single chip): IC No / Name / Address, each
 *  with the value Vision READ and its status — so the student sees what PASSED too.
 *  Address is a SOFT data point: the MyKad address is often outdated and there are other
 *  sources, so it is NEVER a hard "mismatch"/blocker — just shown for reference. Cikgu
 *  Gopal (rendered below) gives the detailed "what to do" only when there's a real problem. */
export function ICChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  if (!doc.vision_run_at) return null

  // The SERVED chip (state + word) when the payload has one for this row; else today's rule (fallback).
  const badge = (kind: ICCheckKind, key: string) => {
    const sc = servedChip(doc, key)
    return (
      <DocChip spoken={false} state={sc ? sc.state : kindToState(kind)}>
        {sc?.label ? t(sc.label) : t(`scholarship.docs.icCheck.${kind}`)}
      </DocChip>
    )
  }

  const row = (label: string, value: string, right: ReactNode) => (
    <div className="flex items-start justify-between gap-2 py-1.5">
      <p className="min-w-0 text-xs text-ground-700">
        <span className="font-medium text-ground-600">{label}: </span>
        <span className="break-words">{value || '—'}</span>
      </p>
      {right}
    </div>
  )

  // Genuineness fingerprint (verification-assurance): when the card doesn't look like a
  // real MyKad photo, an honest amber note — the matched name/IC stay green (they DID
  // match what was typed), but we don't pretend the document is verified. Never blocks;
  // the existing "Replace" link is the re-upload path.
  const suspect = !!doc.authenticity?.status && doc.authenticity.status !== 'genuine'  // canonical: suspect / not_<type>

  return (
    <>
      <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
        {row(t('scholarship.docs.icCheck.icNo'), formatNric(doc.vision_nric || ''), badge(icVerdictKind(doc.vision_nric_verdict), 'icNo'))}
        {row(t('scholarship.docs.icCheck.name'), doc.vision_name, badge(icVerdictKind(doc.vision_name_verdict), 'name'))}
        {doc.vision_address
          ? row(
              t('scholarship.docs.icCheck.address'),
              doc.vision_address,
              null,
            )
          : null}
      </div>
      {suspect && (
        <div className="mt-2 flex items-start gap-2 rounded-xl border border-caution-200 bg-caution-50 px-3 py-2.5">
          <svg className="mt-0.5 h-4 w-4 shrink-0 text-caution-700" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24" aria-hidden>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
          </svg>
          <p className="text-xs text-caution-800">{t(doc.authenticity?.doc_seen === 'sample_document' ? 'scholarship.docs.genuineness.sampleDoc' : 'scholarship.docs.icCheck.notGenuine')}</p>
        </div>
      )}
    </>
  )
}

/** Income earner IC checklist (Check-1 Income) — the SAME standard as the Identity IC
 *  card (IC No / Name / Address, each with the value Vision READ), but the verdict is the
 *  RELATIONSHIP, not an identity match against the student: the NRIC is the EARNER's, so it
 *  is shown for reference only; the Name carries a "links to your family" / "doesn't match"
 *  badge (father/brother/sister via the shared patronymic, mother via birth cert, guardian
 *  via letter). Cikgu Gopal (below) gives the "what to do" only on a real mismatch. */
export function IncomeIcChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string, vars?: Record<string, string>) => string }) {
  const chk = doc.income_ic_check
  if (!chk || !doc.vision_run_at) return null

  // The point of the earner IC is to MATCH the cluster's income proof (STR / salary slip).
  // Show that cross-check: green "Matches the STR document", red on a clash, neutral "from
  // their IC" before any proof exists. (The relationship to the student lives on the birth
  // certificate now, voiced by Cikgu Gopal — not on this card.)
  const proofDoc = chk.proof_kind ? t(`scholarship.docs.type.${chk.proof_kind}`) : ''
  const matchTag = (status?: string) => {
    const kind = status === 'match' ? 'match' : status === 'mismatch' ? 'mismatch' : 'none'
    // TD-742 (ruling 3): a truly wrong card stays red for the student, said against the birth
    // certificate (the card's anchor), and owning that the number may just be misread.
    const label =
      status === 'mismatch' && chk.display_wrong_card
        ? t('scholarship.docs.incomeIcCheck.wrongCard')
      : status === 'match' && proofDoc
        ? t('scholarship.docs.incomeIcCheck.matchesProof', { doc: proofDoc })
        : status === 'mismatch' && proofDoc
          ? t('scholarship.docs.incomeIcCheck.proofMismatch', { doc: proofDoc })
          : t('scholarship.docs.icCheck.fromTheirIc')
    return (
      <DocChip spoken={false} state={kindToState(kind)}>
        {label}
      </DocChip>
    )
  }
  const row = (label: string, value: string, right?: ReactNode) => (
    <div className="flex items-start justify-between gap-2 py-1.5">
      <p className="min-w-0 text-xs text-ground-700">
        <span className="font-medium text-ground-600">{label}: </span>
        <span className="break-words">{value || '—'}</span>
      </p>
      {right}
    </div>
  )

  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {/* TD-742 (ruling 3): the served display words first; a clash with the proof shows on the proof. */}
      {chk.nric ? row(t('scholarship.docs.icCheck.icNo'), formatNric(chk.nric),
        matchTag(chk.display_proof_nric_status ?? chk.proof_nric_status)) : null}
      {row(t('scholarship.docs.icCheck.name'), chk.name, matchTag(chk.display_proof_name_status ?? chk.proof_name_status))}
      {chk.address ? row(t('scholarship.docs.icCheck.address'), chk.address) : null}
    </div>
  )
}

/** One checklist row: the field name, the value read (none on a Type or capped row), the chip, and the
 *  action line under it (the income, bill and STR checklists). */
function row(label: string, val: string | undefined, right?: ReactNode, below?: ReactNode) {
  return (
    <div className="py-1.5">
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 text-xs text-ground-700">
          <span className="font-medium text-ground-600">{label}: </span>
          {val !== undefined ? <span className="break-words">{val || '—'}</span> : null}
        </p>
        {right}
      </div>
      {below}
    </div>
  )
}

/** Chip Sprints 2-5: ONE drawing of the fact chips (served, or a type's fallback) as checklist rows, in
 *  order: the field name, the value read (none on the Type or under a red Type), the chip, and the action
 *  line on an amber / red one. No per-type rule here. */
function chipRows(chips: DocChipData[], t: (key: string) => string, value: Record<string, string | undefined>,
  actionKey: (c: DocChipData) => string, prefix = ''): ReactNode[] {
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  return chips.filter((c) => c.kind === 'fact').map((c) => {
    const label = t(c.label ?? prefix + c.key)
    return <div key={c.key}>{row(label, c.key === 'type' || capped ? undefined : value[c.key],
      <DocChip state={c.state}>{label}</DocChip>, c.student_action !== 'none'
        ? <p className="pb-0.5 text-[11px] text-ground-600" data-chip-action={c.student_action}>{t(actionKey(c))}</p>
        : null)}</div>
  })
}

/** Member-tagged salary slip / EPF checklist (Check-1 Income), chip Sprint 3 (owner 2026-11-28): Type,
 *  Name, IC No and the slip's Date chips (the field name only), each amber / red one with the line saying
 *  what the student does next; then the other values the document read, plain. Name and IC No are
 *  checked against the IC the student uploaded for that SAME member, never against the student. The
 *  officer sees the same colours. The fallback rules live in `@/lib/incomeChecks`. */
export function IncomeProofChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.income_proof_check
  if (!chk) return null
  const all = incomeProofChips(doc, factStatus)
  const value: Record<string, string | undefined> = {
    name: chk.name ?? '', icNo: chk.nric ? formatNric(chk.nric) : '',
    date: (chk.points || []).find((p) => p.key === 'period')?.value ?? '',
  }
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(all, t, value, incomeActionKey, 'scholarship.docs.incomeProofCheck.')}
      {all.filter((c) => c.kind === 'plain').map((c, i) => (
        <div key={`${c.key}-${i}`}>{row(t(c.label ?? `scholarship.docs.incomeProofCheck.${c.key}`), String(c.value ?? ''))}</div>
      ))}
    </div>
  )
}

const BILL_ADDRESS: Record<string, ChipState> = { found: 'green', mismatch: 'red', unconfirmed: 'amber', unreadable: 'amber', not_found: 'amber' }
const BILL_DATE: Record<string, ChipState> = { current: 'green', ageing: 'amber', stale: 'red' }
const CHIP_STATUS: Record<ChipState, DocChipData['status']> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }

/** What the student does about an amber / red bill chip (owner table, chip Sprint 2). */
function billAction(key: string, state: ChipState, reason: string, capped: boolean): DocChipData['student_action'] {
  if (state !== 'amber' && state !== 'red') return 'none'
  if (key === 'type' || capped) return 'reupload'
  if (key === 'date') return reason === 'unknown' ? 'reupload' : 'add_doc'
  if (state === 'red') return 'fix_entry'           // name or address
  return 'we_check'
}

/** The bill's chips: the served ones, or (an old payload) the same rules as `doc_chips_student._utility_bill`. */
export function utilityBillChips(doc: ApplicantDocument): DocChipData[] {
  if (doc.chips?.length) return doc.chips
  const chk = doc.utility_check
  if (!chk) return []
  const s: string | undefined = doc.authenticity?.status
  const type: ChipState | null = !s || s === 'genuine' || s === 'likely_genuine' ? null
    : s === 'final_owed' ? 'grey' : typeof s === 'string' && s.startsWith('not_') ? 'red' : 'amber'
  const cap = type === 'red'
  const make = (key: string, state: ChipState, reason: string): DocChipData => ({
    key, status: CHIP_STATUS[state], state, student_action: billAction(key, state, reason, cap), reason,
    kind: 'fact', label: `scholarship.docs.utilityCheck.${key}`,
  })
  const date = typeof chk.current_status === 'string' && BILL_DATE[chk.current_status] ? chk.current_status : 'unknown'
  const facts: [string, ChipState, string][] = [
    chk.name_note === 'unrelated' ? ['name', 'red', 'unrelated']
      : typeof chk.name === 'string' && chk.name.trim() ? ['name', 'green', 'family'] : ['name', 'grey', 'no_name'],
    ['address', BILL_ADDRESS[chk.address_status] ?? 'grey', chk.address_status ?? ''],
    ['date', BILL_DATE[date] ?? 'amber', date],
  ]
  const out = type ? [make('type', type, String(s))] : []
  for (const [key, state, reason] of facts) out.push(cap ? make(key, 'red', String(s)) : make(key, state, reason))
  return out
}

/** The i18n key for a student action line on a bill chip. */
function billActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return `scholarship.docs.utilityCheck.action.${c.key === 'name' ? 'fixName' : 'fixAddress'}`
  return `scholarship.docs.utilityCheck.action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}

/** Utility bill checklist (Check-1 Income), chip Sprint 2 (owner 2026-11-28): Type, Name, Address and
 *  Date chips (the field name only; colour and symbol carry the state), each amber / red one with the
 *  line saying what the student does next; then the monthly charge as a plain value. The officer sees
 *  the same colours. */
export function UtilityChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.utility_check
  if (!chk) return null
  const chips = utilityBillChips(doc)
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(chips, t, { address: chk.address }, billActionKey, 'scholarship.docs.utilityCheck.')}
      {chk.monthly_bill?.trim() && !capped ? row(t('scholarship.docs.utilityCheck.monthlyBill'), chk.monthly_bill.trim()) : null}
    </div>
  )
}

/** Shared honest genuineness note for the standardised supporting documents (STR / results
 *  slip / BC / EPF) — verification-assurance Sprint 2. Shows an amber "this doesn't look like
 *  a genuine document" note when the fingerprint is low-confidence or wrong-type. Never blocks;
 *  re-upload via the card's existing controls. (The IC has its own note in ICChecklist.) */
/** What the higher-results check says a page IS when the owner ruled it does not count (2026-10-29,
 *  `genuineness/matric_poly_doc.py`, served as `final_owed`): a NON-FINAL page — a semester result
 *  slip, a polytechnic's student portal, a transcript printing an in-progress status — asks for the
 *  final academic transcript ("only the final version counts"); a Matriculation offer letter is not
 *  a results document. */
const NOT_FINAL = new Set(['matric_result_slip', 'poly_result_slip', 'poly_portal_page',
  'matric_transcript_not_final', 'poly_transcript_not_final'])
const NOT_RESULTS = new Set(['matric_offer_letter'])

export function genuinenessNoteKey(docSeen: string | undefined, docType = '', status = ''): string {
  // H9: a stamped SAMPLE was uploaded. Said first: it holds for every type, an offer letter included.
  if (docSeen === 'sample_document') return 'scholarship.docs.genuineness.sampleDoc'
  // Offer exact-read S6 (owner rulings 2026-11-01): a SUSPECT offer is "not an offer letter — upload
  // yours if you have it", never a blocker; a not_offer_letter one is a fail (it does block).
  if (docType === 'offer_letter') {
    return status.startsWith('not_') ? 'scholarship.docs.genuineness.offerNotOffer' : 'scholarship.docs.genuineness.offerSuspect'
  }
  if (docSeen && NOT_FINAL.has(docSeen)) return 'scholarship.docs.genuineness.askFinal'
  if (docSeen && NOT_RESULTS.has(docSeen)) return 'scholarship.docs.genuineness.notResults'
  return 'scholarship.docs.genuineness.note'
}

export function GenuinenessNote({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const s = doc.authenticity?.status
  if (!s || s === 'genuine') return null   // show for any non-genuine canonical status (suspect / not_<type>)
  return <NoteBox text={t(genuinenessNoteKey(doc.authenticity?.doc_seen, doc.doc_type, s))} />
}

function NoteBox({ text }: { text: string }) {
  return (
    <div className="mt-2 flex items-start gap-2 rounded-xl border border-caution-200 bg-caution-50 px-3 py-2.5">
      <svg className="mt-0.5 h-4 w-4 shrink-0 text-caution-700" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24" aria-hidden>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
      </svg>
      <p className="text-xs text-caution-800">{text}</p>
    </div>
  )
}

const S = 'scholarship.docs.strCheck.'
const I = 'scholarship.docs.incomeProofCheck.action.'
const STATE: Record<DocChipData['status'], ChipState> = { verified: 'green', partial: 'amber', not: 'red', unknown: 'grey' }

/** What the student does about an amber / red STR chip (owner table, chip Sprint 4). */
function strAction(key: string, state: ChipState, reason: string, capped: boolean): DocChipData['student_action'] {
  if (state !== 'amber' && state !== 'red') return 'none'
  if (key === 'type' || (capped && key !== 'year')) return 'reupload'
  if (key === 'status') return state === 'red' ? 'add_doc' : 'reupload'
  if (key === 'year') return reason === 'unreadable' ? 'reupload' : 'add_doc'
  return state === 'red' ? 'fix_entry' : 'we_check'
}

/** The STR's chips: the served ones, or (an old payload) the same rules as `doc_chips_student._str_checklist`. */
export function strChips(doc: ApplicantDocument): DocChipData[] {
  if (doc.chips?.length) return doc.chips
  const c = doc.str_check
  if (!c) return []
  const s: string | undefined = doc.authenticity?.status
  const type: ChipState | null = !s || s === 'genuine' || s === 'likely_genuine' ? null
    : s === 'final_owed' ? 'grey' : typeof s === 'string' && s.startsWith('not_') ? 'red' : 'amber'
  const cap = type === 'red'
  const make = (key: string, status: DocChipData['status'], why: unknown, capped = false): DocChipData => {
    const reason = String(why ?? '')
    return { key, status, state: STATE[status], student_action: strAction(key, STATE[status], reason, capped), reason,
      kind: 'fact', label: S + key }
  }
  const ns = c.display_name_status ?? c.name_status
  const nr = c.display_nric_status ?? c.nric_status
  const rows: [string, DocChipData['status'], unknown][] = [['recipient', factStatus(ns), ns]]
  if (typeof c.nric === 'string' && c.nric.trim()) rows.push(['icNo', factStatus(nr), nr])
  rows.push(['status', strFact('status', c.current_status), c.current_status],
    ['year', strFact('year', c.current_status), c.current_status])
  return [...(type ? [make('type', CHIP_STATUS[type], s)] : []),
    ...rows.map(([k, st, why]) => (cap && k !== 'year' ? make(k, 'not', s, true) : make(k, st, why, cap)))]
}

/** The i18n key for a student action line on an STR chip. */
function strActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return I + (c.key === 'icNo' ? 'fixIc' : 'fixName')
  if (a === 'we_check') return I + 'weCheck'
  if (a === 'add_doc') return S + 'action.' + (c.key === 'status' ? 'salary' : 'thisYear')
  return S + 'action.' + (c.key === 'type' || c.reason.startsWith('not_') ? 'uploadStr' : 'reupload')
}

/** STR checklist (Check-1 Income), chip Sprint 4 (owner 2026-11-29): Type (only when the page is not
 *  genuine), Name, IC No (only when a number was read), Status and Year chips, the field name only, each
 *  amber / red one with the line saying what the student does next. Name and IC No are checked against
 *  the STR earner's IC. The officer sees the same colours. */
export function StrChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.str_check
  if (!chk) return null
  const value: Record<string, string | undefined> = {
    recipient: chk.name ?? '', icNo: chk.nric ? formatNric(chk.nric) : '', status: chk.status ?? '', year: chk.year ?? '',
  }
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(strChips(doc), t, value, strActionKey, S)}
    </div>
  )
}

// ── Relationship-proof checklists (Check-1 Income): birth cert + guardianship ──


const R = 'scholarship.docs.relCheck.'

/** The i18n key for a student action line on a relationship chip. */
function relActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return R + 'action.fixEntry'
  if (a === 'we_check') return I + 'weCheck'
  // a wrong type (the Type chip and the name chips it caps) asks for the birth certificate itself; unreadable stays generic
  return c.key === 'type' || c.reason?.startsWith('not_') ? R + 'action.reuploadBc' : R + 'action.reupload'
}

function relBox(rows: ReactNode[]): ReactNode {
  return <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">{rows}</div>
}

/** Birth-certificate checklist (chip S6): Type (only when the page is not genuine), Child, Mother, Father,
 *  the field name only, each amber / red chip with the line saying what the student does next. Child is
 *  checked against you, Mother against her IC, Father against your IC's family name (grey when none is named). */
export function BcChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.bc_check
  if (!chk) return null
  const value: Record<string, string | undefined> = {
    child: chk.child_name, mother: [chk.mother_name, chk.mother_nric].filter(Boolean).join(' · '), father: chk.father_name,
  }
  return relBox(chipRows(relationshipChips(doc, factStatus, R), t, value, relActionKey, R))
}

/** Guardianship-letter checklist (chip S6): Guardian (vs the guardian's IC) and Ward (vs you); no Type chip. */
export function GuardianshipChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.guardianship_check
  if (!chk) return null
  const value: Record<string, string | undefined> = {
    guardian: [chk.guardian_name, chk.guardian_nric].filter(Boolean).join(' · '), ward: chk.ward_name,
  }
  return relBox(chipRows(relationshipChips(doc, factStatus, R), t, value, relActionKey, R))
}

// ── The four academic documents (chip Sprint 5): the SERVED chips only ──────
// Results slip, higher results, semester result, school-leaving certificate. The server's
// `doc_chips_academic` decides every state and action; this draws them in order (`chipRows`), then the
// plain values and the served notes. A payload with no chips draws nothing here (the fallback rules were
// deleted in Sprint 5 Phase C; the plan deletes every fallback in Sprint 9).

// The web's own slip words (actions, value text) live in the lazy `documentsTab` slice: in
// `scholarship.*` they rode /scholarship/application's first load. Served labels stay in `scholarship.docs`.
const A = 'documentsTab.slip.action.'
const ACADEMIC_LABEL: Record<string, string> = {
  results_slip: 'scholarship.docs.slipCheck.', higher_results: 'scholarship.docs.slipCheck.',
  semester_result: 'scholarship.docs.semesterCheck.', school_leaving_cert: 'scholarship.docs.schoolLeavingCheck.',
}
export const ACADEMIC_TYPES = Object.keys(ACADEMIC_LABEL)

/** The i18n key for a student action line on an academic chip. Semester method (study 3.5): the words follow the
 *  REASON where the table gives one (`not_on_page` and `unreadable` share the action `reupload`). A read by the
 *  semester reader (it serves `cgpa_status`) says "a clearer copy of the whole slip" for `unreadable`; an old
 *  read keeps today's words. */
function academicActionKey(c: DocChipData, semesterRead = false): string {
  const a = c.student_action
  if (a === 'reupload' && c.reason === 'not_semester_result') return A + 'notSemester'
  if (a === 'reupload' && c.reason === 'not_on_page') return A + 'notOnPage'
  if (a === 'reupload' && c.reason === 'unreadable' && semesterRead) return A + 'reuploadWhole'
  return a === 'fix_entry' ? A + 'fixEntry' : a === 'add_doc' ? A + 'addDoc' : I + (a === 'we_check' ? 'weCheck' : 'reupload')
}

/** The values read beside the slip's chips (never on the Type or under a red Type). */
function academicValues(doc: ApplicantDocument, t: (key: string) => string): Record<string, string | undefined> {
  const s = doc.academic_check
  if (s) {
    const L = 'documentsTab.slip.'
    const extra = s.extra || []   // request #62: entered, but the slip does not show it (server's list)
    return {
      name: s.candidate_name ?? '',
      subjects: s.subjects === 'match' ? t(L + 'allEntered') : [
        s.missing?.length ? `${t(L + 'missing')}: ${s.missing.join(', ')}` : '',
        extra.length ? `${t(L + 'notOnSlip')}: ${extra.join(', ')}` : ''].filter(Boolean).join('; '),
      results: s.results === 'match' ? t(L + 'allMatch')
        : s.results === 'mismatch' ? (s.mismatched || []).map((m) => `${m.subject} (${t(L + 'youTyped')} ${m.typed}, ${t(L + 'slipSays')} ${m.slip})`).join('; ')
          : s.results === 'uncertain' ? `${t(L + 'uncertainNote')}: ${(s.uncertain || []).map((m) => m.subject).join(', ')}` : '',
      exam: s.exam || s.exam_year,
    }
  }
  // A semester slip that prints no CGPA by design (study 3.5): grey CGPA, "Not on this slip"; nothing is asked.
  if (doc.semester_check?.cgpa_status === 'not_printed') return { cgpa: t('documentsTab.slip.cgpaNotOnSlip') }
  return {}   // the leaving card shows only the served plain values (its check is not sent)
}

export function AcademicChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const P = ACADEMIC_LABEL[doc.doc_type] ?? ''
  // Web review r1: an api from before S5 serves the slip's badge words (`slipCheck.status.*`, deleted in
  // Phase C) as labels; drop those so chipRows draws the field name (`P + key`), as the new api does.
  const semesterRead = doc.semester_check?.cgpa_status !== undefined
  const chips = (doc.chips ?? []).map((c) => {
    if (c.label?.includes('status.')) return { ...c, label: undefined }
    // A wrong semester document: the red Type row carries the one ask; the capped Name / IC No rows do not repeat it.
    if (doc.doc_type === 'semester_result' && c.reason === 'not_semester_result') {
      return c.key === 'type' ? { ...c, label: 'documentsTab.slip.type' } : { ...c, student_action: 'none' as const }
    }
    return c
  })
  const value = academicValues(doc, t)
  const rows = [...chipRows(chips, t, value, (c) => academicActionKey(c, semesterRead), P),
    ...chips.filter((c) => c.kind === 'plain' && (c.value ?? value[c.key])).map((c) => (
      <div key={c.key}>{row(t(P + c.key), String(c.value ?? value[c.key]))}</div>))]
  return (
    <>
      {rows.length ? <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">{rows}</div> : null}
      {chips.filter((c) => c.kind === 'note').map((c) => <NoteBox key={c.key} text={t(c.label ?? '')} />)}
    </>
  )
}