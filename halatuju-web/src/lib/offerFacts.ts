/**
 * THE OFFER LETTER'S CHIPS, the web FALLBACK for a payload with no served `chips` (chip S7, 1 Dec 2026).
 * One rule for both screens, a port of `halatuju_api/apps/scholarship/doc_chips_offer.py` (the parity fixture
 * is tested against it: lib/__tests__/doc-chip-parity.test.ts and student-chip-parity.test.tsx). Display only.
 *
 * Chips, in order (the chip text is the field name only): Type (hidden on genuine / likely genuine; amber
 * suspect; red `not_*`), Name, IC No, Pathway, Reporting date. Name and IC No are red ONLY on `mismatch`.
 * Owner answers (1 Dec, final): Q1 under a red Type Name and IC No keep their colours and Pathway goes grey
 * (a Reporting date status chip too; a plain date stays plain); Q2 a course switch folds into an amber Pathway
 * chip (reason `switched`); Q3 Reporting date green only when `reporting_official` is exactly true (the row
 * carries the date as its value; only the student chip serves it), else the plain date; blank = amber
 * `not_shown`. Owner s7a (2 Dec): on a READ letter an IC `pending` (no IC on the profile to compare) is amber.
 * An unread letter (Name and IC both `pending`) draws Name, IC No, Pathway and Reporting date grey (reason
 * `pending`); a Type chip still shows. A check with no `name` and no `ic` key (an empty `{}`) draws no chips
 * at all (only a Type chip that has spoken).
 */
import type { AdminApplicantDocument } from '@/lib/admin-api'

export type OfferStatus = 'verified' | 'partial' | 'not' | 'unknown'
/** One offer chip row (the officer key; the student screen maps `ic_no` to `icNo`). */
export interface OfferRow {
  key: 'type' | 'name' | 'ic_no' | 'pathway' | 'reportingDate'
  status: OfferStatus
  reason: string
  kind: 'fact' | 'plain'
  value?: string
}
// The cockpit's own shape, restated structurally so this leaf imports nothing back from `officerCockpit.ts`.
type DocumentFactLabel = { key: string; status: OfferStatus; reason?: string; kind?: 'fact' | 'plain'; value?: string }
type Check = Record<string, unknown>
type Pair = [OfferStatus, string]

const word = (v: unknown): string | null => (typeof v === 'string' ? v : null)
const trim = (v: unknown): string => (typeof v === 'string' ? v.trim() : '')
const has = (o: object, k: string | null): k is string => k !== null && Object.prototype.hasOwnProperty.call(o, k)

// Name / IC No words that are not red (red comes ONLY from `mismatch`); anything unlisted is grey.
const NAME: Record<string, OfferStatus> = { match: 'verified', partial: 'partial', uncertain: 'partial', unreadable: 'partial', pending: 'unknown' }
// Owner s7a (2 Dec): IC `pending` on a READ letter (the profile has no IC) is amber; an unread letter never gets here.
const IC: Record<string, OfferStatus> = { match: 'verified', unreadable: 'partial', pending: 'partial', not_printed: 'unknown' }

function nameIc(w: string | null, table: Record<string, OfferStatus>): Pair {
  if (w === 'mismatch') return ['not', w]
  return [has(table, w) ? table[w] : 'unknown', w ?? '']
}

function pathwayPair(c: Check): Pair {
  const w = word(c.pathway)
  if (w === 'match') return ['verified', 'match']
  if (c.pathway_set_by_offer === true) return ['verified', 'set_by_offer']
  if (w === 'mismatch') return ['partial', 'mismatch']
  return ['unknown', w || 'unknown']
}

/** The offer letter's rows from the document's authenticity word and its `pathway_check`. */
export function offerRows(authStatus: unknown, c: Check): OfferRow[] {
  const s = authStatus
  const type: Pair | null = !s || s === 'genuine' || s === 'likely_genuine' ? null
    : s === 'final_owed' ? ['unknown', s]
      : typeof s === 'string' && s.startsWith('not_') ? ['not', s] : ['partial', String(s)]
  const row = (key: OfferRow['key'], [status, reason]: Pair, extra: Partial<OfferRow> = {}): OfferRow =>
    ({ key, status, reason, kind: 'fact', ...extra })
  const rows: OfferRow[] = type ? [row('type', type)] : []
  if (!has(c, 'name') && !has(c, 'ic')) return rows                 // an empty check: nothing read, no chips
  if (word(c.name) === 'pending' && word(c.ic) === 'pending') {
    return [...rows, ...(['name', 'ic_no', 'pathway', 'reportingDate'] as const).map((k) => row(k, ['unknown', 'pending']))]
  }
  const ic = nameIc(word(c.ic), IC)
  if (ic[1] === 'not_printed') ic[1] = ''                          // grey, no reason line
  let path = pathwayPair(c)
  if (c.switched_from && path[0] !== 'partial') path = ['partial', 'switched']   // Q2 (a); a mismatch keeps its word
  if (type && type[0] === 'not') path = ['unknown', type[1]]       // Q1 (a): a red Type greys the Pathway
  rows.push(row('name', nameIc(word(c.name), NAME)), row('ic_no', ic), row('pathway', path))
  const date = trim(c.reporting_date)
  if (date && c.reporting_official !== true) return [...rows, row('reportingDate', ['unknown', 'read'], { kind: 'plain', value: date })]
  const status: Pair = !date ? ['partial', 'not_shown'] : ['verified', 'official']
  // Q1: a red Type greys a Reporting date status chip (its date, when read, rides along); a plain date stays.
  rows.push(row('reportingDate', type && type[0] === 'not' ? ['unknown', type[1]] : status, date ? { value: date } : {}))
  return rows
}

/** The cockpit Documents drawer's fact line for an offer letter (an old payload with no served chips). */
export function offerFacts(doc: AdminApplicantDocument): DocumentFactLabel[] {
  const c = doc.pathway_check
  if (!c || typeof c !== 'object') return []
  return offerRows(doc.authenticity?.status, c as unknown as Check).map(({ key, status, reason, kind, value }) =>
    ({ key, status, reason, kind, ...(kind === 'plain' ? { value } : {}) }))
}
