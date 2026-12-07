import type { EarnerTickConfirmation, EarnerTickConflict, WorkingMemberRole } from '@/lib/api/application'

/**
 * Request #84 follow-ups (TD-755 (b), 2026-11-25): the non-earning occupation
 * codes a served earner-tick disagreement names, for the student's question and the officer's card.
 *
 * The api serves `occupations` (every distinct code, in listing order: a brother listed twice can be
 * "student" and "unemployed"); an api from before that change sends only `occupation`. This only
 * READS the served answer — whether a tick disagrees is `family.earner_tick_conflicts` on the server.
 */
export function conflictOccupations(c: { occupation?: string; occupations?: string[] }): string[] {
  if (Array.isArray(c.occupations) && c.occupations.length) return c.occupations
  return c.occupation ? [c.occupation] : []
}

/** TD-754 (review round 1): the "yes, they work" for *member*, carrying the disagreement the question
 *  showed (its kind and the occupations it named), so the api stores it only if that is still current. */
export function confirmationOf(member: WorkingMemberRole, c: EarnerTickConflict): EarnerTickConfirmation {
  return { member, kind: c.kind, occupations: c.kind === 'not_working' ? conflictOccupations(c) : [] }
}
