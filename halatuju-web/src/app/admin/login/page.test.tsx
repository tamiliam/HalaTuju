/**
 * @jest-environment jsdom
 *
 * Admin sign-in → where the owed-password-change flag is READ (TD-322, review F4d).
 *
 * The server writes `must_change_password` to `app_metadata` (only the service role can); any
 * signed-in browser can rewrite `user_metadata`. So the page must follow `app_metadata` whenever it
 * carries the flag, and fall back to `user_metadata` only for an account no server writer has
 * touched since the move. The api's set-password gate decides for itself; this pins the routing.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import AdminLoginPage from './page'

const push = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push, replace: jest.fn() }) }))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/components/BrandLogo', () => () => null)
jest.mock('@/lib/oauthOrigin', () => ({ enforceCanonicalOrigin: jest.fn() }))
jest.mock('@/lib/sessionPolicy', () => ({
  enforceSingleScope: jest.fn().mockResolvedValue(undefined),
  consumeSuperseded: () => false,
}))
const signIn = jest.fn()
const signOut = jest.fn().mockResolvedValue(undefined)
const resetPw = jest.fn()
jest.mock('@/lib/admin-supabase', () => ({
  adminSignInWithPassword: (...a: unknown[]) => signIn(...a),
  adminSignInWithGoogle: jest.fn(),
  adminResetPassword: (...a: unknown[]) => resetPw(...a),
  adminSignOut: () => signOut(),
}))

const daysAgo = (n: number) => new Date(Date.now() - n * 86_400_000).toISOString()

function signInAs(user: { app_metadata?: object; user_metadata?: object }) {
  signIn.mockResolvedValue({ data: { session: { access_token: 'tok', user } }, error: null })
}

async function submit() {
  render(<AdminLoginPage />)
  fireEvent.change(screen.getByPlaceholderText('admin@organisation.com'),
    { target: { value: 'a@example.org' } })
  fireEvent.change(screen.getByPlaceholderText('admin.enterPassword'),
    { target: { value: 'secret-pass' } })
  fireEvent.click(screen.getByRole('button', { name: 'admin.signIn' }))
}

beforeEach(() => {
  push.mockReset(); signIn.mockReset(); signOut.mockClear()
  global.fetch = jest.fn().mockResolvedValue({
    json: async () => ({ is_admin: true, role: 'org_admin', temp_password_ttl_days: 7 }),
  }) as unknown as typeof fetch
})

describe('admin sign-in reads the owed-password flag from app_metadata first (TD-322)', () => {
  it('sends a server-flagged account to set its password', async () => {
    signInAs({ app_metadata: { must_change_password: true, temp_password_issued_at: daysAgo(1) } })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/admin/set-password'))
  })

  it('ignores a flag the browser wrote when app_metadata says it is done', async () => {
    signInAs({
      app_metadata: { must_change_password: false },
      user_metadata: { must_change_password: true, temp_password_issued_at: daysAgo(1) },
    })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalled())
    expect(push).not.toHaveBeenCalledWith('/admin/set-password')
  })

  it('falls back to user_metadata only when app_metadata carries no flag', async () => {
    signInAs({
      app_metadata: { provider: 'email' },
      user_metadata: { must_change_password: true, temp_password_issued_at: daysAgo(1) },
    })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/admin/set-password'))
  })

  it('refuses an unchanged temp password past the served TTL, read from app_metadata', async () => {
    signInAs({ app_metadata: { must_change_password: true, temp_password_issued_at: daysAgo(10) } })
    await submit()
    await waitFor(() => expect(screen.getByText('errors.tempPasswordExpired')).toBeTruthy())
    expect(signOut).toHaveBeenCalled()
    expect(push).not.toHaveBeenCalled()
    expect(screen.queryByText('errors.invitedHint')).toBeNull()
  })
})

describe('a sign-in that fails says who to ask (staff lifecycle, 2026-10-09)', () => {
  it('adds ONE line under a wrong password — the same line for every address', async () => {
    // Never "your invitation was cancelled": said to whoever typed an address, that would tell a
    // stranger which addresses were ever invited.
    signIn.mockResolvedValue({ data: {}, error: { message: 'Invalid login credentials' } })
    await submit()
    await waitFor(() => expect(screen.getByText('Invalid login credentials')).toBeTruthy())
    expect(screen.getByText('errors.invitedHint')).toBeTruthy()
  })

  it('adds it under "no admin access" too', async () => {
    signInAs({ app_metadata: {} })
    global.fetch = jest.fn().mockResolvedValue({ json: async () => ({ is_admin: false }) }) as unknown as typeof fetch
    await submit()
    await waitFor(() => expect(screen.getByText('errors.noAdminAccess')).toBeTruthy())
    expect(screen.getByText('errors.invitedHint')).toBeTruthy()
  })

  it('tells the holder of a WITHDRAWN account so, in place of "no admin access"', async () => {
    signInAs({ app_metadata: {} })
    global.fetch = jest.fn().mockResolvedValue({
      json: async () => ({ is_admin: false, withdrawn: true }) }) as unknown as typeof fetch
    await submit()
    await waitFor(() => expect(screen.getByText('errors.accessWithdrawn')).toBeTruthy())
    expect(screen.queryByText('errors.noAdminAccess')).toBeNull()
    expect(signOut).toHaveBeenCalled()
  })
})

describe('a failed security check shows plain words, never Supabase raw captcha text (captcha repair)', () => {
  it('blocked: the blocked words plus the Google line, and no invited hint', async () => {
    signIn.mockResolvedValue({ data: {}, error: { code: 'captcha_blocked', message: 'x', name: 'CaptchaError', status: 0 } })
    await submit()
    await waitFor(() => expect(screen.getByText('admin.loginCaptcha.blocked admin.loginCaptcha.google')).toBeTruthy())
    expect(screen.queryByText('errors.invitedHint')).toBeNull()
  })

  it('a raw Supabase captcha refusal is mapped to the failed words', async () => {
    signIn.mockResolvedValue({ data: {}, error: { message: 'captcha protection: request disallowed (timeout-or-duplicate)' } })
    await submit()
    await waitFor(() => expect(screen.getByText('admin.loginCaptcha.failed admin.loginCaptcha.google')).toBeTruthy())
    expect(screen.queryByText(/captcha protection/)).toBeNull()
  })

  it('the reset step has no Google button, so its words carry no Google line', async () => {
    resetPw.mockResolvedValue({ data: {}, error: { code: 'captcha_blocked', message: 'x', name: 'CaptchaError', status: 0 } })
    render(<AdminLoginPage />)
    fireEvent.click(screen.getByRole('button', { name: 'admin.forgotPassword' }))
    expect(screen.queryByRole('button', { name: /admin.signInGoogle/ })).toBeNull()
    fireEvent.change(screen.getByPlaceholderText('admin@organisation.com'), { target: { value: 'a@example.org' } })
    fireEvent.click(screen.getByRole('button', { name: 'admin.sendResetLink' }))
    await waitFor(() => expect(screen.getByText('admin.loginCaptcha.blocked')).toBeTruthy())
    expect(screen.queryByText(/admin\.loginCaptcha\.google/)).toBeNull()
  })
})

describe('a signed-out visit returns to the page it came from (#86, review round 1)', () => {
  afterEach(() => { window.history.pushState({}, '', '/'); window.sessionStorage.clear() })

  it('a safe ?next= wins over the landing after a password sign-in', async () => {
    window.history.pushState({}, '', '/admin/login?next=%2Fadmin%2Fscholarship%2F513')
    signInAs({ app_metadata: {} })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/admin/scholarship/513'))
  })

  it('a pending temporary password wins over ?next= (review round 2)', async () => {
    window.history.pushState({}, '', '/admin/login?next=%2Fadmin%2Fscholarship%2F513')
    signInAs({ app_metadata: { must_change_password: true, temp_password_issued_at: daysAgo(1) } })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/admin/set-password'))
    expect(push).not.toHaveBeenCalledWith('/admin/scholarship/513')
  })

  it('a hostile ?next= is ignored: the landing as before', async () => {
    window.history.pushState({}, '', '/admin/login?next=%2F%2Fevil.example')
    signInAs({ app_metadata: {} })
    await submit()
    await waitFor(() => expect(push).toHaveBeenCalled())
    expect(push.mock.calls[0][0]).toMatch(/^\/admin/)
    expect(push).not.toHaveBeenCalledWith('//evil.example')
  })

  it('the Google button keeps the page for the OAuth callback', async () => {
    window.history.pushState({}, '', '/admin/login?next=%2Fadmin%2Fscholarship%2F513')
    const supa = await import('@/lib/admin-supabase')
    ;(supa.adminSignInWithGoogle as jest.Mock).mockResolvedValue({ data: {}, error: null })
    render(<AdminLoginPage />)
    fireEvent.click(screen.getByRole('button', { name: /admin.signInGoogle/ }))
    const { takeRememberedAdminNext } = await import('@/lib/adminReturnPath')
    await waitFor(() => expect(takeRememberedAdminNext()).toBe('/admin/scholarship/513'))
  })
})

describe('S6b: sign_in_retry is a hiccup, not a refusal', () => {
  it('says try again in plain words, keeps the form, and does not say no access', async () => {
    signInAs({})
    global.fetch = jest.fn().mockResolvedValue({
      status: 503, json: async () => ({ code: 'sign_in_retry' }),
    }) as unknown as typeof fetch
    await submit()
    expect(await screen.findByText('errors.signInRetry')).toBeTruthy()
    expect(screen.queryByText('errors.noAdminAccess')).toBeNull()
    expect(push).not.toHaveBeenCalled()
    expect(screen.getByPlaceholderText('admin.enterPassword')).toBeTruthy()
  })
})
