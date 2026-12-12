/**
 * Officer cockpit — verdict items, the served fact band, document grouping and reliability.
 *
 * One of five modules `officerCockpit.ts` was split into (audit A3.3, structure only — every line
 * below is the line it was; F2 moved the band to the server). `officerCockpit.ts` re-exports all five, so `@/lib/officerCockpit`
 * still serves every importer.
 */

import { docTypeToFact } from '@/lib/docCategory'
import { tOr } from '@/lib/i18n'
import { incomeNoteWords } from '@/lib/incomeNoteRows'
import type { AdminVerdictFact, AdminVerdictItem, AdminApplicantDocument, AiCardNote, OverrideSummary } from '@/lib/admin-api'
import type { CardNoteFound } from '@/lib/api'

// ── Verdict item i18n key ─────────────────────────────────────────────────────

// STR-not-current copy is per-status (decisive, no word-salad). The backend keeps a
// single item code `str_not_current` (resolution/help engines key off that literal),
// and tags the reason in params.status. The custom i18n `t` has NO ICU MessageFormat —
// only flat `{var}` interpolation — so an ICU `select` would render raw. Resolve to a
// flat per-status key here instead: str_not_current_{wrong_type,rejected,stale,
// unreadable,unconfirmed}. Default to 'unconfirmed' (the approved-but-dateless case).
export function verdictItemKey(it: AdminVerdictItem): string {
  if (it.code === 'str_not_current') {
    return `str_not_current_${String(it.params?.status || 'unconfirmed')}`
  }
  // Request #62 review 2: the flat singular form ("All 1 grades match" read wrong).
  if (it.code === 'grades_verified' && Number(it.params?.count) === 1) return 'grades_verified_one'
  return it.code
}

// ── Fact band (served by the API) ────────────────────────────────────────────

/**
 * The AI Prediction band of a fact, in five words (i18n `admin.scholarship.verdict.band.<band>`).
 * F2 (fix plan): computed ONCE, on the server (`apps/scholarship/fact_bands.py`), and served on the
 * case detail as `ai_fact_bands` ({fact: band}). The tiles and the grey "AI Prediction" line both
 * render it; the browser no longer derives a band from the engine status (that copy drifted from
 * the grey line, and the QC floor read neither).
 */
export type FactBand = 'certain' | 'probable' | 'unsure' | 'unverifiable' | 'ruleNotMet'

export type FactTileTone = 'green' | 'amber' | 'blue' | 'red'

/** The colour each band is drawn in (Kent scale; both red bands share the red). */
export const BAND_TONE: Record<FactBand, FactTileTone> = {
  certain: 'green',
  probable: 'blue',
  unsure: 'amber',
  unverifiable: 'red',
  ruleNotMet: 'red',
}

/** The legend order, green to red. */
export const BAND_ORDER: readonly FactBand[] = ['certain', 'probable', 'unsure', 'unverifiable', 'ruleNotMet']

/**
 * The served band of one fact. A band the page does not know (an older API during a deploy, or a
 * fact the server did not band) falls back on the raw status: a 'gap' fact reads 'unverifiable'
 * (red, as it always was), anything else 'unsure': never green, never a claimed broken rule.
 */
export function factBandOf(
  bands: Partial<Record<string, string>> | null | undefined, fact: string, rawStatus?: string | null,
): FactBand {
  const band = bands?.[fact]
  if (band && Object.prototype.hasOwnProperty.call(BAND_TONE, band)) return band as FactBand
  return rawStatus === 'gap' ? 'unverifiable' : 'unsure'
}

// The "genuineness NOT checked yet" note (an evidence code the subtitle promotes on a tile that
// is not green).
const HIGHER_RESULTS_NOT_CHECKED = 'higher_results_not_checked'

