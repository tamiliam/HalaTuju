/**
 * Data Safety S2 (owner D2 a): removing a subject on a results page, the last elective included, is
 * a deliberate clear. The S1 backstop (`grade_map_backstop.py`) puts back a stored group of grades a
 * save left out, which would bring back a subject the student removed. So each removed SUBJECT is
 * recorded here as `<map>:<subject key>`, and the page sync (`onboarding/profile`) names those in
 * `clear_fields`; the server lets only those subjects drop and still merges the rest back (never on
 * the sign-in resend). Review round 1: subject keys, never whole maps, so a marker that outlives its
 * page can never let a half-loaded save wipe the other electives. Forgotten once the sync landed or
 * failed, and whenever the results reload from the server (`auth-context` `cacheProfile`).
 */
import { KEY_RESULTS_CLEARS } from '@/lib/storage'

export type ResultsMap = 'grades' | 'spm_prereq_grades'

export function resultsClearFields(store: Pick<Storage, 'getItem'>): string[] {
  try {
    const raw = JSON.parse(store.getItem(KEY_RESULTS_CLEARS) || '[]')
    return Array.isArray(raw) ? raw.filter((m): m is string => typeof m === 'string' && m.includes(':')) : []
  } catch { return [] }
}

export function markResultsCleared(map: ResultsMap, subject: string): void {
  try {
    const entry = `${map}:${subject}`
    const now = resultsClearFields(localStorage)
    if (!now.includes(entry)) localStorage.setItem(KEY_RESULTS_CLEARS, JSON.stringify([...now, entry]))
  } catch { /* storage unavailable: the S1 backstop keeps the stored grades, as before */ }
}

export function forgetResultsClears(store: Pick<Storage, 'removeItem'>): void {
  try { store.removeItem(KEY_RESULTS_CLEARS) } catch { /* nothing held */ }
}
