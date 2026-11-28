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
import { factStatus } from '@/lib/cockpitDocFacts'
import { incomeActionKey, incomeProofChips } from '@/lib/incomeStudentChips'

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

/** TD-742 linkage Phase 1 (owner ruling 25 Nov 2026): the words a served `display_*` link row can
 *  carry beyond match / mismatch / no_ref. 'not_read' = this document's own value was blank or not
 *  a name (a ':' or a label word), so nothing was compared: grey "Not read", never a green tick and
 *  never a fault. The amber 'check_*' words reuse the birth certificate's labels. null = not one. */
function displayPill(status: string, t: (key: string) => string): { kind: ICCheckKind; label: string } | null {
  if (status === 'not_read') return { kind: 'none', label: t('scholarship.docs.incomeProofCheck.notRead') }
  if (status === 'check_name') return { kind: 'partial', label: t('scholarship.docs.relCheck.checkName') }
  // chip Sprint 3: 'close' (a near-match name) reads like check_name, amber.
  if (status === 'close') return { kind: 'partial', label: t('scholarship.docs.relCheck.checkName') }
  if (status === 'check_near') return { kind: 'partial', label: t('scholarship.docs.relCheck.checkNumberOneDigit') }
  return null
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
  const chips = all.filter((c) => c.kind === 'fact')
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const value: Record<string, string | undefined> = {
    name: chk.name, icNo: chk.nric ? formatNric(chk.nric) : undefined,
    date: (chk.points || []).find((p) => p.key === 'period')?.value,
  }
  const row = (label: string, val: string | undefined, right?: ReactNode, below?: ReactNode) => (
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

  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chips.map((c) => {
        const label = t(c.label ?? `scholarship.docs.incomeProofCheck.${c.key}`)
        const action = c.student_action !== 'none'
          ? <p className="pb-0.5 text-[11px] text-ground-600" data-chip-action={c.student_action}>{t(incomeActionKey(c))}</p>
          : null
        return <div key={c.key}>{row(label, c.key === 'type' || capped ? undefined : value[c.key] ?? '',
          <DocChip state={c.state}>{label}</DocChip>, action)}</div>
      })}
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
  const chips = utilityBillChips(doc).filter((c) => c.kind === 'fact')
  const capped = chips.some((c) => c.key === 'type' && c.state === 'red')
  const value: Record<string, string | undefined> = { address: chk.address }
  const row = (label: string, val: string | undefined, right?: ReactNode, below?: ReactNode) => (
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

  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {chips.map((c) => {
        const label = t(c.label ?? `scholarship.docs.utilityCheck.${c.key}`)
        const action = c.student_action !== 'none'
          ? <p className="pb-0.5 text-[11px] text-ground-600" data-chip-action={c.student_action}>{t(billActionKey(c))}</p>
          : null
        return <div key={c.key}>{row(label, c.key === 'type' || capped ? undefined : value[c.key],
          <DocChip state={c.state}>{label}</DocChip>, action)}</div>
      })}
      {chk.monthly_bill?.trim() && !capped ? row(t('scholarship.docs.utilityCheck.monthlyBill'), chk.monthly_bill.trim()) : null}
    </div>
  )
}

/** STR document checklist (Check-1 Income). Reads the recipient (Name · IC No) and the
 *  currency facts (Status · Year) and verifies Name + IC against the STR EARNER's IC —
 *  the STR is the household benefit in the earner's name. A stale/rejected STR is
 *  flagged (STR is annual — an out-of-date one no longer proves B40). */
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
  return (
    <div className="mt-2 flex items-start gap-2 rounded-xl border border-caution-200 bg-caution-50 px-3 py-2.5">
      <svg className="mt-0.5 h-4 w-4 shrink-0 text-caution-700" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24" aria-hidden>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
      </svg>
      <p className="text-xs text-caution-800">{t(genuinenessNoteKey(doc.authenticity?.doc_seen, doc.doc_type, s))}</p>
    </div>
  )
}

