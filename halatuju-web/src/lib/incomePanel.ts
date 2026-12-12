/**
 * THE OPENED INCOME DOCUMENT'S "CHECKS" PANEL DATA (chip Sprint 3, Phase B) — what the salary slip, EPF
 * statement or support document says beside the IC on file.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule). Names and IC numbers live here and in the panel, never in the
 * drawer row (owner rule, 2026-11-26). Officer side only.
 *
 * IDENTITY RULE (review round 1): the IC beside a slip or EPF is ONLY the card the engine compared it with
 * (`memberIcCard` below mirrors the engine's choice). When anything needed to know that card is missing,
 * or the card gives no clean value, the panel says "Not shown". It never shows another card.
 * drift-test: halatuju-web/src/lib/__tests__/memberIcCardDrift.test.ts
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { INCOME_DOC_CURRENT_MONTHS, INCOME_DOC_TYPES, incomePoint } from '@/lib/incomeChecks'
import { formatNric } from '@/lib/scholarship'

export interface IncomeValue {
  /** i18n key under admin.scholarship.docsDrawer. */
  labelKey: string
  value: string
  /** The row's colour follows this chip's state (the STR Status and Year rows). */
  chipKey?: string
}

export interface IncomeChecks {
  docType: string
  docName: string
  /** The name / IC number on the IC the engine compared; '' = "Not shown". */
  icName: string
  docNric: string
  icNric: string
  /** A salary slip only: the pay period read, and the engine's limit in months (never hard-coded here). */
  period?: string
  limitMonths?: number
  values: IncomeValue[]
  /** The engine read the amount and refused it (officer-only). */
  figureRefused: boolean
  /** Under `figureRefused`: the refused amount, drawn beside the misread line (not in `values`). */
  refused?: IncomeValue
}

const rm = (v: string) => (/^rm/i.test(v) ? v : `RM ${v}`)

/** The server's `name_guard` word lists and letter floor, copied for display (drift-tested:
 *  halatuju-web/src/lib/__tests__/memberIcCardDrift.test.ts). */
export const NAME_MIN_LETTERS = 4
export const NAME_LABEL_WORDS: readonly string[] = [
  'NAMA', 'NAME', 'PENUH', 'FULL', 'PENERIMA', 'RECIPIENT', 'PEMOHON', 'PERMOHONAN',
  'KAD', 'PENGENALAN', 'NO', 'IC', 'MYKAD', 'NRIC', 'BARU', 'LAMA',
  'STATUS', 'SEMASA', 'FASA', 'BAYARAN', 'TARIKH', 'ALAMAT', 'ADDRESS',
  'AHLI', 'PENYATA', 'SULIT', 'DAN', 'PERSENDIRIAN', 'KWSP', 'EPF', 'STR', 'SARA',
  'JUMLAH', 'BIL', 'MAKLUMAT', 'KP', 'K', 'P', 'PASANGAN', 'LULUS', 'DILULUSKAN', 'CARUMAN',
  'TIDAK', 'BERKENAAN',
]
export const NAME_JOINING_WORDS: readonly string[] = ['BIN', 'BINTI', 'ANAK', 'A', 'L', 'P', 'S', 'O', 'D']
const NOT_A_NAME = new Set([...NAME_LABEL_WORDS, ...NAME_JOINING_WORDS])

/** The server's `name_guard.clean_person_name`, for display only: '' ("Not shown") when the value is no
 *  name (IC numbers dropped, a leading "NAMA :" label dropped, leading/trailing marks trimmed, fewer than
 *  4 letters, or only label / joining words such as "PENERIMA" or "BIN"). */
export function shownName(raw: unknown): string {
  let s = (typeof raw === 'string' ? raw : '').replace(/\d{6}\s*-?\s*\d{2}\s*-?\s*\d{4}/g, ' ')
  s = s.split(/\s+/).filter(Boolean).join(' ').replace(/^NAMA(\s+(PENERIMA|AHLI|PENUH|PASANGAN))?\s*:\s*/i, '')
  s = s.replace(/^[^\p{L}]+/u, '').replace(/[\s:;,|()-]+$/, '')
  if ((s.match(/\p{L}/gu) || []).length < NAME_MIN_LETTERS) return ''
  const words = s.toUpperCase().match(/[A-Z]+/g) || []
  return words.length && words.every((w) => NOT_A_NAME.has(w)) ? '' : s
}

/** A served `uploaded_at` as microseconds (the engine orders on the full value), or null when unreadable. */
function uploadedMicros(ts: unknown): number | null {
  if (typeof ts !== 'string') return null
  const m = ts.match(/^(.*T\d{2}:\d{2}:\d{2})(?:\.(\d+))?(.*)$/)
  if (!m) return null
  const ms = Date.parse(m[1] + m[3])
  if (Number.isNaN(ms)) return null
  return ms * 1000 + Number(((m[2] || '') + '000000').slice(0, 6))
}

type Card = { doc: AdminApplicantDocument } | null | undefined

