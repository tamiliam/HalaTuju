/**
 * Officer "Blockers" card — exactly what a student still owes, in the ADMIN's voice,
 * so the officer can advise them on the phone without asking for screenshots.
 *
 * The data is `application.consent_blockers` from the admin payload — the SAME list the
 * student's consent POST enforces (services.consent_blockers), so the officer and the
 * student can never be told different things. Nothing is recomputed here; this module
 * only maps codes → i18n keys and works out which wizard step to send them to.
 *
 * Pure functions only (no React), so they unit-test in a plain node env.
 */
// TD-403: a year-qualified code (`str_stale:2025`) — its home is the shared leaf, re-exported here.
import { tOr } from './i18n'
import { isYearQualified } from './blockerCodes'
import { incomeRouteNotChosen } from './incomeNoteRows'
import type { CardNote } from './api/cardNotes'

export { isYearQualified }

// Statuses whose cockpit shows the Blockers card. SHORTLISTED only: the card answers "what does
// this student still owe before they can submit?", and a student at `profile_complete` (Awaiting
// review) has already submitted — the gate is behind them, so the box could only ever read
// "Nothing outstanding", which is deadweight on the screen (owner 2026-07-25, retiring the
// `profile_complete` entry the 2026-07-22 note left droppable). The nudge button the card hosts is
// pre-submission by definition too (`nudge.is_applicable`), so nothing is lost with it.
export const BLOCKER_BOX_STATUSES = ['shortlisted'] as const

export function showsBlockerBox(status: string | null | undefined): boolean {
  return (BLOCKER_BOX_STATUSES as readonly string[]).includes(status || '')
}

/**
 * Split a member-qualified code — the income gate emits `parent_ic_missing:mother` /
 * `salary_slip_missing:father` so the line can name the person. Everything else is bare.
 */
export function parseBlocker(raw: string): { code: string; member: string } {
  const [code = '', member = ''] = (raw || '').split(':')
  return { code, member }
}

/** The wizard step a blocker belongs to: a form step, or `documents` for everything else. */
export type BlockerStep = 'quiz' | 'story' | 'funding' | 'documents'

// Only the section codes map to an earlier step. EVERYTHING else the consent gate can emit
// (a red card, the income documents, our own "try later" blocks) is resolved in the Documents
// step, so `documents` is the default, and a code we don't know yet still lands somewhere sensible.
const STEP_OF: Record<string, BlockerStep> = {
  quiz_incomplete: 'quiz',
  story_incomplete: 'story',
  family_incomplete: 'story',
  address_incomplete: 'story',
  funding_incomplete: 'funding',
}

export function stepOf(code: string): BlockerStep {
  return STEP_OF[code] || 'documents'
}

// ── Request #90 P2d2: the box counts the red cards (key doc v1.2, "The Blockers box") ─────────
// The consent gate blocks on a red Identity, Academic or Pathway card with one code per card
// (`card_blocks.py`, served since P2c). The box does not list them: it says how many cards are
// in each red band, names them and sends the officer to the cards ("See the cards"), where the
// rows under the tiles say what was found and what is needed. Income: the gate still sends its
// document codes (the Income card's own codes come with the gate part), so those lines stay: the box must
// name what the gate really asks for. One case is already the card's own: the income question not answered.
// The gate's `income_incomplete` and the Income row then say the same, so Income is counted with the cards.

/** The two red bands, in the order the box names them. Keys of `admin.scholarship.verdict.band`. */
export type RedBand = 'unverifiable' | 'ruleNotMet'
const RED_BAND_ORDER: readonly RedBand[] = ['unverifiable', 'ruleNotMet']
/** The cards in tile order. Keys of `admin.scholarship.verdict.fact`. */
const CARD_ORDER: readonly string[] = ['identity', 'academic', 'pathway', 'income']

/** Each card code the gate can send: its card and its red band (`card_blocks.py`). */
export const CARD_BLOCK_CODES: Readonly<Record<string, { card: string; band: RedBand }>> = {
  identity_unverifiable: { card: 'identity', band: 'unverifiable' },
  academic_unverifiable: { card: 'academic', band: 'unverifiable' },
  academic_rule_not_met: { card: 'academic', band: 'ruleNotMet' },
  pathway_unverifiable: { card: 'pathway', band: 'unverifiable' },
  pathway_rule_not_met: { card: 'pathway', band: 'ruleNotMet' },
  income_unverifiable: { card: 'income', band: 'unverifiable' },
  income_rule_not_met: { card: 'income', band: 'ruleNotMet' },
}