export function StrChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.str_check
  if (!chk) return null

  const pill = (kind: ICCheckKind, label: string) => (
    <DocChip spoken={false} state={kindToState(kind)}>{label}</DocChip>
  )
  const vsIc = (status: string) => {
    const shown = displayPill(status, t)
    return shown
      ? pill(shown.kind, shown.label)
      : status === 'match'
        ? pill('match', t('scholarship.docs.incomeProofCheck.matchesIc'))
        : status === 'mismatch'
          ? pill('mismatch', t('scholarship.docs.incomeProofCheck.mismatchIc'))
          : pill('none', t('scholarship.docs.incomeProofCheck.addIc'))
  }
  // The STR model is exactly four variables — Name · IC · Status · Year (owner 2026-07-07).
  // STATUS answers "is it approved?" (Lulus/diluluskan); YEAR answers "is it for this cycle?"
  // (a date, never an amount). The single currency ladder decomposes onto the two axes.
  const APPROVED_STATES = ['current', 'unconfirmed']   // a "Lulus" was read/inferred
  // TD-403: a page of ANOTHER year — earlier ('stale', whether or not its status read) or later
  // ('future' — likely next year's application) — carries no status chip at all: its status is about
  // another year, so "Approved" would claim what we do not know. The Year row says what is needed.
  const statusPill =
    APPROVED_STATES.includes(chk.current_status)
      ? pill('match', t('scholarship.docs.strCheck.approved'))
      : chk.current_status === 'unknown'
        ? pill('none', t('scholarship.docs.strCheck.unknown'))
        : chk.current_status === 'future' || chk.current_status === 'stale'
          ? null
          : pill('mismatch', t(`scholarship.docs.strCheck.${chk.current_status}`))
  // Year: current (dated this cycle) → green; unconfirmed (approved, no date) → amber; stale
  // (prior year) → red; future (a later year) → amber, neutral wording; anything not approved →
  // neutral (the Status row carries that story).
  const yearPill =
    chk.current_status === 'current'
      ? pill('match', t('scholarship.docs.strCheck.current'))
      : chk.current_status === 'unconfirmed'
        ? pill('partial', t('scholarship.docs.strCheck.unconfirmed'))
        : chk.current_status === 'stale'
          ? pill('mismatch', t('scholarship.docs.strCheck.stale'))
          : chk.current_status === 'future'
            ? pill('partial', t('scholarship.docs.strCheck.future'))
            : pill('none', t('scholarship.docs.strCheck.unknown'))
  const row = (label: string, value: string, right: ReactNode) => (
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
      {/* TD-742: a recipient name not read shows grey "Not read" (the served display words first). */}
      {row(t('scholarship.docs.strCheck.recipient'), chk.name, vsIc(chk.display_name_status ?? chk.name_status))}
      {chk.nric ? row(t('scholarship.docs.strCheck.icNo'), formatNric(chk.nric),
        vsIc(chk.display_nric_status ?? chk.nric_status)) : null}
      {row(t('scholarship.docs.strCheck.status'), chk.status, statusPill)}
      {row(t('scholarship.docs.strCheck.year'), chk.year, yearPill)}
    </div>
  )
}

// ── Relationship-proof checklists (Check-1 Income): birth cert + guardianship ──


function relPill(status: string, t: (k: string) => string): ReactNode {
  const kind: ICCheckKind =
    status === 'match' ? 'match'
      : status === 'mismatch' ? 'mismatch'
        : status === 'check' || status === 'check_near' || status === 'check_name' || status === 'check_both' ? 'partial'
          : 'none'
  const label =
    status === 'match' ? t('scholarship.docs.relCheck.confirmed')
      : status === 'mismatch' ? t('scholarship.docs.relCheck.mismatch')
        : status === 'check_near' ? t('scholarship.docs.relCheck.checkNumberOneDigit')
          : status === 'check' ? t('scholarship.docs.relCheck.checkNumber')
            // #19: spelt differently, same IC number. The student must NOT be told to correct a
            // certificate — the document is right and the spelling difference is real.
            : status === 'check_name' ? t('scholarship.docs.relCheck.checkName')
              : status === 'check_both' ? t('scholarship.docs.relCheck.checkBoth')   // #78: both read, both slightly off
                : status === 'not_read' ? t('scholarship.docs.incomeProofCheck.notRead')   // TD-742: grey
                  : t('scholarship.docs.relCheck.reviewing')
  return <DocChip spoken={false} state={kindToState(kind)}>{label}</DocChip>
}

function relRow(label: string, value: string, right: ReactNode): ReactNode {
  return (
    <div className="flex items-start justify-between gap-2 py-1.5">
      <p className="min-w-0 text-xs text-ground-700">
        <span className="font-medium text-ground-600">{label}: </span>
        <span className="break-words">{value || '—'}</span>
      </p>
      {right}
    </div>
  )
}

/** Birth-certificate checklist — links the student to their mother (the income earner):
 *  Child (vs you) · Mother (vs Mother's IC) · Father (vs your IC's family name). */
export function BcChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.bc_check
  if (!chk) return null
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {relRow(t('scholarship.docs.relCheck.child'), chk.child_name, relPill(chk.child_status, t))}
      {relRow(t('scholarship.docs.relCheck.mother'),
              [chk.mother_name, chk.mother_nric].filter(Boolean).join(' · '),
              relPill(chk.display_mother_status ?? chk.mother_status, t))}
      {chk.father_name ? relRow(t('scholarship.docs.relCheck.father'), chk.father_name, relPill(chk.father_status, t)) : null}
    </div>
  )
}

/** Guardianship-letter checklist — ties the guardian to the student (the ward):
 *  Guardian (vs Guardian's IC) · Ward (vs you). */
