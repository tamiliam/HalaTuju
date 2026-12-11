/**
 * @jest-environment jsdom
 *
 * TD-706 — the sign-in hydrate copies the profile's saved quiz into this browser. Since the STPM
 * quiz now saves to the profile too, an STPM-shaped result (it always carries `riasec_seed`) goes
 * to the STPM key, and the main key is cleared so no stale SPM-leaver copy is left to be synced
 * back over it. A main-quiz result is copied to the main key exactly as before. Mounts the REAL
 * AuthProvider (the hydratePendingMoveUp pattern).
 */
import { render, waitFor } from '@testing-library/react'

import { AuthProvider } from '@/lib/auth-context'
import { KEY_GRADES, KEY_QUIZ_SIGNALS, KEY_STPM_QUIZ_SIGNALS } from '@/lib/storage'

let mockProfile: Record<string, unknown> = {}
jest.mock('next/navigation', () => ({ usePathname: () => '/dashboard' }))
jest.mock('@/lib/api', () => ({ getProfile: jest.fn(() => Promise.resolve(mockProfile)) }))
jest.mock('@/lib/supabase', () => ({
  getSession: () => Promise.resolve({ session: { access_token: 'tkn', user: { is_anonymous: false } } }),
  signInAnonymously: jest.fn(),
  getSupabase: () => ({
    auth: { onAuthStateChange: () => ({ data: { subscription: { unsubscribe: jest.fn() } } }) },
  }),
}))

const SERVER = { nric: '030303-01-1234', exam_type: 'spm', results_held: 'spm', grades: { bm: 'A' } }
const MAIN = { field_interest: { field_business: 3 }, work_preference_signals: { problem_solving: 2 } }
const STPM = { riasec_seed: { riasec_I: 3 }, field_interest: { field_engineering: 3 }, field_key: { field_key_mekanikal: 3 } }
const OLD_MAIN = { field_interest: { field_health: 1 } }

beforeEach(() => localStorage.clear())

async function hydrate(signals: unknown) {
  mockProfile = { ...SERVER, student_signals: signals }
  render(<AuthProvider><div>app</div></AuthProvider>)
  await waitFor(() => expect(localStorage.getItem(KEY_GRADES)).not.toBeNull())   // the hydrate ran
}
const read = (k: string) => JSON.parse(localStorage.getItem(k) as string)

it('an STPM-quiz result goes to the STPM key and clears a stale main copy', async () => {
  localStorage.setItem(KEY_QUIZ_SIGNALS, JSON.stringify(OLD_MAIN))
  await hydrate(STPM)
  expect(read(KEY_STPM_QUIZ_SIGNALS)).toEqual(STPM)
  expect(localStorage.getItem(KEY_QUIZ_SIGNALS)).toBeNull()
})

it('a main-quiz result goes to the main key as before, and the STPM key is left alone', async () => {
  localStorage.setItem(KEY_STPM_QUIZ_SIGNALS, JSON.stringify(STPM))
  await hydrate(MAIN)
  expect(read(KEY_QUIZ_SIGNALS)).toEqual(MAIN)
  expect(read(KEY_STPM_QUIZ_SIGNALS)).toEqual(STPM)
})

it('no quiz on the profile ({}) writes neither key', async () => {
  localStorage.setItem(KEY_QUIZ_SIGNALS, JSON.stringify(OLD_MAIN))
  await hydrate({})
  expect(read(KEY_QUIZ_SIGNALS)).toEqual(OLD_MAIN)
  expect(localStorage.getItem(KEY_STPM_QUIZ_SIGNALS)).toBeNull()
})
