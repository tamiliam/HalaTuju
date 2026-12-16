/**
 * @jest-environment jsdom
 *
 * TD-1155 control: the real AuthProvider, AuthGateModal and /auth/callback
 * together. A NEW student (no NRIC) who started Google sign-in from Apply
 * must land back on the apply page with the IC step already open. This plain
 * path passes on the current code; the failing paths are still being pinned
 * (see the TD-1155 split plan in the batch 42 hand-back).
 */
import { act, render, screen, waitFor } from '@testing-library/react'

import { AuthProvider } from '@/lib/auth-context'
import AuthGateModal from './AuthGateModal'
import AuthCallback from '@/app/auth/callback/page'
import { KEY_PENDING_AUTH_ACTION } from '@/lib/storage'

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

function ApplyStub() { return <p>apply page</p> }

it('after Google sign-in from Apply, a new student lands on the apply page with the IC step open', async () => {
  localStorage.setItem(KEY_PENDING_AUTH_ACTION, JSON.stringify({ reason: 'apply', courseId: null, at: Date.now() }))
  mockGetProfile.mockImplementation(() => new Promise((r) => setTimeout(() => r({ nric: null }), 1500)))
  const tree = (page: React.ReactNode) => <AuthProvider>{page}<AuthGateModal /></AuthProvider>
  const view = render(tree(<AuthCallback />))
  await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/scholarship/apply'), { timeout: 3000 })
  mockPath = '/scholarship/apply'
  view.rerender(tree(<ApplyStub />))
  await act(async () => { await new Promise((r) => setTimeout(r, 2000)) })
  expect(screen.getByText('authGate.icSubtitle')).toBeTruthy()
})