export function isCardBlock(raw: string): boolean {
  return Object.prototype.hasOwnProperty.call(CARD_BLOCK_CODES, parseBlocker(raw).code)
}

/** The box's three parts: the unfinished form steps, the red cards by band, and every other
 *  document line (income, our own "try later" blocks, a code not known yet), in served order. */
export interface BlockerGroups {
  formSteps: string[]
  cardBands: Array<{ band: RedBand; cards: string[] }>
  documents: string[]
}

export function groupBlockers(codes: string[] | null | undefined, notes?: CardNote[] | null): BlockerGroups {
  const asked = notes?.some((n) => incomeRouteNotChosen(n) && n.blocks && n.band === 'unverifiable')
  const list = (codes || []).map((c) => (asked && c === 'income_incomplete' ? 'income_unverifiable' : c))
  const formSteps = list.filter((c) => stepOf(parseBlocker(c).code) !== 'documents')
  const cardBands = RED_BAND_ORDER.map((band) => ({
    band,
    cards: CARD_ORDER.filter((card) => list.some((c) => {
      const hit = CARD_BLOCK_CODES[parseBlocker(c).code]
      return !!hit && hit.card === card && hit.band === band
    })),
  })).filter((g) => g.cards.length > 0)
  const documents = list.filter((c) => stepOf(parseBlocker(c).code) === 'documents' && !isCardBlock(c))
  return { formSteps, cardBands, documents }
}

/** i18n key of one unfinished form step ("Quiz: not finished."). */
export function formStepLabelKey(code: string): string {
  return `admin.scholarship.blockers.formStep.${parseBlocker(code).code}`
}

/**
 * i18n key for one blocker line. A member-qualified code uses the `_member` variant,
 * which interpolates the person's name (reusing the wizard's member labels); a
 * year-qualified one (`isYearQualified`) uses the `_year` variant with `{year}`.
 */
export function blockerLabelKey(raw: string): string {
  const { code, member } = parseBlocker(raw)
  const suffix = member ? (isYearQualified(code) ? '_year' : '_member') : ''
  return `admin.scholarship.blockers.item.${code}${suffix}`
}

/** The officer's words for one blocker line; a code with no label of its own reads the general line, never a raw key. */
export function blockerLine(
  raw: string,
  vars: Record<string, string> | undefined,
  t: (key: string, params?: Record<string, string>) => string,
): string {
  return tOr(t, blockerLabelKey(raw), t('admin.scholarship.blockers.item.generic'), vars)
}

/** The interpolation values for one blocker line: `{year}` or `{member}` (already translated). */
export function blockerVars(raw: string, t: (key: string) => string): Record<string, string> | undefined {
  const { code, member } = parseBlocker(raw)
  if (!member) return undefined
  return isYearQualified(code) ? { year: member } : { member: t(memberLabelKey(member)) }
}

/** i18n key for a member's display name — the same labels the income wizard uses. */
export function memberLabelKey(member: string): string {
  return `scholarship.docs.income.wizard.member.${member}`
}

// ── "You haven't submitted yet" reminder button ──────────────────────────────
// The server computes the whole state (nudge.nudge_state); the button only renders it.
export interface NudgeState {
  applicable: boolean
  sent_at: string | null
  available: boolean
  available_at: string | null
}

/**
 * What the Blockers-box reminder button should show, from the server-computed nudge state.
 * Pure (the component formats the dates). `canManage` = the caller is org_admin/super.
 *   show    — render the button at all
 *   enabled — clickable now (else greyed with a note)
 *   label   — 'send' (never nudged) | 'again' (a nudge has gone out)
 *   note    — which status line to show under the button:
 *             'pending'  = before the one-time auto nudge (manual unlocks after it fires)
 *             'cooldown' = a nudge was sent recently; wait before another
 *             'sent'     = available again, showing when the last one went out
 *             null       = nothing to add
 */
export function nudgeButton(
  nudge: NudgeState | null | undefined,
  canManage: boolean,
): { show: boolean; enabled: boolean; label: 'send' | 'again'; note: 'pending' | 'cooldown' | 'sent' | null } {
  if (!canManage || !nudge?.applicable) {
    return { show: false, enabled: false, label: 'send', note: null }
  }
  const label: 'send' | 'again' = nudge.sent_at ? 'again' : 'send'
  if (nudge.available) return { show: true, enabled: true, label, note: nudge.sent_at ? 'sent' : null }
  return { show: true, enabled: false, label, note: nudge.sent_at ? 'cooldown' : 'pending' }
}
