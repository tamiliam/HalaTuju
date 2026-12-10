/**
 * @jest-environment jsdom
 *
 * A signed-out visitor who opened the gate from /scholarship/application (reminder-email link)
 * returns to /scholarship/application, never the apply form. The path is fixed in the modal: nothing
 * from storage or the URL decides it, so it cannot be an open redirect. `t` echoes its key.
 */
import { render, waitFor } from '@testing-library/react'

import AuthGateModal from './AuthGateModal'
import { APPLY_PROGRAMME_KEY } from '@/lib/applyReturn'

const mockPush = jest.fn()
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn() }),
  usePathname: () => '/scholarship/apply',
}))
jest.mock('@/lib/supabase', () => ({
  signInWithPhone: jest.fn(), verifyOTP: jest.fn(), signInWithGoogle: jest.fn(),
}))
jest.mock('@/lib/api', () => ({
  __esModule: true,
  claimNric: jest.fn(),
  syncProfile: jest.fn(() => Promise.resolve({})),
  getProfile: jest.fn(() => Promise.resolve({})),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
  tOr: (t: (k: string) => string, k: string, fallback: string) => (t(k) === k ? fallback : t(k)),
}))
jest.mock('@/lib/auth-context', () => ({
  useAuth: () => ({
    authGateReason: 'application',
    authGateCourseId: null,
    hideAuthGate: jest.fn(),
    isAuthenticated: true,          // a RETURNING user: the gate syncs and closes at once
    isAnonymous: false,
    token: 'tkn',
    session: { user: { user_metadata: {} } },
    status: 'ready',
    profile: null,
    refreshProfile: jest.fn(() => Promise.resolve()),
  }),
}))

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  jest.clearAllMocks()
})

it('returns to /scholarship/application even when an apply gift is remembered in the tab', async () => {
  sessionStorage.setItem(APPLY_PROGRAMME_KEY, 'sabah')
  render(<AuthGateModal />)
  await waitFor(() => expect(mockPush).toHaveBeenCalledWith('/scholarship/application'))
  expect(mockPush).not.toHaveBeenCalledWith(expect.stringContaining('/scholarship/apply?'))
})
