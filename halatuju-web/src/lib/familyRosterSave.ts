// The few family-list helpers the /profile SAVE needs. They live apart from `familyRoster.ts` on
// purpose: that module carries the profession lists and the Story-only helpers, and importing it
// from the profile page's first load cost the page about a kilobyte of its budget. `familyRoster.ts`
// re-exports these, so every other caller is unchanged.
import type { OtherMember } from '@/lib/familyRoster'

/** Longest name the API keeps (family.clean_other_members caps it at 200). */
export const MEMBER_NAME_MAX = 200

/** A member the student added (or emptied) with the name left blank: the form holds `name: ''`.
 *  An old entry saved before names were asked has NO `name` key and is never flagged. */
export function memberNameMissing(m: OtherMember): boolean {
  return typeof m.name === 'string' && m.name.trim() === ''
}

/** Every member with a `name` key (empty string when blank) — for the profile save, which sends the
 *  list as it is. The Story save goes through `cleanOtherMembers`, which does the same. */
export function withMemberNames(members: OtherMember[]): OtherMember[] {
  return members.map((m) => ({ ...m, name: String(m.name ?? '').trim().slice(0, MEMBER_NAME_MAX) }))
}

/** The two split counts exactly as a save must send them (family list P1 contract):
 *  - "finished" is the stored value, or null until the student answers; NEVER a default 0;
 *  - moved out is cleared with it (null when finished is null), never above it, 0 when finished is 0. */
export function siblingSplitPayload(
  finished: number | null | undefined, away: number | null | undefined,
): { siblings_finished_tertiary: number | null; siblings_finished_away: number | null } {
  if (finished == null) return { siblings_finished_tertiary: null, siblings_finished_away: null }
  return { siblings_finished_tertiary: finished, siblings_finished_away: Math.min(Math.max(away ?? 0, 0), finished) }
}
