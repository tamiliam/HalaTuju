// Structured family roster (the "About your family" redesign, 2026-06).
// Mirrors halatuju_api/apps/scholarship/family.py — keep the codes IN SYNC.
// Labels are i18n keys (`scholarship.family.profession.<code>`), rendered by the
// form; this module is just codes, groups, and the pure helpers.
// drift-test: halatuju-web/src/lib/__tests__/familyRosterDrift.test.ts

export type ProfessionCode = string

export type FamilyRole = 'brother' | 'sister' | 'guardian'

export interface OtherMember {
  role: FamilyRole
  occupation: ProfessionCode
  occupation_other?: string
  // Family list P3: "Name (as in IC)". Entries saved before names were asked have no `name` key.
  name?: string
}

/** Longest name the API keeps (family.clean_other_members caps it at 200). */
export const MEMBER_NAME_MAX = 200

// Grouped for the dropdown's <optgroup>s. Order + codes match family.py exactly.
export const PROFESSION_GROUPS: { groupKey: string; codes: ProfessionCode[] }[] = [
  {
    groupKey: 'employed',
    codes: [
      'gov', 'professional', 'teacher', 'uniform', 'healthcare', 'factory',
      'technician', 'clerk', 'private', 'retail', 'storekeeper', 'fnb',
      'security', 'cleaner', 'maintenance', 'plantation',
    ],
  },
  {
    groupKey: 'informal',
    codes: [
      'hawker', 'farmer', 'smallholder', 'fisherman', 'livestock', 'ehailing',
      'driver', 'construction', 'supervisor', 'mechanic', 'craft', 'hairdresser',
      'tuition', 'caregiver', 'agent', 'odd_jobs', 'self_employed',
    ],
  },
  {
    groupKey: 'other',
    codes: ['homemaker', 'retired', 'unemployed', 'unable', 'deceased', 'no_contact', 'other'],
  },
]

export const PROFESSION_CODES: ProfessionCode[] = PROFESSION_GROUPS.flatMap((g) => g.codes)

export const FAMILY_ROLES: FamilyRole[] = ['brother', 'sister', 'guardian']

// Professions that do NOT earn income — mirror of family.NON_EARNING. Used to
// prefill the income wizard's "who works" select from the roster.
// drift-test: halatuju-web/src/lib/__tests__/familyRosterDrift.test.ts
export const NON_EARNING: ReadonlySet<ProfessionCode> = new Set([
  'homemaker', 'retired', 'unemployed', 'unable', 'deceased', 'no_contact',
])

export const MAX_OTHER_MEMBERS = 6

/** First-in-family is a CONSEQUENCE, not a toggle: true iff no sibling is in (or
 * through) tertiary education — the "in college or university" count. */
export function derivedFirstInFamily(siblingsInTertiary: number | null | undefined): boolean {
  return (siblingsInTertiary || 0) === 0
}

export interface RosterEarnerInput {
  father_occupation?: ProfessionCode
  mother_occupation?: ProfessionCode
  other_family_members?: OtherMember[]
}

/** Member roles whose profession earns income — the prefill default for the income
 * wizard's "who is working" select (so the student doesn't re-name the same people).
 * Roles use the income wizard's vocabulary: father/mother/guardian/brother/sister. */
export function earningMembers(roster: RosterEarnerInput): string[] {
  const out: string[] = []
  if (roster.father_occupation && !NON_EARNING.has(roster.father_occupation)) out.push('father')
  if (roster.mother_occupation && !NON_EARNING.has(roster.mother_occupation)) out.push('mother')
  for (const m of roster.other_family_members ?? []) {
    if (m && FAMILY_ROLES.includes(m.role) && m.occupation && !NON_EARNING.has(m.occupation) && !out.includes(m.role)) {
      out.push(m.role)
    }
  }
  return out
}

/** Order-independent equality of two member lists — used to decide whether the income
 *  wizard's roster-derived default actually needs re-seeding (avoids a render loop). */
export function sameMemberSet(a: readonly string[], b: readonly string[]): boolean {
  if (a.length !== b.length) return false
  const sa = new Set(a)
  return b.every((m) => sa.has(m))
}

/** Normalise the member pool to safe shapes (drops malformed, caps length). */
export function cleanOtherMembers(raw: unknown): OtherMember[] {
  if (!Array.isArray(raw)) return []
  const out: OtherMember[] = []
  for (const m of raw.slice(0, MAX_OTHER_MEMBERS)) {
    if (!m || typeof m !== 'object') continue
    const role = (m as OtherMember).role
    const occ = (m as OtherMember).occupation
    if (!FAMILY_ROLES.includes(role) || !PROFESSION_CODES.includes(occ)) continue
    const entry: OtherMember = { role, occupation: occ }
    const other = ((m as OtherMember).occupation_other || '').trim().slice(0, 120)
    if (occ === 'other' && other) entry.occupation_other = other
    // CONTRACT with the API: every member goes out with a `name` key (empty when blank).
    entry.name = String((m as OtherMember).name ?? '').trim().slice(0, MEMBER_NAME_MAX)
    out.push(entry)
  }
  return out
}

// A person's NAME may contain letters, spaces, and the connectors that appear in Malaysian names:
// "/" (A/L, A/P, S/O, D/O), "@" (alias — "SITI @ AISHAH"), plus initials (.), apostrophes (D'CRUZ)
// and hyphens (NUR-AIN). It must contain NO digits — an IC / phone typed into a name box is exactly
// the error this guards against (a real case: a father_name stored as an IC number). Mirrors
// family.is_valid_person_name in the backend — keep IN SYNC.
// drift-test: halatuju-web/src/lib/__tests__/familyRosterDrift.test.ts
const PERSON_NAME_RE = /^[A-Za-z][A-Za-z\s./@'-]*$/

export function isValidPersonName(name: string | null | undefined): boolean {
  const t = (name || '').trim()
  return t === '' || PERSON_NAME_RE.test(t)   // empty is "not invalid" — required-ness is separate
}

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

/** Family list P4: the "Your story" label key for a role (father and mother have their own keys). */
export function storyRoleKey(role: string): string {
  const CA = 'scholarship.nextSteps.story.cardA'
  return role === 'father' || role === 'mother' ? `${CA}.${role}` : `${CA}.role.${role}`
}

type Archived = { role: string; name: string; document_ids?: number[] | null }

/** Family list P4: the people a Story save took off the earner list. They are in `archived_earners`
 *  after the save but were not before it, and they have papers on file. Salary route only. A role can
 *  repeat, so people are matched by role and name, and counted (two unnamed brothers stay two). */
export function droppedBySave<A extends Archived>(
  before: { archived_earners?: A[] | null },
  after: { archived_earners?: A[] | null; income_route?: string | null },
): A[] {
  if (after.income_route !== 'salary') return []
  const key = (p: Archived) => `${p.role}|${(p.name || '').trim()}`
  const seen = new Map<string, number>()
  for (const p of before.archived_earners || []) seen.set(key(p), (seen.get(key(p)) || 0) + 1)
  return (after.archived_earners || []).filter((p) => {
    const left = seen.get(key(p)) || 0
    if (left > 0) { seen.set(key(p), left - 1); return false }
    return (p.document_ids || []).length > 0
  })
}
