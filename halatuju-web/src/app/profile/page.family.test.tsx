/**
 * @jest-environment jsdom
 *
 * Family list P3, the PROFILE door: what a /profile Save sends for the family fields.
 * (The Story door is pinned in lib/__tests__/familyListContract.test.tsx.)
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import ProfilePage from './page'
import { getProfile, updateProfile } from '@/lib/api'

const mockRouter = { push: jest.fn(), replace: jest.fn() }
const mockAuth = {
  session: { user: { email: 'stu@example.com' } }, token: 'tkn', isAuthenticated: true, isLoading: false,
  showAuthGate: jest.fn(), refreshProfile: jest.fn(() => Promise.resolve()),
}
const mockT = { t: (k: string) => k, locale: 'en' }
const mockToast = { showToast: jest.fn() }
const mockGuard = { ready: true, loading: false, needsNric: false }
const mockPostcode = { edited: jest.fn(), lookup: jest.fn() }

jest.mock('next/navigation', () => ({ useRouter: () => mockRouter }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}))
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))
jest.mock('@/lib/auth-context', () => ({ useAuth: () => mockAuth }))
jest.mock('@/lib/useOnboardingGuard', () => ({ useOnboardingGuard: () => mockGuard }))
jest.mock('@/components/ToastContext', () => ({ useToast: () => mockToast }))
jest.mock('@/lib/usePostcodeAutofill', () => ({ usePostcodeAutofill: () => mockPostcode }))
jest.mock('@/lib/api', () => ({
  getProfile: jest.fn(),
  getSavedCourses: jest.fn(() => Promise.resolve({ saved_courses: [] })),
  updateProfile: jest.fn(() => Promise.resolve({ message: 'ok' })),
  claimNric: jest.fn(), unsaveCourse: jest.fn(), updateSavedCourseStatus: jest.fn(),
  sendVerificationEmail: jest.fn(() => Promise.resolve({})),
  sendPhoneVerification: jest.fn(), checkPhoneVerification: jest.fn(),
}))
jest.mock('@/components/AppHeader', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/SchoolSelect', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/FamilyRosterFields', () => ({ __esModule: true,
  // A button stands in for typing a parent's name (Data Safety S2: the list is sent only when changed).
  default: ({ onUpdate }: { onUpdate: (k: string, v: string) => void }) =>
    <button data-testid="roster" onClick={() => onUpdate('fatherName', 'SAMPLE FATHER B')} /> }))
jest.mock('@/components/Toggle', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/profile/LazyGuardianContactSection', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/profile/LazyCourseInterestsSection', () => ({
  __esModule: true, default: () => <div data-testid="interests" />,
}))
jest.mock('@/components/scholarship/LazyPathwayPicker', () => ({
  __esModule: true, default: () => <div data-testid="pathway-picker" />,
}))

const profileMock = getProfile as jest.Mock
const updateMock = updateProfile as jest.Mock
const BASE = {
  name: 'TEST STUDENT', gender: 'female', nationality: 'malaysian', nric: '030303-02-2022',
  preferred_state: 'Kedah', address: '12 Jalan A', postal_code: '08000', city: 'Sungai Petani',
  household_income: 2500, household_size: 5, angka_giliran: 'AB123C456',
  contact_email: 'c@example.com', contact_email_verified: true, contact_phone: '012-345 6789',
  merit_score: 88.5, school: 'SMK Test', nric_locked: true,
}
async function saveFamily(profile: Record<string, unknown>) {
  profileMock.mockResolvedValue({ ...BASE, ...profile })
  render(<ProfilePage />)
  await waitFor(() => expect(screen.getAllByText('profile.edit').length).toBeGreaterThan(0))
  fireEvent.click(screen.getAllByText('profile.edit')[3])
  fireEvent.change(screen.getByDisplayValue('5'), { target: { value: '6' } })
  // Data Safety S2: only the family keys that changed are sent.
  fireEvent.click(screen.getByTestId('roster'))
  await act(async () => { fireEvent.click(screen.getByText('profile.save')) })
  await waitFor(() => expect(updateMock).toHaveBeenCalled())
  return updateMock.mock.calls[0][0] as Record<string, unknown>
}
beforeEach(() => { jest.clearAllMocks(); localStorage.clear(); window.history.replaceState({}, '', '/profile') })

// Review round 1: only the changed keys travel, inside the family list too. The split's own
// normalising (null until answered, moved-out capped) is pinned in familyListContract.test.tsx.
const UNTOUCHED = ['siblings_finished_tertiary', 'siblings_finished_away', 'other_family_members',
  'mother_name', 'siblings_in_tertiary']

describe('profile save: family list contract', () => {
  it('an old row with no members named: the stored list and split are never resent as null or 0', async () => {
    const p = await saveFamily({ siblings_in_tertiary: 1, other_family_members: [{ role: 'brother', occupation: 'gov' }] })
    expect(p).toMatchObject({ father_name: 'SAMPLE FATHER B', household_size: 6 })
    for (const k of UNTOUCHED) expect(p).not.toHaveProperty(k)
  })

  it('a stored number and member names stay on the server, untouched', async () => {
    const p = await saveFamily({ siblings_in_tertiary: 1, siblings_finished_tertiary: 3, siblings_finished_away: 2,
      other_family_members: [{ role: 'sister', occupation: 'gov', name: 'Sample Name A' }] })
    for (const k of UNTOUCHED) expect(p).not.toHaveProperty(k)
    expect(p).not.toHaveProperty('clear_fields')
  })
})
