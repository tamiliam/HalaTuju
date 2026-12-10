/**
 * S6d: the Mentor switch's shared words — the one switch key (part 3b: "Mentor assigned students", the
 * reviewer's "Review assigned students" for mentors), its strings, the count line and what to say when a change
 * is refused. The rules are the server's (`staff_permissions.MENTOR_KEYS`); the screen only draws them.
 */
export const MENTOR_SWITCH_KEYS = ['mentor.assigned'] as const
export type MentorSwitchKey = (typeof MENTOR_SWITCH_KEYS)[number]

/** Switch key -> the string naming it; its hint is the same key with `Hint` appended. */
export const MENTOR_SWITCH_I18N: Record<MentorSwitchKey, string> = {
  'mentor.assigned': 'admin.mentors.switches.assigned',
}

export const mentorSwitchHintKey = (key: MentorSwitchKey) => `${MENTOR_SWITCH_I18N[key]}Hint`

/** The refusal codes the Mentors door answers with that have their own words (one door for every mentor).
 *  `has_scholars` is counted (`mentorSwitchRefusalText` reads the 409's count). */
export const MENTOR_SWITCH_REFUSAL_CODES = [
  'unknown_permission', 'bad_request', 'not_active', 'not_a_mentor', 'not_stored', 'own_permissions',
  'not_found', 'not_editable',
] as const

/** Part 3b: the 409 a switch-off meets while the mentor holds current scholars (as `has_open_cases` is for a
 *  reviewer's `review`). It carries the count only — `affected_scholars` (and `scholars_now`). */
export const MENTOR_SWITCH_HAS_SCHOLARS = 'has_scholars'

type T = (key: string, params?: Record<string, string | number>) => string

/** `.one` / `.many` by the count, `.some` (or `.none`) when there is no count — the reviewer's counted words. */
const counted = (t: T, key: string, n: unknown, zero: 'some' | 'none') =>
  typeof n !== 'number' || n < 1 ? t(`${key}.${zero}`) : t(`${key}.${n === 1 ? 'one' : 'many'}`, { n })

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