// The confident "outside this gift's criteria" codes: usually the reason a tile is red. PINNED to the
// backend `award.CONFIDENT_DISQUALIFIERS` by `__tests__/disqualifier-drift.test.ts`. Request #90 P2b2:
// `offer_not_official` is no longer one (a not-official offer is a red Type chip, so Can't verify).
export const CONFIDENT_DISQUALIFIERS = new Set<string>([
  'income_above_b40_line',
  'pathway_funded_or_abroad',
  'pathway_start_year_outside',
  'pathway_offer_private',
])

/**
 * The tile's one-line subtitle item, for a tile WITHOUT a served card note: a card the server
 * sent no note for (a card it could
 * not score by points, an older API, the serializer's fallback). Request #90 P2d1: a card WITH a
 * note shows its band only; its reasons are the row under the tiles (`cardNoteLines`).
 * A confident disqualifier leads, so the tile names the reason it is red (#804). Next, the first
 * unresolved problem. Otherwise, on a tile that is not green, the "genuineness NOT checked yet"
 * note leads the positive lines. Then the first evidence line that is not a soft signal (those are
 * the "For the interview" line; the engine lists the utility lines FIRST in Income evidence).
 * Null = fall back to the status.
 */
export function factSubtitleItem(fact: AdminVerdictFact, band: FactBand): AdminVerdictItem | null {
  const decisive = fact.unresolved.find((it) => CONFIDENT_DISQUALIFIERS.has(it.code))
  if (decisive) return decisive
  if (fact.unresolved.length > 0) return fact.unresolved[0]
  if (band !== 'certain') {
    const nc = fact.evidence.find((e) => e.code === HIGHER_RESULTS_NOT_CHECKED)
    if (nc) return nc
  }
  return fact.evidence.find((e) => !INTERVIEW_SIGNALS.has(e.code)) ?? null
}

/** The detail list under the tiles: every line except the one the tile's subtitle already shows. */
export function factDetailItems(
  fact: AdminVerdictFact, band: FactBand,
): { unresolved: AdminVerdictItem[]; evidence: AdminVerdictItem[] } {
  const shown = factSubtitleItem(fact, band)
  return {
    unresolved: fact.unresolved.filter((it) => it !== shown),
    evidence: fact.evidence.filter((it) => it !== shown),
  }
}

// ── Card rows: "Why the cards are not Certain" (request #90 P2d1) ─────────────

/** The cards whose tiles show the band only and whose reasons come from the served card notes.
 *  A card with no served note (an older api) keeps today's tile and list. */
export const NOTE_CARDS: readonly string[] = ['identity', 'academic', 'pathway', 'income']

/** A tile that WAITS: a card still being read, drawn grey "Waiting" instead of its band. A red
 *  band still shows red (it blocks consent whether or not a document is still being read). Waiting
 *  is display only: never a band (key doc v1.2). */
export function isWaitingTile(fact: AdminVerdictFact, band: FactBand): boolean {
  return NOTE_CARDS.includes(fact.fact) && fact.waiting === true && BAND_TONE[band] !== 'red'
}

/** The soft signals (they cost no points) that show as one "For the interview" line: the utility
 *  lines the key doc names (water and electricity bills, unpaid arrears). A SUBSET of the backend
 *  `fact_bands.SOFT_EVIDENCE`, pinned by `__tests__/cardNotesDrift.test.ts`: every other soft
 *  code is listed there with where it shows instead (`pathway_declared` on the Pathway row; the
 *  `INCOME_NOTED_SIGNALS` below), so a new backend soft code
 *  fails the test until someone decides where it goes. */
export const INTERVIEW_SIGNALS = new Set<string>(['utility_percapita_b40', 'utility_percapita_high', 'utility_hardship'])

/** The Income soft signals that today's Income list shows. Once the Income row replaces that list they
 *  join the "For the interview" line, so nothing an officer reads today is lost. */
export const INCOME_NOTED_SIGNALS = new Set<string>(['unemployment_epf_corroborated', 'household_size_confirm'])

export function interviewSignals(verdict: AdminVerdictFact[] | null | undefined, incomeNoted = false): AdminVerdictItem[] {
  return (verdict || []).flatMap((f) => f.evidence.filter((e) => INTERVIEW_SIGNALS.has(e.code)
    || (incomeNoted && INCOME_NOTED_SIGNALS.has(e.code))))
}

