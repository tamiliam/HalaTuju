/**
 * Chip Sprint 3 (owner 2026-11-28): the student's salary slip and EPF chips, the web FALLBACK for a
 * payload with no served `chips` (rules: `doc_chips_student._income_proof_checklist`; the parity fixture
 * keeps them in step). Kept apart from `incomeChecks.ts` so the admin pages never reach the student slice.
 */
import type { ChipState, DocChipData } from '@/lib/docChips'
import {
  incomeIcStatus, incomePoint, plain, slipDateStatus, type FactStatusFn, type IncomeDoc, type Point, type Status,
} from '@/lib/incomeChecks'

const CHIP_STATUS: Record<ChipState, Status> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }
const STATE: Record<Status, ChipState> = { verified: 'green', partial: 'amber', not: 'red', unknown: 'grey' }
const I = 'scholarship.docs.incomeProofCheck.'

/** What the student does about an amber / red income chip (owner table, chip Sprint 3). */
function incomeAction(key: string, state: ChipState, reason: string, capped: boolean): DocChipData['student_action'] {
  if (state !== 'amber' && state !== 'red') return 'none'
  if (key === 'type' || capped) return 'reupload'
  if (key === 'date') return reason === 'unknown' ? 'reupload' : 'add_doc'
  if (state === 'red' && (key === 'name' || key === 'icNo')) return 'fix_entry'
  if (state === 'amber' && key === 'icNo') return 'reupload'
  return 'we_check'
}

/** The student's income chips: the served ones, or (an old payload) the server's rules. */
export function incomeProofChips(doc: IncomeDoc, fs: FactStatusFn): DocChipData[] {
  if (doc.chips?.length) return doc.chips
  const c = doc.income_proof_check
  if (!c) return []
  const s = doc.authenticity?.status
  const type: ChipState | null = !s || s === 'genuine' || s === 'likely_genuine' ? null
    : s === 'final_owed' ? 'grey' : s.startsWith('not_') ? 'red' : 'amber'
  const cap = type === 'red'
  const make = (key: string, state: ChipState, reason: string, capped = false): DocChipData => ({
    key, status: CHIP_STATUS[state], state, student_action: incomeAction(key, state, reason, capped), reason,
    kind: 'fact', label: `${I}${key}`,
  })
  const out = type ? [make('type', type, String(s))] : []
  const ns = c.display_name_status ?? c.name_status
  const rows: [string, [Status, string]][] = [['name', [fs(ns), String(ns ?? '')]]]
  const ic = incomeIcStatus(doc, c, cap, fs)
  if (ic) rows.push(['icNo', ic])
  const slip = doc.doc_type === 'salary_slip'
  if (slip) rows.push(['date', slipDateStatus(incomePoint(c, 'period'))])
  for (const [key, [status, reason]] of rows) {
    out.push(cap && key !== 'date' ? make(key, 'red', String(s), true) : make(key, STATE[status], reason, cap))
  }
  if (cap) return out
  for (const p of Array.isArray(c.points) ? (c.points as Point[]) : []) {
    // reason '' and a trimmed value, as the server serves them (`doc_chips_student._plain`).
    if (!(slip && p.key === 'period')) {
      out.push({ ...plain(p.key, typeof p.value === 'string' ? p.value.trim() : '', `${I}${p.key}`), reason: '' })
    }
  }
  return out
}

/** The i18n key for a student action line on an income chip. */
export function incomeActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return `${I}action.${c.key === 'icNo' ? 'fixIc' : 'fixName'}`
  return `${I}action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}
