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
// Draws a marker for the award offer and the agreement link whenever the page hands it either.
jest.mock('@/components/scholarship/LazyApplicationAwardPanels', () => ({
  __esModule: true,
  default: (p: { award: unknown; bursary: { pdf_url?: string } | null }) => (
    <>
      {p.award ? <div data-testid="award-panel">award</div> : null}
      {p.bursary?.pdf_url ? <a href={p.bursary.pdf_url}>agreement-pdf</a> : null}
    </>
  ),
}))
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

it('the sign-in button asks for the "application" gate, which returns her to /scholarship/application', async () => {
  authState = { status: 'anonymous', token: null, profile: null }
  render(<ScholarshipApplicationPage />)
  fireEvent.click(await screen.findByText('scholarship.apply.signInButton'))
  expect(showAuthGate).toHaveBeenCalledWith('application')
})

it('signed in with a token: unchanged — the application loads, no sign-in card, no redirect', async () => {
  authState = { status: 'ready', token: 'tok', profile: null }
  render(<ScholarshipApplicationPage />)
  expect(await screen.findByText('scholarship.application.receivedTitle')).toBeTruthy()
  expect(screen.queryByText('scholarship.application.signInTitle')).toBeNull()
  expect(replace).not.toHaveBeenCalled()
})

// TD-458 shared phone (review round 1): signed out WHILE on the page — another tab, or a failed
// token refresh (both fire SIGNED_OUT). She is no longer redirected away, so the card must not
// draw on top of the last student's gift line, award offer or agreement link.
type BursaryReply = Awaited<ReturnType<typeof api.getBursaryAgreement>>
function loadStudentA() {
  mockApi.getMyScholarshipApplications.mockResolvedValue({
    applications: [{ id: 1, status: 'submitted', cohort_name: 'Synthetic Gift A' }],
  } as unknown as AppsReply)
  mockApi.getStudentAward.mockResolvedValue({
    offer: { id: 9, status: 'offered' }, acceptance_enabled: true, agreement_enabled: true, is_minor: false,
  } as unknown as AwardReply)
  mockApi.getBursaryAgreement.mockResolvedValue({ pdf_url: 'https://example.test/agreement-a.pdf' } as unknown as BursaryReply)
}

async function renderLoadedA() {
  loadStudentA()
  authState = { status: 'ready', token: 'tok-a', profile: null }
  const view = render(<ScholarshipApplicationPage />)
  expect(await screen.findByTestId('application-gift-line')).toBeTruthy()
  expect(await screen.findByTestId('award-panel')).toBeTruthy()
  expect(await screen.findByText('agreement-pdf')).toBeTruthy()
  return view
}

it('td-new-application-link-signed-out-bounce: signed out while loaded shows the sign-in card and nothing of the last student', async () => {
  const { rerender } = await renderLoadedA()
  authState = { status: 'anonymous', token: null, profile: null }
  rerender(<ScholarshipApplicationPage />)
  expect(await screen.findByText('scholarship.application.signInTitle')).toBeTruthy()
  expect(screen.queryByTestId('application-gift-line')).toBeNull()
  expect(screen.queryByText(/Synthetic Gift A/)).toBeNull()
  expect(screen.queryByTestId('application-one-at-a-time')).toBeNull()
  expect(screen.queryByTestId('award-panel')).toBeNull()
  expect(screen.queryByText('agreement-pdf')).toBeNull()
  expect(replace).not.toHaveBeenCalled()
})

it('td-new-application-link-signed-out-bounce: signed out, then another account signs in on the tab: loading, never the last student', async () => {
  const { rerender } = await renderLoadedA()
  authState = { status: 'anonymous', token: null, profile: null }
  rerender(<ScholarshipApplicationPage />)
  await screen.findByText('scholarship.application.signInTitle')
  // Student B's answers have not come back yet.
  mockApi.getMyScholarshipApplications.mockReturnValue(new Promise(() => {}) as ReturnType<typeof api.getMyScholarshipApplications>)
  mockApi.getStudentAward.mockReturnValue(new Promise(() => {}) as ReturnType<typeof api.getStudentAward>)
  authState = { status: 'ready', token: 'tok-b', profile: null }
  rerender(<ScholarshipApplicationPage />)
  expect(await screen.findByText('scholarship.apply.loading')).toBeTruthy()
  expect(screen.queryByTestId('application-gift-line')).toBeNull()
  expect(screen.queryByText('scholarship.application.receivedTitle')).toBeNull()
  expect(screen.queryByTestId('award-panel')).toBeNull()
  expect(screen.queryByText('agreement-pdf')).toBeNull()
  expect(mockApi.getMyScholarshipApplications).toHaveBeenLastCalledWith({ token: 'tok-b' })
})

it('needs-nric: unchanged — still sent to the apply page, where the IC step lives', async () => {
  authState = { status: 'needs-nric', token: 'tok', profile: null }
  render(<ScholarshipApplicationPage />)
  await waitFor(() => expect(replace).toHaveBeenCalledWith('/scholarship/apply'))
  expect(screen.queryByText('scholarship.application.signInTitle')).toBeNull()
})
