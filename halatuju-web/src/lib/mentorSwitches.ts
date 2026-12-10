/**
 * S6d: the Mentor switches' shared words — the two switch keys, their strings, and what to say when a change
 * is refused. The rules are the server's (`staff_permissions.MENTOR_KEYS`); the screen only draws them.
 */
export const MENTOR_SWITCH_KEYS = ['mentor.log', 'mentor.notes'] as const
export type MentorSwitchKey = (typeof MENTOR_SWITCH_KEYS)[number]

/** Switch key -> the string naming it; its hint is the same key with `Hint` appended. */
export const MENTOR_SWITCH_I18N: Record<MentorSwitchKey, string> = {
  'mentor.log': 'admin.mentors.switches.log',
  'mentor.notes': 'admin.mentors.switches.notes',
}

export const mentorSwitchHintKey = (key: MentorSwitchKey) => `${MENTOR_SWITCH_I18N[key]}Hint`

/** The refusal codes the Mentors door answers with that have their own words (one door for every mentor). */
export const MENTOR_SWITCH_REFUSAL_CODES = [
  'unknown_permission', 'bad_request', 'not_active', 'not_a_mentor', 'not_stored', 'own_permissions',
  'not_found',
] as const

type T = (key: string, params?: Record<string, string | number>) => string

/**
 * What to say when changing the switches fails — never nothing. A code in words; else a 403 as no power; else
 * the server's own sentence; else a generic line. No answer at all (a dropped connection) says it could not
 * be sent.
 */
export function mentorSwitchRefusalText(e: unknown, t: T): string {
  const err = (e ?? {}) as { status?: number; code?: string; message?: string }
  if (typeof err.status !== 'number' || err.status === 0 || err.code === 'network_failure') {
    return t('admin.mentors.switches.error.network')
  }
  if (err.code && (MENTOR_SWITCH_REFUSAL_CODES as readonly string[]).includes(err.code)) {
    return t(`admin.mentors.switches.error.${err.code}`)
  }
  if (err.status === 403) return t('admin.mentors.switches.error.forbidden')
  const msg = err.message ?? ''
  return msg && !msg.startsWith('Admin API error:') ? msg : t('admin.mentors.switches.error.generic')
}
