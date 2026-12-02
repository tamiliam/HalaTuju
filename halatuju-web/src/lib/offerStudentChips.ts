/**
 * Chip S7 (1 Dec 2026): the student's offer letter chips, the web FALLBACK for a payload with no served
 * `chips` (rules: `doc_chips_student._offer_checklist` over `doc_chips_offer`; the parity fixture tests
 * them). The rows are the officer's (`offerRows`), the Pathway chip reads "Course", and what the student does
 * about an amber / red chip comes with it. The Reporting date status chip carries the date read as its value
 * (green, or grey under a red Type). The values copied off the letter follow as plain values (the value only,
 * no "from your letter" tag); an empty check `{}` gives no status chips, only those plain values.
 */
import type { ChipState, DocChipData } from '@/lib/docChips'
import { offerRows, type OfferStatus } from '@/lib/offerFacts'
import type { ApplicantDocument } from '@/lib/api'

const O = 'scholarship.docs.offerCheck.'
const STATE: Record<OfferStatus, ChipState> = { verified: 'green', partial: 'amber', not: 'red', unknown: 'grey' }
// officer row key -> [student key, label]
const KEYS: Record<string, [string, string]> = {
  type: ['type', 'type'], name: ['name', 'name'], ic_no: ['icNo', 'icNo'], pathway: ['pathway', 'course'],
  reportingDate: ['reportingDate', 'reportingDate'],
}
const trim = (v: unknown) => (typeof v === 'string' ? v.trim() : '')

/** What the student does about an amber / red offer chip (`doc_chips_offer.offer_student_action`). */
export function offerAction(key: string, state: ChipState, reason: string): DocChipData['student_action'] {
  if (state !== 'amber' && state !== 'red') return 'none'
  if (key === 'type') return state === 'red' ? 'reupload' : 'add_doc'
  if (key === 'name') return state === 'red' ? 'fix_entry' : reason === 'unreadable' ? 'reupload' : 'we_check'
  if (key === 'icNo') return state === 'red' ? 'fix_entry' : 'we_check'
  return 'we_check'
}

/** The student's offer chips: the served ones, or (an old payload) the server's rules. */
export function offerStudentChips(doc: Pick<ApplicantDocument, 'chips' | 'pathway_check' | 'authenticity'>): DocChipData[] {
  if (doc.chips?.length) return doc.chips
  const c = doc.pathway_check as unknown as Record<string, unknown> | null | undefined
  if (!c || typeof c !== 'object') return []
  const out: DocChipData[] = offerRows(doc.authenticity?.status, c).map((r) => {
    const [key, label] = KEYS[r.key]
    const state = STATE[r.status]
    const chip: DocChipData = { key, status: r.status, state, student_action: offerAction(key, state, r.reason),
      reason: r.kind === 'plain' ? '' : r.reason, kind: r.kind, label: O + label }   // the server gives a plain value no reason
    return r.value !== undefined ? { ...chip, value: r.value } : chip   // a plain value, or the date on its status chip
  })
  const values: [string, string][] = [
    ['programme', trim(c.programme)], ['institution', trim(c.institution)], ['issuer', trim(c.issuer)],
    ['date', trim(c.offer_date) || trim(c.intake)], ['address', trim(c.address)],
  ]
  for (const [key, value] of values) {
    if (value) out.push({ key, status: 'unknown', state: 'grey', student_action: 'none', reason: '', kind: 'plain', label: O + key, value })
  }
  return out
}

/** The i18n key for the line under an amber / red offer chip. */
export function offerActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return `${O}action.${c.key === 'icNo' ? 'fixIc' : 'fixName'}`
  return `${O}action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}
