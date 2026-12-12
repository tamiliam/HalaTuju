/**
 * Request #90 P2d2: the words of one card's row ("Found: ... Needed: ..."), for ANY screen.
 *
 * Key doc v1.2 ("The Blockers box"): "The student's checklist and the cockpit use the same found /
 * needed words." The cockpit's rows are `cockpitVerdict.cardNoteLines` (P2d1), which reads the
 * `admin.*` words; a student route may not reach an `admin.*` key (`sliceReach.test.ts`), so this is
 * the same logic with the message namespace passed in. The student page reads the same words,
 * copied under `documentsTab.consentNotes`.
 *
 * ⚠ PINNED: `__tests__/cardNoteRows.test.ts` runs this and `cardNoteLines` on the same notes and
 * requires the same result, and requires the student words to equal the officer words in every
 * language. A change to one without the other fails there. (Open point for after P2d1's review:
 * make `cardNoteLines` call this, so there is one copy.)
 *
 * Pure (no React): every sentence is an i18n key under `ns`.
 */
import { tOr } from '@/lib/i18n'
import { incomeNoteWords } from '@/lib/incomeNoteRows'
import type { CardNote, CardNoteFound } from '@/lib/api/cardNotes'

type TFn = (key: string, params?: Record<string, string>) => string

/** One piece of a "Found:" line: a sentence (the renderer adds the full stop) and, where the
 *  sentence names chips that cost points, the points (officer screens only). */
export interface NoteRowSegment { text: string; points?: string }
export interface NoteRowWords {
  found: NoteRowSegment[]
  /** i18n key of the label before the "needed" lines ("Needed:" / "To make it Certain:"); null = no line. */
  needLabel: string | null
  needed: string[]
}

const UNREADABLE_REASONS = new Set(['not_readable', 'unreadable'])
/** The value chips of each track: a copy of `cockpitVerdict.READ_CHIPS` (that file holds `admin.*`
 *  words, so a student route may not import it). Pinned equal by `__tests__/cardNoteRows.test.ts`.
 *  When every one of them is unreadable, the whole document "cannot be read". */
export const READ_CHIPS: Record<string, readonly string[]> = {
  ic: ['name', 'ic_no'],
  spm_slip: ['results', 'subjects', 'name', 'ic'],
  stpm: ['kind', 'cgpa', 'results', 'name', 'ic'],
  higher: ['kind', 'cgpa', 'name', 'ic'],
  offer: ['pathway', 'name', 'ic_no'],
}
/** The chip that IS the broken rule: its sentence is the rule's, so the chip is not repeated. */
const RULE_CHIP: Record<string, string> = { pathway: 'pathway', academic: 'results' }
/** The documents a broken rule is about: the rule's own "needed" line replaces theirs. */
const RULE_DOCS: Record<string, readonly string[]> = {
  pathway: ['offer_letter'], academic: ['results_slip', 'higher_results'],
}

/**
 * The words of ONE card's row, from the served note (`apps/scholarship/card_notes.py`), under the
 * message namespace `ns`. Same order as `cardNoteLines`: a broken rule first, then per document a
 * missing or unreadable document, unreadable chips, red chips, amber chips; the declared course when
 * the offer letter is missing; "still being read" when the card waits. Needed: the rule's own line,
 * then one line per document. `points: false` leaves the points out (the student sees no points).
 */
export function cardNoteRowWords(
  ns: string, note: CardNote, t: TFn,
  opts: { declaredCourse?: string | null; points?: boolean } = {},
): NoteRowWords {
  if (note.card === 'income') return incomeNoteWords(ns, note, t, opts.points !== false)
  const found: NoteRowSegment[] = []
  const rules = note.rules || []
  const ruleChip = rules.length ? RULE_CHIP[note.card] : undefined
  for (const code of rules) found.push({ text: tOr(t, `${ns}.rule.${code}`, code) })

  const withPoints = opts.points !== false
  const pts = (n: number) => (withPoints
    ? t(n === 1 ? `${ns}.points_one` : `${ns}.points_other`, { n: String(n) }) : undefined)
  const chipName = (c: string) => tOr(t, `${ns}.chipName.${c}`, c)
  const names = (list: CardNoteFound[]) => {
    const n = list.map((i) => chipName(String(i.chip)))
    return n.length <= 1 ? (n[0] ?? '') : `${n.slice(0, -1).join(', ')}${t(`${ns}.and`)}${n[n.length - 1]}`
  }
  const sum = (list: CardNoteFound[]) => list.reduce((s, i) => s + (i.points || 0), 0)
  const plural = (list: CardNoteFound[]) => (list.length === 1 ? 'one' : 'other')
  const seg = (text: string, points?: string): NoteRowSegment => (points ? { text, points } : { text })

  // Group by document, in the served order (biggest cost first).
  const byTrack = new Map<string, CardNoteFound[]>()
  for (const i of note.found || []) {
    if (ruleChip && i.chip === ruleChip) continue
    byTrack.set(i.track, [...(byTrack.get(i.track) || []), i])
  }
  let offerMissing = false
  byTrack.forEach((items, track) => {
    const doc = tOr(t, `${ns}.doc.${track}`, track)
    for (const i of items.filter((x) => x.chip === null)) {
      if (i.state === 'missing') {
        found.push({ text: tOr(t, `${ns}.missing.${track}`, t(`${ns}.missing.any`, { doc })) })
        if (track === 'offer') offerMissing = true
      } else {
        found.push({ text: tOr(t, `${ns}.cannotRead.${track}`, t(`${ns}.cannotRead.any`, { doc })) })
      }
    }
    const chips = items.filter((x) => x.chip !== null)
    const unread = chips.filter((x) => UNREADABLE_REASONS.has(x.reason))
    if (unread.length) {
      // "The IC photo cannot be read" only when NONE of the document's values could be read (P2d1
      // review N1); one unreadable chip names just that chip.
      const values = READ_CHIPS[track]
      if (values && values.every((c) => unread.some((x) => x.chip === c))) {
        found.push({ text: tOr(t, `${ns}.cannotRead.${track}`, t(`${ns}.cannotRead.any`, { doc })) })
      }
      found.push(seg(t(`${ns}.unreadable_${plural(unread)}`, { chips: names(unread) }), pts(sum(unread))))
    }
    for (const state of ['red', 'amber'] as const) {
      const list = chips.filter((x) => x.state === state && !UNREADABLE_REASONS.has(x.reason))
      if (list.length) {
        found.push(seg(t(`${ns}.${state}_${plural(list)}`, { chips: names(list), doc }), pts(sum(list))))
      }
    }
  })
  if (note.card === 'pathway' && offerMissing && opts.declaredCourse) {
    found.push({ text: t(`${ns}.declared`, { course: opts.declaredCourse }) })
  }
  if (note.waiting) found.push({ text: t(`${ns}.stillBeingRead`) })

  const ruleDocs = rules.length ? (RULE_DOCS[note.card] || []) : []
  const needed = [
    ...rules.map((code) => tOr(t, `${ns}.ruleNeed.${code}`, '')).filter(Boolean),
    ...(note.needed || []).filter((n) => !ruleDocs.includes(n.doc)).map((n) => {
      const action = n.action === 'upload' && n.doc === 'offer_letter' && opts.declaredCourse ? 'uploadForCourse' : n.action
      return tOr(t, `${ns}.need.${n.doc}.${action}`, t(`${ns}.need.any.${n.action}`))
    }),
  ]
  return {
    found,
    needLabel: needed.length ? (note.kind === 'toCertain' ? `${ns}.toCertain` : `${ns}.needed`) : null,
    needed,
  }
}
