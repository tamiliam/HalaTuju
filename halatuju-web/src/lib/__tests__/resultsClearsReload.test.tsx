/**
 * @jest-environment jsdom
 *
 * Data Safety S2, review round 1: a results-removal marker is forgotten when the results reload
 * from the server (AuthProvider's profile cache), so it can never outlive the copy it was made on.
 */
import { act, render, waitFor } from '@testing-library/react'

import { AuthProvider } from '@/lib/auth-context'
import { KEY_RESULTS_CLEARS } from '@/lib/storage'

jest.mock('next/navigation', () => ({
  usePathname: () => '/dashboard',
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
}))
const SESSION = { access_token: 'tkn', user: { id: 'u-1', is_anonymous: false } }
jest.mock('@/lib/supabase', () => ({
  getSession: () => Promise.resolve({ session: SESSION }),
  getSupabase: () => ({ auth: { onAuthStateChange: () => ({ data: { subscription: { unsubscribe: jest.fn() } } }) } }),
}))
let resolveProfile: (p: unknown) => void = () => {}
jest.mock('@/lib/api', () => ({
  getProfile: jest.fn(() => new Promise((r) => { resolveProfile = r })),
}))

it('the marker stays until the server profile lands, then is forgotten', async () => {
  await act(async () => { render(<AuthProvider><div>page</div></AuthProvider>) })
  localStorage.setItem(KEY_RESULTS_CLEARS, JSON.stringify(['grades:phy']))
  expect(localStorage.getItem(KEY_RESULTS_CLEARS)).not.toBeNull()   // control: nothing cached yet
  await act(async () => { resolveProfile({ nric: null, grades: { bm: 'A' } }) })
  await waitFor(() => expect(localStorage.getItem(KEY_RESULTS_CLEARS)).toBeNull())
})
