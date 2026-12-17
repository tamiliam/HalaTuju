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
import type { DocChipData } from '@/lib/docChips'
import { incomeActionKey } from '@/lib/incomeStudentChips'
import { servedChips } from './servedChips'

// ── The identity cards (chip Doc 7): the SERVED chips only ──────────────────

const IC = 'scholarship.docs.icCheck.'

/** The i18n key for a student action line on an IC chip. Your own IC is checked against what you entered;
 *  the earner's IC against their income document, so its lines say "their". */
function icActionKey(c: DocChipData, earner: boolean): string {
  const a = c.student_action
  if (a === 'we_check') return IC + 'action.weCheck'
  if (a === 'fix_entry') return IC + 'action.' + (earner ? 'fixProof' : c.key === 'icNo' ? 'fixIc' : 'fixName')
  return IC + 'action.' + (earner ? 'reuploadTheirs' : 'reupload')
}

/** The served IC checklist: the Type chip (only when the card is not genuine), IC No and Name chips (the
 *  field name only), each amber / red one with the line saying what the student does next; the Address
 *  plain (a MyKad address is often old, so it is never checked); then the served note (not a real MyKad,
 *  or a sample copy). `doc_chips_identity` decides every state and action; this draws them in order. */
function IdentityRows({ doc, t, value, earner }: { doc: ApplicantDocument; t: (key: string) => string
  value: Record<string, string | undefined>; earner: boolean }) {
  const chips = servedChips(doc)
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const notes = chips.filter((c) => c.kind === 'note')
  const plain = capped ? [] : chips.filter((c) => c.kind === 'plain' && (c.value ?? value[c.key]))
  if (!chips.some((c) => c.kind === 'fact') && !plain.length && !notes.length) return null
  return (
    <>
      <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
        {chipRows(chips, t, value, (c) => icActionKey(c, earner), IC)}
        {plain.map((c) => <div key={c.key}>{row(t(c.label ?? IC + c.key), String(c.value ?? value[c.key]))}</div>)}
      </div>
      {notes.map((c, i) => <NoteBox key={`${c.key}-${i}`} text={t(c.label ?? '')} />)}
    </>
  )
}

const nricOf = (v: unknown) => (typeof v === 'string' && v ? formatNric(v) : '')

/** Your own IC (chip Doc 7): IC No and Name are checked against what you entered. */
export function ICChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  if (!doc.vision_run_at) return null
  const value = { icNo: nricOf(doc.vision_nric), name: doc.vision_name, address: doc.vision_address }
  return <IdentityRows doc={doc} t={t} value={value} earner={false} />
}

/** The earner's IC (chip Doc 7): IC No and Name are checked against that person's income document (the STR or
 *  the payslip): green when they match, grey when they disagree (the income document shows the red) or when there
 *  is no income document yet, amber
 *  when the card could not be read or looks like another family member's card. */
export function IncomeIcChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.income_ic_check
  if (!chk || !doc.vision_run_at) return null
  const value = { icNo: nricOf(chk.nric), name: chk.name, address: chk.address }
  return <IdentityRows doc={doc} t={t} value={value} earner />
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

/** Chip Sprints 2-5: ONE drawing of the served fact chips as checklist rows, in
 *  order: the field name, the value read (none on the Type or under a red Type), the chip, and the action
 *  line on an amber / red one. No per-type rule here. A value the chip itself carries (chip S7: only the
 *  offer's Reporting date) is the one the server chose to show, so it is drawn as served, red Type or not. */
export function chipRows(chips: DocChipData[], t: (key: string) => string, value: Record<string, string | undefined>,
  actionKey: (c: DocChipData) => string, prefix = '', greyKey?: (c: DocChipData) => string | undefined): ReactNode[] {
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  return chips.filter((c) => c.kind === 'fact').map((c) => {
    const label = t(c.label ?? prefix + c.key)
    const val = c.value !== undefined && c.value !== null ? String(c.value) : c.key === 'type' || capped ? undefined : value[c.key]
    const grey = c.state === 'grey' && greyKey ? greyKey(c) : undefined
    return <div key={c.key}>{row(label, val,
      <DocChip state={c.state}>{label}</DocChip>, c.student_action !== 'none'
        ? <p className="pb-0.5 text-[11px] text-ground-600" data-chip-action={c.student_action}>{t(actionKey(c))}</p>
        : grey ? <p className="pb-0.5 text-[11px] text-ground-500" data-chip-note>{t(grey)}</p> : null)}</div>
  })
}

/** Member-tagged salary slip / EPF checklist (Check-1 Income), chip Sprint 3 (owner 2026-11-28): Type,
 *  Name, IC No and the slip's Date chips (the field name only), each amber / red one with the line saying
 *  what the student does next; then the other values the document read, plain. Name and IC No are
 *  checked against the IC the student uploaded for that SAME member, never against the student. The
 *  officer sees the same colours. */