/** The course the student declared (the Pathway fact's `pathway_declared` line), or null. A
 *  pathway CODE (stpm, matric...) is localised; a "course — institution" text is shown as is. */
export function declaredCourse(
  verdict: AdminVerdictFact[] | null | undefined, t: (key: string, params?: Record<string, string>) => string,
): string | null {
  const pathway = (verdict || []).find((f) => f.fact === 'pathway')
  const it = pathway?.evidence.find((e) => e.code === 'pathway_declared')
  const v = it?.params?.pathway
  if (typeof v !== 'string' || !v.trim()) return null
  return tOr(t, `scholarship.actionCentre.pathwayName.${v}`, v)
}

/** One piece of a "Found:" line: a sentence (the renderer adds the full stop) and, where the
 *  sentence names chips that cost points, the points in grey. */
export interface NoteSegment { text: string; points?: string }
export interface NoteRowLines {
  found: NoteSegment[]
  /** i18n key of the label before the "needed" lines ("Needed:" / "To make it Certain:"); null = no line. */
  needLabel: string | null
  needed: string[]
}

const NOTE = 'admin.scholarship.verdict.notes'
const UNREADABLE_REASONS = new Set(['not_readable', 'unreadable'])
/** The value chips of each track (`card_points.WEIGHTS` without `type` and the 0-weight reporting
 *  date). When every one of them is unreadable, the whole document "cannot be read". */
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
 * The words of ONE card's row, from the served note (`apps/scholarship/card_notes.py`). Pure: every
 * sentence is an i18n key, so the row reads the same for an admin, a reviewer or the student.
 * Found: a broken rule first, then per document (biggest cost first, as served) a missing or
 * unreadable document, unreadable chips, red chips, amber chips; the declared course when the offer
 * letter is missing; "still being read" when the card waits. Needed: the rule's own line, then one
 * line per document; a card that does not block says what would make it Certain instead.
 */
