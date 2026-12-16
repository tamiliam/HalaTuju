/**
 * Request #90 P2f2e-2: the words of the INCOME card's row, from the served note
 * (`apps/scholarship/card_notes.income_note`, officers only). Income has its own module because its
 * documents belong to an earner ("the father's payslip") and one card can hold several earners.
 *
 * Nothing is scored here: the band and the items are the server's. Pure (no React): every
 * sentence is an i18n key under `<ns>.income`.
 */
import { tOr } from '@/lib/i18n'
import type { CardNote, CardNoteFound } from '@/lib/api/cardNotes'

type TFn = (key: string, params?: Record<string, string>) => string

/** One piece of a "Found:" line: a sentence (the renderer adds the full stop). */
export interface NoteRowSegment { text: string }
export interface NoteRowWords {
  found: NoteRowSegment[]
  /** i18n key of the label before the "needed" lines ("Needed:" / "To make it Certain:"); null = no line. */
  needLabel: string | null
  needed: string[]
}

const UNREADABLE_REASONS = new Set(['not_readable', 'unreadable'])
/** The chip that says how recent a document is: what is needed is then a recent one, not "the right one". */
const FRESH_CHIP: Record<string, string> = { str: 'current', income_proof: 'date' }

/** A brother's or sister's STR proves nothing (owner ruling 2026-09-19), so a better copy of it is no help. */
const SIBLINGS = new Set(['brother', 'sister'])

/** True when the server says the income question is not answered yet (mock v2, Case 1). */
export function incomeRouteNotChosen(note: CardNote | null | undefined): boolean {
  return note?.card === 'income' && note.route === '' && note.found.length === 0
}

export function incomeNoteWords(ns: string, note: CardNote, t: TFn): NoteRowWords {
  const I = `${ns}.income`
  const needLabel = note.kind === 'toCertain' ? `${ns}.toCertain` : `${ns}.needed`
  if (incomeRouteNotChosen(note)) {
    return { found: [{ text: t(`${I}.routeNotChosen`) }], needLabel, needed: [t(`${I}.routeNeed`)] }
  }
  const list = (parts: string[]) => (parts.length <= 1 ? (parts[0] ?? '')
    : `${parts.slice(0, -1).join(', ')}${t(`${ns}.and`)}${parts[parts.length - 1]}`)
  const who = (member?: string) => tOr(t, `${I}.who.${member || 'earner'}`, t(`${I}.who.earner`))
  const docName = (doc: string, member?: string) => tOr(t, `${I}.doc.${doc}`, t(`${I}.doc.any`), { who: who(member) })
  const chipName = (c: string | null) => tOr(t, `${I}.chipName.${c}`, tOr(t, `${ns}.chipName.${c}`, String(c)))

  const ruled = note.rules.length > 0
  const found: NoteRowSegment[] = note.rules.map((code) => ({ text: tOr(t, `${I}.rule.${code}`, code) }))
  // One group per document of one earner, in the served order (biggest cost first).
  const groups = new Map<string, CardNoteFound[]>()
  for (const i of note.found) {
    if (ruled && i.track === 'within_limit') continue      // the rule's own sentence says it
    const key = `${i.track}:${i.doc}:${i.member || ''}`
    groups.set(key, [...(groups.get(key) || []), i])
  }
  groups.forEach((items) => {
    const { doc: docType, track, member } = items[0]
    const doc = docName(docType, member)
    const vars = { doc, who: who(member) }
    const whole = items.find((i) => i.chip === null)
    if (whole) {
      found.push({ text: t(`${I}.${whole.state === 'missing' ? 'missing' : 'cannotRead'}`, vars) })
      return
    }
    // A chip with its own sentence ("The STR is for an old year"), then the rest by state.
    const rest: CardNoteFound[] = []
    for (const i of items) {
      const state = UNREADABLE_REASONS.has(i.reason) ? 'unreadable' : i.state
      const base = `${I}.chip.${track}.${i.chip}.${state}`
      // An out-of-date STR names the year that was read ("for 2025"); none read (or an older api) keeps the plain words.
      const named = i.year && /^20\d{2}$/.test(i.year) ? tOr(t, `${base}Year`, '', { ...vars, year: i.year }) : ''
      // A paper that was read but shows no monthly amount: its own sentence, with the person when one is sent.
      const noAmount = i.reason === 'no_amount'
        ? tOr(t, `${base}${member ? 'NoAmount' : 'NoAmountAny'}`, '', vars) : ''
      const own = named || noAmount || tOr(t, base, '', vars)
      if (own) found.push({ text: own })
      else rest.push(i)
    }
    for (const state of ['unreadable', 'red', 'amber'] as const) {
      const some = rest.filter((i) => (UNREADABLE_REASONS.has(i.reason) ? 'unreadable' : i.state) === state)
      if (!some.length) continue
      const key = `${state}_${some.length === 1 ? 'one' : 'other'}`
      const text = t(state === 'unreadable' ? `${I}.${key}` : `${ns}.${key}`, { chips: list(some.map((i) => chipName(i.chip))), doc })
      found.push({ text })
    }
  })
  // Why the card is held below Certain although nothing is left to fix (an informal, declared amount, or a check not done).
  for (const h of note.held || []) {
    const members = Array.isArray(h.params.members) ? h.params.members.map(String) : []
    const text = tOr(t, `${I}.held.${h.code}`, '', { members: list(members.map(who)) })
    if (text) found.push({ text })
  }
  if (note.waiting) found.push({ text: t(`${ns}.stillBeingRead`) })

  const needLine = (n: CardNote['needed'][number]) => {
    if (n.doc === 'str' && SIBLINGS.has(n.member || '')) return t(`${I}.need.str.parent`)
    const items = note.found.filter((i) => i.doc === n.doc && (i.member || '') === (n.member || ''))
    const old = n.action === 'check' && items.some((i) => i.chip !== null && i.chip === FRESH_CHIP[i.track])
    const vars = { doc: docName(n.doc, n.member), who: who(n.member) }
    const action = old ? 'recent' : n.action
    // "A paper that shows the father's monthly income": person-free when no member is sent.
    if (action === 'show_amount' && !n.member) return t(`${I}.need.any.show_amount`)
    // TD-1091: a paper with no show_amount words of its own (EPF) still names its earner, so two parents'
    // lines are never the same sentence twice.
    const anyKey = action === 'show_amount' ? 'show_amountWho' : action
    return tOr(t, `${I}.need.${n.doc}.${action}`, t(`${I}.need.any.${anyKey}`, vars), vars)
  }
  // Over the limit: the income papers are right there, so the rule's one line names them all.
  const shows = ruled ? note.needed.filter((n) => INCOME_PAPERS.has(n.doc)) : []
  const needed = [
    ...(shows.length ? note.rules.map((code) => tOr(t, `${I}.ruleNeed.${code}`, '', {
      docs: list(shows.map((n) => docName(n.doc, n.member))) })).filter(Boolean) : []),
    ...note.needed.filter((n) => !shows.includes(n)).map(needLine),
  ]
  return { found, needLabel: needed.length ? needLabel : null, needed }
}

const INCOME_PAPERS = new Set(['salary_slip', 'epf', 'income_support_doc'])
