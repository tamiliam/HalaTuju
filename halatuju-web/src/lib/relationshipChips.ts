/**
 * CHIP S6 RELATIONSHIP, the OFFICER-side rules: the birth certificate's and the guardianship letter's chips
 * for a payload with no served `chips` (an old cache), used by `cockpitDocFacts` and the s9a tick helper.
 * The student screen does NOT use this any more: since chip S9 B2 it draws only the chips the server serves.
 * Display only; it mirrors `halatuju_api/apps/scholarship/doc_chips_relationship.py` and the parity fixture
 * keeps the two in step (drift-test: halatuju-web/src/lib/__tests__/doc-chip-parity.test.ts
 * and nothing on the student screen).
 *
 * Birth certificate: Type (shown first, only when the genuineness check says anything but genuine), Child,
 * Mother, Father. A wrong type (`not_*`) caps Child, Mother and Father red. Guardianship letter: Guardian,
 * Ward, no Type chip. Nothing read at all: every name chip is amber (reason `unreadable`). A certificate
 * that names no father shows Father grey (reason `no_father`). `factStatus` comes in as a parameter, as in
 * `incomeProofChips`, so this leaf never imports `cockpitDocFacts` (which imports it).
 */
import type { ChipState, DocChipData } from '@/lib/docChips'
import type { FactStatusFn, Status } from '@/lib/incomeChecks'

type Check = Record<string, unknown>
export type RelDoc = {
  doc_type: string; chips?: DocChipData[]
  authenticity?: { status?: string } | null
  bc_check?: object | null; guardianship_check?: object | null
}

const STATE: Record<Status, ChipState> = { verified: 'green', partial: 'amber', not: 'red', unknown: 'grey' }
const trim = (v: unknown) => (typeof v === 'string' ? v.trim() : '')
const word = (v: unknown) => (v === null || v === undefined ? '' : String(v))

/** What the student does about an amber / red relationship chip (`doc_chips_relationship.student_action`). */
export function relationshipAction(key: string, state: ChipState, reason: string, capped: boolean): DocChipData['student_action'] {
  if (state !== 'amber' && state !== 'red') return 'none'
  if (key === 'type') return state === 'red' ? 'reupload' : 'we_check'
  if (capped || reason === 'unreadable') return 'reupload'
  return state === 'red' ? 'fix_entry' : 'we_check'
}

/** The relationship document's chips: the served ones, or the server's rules. `label` is the student's
 *  i18n prefix (`scholarship.docs.relCheck.`); the officer's drawer draws by key and passes none. */
export function relationshipChips(doc: RelDoc, fs: FactStatusFn, label = ''): DocChipData[] {
  if (doc.chips?.length) return doc.chips
  const bc = doc.doc_type === 'birth_certificate'
  const c = (bc ? doc.bc_check : doc.guardianship_check) as Check | null | undefined
  if (!c || typeof c !== 'object') return []
  const s = doc.authenticity?.status
  const gf: { state: ChipState; reason: string } | null = !bc || !s || s === 'genuine' || s === 'likely_genuine' ? null
    : s === 'final_owed' ? { state: 'grey', reason: s } : s.startsWith('not_') ? { state: 'red', reason: s } : { state: 'amber', reason: s }
  const cap = gf?.state === 'red'
  const unreadable = !!c.unreadable
  const make = (key: string, status: Status, reason: string, capped = false): DocChipData => {
    const state = STATE[status]
    return { key, status, state, student_action: relationshipAction(key, state, reason, capped), reason, kind: 'fact',
      ...(label ? { label: label + key } : {}) }
  }
  const words: [string, Status, string][] = []
  if (bc) {
    const ms = c.display_mother_status ?? c.mother_status
    words.push(['child', fs(c.child_status as string), word(c.child_status)], ['mother', fs(ms as string), word(ms)])
    const f = c.father_status
    if (trim(c.father_name) || (f && f !== 'no_ref')) words.push(['father', fs(f as string), word(f)])
    else words.push(['father', unreadable ? 'partial' : 'unknown', unreadable ? 'unreadable' : 'no_father'])
  } else {
    words.push(['guardian', fs(c.guardian_status as string), word(c.guardian_status)], ['ward', fs(c.ward_status as string), word(c.ward_status)])
  }
  const out: DocChipData[] = gf ? [make('type', gf.state === 'red' ? 'not' : gf.state === 'amber' ? 'partial' : 'unknown', gf.reason)] : []
  for (const [key, status, reason] of words) {
    out.push(cap ? make(key, 'not', gf!.reason, true) : unreadable ? make(key, 'partial', 'unreadable') : make(key, status, reason))
  }
  return out
}