export function cardNoteLines(
  note: AiCardNote, t: (key: string, params?: Record<string, string>) => string,
  opts: { declaredCourse?: string | null } = {},
): NoteRowLines {
  if (note.card === 'income') return incomeNoteWords(NOTE, note, t)
  const found: NoteSegment[] = []
  const rules = note.rules || []
  const ruleChip = rules.length ? RULE_CHIP[note.card] : undefined
  for (const code of rules) found.push({ text: tOr(t, `${NOTE}.rule.${code}`, code) })

  const pts = (n: number) => t(n === 1 ? `${NOTE}.points_one` : `${NOTE}.points_other`, { n: String(n) })
  const chipName = (c: string) => tOr(t, `${NOTE}.chipName.${c}`, c)
  const names = (list: CardNoteFound[]) => {
    const n = list.map((i) => chipName(String(i.chip)))
    return n.length <= 1 ? (n[0] ?? '') : `${n.slice(0, -1).join(', ')}${t(`${NOTE}.and`)}${n[n.length - 1]}`
  }
  const sum = (list: CardNoteFound[]) => list.reduce((s, i) => s + (i.points || 0), 0)
  const plural = (list: CardNoteFound[]) => (list.length === 1 ? 'one' : 'other')

  // Group by document, in the served order (biggest cost first).
  const byTrack = new Map<string, CardNoteFound[]>()
  for (const i of note.found || []) {
    if (ruleChip && i.chip === ruleChip) continue
    byTrack.set(i.track, [...(byTrack.get(i.track) || []), i])
  }
  let offerMissing = false
  byTrack.forEach((items, track) => {
    const doc = tOr(t, `${NOTE}.doc.${track}`, track)
    for (const i of items.filter((x) => x.chip === null)) {
      if (i.state === 'missing') {
        found.push({ text: tOr(t, `${NOTE}.missing.${track}`, t(`${NOTE}.missing.any`, { doc })) })
        if (track === 'offer') offerMissing = true
      } else {
        found.push({ text: tOr(t, `${NOTE}.cannotRead.${track}`, t(`${NOTE}.cannotRead.any`, { doc })) })
      }
    }
    const chips = items.filter((x) => x.chip !== null)
    const unread = chips.filter((x) => UNREADABLE_REASONS.has(x.reason))
    if (unread.length) {
      // "The IC photo cannot be read" only when NONE of the document's values could be read (mock
      // v2: Name and IC No both unreadable). One unreadable chip names just that chip.
      const values = READ_CHIPS[track]
      if (values && values.every((c) => unread.some((x) => x.chip === c))) {
        found.push({ text: tOr(t, `${NOTE}.cannotRead.${track}`, t(`${NOTE}.cannotRead.any`, { doc })) })
      }
      found.push({ text: t(`${NOTE}.unreadable_${plural(unread)}`, { chips: names(unread) }), points: pts(sum(unread)) })
    }
    for (const state of ['red', 'amber'] as const) {
      const list = chips.filter((x) => x.state === state && !UNREADABLE_REASONS.has(x.reason))
      if (list.length) {
        found.push({ text: t(`${NOTE}.${state}_${plural(list)}`, { chips: names(list), doc }), points: pts(sum(list)) })
      }
    }
  })
  if (note.card === 'pathway' && offerMissing && opts.declaredCourse) {
    found.push({ text: t(`${NOTE}.declared`, { course: opts.declaredCourse }) })
  }
  if (note.waiting) found.push({ text: t(`${NOTE}.stillBeingRead`) })

  const ruleDocs = rules.length ? (RULE_DOCS[note.card] || []) : []
  const needed = [
    ...rules.map((code) => tOr(t, `${NOTE}.ruleNeed.${code}`, '')).filter(Boolean),
    ...(note.needed || []).filter((n) => !ruleDocs.includes(n.doc)).map((n) => {
      const action = n.action === 'upload' && n.doc === 'offer_letter' && opts.declaredCourse ? 'uploadForCourse' : n.action
      return tOr(t, `${NOTE}.need.${n.doc}.${action}`, t(`${NOTE}.need.any.${n.action}`))
    }),
  ]
  return {
    found,
    needLabel: needed.length ? (note.kind === 'toCertain' ? `${NOTE}.toCertain` : `${NOTE}.needed`) : null,
    needed,
  }
}

// ── Document grouping ────────────────────────────────────────────────────────

// Which fact a doc_type belongs to now has ONE home, `@/lib/docCategory`, because three screens
// answered the question and only this one had been corrected (TD-262 / W5). The type is
// re-exported so the cockpit's own consumers keep importing it from here.
export type { DocFact } from '@/lib/docCategory'

export interface GroupedDocuments {
  identity: AdminApplicantDocument[]
  academic: AdminApplicantDocument[]
  pathway: AdminApplicantDocument[]
  income: AdminApplicantDocument[]
  additional: AdminApplicantDocument[]
  other: AdminApplicantDocument[]
  // Phase 2: replaced (superseded) documents — version history, kept out of every fact
  // group and shown under an "Old / Replaced" list so a superseded doc never reads as live.
  superseded: AdminApplicantDocument[]
}

/**
 * Group a flat list of documents under the verification-fact sections plus the
 * "additional" (supporting) and "other" (reviewer-requested extras) buckets. Any
 * superseded (replaced) document is diverted to the `superseded` bucket regardless of
 * its doc_type, so the fact sections only ever show the live copy.
 */
