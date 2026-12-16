/**
 * Why the server refused the student's Submit (`POST .../applications/<id>/confirm/`).
 * The API sends `code: 'round_finished'` or `code: 'incomplete_profile'` in the body; the client
 * carries it on `bodyCode` (`code` prefers the human sentence). Anything else, including a
 * network failure, gets the general sentence.
 */
const REFUSAL_KEYS: Record<string, string> = {
  round_finished: 'scholarship.nextSteps.confirmRoundFinished',
  incomplete_profile: 'scholarship.nextSteps.confirmIncomplete',
}

export const CONFIRM_GENERAL_KEY = 'scholarship.nextSteps.confirmError'

export function confirmRefusalKey(err: unknown): string {
  const code = (err as { bodyCode?: unknown } | null)?.bodyCode
  return (typeof code === 'string' && REFUSAL_KEYS[code]) || CONFIRM_GENERAL_KEY
}
