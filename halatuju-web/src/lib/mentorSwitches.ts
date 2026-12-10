/**
 * S6d: the Mentor switches' shared words — the two keys in the reviewer's order (part 3b: "Mentor assigned
 * students", the reviewer's "Review assigned students"; part 3c: "Super mentor", the reviewer's "Quality check"),
 * their strings, the count line and what to say when a change is refused. The rules are the server's
 * (`staff_permissions.MENTOR_KEYS`, `MENTOR_DEFAULT_ON`, `MENTOR_INACTIVE`); the screen only draws them.
 */
export const MENTOR_SWITCH_KEYS = ['mentor.assigned', 'mentor.super'] as const
export type MentorSwitchKey = (typeof MENTOR_SWITCH_KEYS)[number]

/** Part 3c: the keys an unstored row reads as ON (the server's `MENTOR_DEFAULT_ON`): "Mentor assigned students"
 *  defaults ON, "Super mentor" defaults OFF. Words only (the "On by default" / "Off by default" lines); what a
 *  person holds is always the served `held`. */
export const MENTOR_SWITCH_DEFAULT_ON: readonly MentorSwitchKey[] = ['mentor.assigned']

/** Switch key -> the string naming it; its hint is the same key with `Hint` appended. */
export const MENTOR_SWITCH_I18N: Record<MentorSwitchKey, string> = {
  'mentor.assigned': 'admin.mentors.switches.assigned',
  'mentor.super': 'admin.mentors.switches.super',
}

export const mentorSwitchHintKey = (key: MentorSwitchKey) => `${MENTOR_SWITCH_I18N[key]}Hint`

/** Part 3c: the "Not active yet" tag and its line ("It does nothing yet ..."), for a key the box serves in
 *  `inactive` (today `mentor.super`: switchable and stored, but it grants nothing until its feature is built). */
export const MENTOR_SWITCH_NOT_ACTIVE_TAG = 'admin.mentors.switches.notActiveYet'
export const MENTOR_SWITCH_NOT_ACTIVE_LINE = 'admin.mentors.switches.notActiveYetLine'

/** Part 3c: is ``key`` served as not active yet? Read off the box's `inactive` only; an api from before 3c (no
 *  `inactive`) marks nothing. */
export function mentorSwitchInactive(box: { inactive?: readonly string[] | null } | null | undefined,
                                     key: string): boolean {
  return !!box?.inactive?.includes(key)
}

/** The refusal codes the Mentors door answers with that have their own words (one door for every mentor).
 *  `has_scholars` is counted (`mentorSwitchRefusalText` reads the 409's count). */
export const MENTOR_SWITCH_REFUSAL_CODES = [
  'unknown_permission', 'bad_request', 'not_active', 'not_a_mentor', 'not_stored', 'own_permissions',
  'not_found', 'not_editable',
] as const

/** Part 3b: the 409 a switch-off meets while the mentor holds current scholars (as `has_open_cases` is for a
 *  reviewer's `review`). It carries the count only — `affected_scholars` (and `scholars_now`). */
export const MENTOR_SWITCH_HAS_SCHOLARS = 'has_scholars'

type T = (key: string, params?: Record<string, string>) => string

/** `.one` / `.many` by the count, `.some` (or `.none`) when there is no count — the reviewer's counted words. */
const counted = (t: T, key: string, n: unknown, zero: 'some' | 'none') =>
  typeof n !== 'number' || n < 1 ? t(`${key}.${zero}`) : t(`${key}.${n === 1 ? 'one' : 'many'}`, { n: String(n) })

/** Part 3b: the count line of a plan ("This affects 3 current scholars."), from its served `affected_scholars`. */
export function mentorSwitchConsequence(plan: { affected_scholars?: number } | null | undefined, t: T): string {
  return counted(t, 'admin.mentors.switches.affects', plan?.affected_scholars, 'none')
}

/**
 * What to say when changing the switches fails — never nothing. A code in words (`has_scholars` with its count);
 * else a 403 as no power; else the server's own sentence; else a generic line. No answer at all (a dropped
 * connection) says it could not be sent.
 */
export function mentorSwitchRefusalText(e: unknown, t: T): string {
  const err = (e ?? {}) as { status?: number; code?: string; message?: string; body?: Record<string, unknown> }
  if (typeof err.status !== 'number' || err.status === 0 || err.code === 'network_failure') {
    return t('admin.mentors.switches.error.network')
  }
  if (err.code === MENTOR_SWITCH_HAS_SCHOLARS) {
    return counted(t, 'admin.mentors.switches.error.has_scholars', err.body?.affected_scholars, 'some')
  }
  if (err.code && (MENTOR_SWITCH_REFUSAL_CODES as readonly string[]).includes(err.code)) {
    return t(`admin.mentors.switches.error.${err.code}`)
  }
  if (err.status === 403) return t('admin.mentors.switches.error.forbidden')
  const msg = err.message ?? ''
  return msg && !msg.startsWith('Admin API error:') ? msg : t('admin.mentors.switches.error.generic')
}
