/**
 * @jest-environment jsdom
 *
 * TD-1155: the real AuthProvider, AuthGateModal and /auth/callback together.
 * A NEW student (no NRIC) who started Google sign-in from Apply must land back
 * on the apply page with the IC step open, and the popup must stay on (or come
 * back to) the IC step for as long as she is signed in without an IC.
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import { AuthProvider, useAuth } from '@/lib/auth-context'
import AuthGateModal from './AuthGateModal'
import AuthCallback from '@/app/auth/callback/page'
import { KEY_GRADES, KEY_OWNER, KEY_PENDING_AUTH_ACTION } from '@/lib/storage'

let mockPath = '/auth/callback'
const mockReplace = jest.fn()
const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  usePathname: () => mockPath,
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
}))

type Cb = (event: string, s: unknown) => void
const listeners: Cb[] = []
const SESSION = { access_token: 'tkn', user: { id: 'u-new', is_anonymous: false, user_metadata: { full_name: 'Siti' } } }
jest.mock('@/lib/supabase', () => ({
  getSession: jest.fn(() => Promise.resolve({ session: SESSION, error: null })),
  signInWithPhone: jest.fn(), verifyOTP: jest.fn(), signInWithGoogle: jest.fn(),
  getSupabase: () => ({
    auth: {
      onAuthStateChange: (cb: Cb) => {
        listeners.push(cb)
        setTimeout(() => cb('INITIAL_SESSION', SESSION), 0)
        setTimeout(() => cb('SIGNED_IN', SESSION), 0)
        return { data: { subscription: { unsubscribe: jest.fn() } } }
      },
    },
  }),
}))
const mockGetProfile = jest.fn()
jest.mock('@/lib/api', () => ({
  __esModule: true,
  claimNric: jest.fn(),
  syncProfile: jest.fn(() => Promise.resolve({})),
  getProfile: (...a: unknown[]) => mockGetProfile(...a),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
  tOr: (t: (k: string) => string, k: string, fallback: string) => (t(k) === k ? fallback : t(k)),
}))

beforeEach(() => {
  localStorage.clear(); sessionStorage.clear(); jest.clearAllMocks(); listeners.length = 0
  mockPath = '/auth/callback'
})

/** The apply page as a needs-nric student sees it: one button that opens the gate (apply/page.tsx). */
function ApplyStub() {
  const { showAuthGate } = useAuth()
  return <button onClick={() => showAuthGate('apply')}>apply page</button>
}

/** Google sign-in from Apply, back through /auth/callback, onto the apply page; waits for the popup. */
async function returnFromGoogle() {
  localStorage.setItem(KEY_PENDING_AUTH_ACTION, JSON.stringify({ reason: 'apply', courseId: null, at: Date.now() }))
  mockGetProfile.mockImplementation(() => new Promise((r) => setTimeout(() => r({ nric: null }), 1500)))
  const tree = (page: React.ReactNode) => <AuthProvider>{page}<AuthGateModal /></AuthProvider>
  const view = render(tree(<AuthCallback />))
  await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/scholarship/apply'), { timeout: 3000 })
  mockPath = '/scholarship/apply'
  view.rerender(tree(<ApplyStub />))
  await act(async () => { await new Promise((r) => setTimeout(r, 2000)) })
}

it('after Google sign-in from Apply, a new student lands on the apply page with the IC step open', async () => {
  await returnFromGoogle()
  expect(screen.getByText('authGate.icSubtitle')).toBeTruthy()
})

// (b) The popup is already on the IC step when its reason changes. The reset effect used to set the
// step back to 'login' while the advance effect still saw the old 'ic' and bailed out: the popup then
// showed the Google button to a student who is already signed in with Google.
it('stays on the IC step when an nric-required event switches the popup from apply to profile', async () => {
  await returnFromGoogle()
  await act(async () => { window.dispatchEvent(new CustomEvent('nric-required')) })
  expect(screen.getByText('authGate.icSubtitle')).toBeTruthy()
  expect(screen.queryByText('authGate.googleLogin')).toBeNull()
})

it('opens on the IC step again after a dismiss and a second press of Apply', async () => {
  await returnFromGoogle()
  fireEvent.click(screen.getByText('authGate.continueBrowsing'))
  expect(screen.queryByText('authGate.icSubtitle')).toBeNull()
  fireEvent.click(screen.getByText('apply page'))
  await act(async () => { await new Promise((r) => setTimeout(r, 0)) })
  expect(screen.getByText('authGate.icSubtitle')).toBeTruthy()
  expect(screen.queryByText('authGate.googleLogin')).toBeNull()
})

// (c) This browser's data was tagged to ANOTHER account (TD-458). The wipe on sign-in used to take
// the pending action with it: the callback had already read it and sent her to Apply, but nothing
// was left to resume, so no popup opened.
it('opens the IC step even when the browser data belonged to another account', async () => {
  localStorage.setItem(KEY_OWNER, 'u-old')
  localStorage.setItem(KEY_GRADES, JSON.stringify({ bm: 'A' }))
  await returnFromGoogle()
  expect(screen.getByText('authGate.icSubtitle')).toBeTruthy()
  expect(localStorage.getItem(KEY_GRADES)).toBeNull()   // the other account's data is still wiped
  expect(localStorage.getItem(KEY_OWNER)).toBe('u-new')
})
