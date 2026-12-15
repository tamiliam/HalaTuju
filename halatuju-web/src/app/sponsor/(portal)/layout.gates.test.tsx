/**
 * @jest-environment jsdom
 *
 * TD-065 surface (12): the sponsor portal's account-state gates (`layout.tsx`).
 * The real layout, the real SponsorPortalProvider run; only the
 * API layer (`@/lib/api`, the Supabase client) is mocked, and the heavy child forms are stubs that
 * name themselves. Each gate state must render its own screen and nothing behind it.
 */
import { render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import SponsorPortalLayout from './layout'
import { SponsorAuthContext } from '@/lib/sponsor-auth-context'

const replace = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace }) }))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/lib/messagesSponsor', () => ({}))
const superseded = jest.fn()
jest.mock('@/lib/sessionPolicy', () => ({ wasScopeSuperseded: (...a: unknown[]) => superseded(...a) }))
jest.mock('@/lib/sponsor-supabase', () => ({ getSponsorSession: jest.fn(), getSponsorSupabase: jest.fn() }))

const getSponsorPool = jest.fn()
const waitingCount = jest.fn()
jest.mock('@/lib/api', () => ({
  getStudentsWaitingCount: (...a: unknown[]) => waitingCount(...a),
  getSponsorPool: (...a: unknown[]) => getSponsorPool(...a),
  getSponsorWallet: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorImpact: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorActivity: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorCommunity: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorStatement: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorTrust: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorGraduationMessages: jest.fn().mockRejectedValue(new Error('x')),
  getSponsorReferrals: jest.fn().mockRejectedValue(new Error('x')),
}))

jest.mock('@/components/SponsorLanding', () => ({ __esModule: true, default: ({ count }: { count: number }) => <div>LANDING {count}</div> }))
jest.mock('@/components/SponsorDetailsForm', () => ({ __esModule: true, default: () => <div>DETAILS FORM</div> }))
jest.mock('@/components/SponsorNotifyPrefs', () => ({ __esModule: true, default: () => <div>NOTIFY PREFS</div> }))
jest.mock('@/components/sponsors/SponsorTermsWizard', () => ({
  __esModule: true,
  default: ({ accountName }: { accountName: string }) => <div>TERMS WIZARD {accountName}</div>,
}))
jest.mock('@/components/sponsor/SponsorShell', () => ({
  __esModule: true,
  default: ({ children, nav }: { children: ReactNode; nav?: boolean }) => (
    <div data-testid="chrome" data-nav={nav ? 'yes' : 'no'}>{children}</div>
  ),
  SponsorCard: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}))

type Acct = Record<string, unknown> | null
function renderGate(over: { signedIn?: boolean; isLoading?: boolean; account?: Acct }) {
  const value = {
    session: null, token: 'tok', isLoading: over.isLoading ?? false,
    isSignedIn: over.signedIn ?? true, account: over.account ?? null,
    refreshAccount: jest.fn(),
  } as never
  return render(
    <SponsorAuthContext.Provider value={value}>
      <SponsorPortalLayout><div>PORTAL CHILD</div></SponsorPortalLayout>
    </SponsorAuthContext.Provider>,
  )
}
const approved = { id: 1, name: 'Made-up Sponsor', status: 'approved', profile_complete: true }

beforeEach(() => {
  // Never resolves unless a test asks: a count landing after the test ends would set state outside act().
  waitingCount.mockReset().mockReturnValue(new Promise(() => {}))
  replace.mockReset(); superseded.mockReset().mockReturnValue(false)
  getSponsorPool.mockReset().mockResolvedValue({ students: [] })
})

describe('TD-065 (12): sponsor portal gates', () => {
  it('signed out: the public landing with the waiting count, no portal, no chrome', async () => {
    waitingCount.mockResolvedValue({ count: 5 })
    renderGate({ signedIn: false })
    await waitFor(() => expect(screen.getByText('LANDING 5')).toBeTruthy())
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
    expect(screen.queryByTestId('chrome')).toBeNull()
    expect(replace).not.toHaveBeenCalled()
  })

  it('signed out after a supersede: sends the tab to /sponsor/login', async () => {
    superseded.mockReturnValue(true)
    renderGate({ signedIn: false })
    await waitFor(() => expect(replace).toHaveBeenCalledWith('/sponsor/login'))
  })

  it('signed in but still loading: the loading line only', () => {
    renderGate({ isLoading: true, account: approved })
    expect(screen.getByText('common.loading')).toBeTruthy()
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
  })

  it('not registered yet: the details form, never the portal', () => {
    renderGate({ account: { registered: false } })
    expect(screen.getByText('DETAILS FORM')).toBeTruthy()
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
  })

  it('registered but profile incomplete: the details form even if approved', () => {
    renderGate({ account: { ...approved, profile_complete: false } })
    expect(screen.getByText('DETAILS FORM')).toBeTruthy()
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
  })

  it('needs terms: the terms wizard, ahead of the status screens, with no tabs', () => {
    renderGate({ account: { ...approved, terms: { needs_terms: true } } })
    expect(screen.getByText('TERMS WIZARD Made-up Sponsor')).toBeTruthy()
    expect(screen.getByTestId('chrome').getAttribute('data-nav')).toBe('no')
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
  })

  it('pending: the pending title and body; no portal, no tabs', () => {
    renderGate({ account: { ...approved, status: 'pending' } })
    expect(screen.getByText('sponsorPortal.pendingTitle')).toBeTruthy()
    expect(screen.getByText('sponsorPortal.pendingBody')).toBeTruthy()
    expect(screen.getByTestId('chrome').getAttribute('data-nav')).toBe('no')
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
    expect(getSponsorPool).not.toHaveBeenCalled()
  })

  it.each(['suspended', 'rejected'])('%s: the inactive screen; no portal and no pool fetch', (status) => {
    renderGate({ account: { ...approved, status } })
    expect(screen.getByText('sponsorPortal.inactiveTitle')).toBeTruthy()
    expect(screen.getByText('sponsorPortal.inactiveBody')).toBeTruthy()
    expect(screen.getByTestId('chrome').getAttribute('data-nav')).toBe('no')
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
    expect(getSponsorPool).not.toHaveBeenCalled()
  })

  it('approved: loading until the pool probe settles, then the children inside tabbed chrome', async () => {
    renderGate({ account: approved })
    expect(screen.getByText('common.loading')).toBeTruthy()
    await waitFor(() => expect(screen.getByText('PORTAL CHILD')).toBeTruthy())
    expect(getSponsorPool).toHaveBeenCalledWith({ token: 'tok' })
    expect(screen.getByTestId('chrome').getAttribute('data-nav')).toBe('yes')
    expect(screen.queryByText('sponsorPortal.pendingTitle')).toBeNull()
  })

  it('approved with the pool switched off (probe fails): coming-soon plus prefs, not the children', async () => {
    getSponsorPool.mockRejectedValue(new Error('404'))
    renderGate({ account: approved })
    await waitFor(() => expect(screen.getByText('sponsorPortal.approvedTitle')).toBeTruthy())
    expect(screen.getByText('sponsorPortal.approvedBody')).toBeTruthy()
    expect(screen.getByText('sponsorPortal.comingSoon')).toBeTruthy()
    expect(screen.getByText('NOTIFY PREFS')).toBeTruthy()
    expect(screen.queryByText('PORTAL CHILD')).toBeNull()
  })
})