export function groupDocumentsByFact(
  documents: AdminApplicantDocument[],
): GroupedDocuments {
  const groups: GroupedDocuments = {
    identity: [],
    academic: [],
    pathway: [],
    income: [],
    additional: [],
    other: [],
    superseded: [],
  }
  for (const doc of documents) {
    if (doc.superseded_at) {
      groups.superseded.push(doc)
      continue
    }
    const fact = docTypeToFact(doc.doc_type)
    groups[fact].push(doc)
  }
  // Fixed within-section order. ACADEMIC: the SPM results slip first, the current-CGPA semester
  // slip below. ADDITIONAL: school-leaving cert → statement of intent → photo (anything else last;
  // "any other document/photo" lives in OTHER, not here).
  const orderBy = (list: AdminApplicantDocument[], order: string[]) => {
    const rank = (dt: string) => { const i = order.indexOf(dt); return i < 0 ? 99 : i }
    list.sort((a, b) => rank(a.doc_type) - rank(b.doc_type))
  }
  orderBy(groups.academic, ['higher_results', 'results_slip', 'semester_result'])
  orderBy(groups.additional, ['school_leaving_cert', 'statement_of_intent', 'photo'])
  return groups
}

/** Request #90 P2e: one REQUIRED document as the api serves it (`required_doc_rows`): the card it
 *  is listed under, its code, and whether it is on file ('uploaded'), not on file ('missing'), or
 *  cannot be asked yet ('waiting': the income route is not chosen). */
export interface RequiredDocRow { card: string; doc_type: string; state: 'uploaded' | 'missing' | 'waiting' | 'checking'; member?: string; reason?: string }

/** The served required-document rows filed under the drawer's sections (the card is the section key;
 *  an unknown card is `other`), plus the "x of y uploaded" count (waiting rows are not counted).
 *  Once the income route is chosen the api serves its compulsory slots as income rows (the gate's own
 *  answer: STR, earner IC, evidence, relationship document), so they are counted here too (mock v2:
 *  "5 of 5 uploaded") and a supporting document never is. Absent rows (an older api) = nothing extra. */
export function groupRequiredRows(rows: RequiredDocRow[] | null | undefined) {
  const keys = ['identity', 'academic', 'pathway', 'income', 'additional', 'other']
  const by: Record<string, RequiredDocRow[]> = Object.fromEntries(keys.map((k) => [k, []]))
  let uploaded = 0
  let total = 0
  for (const r of rows || []) {
    by[keys.includes(r.card) ? r.card : 'other'].push(r)
    if (r.state === 'waiting') continue
    total += 1
    if (r.state === 'uploaded') uploaded += 1
  }
  return { by, uploaded, total }
}

// ── AI reliability (the scorekeeper — verification-assurance Sprint 3) ─────────

export const RELIABILITY_FACTS = ['identity', 'academic', 'pathway', 'income'] as const
export interface FactReliability { fact: string; decided: number; agree: number; pct: number }
export interface Reliability {
  applications: number
  perFact: FactReliability[]
  overall: { decided: number; agree: number; pct: number }
  /** ⚠ THE HONESTY FIELD. Every version of `verdict_engine` that produced a prediction in
   *  this roll-up. The rate above BLENDS them (owner 2026-09-11: surface the mix now, split
   *  the roll-up per version once there is enough under each to compare). Sorted, so the
   *  card renders the same order every time. */
  engineVersions: string[]
}

/** Turn the raw override metrics (how often the human DISAGREED with the AI) into the
 *  AGREEMENT view the card renders — per fact + overall. Agreement = 1 − override rate.
 *  Pure; `pct` is a 0–1 fraction (the component formats it). */
export function verdictReliability(m: OverrideSummary): Reliability {
  const perFact = RELIABILITY_FACTS.map((fact) => {
    const f = m.per_fact?.[fact] || { decided: 0, overrides: 0 }
    const agree = Math.max(0, f.decided - f.overrides)
    return { fact, decided: f.decided, agree, pct: f.decided ? agree / f.decided : 0 }
  })
  const agree = Math.max(0, m.fact_decisions - m.overrides)
  return {
    applications: m.applications,
    perFact,
    overall: { decided: m.fact_decisions, agree, pct: m.fact_decisions ? agree / m.fact_decisions : 0 },
    // Empty keys ('' = a caller that did not say) are dropped: they are an absence of
    // provenance, not a generation, and listing '' as a version would invent one.
    engineVersions: Object.keys(m.engine_versions || {}).filter(Boolean).sort(),
  }
}
