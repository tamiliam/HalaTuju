/**
 * Which Close card the officer cockpit offers, and with which reasons (TD-352, 2026-10-06).
 *
 * Owner ruling (option A): a stalled application is released by an officer closing it by hand.
 * TD-488 (owner ruling 2026-11-07): close is an extraordinary step. Before an award the api
 * (`closure.close_application`) closes only at `submitted` and `recommended`
 * (`PRE_AWARD_CLOSEABLE`); every other pre-award stage answers `stage_not_closeable`, so the card
 * is not offered there. After an award nothing changed. Each close takes a reason that fits the
 * stage. This is the web's copy of that reasons-by-stage table, so the card never offers a
 * reason the api would refuse with `reason_not_allowed`. The api's other refusal,
 * `sponsorship_open` (a live offer or paid money, before a funded state), is mirrored only where it
 * is certain: an `awarded` case always holds its offer, so no card is offered there. Elsewhere the
 * admin detail does not carry the sponsorship, so the server answers and the card shows why.
 *
 * drift-test: halatuju-web/src/lib/__tests__/closeOfferDrift.test.ts
 */
import type { ClosureReason } from '@/lib/admin-api/lifecycle'

/** Before a funder has committed — the classification. A close here frees the student and emails her. */
export const PRE_AWARD_STATUSES = [
  'submitted', 'shortlisted', 'profile_complete', 'interviewing', 'interviewed', 'recommended',
] as const
/** TD-488: the only pre-award stages a close works at (the api's `PRE_AWARD_CLOSEABLE`). */
export const PRE_AWARD_CLOSEABLE = ['submitted', 'recommended'] as const
/** A funder has committed (awarded) or the student is funded (active / maintenance). */
export const POST_AWARD_STATUSES = ['awarded', 'active', 'maintenance'] as const

export const PRE_AWARD_REASONS: readonly ClosureReason[] = ['stalled', 'withdrawn']
export const POST_AWARD_REASONS: readonly ClosureReason[] = [
  'graduated', 'completed', 'withdrawn', 'lapsed', 'terminated', 'stalled',
]

export interface CloseOffer {
  show: boolean
  preAward: boolean
  reasons: readonly ClosureReason[]
}

/**
 * `canClose` — the server's served `can_close_pre_award` (S1, TD-664 a; TD-921: the write rule AND the
 * Manage applications key): the one answer the close door asks, before AND after an award. It gates BOTH
 * stages, so the card is never key-blind. For anyone else the card is not offered rather than showing a
 * button that answers 403.
 */
export function closeOffer(status: string, canClose: boolean): CloseOffer {
  if ((PRE_AWARD_STATUSES as readonly string[]).includes(status)) {
    // TD-488: shortlisted / profile_complete / interviewing / interviewed are declined, not closed.
    return canClose && (PRE_AWARD_CLOSEABLE as readonly string[]).includes(status)
      ? { show: true, preAward: true, reasons: PRE_AWARD_REASONS }
      : { show: false, preAward: true, reasons: [] }
  }
  // `awarded` always holds the sponsor's offer, so the api refuses every close there
  // (`sponsorship_open`) and no admin door releases it today (TD-366, an owner decision). The card is
  // not offered rather than show a button that always refuses (TD-363).
  if (status === 'awarded') return { show: false, preAward: false, reasons: [] }
  if ((POST_AWARD_STATUSES as readonly string[]).includes(status)) {
    return canClose ? { show: true, preAward: false, reasons: POST_AWARD_REASONS }
      : { show: false, preAward: false, reasons: [] }
  }
  return { show: false, preAward: false, reasons: [] }
}

/**
 * The status a STAGE gate should read for a `closed` case (TD-352 review round 1).
 *
 * `closed` used to mean "a funded file, closed": every closed case had been QC-accepted and had
 * run its course, so the cockpit's stage sets list it beside recommended / active. Since TD-352 an
 * officer may close a STALLED case from any in-play status, so a closed case is post-award only if
 * it reached that stage — which its milestone stamp says. For any other status this is the
 * status unchanged.
 *   `stageStatus(app, 'recommended_at')` — for "QC accepted" (the "recommended by" line, the
 *       decision summary): a closed case counts only if QC accepted it.
 *   `stageStatus(app, 'active_at')` — for "funded" (the Awarded·Active·Maintenance chips, the
 *       witness card): a closed case counts only if it was funded.
 * A closed case without the stamp reads as '' — no stage set holds it.
 */
export function stageStatus(
  app: { status: string; recommended_at?: string | null; active_at?: string | null } | null | undefined,
  stamp: 'recommended_at' | 'active_at',
): string {
  if (!app) return ''
  return app.status === 'closed' && !app[stamp] ? '' : app.status
}

/**
 * The api's refusal codes and the `admin.closure.error.*` sentence each one shows.
 * `reason_not_allowed` shares "Choose a valid closure reason." — the dropdown never offers a
 * refused reason, so it is reached only by a stale tab, and every en.json key ships on most routes.
 */
const ERROR_KEY = new Map([
  ['bad_reason', 'bad_reason'], ['reason_not_allowed', 'bad_reason'],
  ['not_closeable', 'not_closeable'], ['sponsorship_open', 'sponsorship_open'],
  ['decline_pending', 'decline_pending'], ['stage_not_closeable', 'stage_not_closeable'],
])

/** The message key for a failed close: its sentence when the code is known, else generic. */
export function closeErrorKey(code: string | undefined): string {
  return `admin.closure.error.${ERROR_KEY.get(code ?? '') ?? 'generic'}`
}