export function IncomeProofChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.income_proof_check
  if (!chk) return null
  const all = servedChips(doc)
  const value: Record<string, string | undefined> = {
    name: chk.name ?? '', icNo: typeof chk.nric === 'string' && chk.nric ? formatNric(chk.nric) : '',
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

/** The i18n key for a student action line on a bill chip. Only the Address asks for a fix: a bill in another
 *  person's name is fine and asks nothing (owner, request #1219, TD-1458). */
function billActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return 'scholarship.docs.utilityCheck.action.fixAddress'
  return `scholarship.docs.utilityCheck.action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}

/** The grey line under a bill chip: only a bill in another person's name says so, neutrally (TD-1458). */
function billGreyKey(c: DocChipData): string | undefined {
  return c.key === 'name' && c.reason === 'unrelated' ? 'scholarship.docs.utilityCheck.otherName' : undefined
}

/** Utility bill checklist (Check-1 Income), chip Sprint 2 (owner 2026-11-28): Type, Name, Address and
 *  Date chips (the field name only; colour and symbol carry the state), each amber / red one with the
 *  line saying what the student does next; then the monthly charge as a plain value. The officer sees
 *  the same colours. */
export function UtilityChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.utility_check
  if (!chk) return null
  const chips = servedChips(doc)
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(chips, t, { address: chk.address }, billActionKey, 'scholarship.docs.utilityCheck.', billGreyKey)}
      {chk.monthly_bill?.trim() && !capped ? row(t('scholarship.docs.utilityCheck.monthlyBill'), chk.monthly_bill.trim()) : null}
    </div>
  )
}

/** Shared honest genuineness note for the standardised supporting documents (STR / results
 *  slip / BC / EPF) — verification-assurance Sprint 2. Shows an amber "this doesn't look like
 *  a genuine document" note when the fingerprint is low-confidence or wrong-type. Never blocks;
 *  re-upload via the card's existing controls. (Both ICs draw their served notes in their own checklists.) */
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
  // chip Doc 7 (review r1): a READ earner's IC with served chips draws its served note in its own checklist,
  // never this one too (one note per card); a card not read yet keeps this note
  if (doc.doc_type === 'parent_ic' && doc.vision_run_at && servedChips(doc).length > 0) return null
  return <NoteBox text={t(genuinenessNoteKey(doc.authenticity?.doc_seen, doc.doc_type, s))} />
}

export function NoteBox({ text }: { text: string }) {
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
/** The i18n key for a student action line on an STR chip. */
function strActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return I + (c.key === 'icNo' ? 'fixIc' : 'fixName')
  if (a === 'we_check') return I + 'weCheck'
  if (a === 'add_doc') return S + 'action.' + (c.key === 'status' ? 'salary' : 'thisYear')
  return S + 'action.' + (c.key === 'type' || c.reason?.startsWith('not_') ? 'uploadStr' : 'reupload')
}

/** STR checklist (Check-1 Income), chip Sprint 4 (owner 2026-11-29): Type (only when the page is not
 *  genuine), Name, IC No (only when a number was read), Status and Year chips, the field name only, each
 *  amber / red one with the line saying what the student does next. Name and IC No are checked against
 *  the STR earner's IC. The officer sees the same colours. */
export function StrChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.str_check
  if (!chk) return null
  const value: Record<string, string | undefined> = {
    recipient: chk.name ?? '', icNo: typeof chk.nric === 'string' && chk.nric ? formatNric(chk.nric) : '', status: chk.status ?? '', year: chk.year ?? '',
  }
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chipRows(servedChips(doc), t, value, strActionKey, S)}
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
  return relBox(chipRows(servedChips(doc), t, value, relActionKey, R))
}

/** Guardianship-letter checklist (chip S6): Guardian (vs the guardian's IC) and Ward (vs you); no Type chip. */
export function GuardianshipChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.guardianship_check
  if (!chk) return null
  const value: Record<string, string | undefined> = {
    guardian: [chk.guardian_name, chk.guardian_nric].filter(Boolean).join(' · '), ward: chk.ward_name,
  }
  return relBox(chipRows(servedChips(doc), t, value, relActionKey, R))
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
  const semesterRead = doc.semester_check?.cgpa_status !== undefined
  // Web review r1: an api from before S5 serves the slip's badge words (`slipCheck.status.*`, deleted in
  // Phase C) as labels; drop those so chipRows draws the field name (`P + key`), as the new api does.
  // A wrong semester document: the api serves the one ask on the red Type row and none on the capped Name /
  // IC No rows (`doc_chips_academic.student_action`); this draws what it serves, label and action alike.
  const chips = (doc.chips ?? []).map((c) => (c.label?.includes('status.') ? { ...c, label: undefined } : c))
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