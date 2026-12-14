/**
 * @jest-environment jsdom
 *
 * TD-1073: returning to the browser tab (a new session object) or a renewed token must not reload
 * the profile and wipe what the student is typing in an open edit panel. A different student
 * signing in on the same tab still reloads everything.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

import ProfilePage from './page'
import { getProfile } from '@/lib/api'

const mockRouter = { push: jest.fn(), replace: jest.fn() }
const showAuthGate = jest.fn()
const sess = (id: string, token: string) => ({ access_token: token, user: { id, email: `${id}@example.com` } })
const mockAuth = {
  session: sess('u1', 't1') as unknown, token: 't1' as string | null, isAuthenticated: true, isLoading: false,
  showAuthGate, refreshProfile: jest.fn(() => Promise.resolve()),
}
const mockT = { t: (k: string) => k, locale: 'en' }

jest.mock('next/navigation', () => ({ useRouter: () => mockRouter }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}))
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))
jest.mock('@/lib/auth-context', () => ({ useAuth: () => mockAuth }))
jest.mock('@/lib/useOnboardingGuard', () => ({ useOnboardingGuard: () => ({ ready: true, loading: false, needsNric: false }) }))
jest.mock('@/components/ToastContext', () => ({ useToast: () => ({ showToast: jest.fn() }) }))
jest.mock('@/lib/usePostcodeAutofill', () => ({ usePostcodeAutofill: () => ({ edited: jest.fn(), lookup: jest.fn() }) }))
jest.mock('@/lib/api', () => ({
  getProfile: jest.fn(),
  getSavedCourses: jest.fn(() => Promise.resolve({ saved_courses: [] })),
  updateProfile: jest.fn(), claimNric: jest.fn(), unsaveCourse: jest.fn(), updateSavedCourseStatus: jest.fn(),
  sendVerificationEmail: jest.fn(), sendPhoneVerification: jest.fn(), checkPhoneVerification: jest.fn(),
}))
jest.mock('@/components/AppHeader', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/SchoolSelect', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/FamilyRosterFields', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/Toggle', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/profile/LazyGuardianContactSection', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/profile/LazyCourseInterestsSection', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/scholarship/LazyPathwayPicker', () => ({ __esModule: true, default: () => null }))

const BASE = {
  gender: 'female', nationality: 'malaysian', nric: '030303-02-2022', preferred_state: 'Kedah',
  address: '12 Jalan A', postal_code: '08000', city: 'Sungai Petani', household_income: 2500,
  household_size: 5, nric_locked: true,
}

describe('profile page keeps typing across tab return and token renewal', () => {
  beforeEach(() => {
    jest.clearAllMocks()
    window.history.replaceState({}, '', '/profile')
    mockAuth.session = sess('u1', 't1')
    mockAuth.token = 't1'
  })

  it('keeps typed text, then reloads for a different student', async () => {
    ;(getProfile as jest.Mock).mockImplementation(({ token }: { token: string }) =>
      Promise.resolve({ ...BASE, name: token === 't9' ? 'MEI LING' : 'AZLAN BIN TEST' }))
    const { rerender } = render(<ProfilePage />)
    await waitFor(() => expect(screen.getAllByText('profile.edit').length).toBe(5))
    fireEvent.click(screen.getAllByText('profile.edit')[0])
    const box = (await screen.findByLabelText('profile.name')) as HTMLInputElement
    expect(box.value).toBe('AZLAN BIN TEST')
    fireEvent.change(box, { target: { value: 'AZLAN BIN TEST Junior' } })

    mockAuth.session = sess('u1', 't1')   // tab return: new session object, same token and user
    rerender(<ProfilePage />)
    mockAuth.session = sess('u1', 't2'); mockAuth.token = 't2'   // renewal: new token, same user
    rerender(<ProfilePage />)
    expect((screen.getByLabelText('profile.name') as HTMLInputElement).value).toBe('AZLAN BIN TEST Junior')
    expect(getProfile).toHaveBeenCalledTimes(1)

    mockAuth.session = sess('u9', 't9'); mockAuth.token = 't9'   // someone else signs in
    rerender(<ProfilePage />)
    await waitFor(() => expect(getProfile).toHaveBeenCalledTimes(2))
    expect(getProfile).toHaveBeenLastCalledWith({ token: 't9' })
    await waitFor(() => expect((screen.getByLabelText('profile.name') as HTMLInputElement).value).toBe('MEI LING'))
  })
})
