/**
 * @jest-environment jsdom
 *
 * A signed-out visitor to /scholarship/application (the reminder emails link here) STAYS on the
 * page and sees a sign-in card. They used to be bounced to /scholarship/apply, which shows the one
 * programme open now: students of a closed cohort read that as a broken link.
 *
 * `t` echoes its key.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ScholarshipApplicationPage from './page'
import * as api from '@/lib/api'

const replace = jest.fn()
const showAuthGate = jest.fn()
let authState: { status: string; token: string | null; profile: null }

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
jest.mock('@/lib/auth-context', () => ({ useAuth: () => ({ ...authState, showAuthGate }) }))
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace }) }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}))
jest.mock('@/components/AppHeader', () => () => null)
jest.mock('@/components/AppFooter', () => () => null)
jest.mock('@/components/ScholarshipNextSteps', () => () => null)
jest.mock('@/components/ActionCentre', () => () => null)
jest.mock('@/components/scholarship/LazyInterviewBookingPanel', () => () => null)
jest.mock('@/lib/api')
const mockApi = api as jest.Mocked<typeof api>
type AppsReply = Awaited<ReturnType<typeof api.getMyScholarshipApplications>>
type AwardReply = Awaited<ReturnType<typeof api.getStudentAward>>

beforeEach(() => {
  jest.resetAllMocks()
  mockApi.getStudentAward.mockResolvedValue({ offer: null, is_minor: false } as AwardReply)
  mockApi.getMyScholarshipApplications.mockResolvedValue({ applications: [{ id: 1, status: 'submitted' }] } as unknown as AppsReply)
})

it('td-new-application-link-signed-out-bounce: a signed-out visitor stays, sees the card, and is not sent to /scholarship/apply', async () => {
  authState = { status: 'anonymous', token: null, profile: null }
  render(<ScholarshipApplicationPage />)
  expect(await screen.findByText('scholarship.application.signInTitle')).toBeTruthy()
  expect(replace).not.toHaveBeenCalled()
  expect(mockApi.getMyScholarshipApplications).not.toHaveBeenCalled()
})

it('the sign-in button asks for the "application" gate, which returns her to /scholarship/application', () => {
  authState = { status: 'anonymous', token: null, profile: null }
  render(<ScholarshipApplicationPage />)
  fireEvent.click(screen.getByText('scholarship.apply.signInButton'))
  expect(showAuthGate).toHaveBeenCalledWith('application')
})

it('signed in with a token: unchanged — the application loads, no sign-in card, no redirect', async () => {
  authState = { status: 'ready', token: 'tok', profile: null }
  render(<ScholarshipApplicationPage />)
  expect(await screen.findByText('scholarship.application.receivedTitle')).toBeTruthy()
  expect(screen.queryByText('scholarship.application.signInTitle')).toBeNull()
  expect(replace).not.toHaveBeenCalled()
})

it('needs-nric: unchanged — still sent to the apply page, where the IC step lives', async () => {
  authState = { status: 'needs-nric', token: 'tok', profile: null }
  render(<ScholarshipApplicationPage />)
  await waitFor(() => expect(replace).toHaveBeenCalledWith('/scholarship/apply'))
  expect(screen.queryByText('scholarship.application.signInTitle')).toBeNull()
})