export function GuardianshipChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.guardianship_check
  if (!chk) return null
  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {relRow(t('scholarship.docs.relCheck.guardian'),
              [chk.guardian_name, chk.guardian_nric].filter(Boolean).join(' · '), relPill(chk.guardian_status, t))}
      {relRow(t('scholarship.docs.relCheck.ward'), chk.ward_name, relPill(chk.ward_status, t))}
    </div>
  )
}

// ── Results-slip clinical 3-check (Check-1 Academic) ─────────────────────
// Same shape as the IC checklist: three rows the student can read at a glance —
// Name · Subjects · Results — each with what we read + a pass/fail badge, plus
// the exam (year) as a soft data point. Cikgu Gopal (below) gives the specific
// "what to do" only when there's a real problem.

// not_spm: S4, never drawn here. not_compared (owner 2026-11-06): a tertiary student with no SPM prereq —
// nothing to compare her slip with, so no tick, no warning and NO ROW (nothing was checked, so nothing
// to say; request #62 review 2).
export const SLIP_STATUSES = ['match', 'partial', 'mismatch', 'unreadable', 'uncertain', 'pending', 'not_spm', 'not_compared'] as const
type SlipStatus = (typeof SLIP_STATUSES)[number]

/** The badge's i18n key, or null when the status draws no badge (nothing was compared). */
export function slipStatusLabelKey(s: SlipStatus): string | null {
  return s === 'not_spm' || s === 'not_compared' ? null : `scholarship.docs.slipCheck.status.${s}`
}

function slipBadgeKind(s: SlipStatus): ICCheckKind {
  if (s === 'match') return 'match'
  if (s === 'partial' || s === 'uncertain') return 'partial' // amber "please check"
  if (s === 'mismatch') return 'mismatch'
  if (s === 'unreadable') return 'unreadable'
  return 'none' // pending
}

export function ResultsSlipChecklist({ doc, t }: { doc: ApplicantDocument; t: (key: string) => string }) {
  const chk = doc.academic_check
  if (!chk) return null

  const badge = (s: SlipStatus, key: string) => {
    const labelKey = slipStatusLabelKey(s)
    if (!labelKey) return null
    const kind = slipBadgeKind(s)
    const sc = servedChip(doc, key)
    return (
      <DocChip spoken={false} state={sc ? sc.state : kindToState(kind)}>
        {sc?.label ? t(sc.label) : t(labelKey)}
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

  const entered = chk.slip_count - chk.missing.length
  const extra = chk.extra || []   // request #62: entered, but the slip does not show it (server's list)
  const subjectsValue =
    chk.subjects === 'match'
      ? t('scholarship.docs.slipCheck.allEntered')
      : chk.subjects === 'mismatch'
        ? [
            chk.missing.length ? `${t('scholarship.docs.slipCheck.missing')}: ${chk.missing.join(', ')}` : '',
            extra.length ? `${t('scholarship.docs.slipCheck.notOnSlip')}: ${extra.join(', ')}` : '',
          ].filter(Boolean).join('; ')
        : '—'
  const resultsValue =
    chk.results === 'match'
      ? t('scholarship.docs.slipCheck.allMatch')
      : chk.results === 'mismatch'
        ? chk.mismatched
            .map((m) => `${m.subject} (${t('scholarship.docs.slipCheck.youTyped')} ${m.typed}, ${t('scholarship.docs.slipCheck.slipSays')} ${m.slip})`)
            .join('; ')
        : chk.results === 'uncertain'
          ? `${t('scholarship.docs.slipCheck.uncertainNote')}: ${(chk.uncertain || []).map((m) => m.subject).join(', ')}`
          : '—'

  return (
    <div className="mt-2 rounded-xl border border-ground-100 bg-ground-50/60 px-3 divide-y divide-ground-100">
      {row(t('scholarship.docs.slipCheck.name'), chk.candidate_name, badge(chk.name, 'name'))}
      {chk.subjects !== 'not_compared' && row(
        // Only show the "(entered/total)" count when there's a real subjects mismatch;
        // for match / couldn't-read / pending it's noise (and "(0/0)" looks broken).
        chk.subjects === 'mismatch' && chk.missing.length > 0
          ? `${t('scholarship.docs.slipCheck.subjects')} (${entered}/${chk.slip_count})`
          : t('scholarship.docs.slipCheck.subjects'),
        subjectsValue,
        badge(chk.subjects, 'subjects'),
      )}
      {chk.results !== 'not_compared' && row(t('scholarship.docs.slipCheck.results'), resultsValue, badge(chk.results, 'results'))}
      {chk.exam_year || chk.exam
        ? row(
            t('scholarship.docs.slipCheck.exam'),
            chk.exam || chk.exam_year,
            null,
          )
        : null}
    </div>
  )
}