/**
 * The parent IC the engine compares with `member`'s income proof. Mirrors
 * `income_engine.identity_checks._member_ic_doc` -> `_cluster_docs(app, member, 'parent_ic').first()`
 * (also what `link_display.income_proof_display` compares): live `parent_ic` cards only, newest first by
 * `document_snapshot.SNAPSHOT_ORDER` (uploaded_at, then id); salary route = the tag equals the member;
 * any other route = the tag equals the member, or an untagged card when no earner is named or the member
 * is the earner. Returns the FIRST such card, `null` when there is none, and `undefined` when the payload
 * lacks an input the engine uses (route not served, an unreadable upload time): the caller shows nothing.
 * drift-test: halatuju-web/src/lib/__tests__/memberIcCardDrift.test.ts
 */
export function memberIcCard(app: AdminScholarshipDetail, member: string): Card {
  if (!member || app.income_route === undefined) return undefined
  const route = (app.income_route || '').trim()
  const earner = (app.income_earner || '').trim()
  const allowed = route === 'salary' ? [member] : (earner && member !== earner ? [member] : [member, ''])
  const cands = (app.documents ?? []).filter((d) => d.doc_type === 'parent_ic' && !d.superseded_at
    && allowed.includes(d.household_member || ''))
  if (cands.length === 0) return null
  const keyed = cands.map((d) => ({ d, at: uploadedMicros(d.uploaded_at) }))
  if (cands.length > 1 && keyed.some((k) => k.at === null)) return undefined
  keyed.sort((a, b) => ((b.at ?? 0) - (a.at ?? 0)) || (b.d.id - a.d.id))
  return { doc: keyed[0].d }
}

/** The name and number to show off that card beside `member`'s slip, each '' ("Not shown") unless the
 *  card is safe to show: its own check was made for that same member (review round 2: the card's
 *  `display_wrong_card` is judged for the card's member, the tag or else the declared earner, while the
 *  slip side drops a card off the chain for the SLIP's member; an untagged card with no earner named has
 *  member '' and its wrong-card flag means nothing for the slip), not a wrong card, not half-read (the
 *  engine may set it aside), and with a clean value. */
function cardValues(card: Card, member: string): { name: string; nric: string } {
  const icc = card?.doc.income_ic_check
  if (!card || !icc || !member || (icc.member || '').trim() !== member || icc.display_wrong_card || icc.deferred) {
    return { name: '', nric: '' }
  }
  return { name: shownName(card.doc.vision_name), nric: (card.doc.vision_nric || '').trim() }
}

/** A red Type that names another document. An unsigned letter (`unapproved`) is red too, but its values still show (request #90). */
const typeRed = (chips: DocChipData[]) => chips.some((c) => c.key === 'type' && c.state === 'red' && c.reason !== 'unapproved')

/** `chips` = what the drawer row draws for `d` (a red Type chip = a wrong type: the values are dropped). */
export function incomeChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail,
  chips: DocChipData[] = d.chips ?? []): IncomeChecks | undefined {
  if (!INCOME_DOC_TYPES.includes(d.doc_type)) return undefined
  const capped = typeRed(chips)
  const values: IncomeValue[] = []
  const add = (labelKey: string, v: string | undefined, money = false) => {
    const s = (v || '').trim()
    if (s && !capped) values.push({ labelKey, value: money ? rm(s) : s })
  }
  if (d.doc_type === 'income_support_doc') {
    const c = d.support_doc_check
    if (!c) return undefined
    add('fact.amount', c.amount, true)
    // The engine compares a support document with no IC, so no IC is set beside it.
    return { docType: d.doc_type, docName: shownName(c.name), icName: '', docNric: '', icNric: '', values, figureRefused: false }
  }
  const c = d.income_proof_check
  if (!c) return undefined
  const ic = cardValues(memberIcCard(app, c.member || ''), c.member || '')
  const slip = d.doc_type === 'salary_slip'
  const figureRefused = !!d.figure_refused && !capped
  const amount = slip ? incomePoint(c, 'amount', 'gross_income', 'net_income') : incomePoint(c, 'avgContribution')
  const amountKey = slip ? 'fact.amount' : 'fact.contribution'
  if (!figureRefused) add(amountKey, amount, true)
  if (!slip) {
    add('checks.income.monthsAveraged', incomePoint(c, 'monthsAveraged'))
    add('fact.balance', incomePoint(c, 'totalAccumulated'), true)
    add('fact.statementDate', incomePoint(c, 'statementDate'))
    add('fact.address', incomePoint(c, 'address'))
  }
  return {
    docType: d.doc_type, docName: shownName(c.name), icName: ic.name,
    docNric: c.nric ? formatNric(c.nric) : '', icNric: ic.nric ? formatNric(ic.nric) : '',
    ...(slip ? { period: incomePoint(c, 'period'), limitMonths: INCOME_DOC_CURRENT_MONTHS } : {}),
    values, figureRefused,
    ...(figureRefused && amount ? { refused: { labelKey: amountKey, value: rm(amount) } } : {}),
  }
}
