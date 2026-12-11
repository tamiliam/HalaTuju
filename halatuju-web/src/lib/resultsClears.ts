/**
 * Data Safety S2 (owner D2 a): removing a subject on a results page, the last elective included, is
 * a deliberate clear. The S1 backstop (`grade_map_backstop.py`) puts back a stored group of grades a
 * save left out, which would bring back a subject the student removed. So the removal is recorded
 * here per map, and the page sync (`onboarding/profile`) names those maps in `clear_fields`; the
 * server then writes the map as typed (never on the sign-in resend). Forgotten once the sync landed.
 */
import { KEY_RESULTS_CLEARS } from '@/lib/storage'

export type ResultsMap = 'grades' | 'spm_prereq_grades'

export function resultsClearFields(store: Pick<Storage, 'getItem'>): string[] {
  try {
    const raw = JSON.parse(store.getItem(KEY_RESULTS_CLEARS) || '[]')
    return Array.isArray(raw) ? raw.filter((m): m is string => typeof m === 'string') : []
  } catch { return [] }
}

export function markResultsCleared(map: ResultsMap): void {
  try {
    const now = resultsClearFields(localStorage)
    if (!now.includes(map)) localStorage.setItem(KEY_RESULTS_CLEARS, JSON.stringify([...now, map]))
  } catch { /* storage unavailable: the S1 backstop keeps the stored grades, as before */ }
}

export function forgetResultsClears(store: Pick<Storage, 'removeItem'>): void {
  try { store.removeItem(KEY_RESULTS_CLEARS) } catch { /* nothing held */ }
}
