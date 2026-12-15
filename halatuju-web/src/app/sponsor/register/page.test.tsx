/**
 * @jest-environment jsdom
 *
 * TD-065 surface (13): the sponsor register form (`register/page.tsx`). Field input, validation
 * messages, the submit gate, the sign-up and register calls with their payloads, and the success
 * (session / confirm-your-email) and failure paths. Only the API layer and Supabase are mocked.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import SponsorRegisterPage from './page'
import { KEY_SPONSOR_PENDING, KEY_SPONSOR_REF } from '@/lib/storage'

const push = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push, replace: jest.fn() }) }))
jest.mock('next/link', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <a>{children}</a> }))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/lib/messagesSponsor', () => ({}))
jest.mock('@/components/BrandLogo', () => () => null)
const signUp = jest.fn()
const google = jest.fn()
jest.mock('@/lib/sponsor-supabase', () => ({
  sponsorSignUpWithPassword: (...a: unknown[]) => signUp(...a),
  sponsorSignInWithGoogle: (...a: unknown[]) => google(...a),
}))
const registerSponsor = jest.fn()
jest.mock('@/lib/api', () => ({ registerSponsor: (...a: unknown[]) => registerSponsor(...a) }))

const submit = () => screen.getByRole('button', { name: /sponsorAuth\.(signUp|creating)$/ }) as HTMLButtonElement
const textbox = (i: number) => screen.getAllByRole('textbox')[i] as HTMLInputElement
const pw = () => document.querySelectorAll('input[type="password"]')
const phone = () => screen.getByPlaceholderText('sponsorAuth.phonePlaceholder') as HTMLInputElement

function fillValid() {
  fireEvent.change(textbox(0), { target: { value: ' Made-up Sponsor ' } })
  fireEvent.change(document.querySelector('input[type="email"]')!, { target: { value: ' made-up@example.com ' } })
  fireEvent.change(pw()[0], { target: { value: 'Abcdefg1' } })
  fireEvent.change(pw()[1], { target: { value: 'Abcdefg1' } })
  fireEvent.change(phone(), { target: { value: '012-345 6789' } })
  fireEvent.change(screen.getByDisplayValue('sponsorAuth.sourcePlaceholder'), { target: { value: 'social' } })
  fireEvent.click(screen.getByRole('checkbox'))
}

beforeEach(() => {
  push.mockReset(); signUp.mockReset(); google.mockReset(); registerSponsor.mockReset().mockResolvedValue({})
  sessionStorage.clear()
})

describe('TD-065 (13): sponsor register form, validation', () => {
  it('starts disabled and enables only when every field is valid', () => {
    render(<SponsorRegisterPage />)
    expect(submit().disabled).toBe(true)
    fillValid()
    expect(submit().disabled).toBe(false)
  })

  it.each([
    ['a mismatched password', () => fireEvent.change(pw()[1], { target: { value: 'Different1' } })],
    ['a weak password', () => { fireEvent.change(pw()[0], { target: { value: 'abcdefgh' } }); fireEvent.change(pw()[1], { target: { value: 'abcdefgh' } }) }],
    ['a bad email', () => fireEvent.change(document.querySelector('input[type="email"]')!, { target: { value: 'nope' } })],
    ['a short phone', () => fireEvent.change(phone(), { target: { value: '12' } })],
    ['no source', () => fireEvent.change(screen.getByDisplayValue('sponsorAuth.sourceOption.social'), { target: { value: '' } })],
    ['no consent', () => fireEvent.click(screen.getByRole('checkbox'))],
    ['a blank name', () => fireEvent.change(textbox(0), { target: { value: '   ' } })],
  ])('stays disabled with %s', (_n, spoil) => {
    render(<SponsorRegisterPage />)
    fillValid()
    spoil()
    expect(submit().disabled).toBe(true)
    fireEvent.submit(submit().closest('form') as HTMLFormElement)
    expect(signUp).not.toHaveBeenCalled()
  })

  it('shows each message only for the field it belongs to', () => {
    render(<SponsorRegisterPage />)
    expect(screen.queryByText('sponsorAuth.emailInvalid')).toBeNull()
    expect(screen.queryByText('sponsorAuth.pwMismatch')).toBeNull()
    expect(screen.queryByText('sponsorAuth.phoneInvalid')).toBeNull()
    fireEvent.change(document.querySelector('input[type="email"]')!, { target: { value: 'nope' } })
    expect(screen.getByText('sponsorAuth.emailInvalid')).toBeTruthy()
    fireEvent.change(pw()[0], { target: { value: 'Abcdefg1' } })
    fireEvent.change(pw()[1], { target: { value: 'Abcdefg2' } })
    expect(screen.getByText('sponsorAuth.pwMismatch')).toBeTruthy()
    fireEvent.change(phone(), { target: { value: '12' } })
    expect(screen.getByText('sponsorAuth.phoneInvalid')).toBeTruthy()
    fireEvent.change(pw()[1], { target: { value: 'Abcdefg1' } })
    expect(screen.queryByText('sponsorAuth.pwMismatch')).toBeNull()
  })

  it('ticks the password rules as they pass', () => {
    render(<SponsorRegisterPage />)
    expect(screen.getByText('• sponsorAuth.pwMinLength')).toBeTruthy()
    fireEvent.change(pw()[0], { target: { value: 'Abcdefg1' } })
    expect(screen.getByText('✓ sponsorAuth.pwMinLength')).toBeTruthy()
    expect(screen.getByText('✓ sponsorAuth.pwMixedCase')).toBeTruthy()
    expect(screen.getByText('✓ sponsorAuth.pwNumber')).toBeTruthy()
  })

  it('keeps only digits in the phone box and shows the chosen country dial code', () => {
    render(<SponsorRegisterPage />)
    fireEvent.change(phone(), { target: { value: '+0 12-3a45' } })
    expect(phone().value).toBe('12345')
    fireEvent.change(screen.getByDisplayValue(/Malaysia/), { target: { value: 'SG' } })
    expect(screen.getByText(/\+65$/)).toBeTruthy()
  })
})

describe('TD-065 (13): sponsor register form, submit', () => {
  it('with a session: signs up, registers with the exact payload and token, clears the stash, goes to /sponsor', async () => {
    signUp.mockResolvedValue({ data: { session: { access_token: 'sess-tok' } }, error: null })
    sessionStorage.setItem(KEY_SPONSOR_REF, 'INVITE1')
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(push).toHaveBeenCalledWith('/sponsor'))
    expect(signUp).toHaveBeenCalledWith('made-up@example.com', 'Abcdefg1', 'Made-up Sponsor')
    expect(registerSponsor).toHaveBeenCalledTimes(1)
    expect(registerSponsor).toHaveBeenCalledWith(
      { name: 'Made-up Sponsor', phone: '+60 123456789', source: 'social', consent: true, ref: 'INVITE1' },
      { token: 'sess-tok' },
    )
    expect(sessionStorage.getItem(KEY_SPONSOR_PENDING)).toBeNull()
    expect(sessionStorage.getItem(KEY_SPONSOR_REF)).toBeNull()
  })

  it('omits ref when there is no invite code', async () => {
    signUp.mockResolvedValue({ data: { session: { access_token: 't' } }, error: null })
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(registerSponsor).toHaveBeenCalledTimes(1))
    expect(registerSponsor.mock.calls[0][0]).not.toHaveProperty('ref')
  })

  it('without a session: stashes the details, shows the confirm-your-email screen, registers nothing', async () => {
    signUp.mockResolvedValue({ data: { session: null }, error: null })
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(screen.getByText('sponsorAuth.confirmTitle')).toBeTruthy())
    expect(screen.getByText('made-up@example.com')).toBeTruthy()
    expect(registerSponsor).not.toHaveBeenCalled()
    expect(push).not.toHaveBeenCalled()
    expect(JSON.parse(sessionStorage.getItem(KEY_SPONSOR_PENDING)!)).toEqual(
      { name: 'Made-up Sponsor', phone: '123456789', country: 'MY', source: 'social' },
    )
  })

  it('a sign-up error is printed, the form stays, nothing is registered', async () => {
    signUp.mockResolvedValue({ data: {}, error: { message: 'User already registered' } })
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(screen.getByText('User already registered')).toBeTruthy())
    expect(registerSponsor).not.toHaveBeenCalled()
    expect(submit().disabled).toBe(false)
  })

  it('a captcha sign-up error prints the plain captcha words, with the Google line', async () => {
    signUp.mockResolvedValue({ data: {}, error: { code: 'captcha_blocked', message: 'x', name: 'CaptchaError', status: 0 } })
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(screen.getByText('sponsorAuth.captchaBlocked sponsorAuth.captchaGoogle')).toBeTruthy())
  })

  it('a failed register after sign-up prints registerFailed and does not navigate', async () => {
    signUp.mockResolvedValue({ data: { session: { access_token: 't' } }, error: null })
    registerSponsor.mockRejectedValue(new Error('boom'))
    render(<SponsorRegisterPage />)
    fillValid()
    fireEvent.click(submit())
    await waitFor(() => expect(screen.getByText('sponsorAuth.registerFailed')).toBeTruthy())
    expect(push).not.toHaveBeenCalled()
    expect(submit().disabled).toBe(false)
  })

  it('Google sign-up: calls the Google sign-in, and prints its error', async () => {
    google.mockResolvedValue({ error: { message: 'google down' } })
    render(<SponsorRegisterPage />)
    fireEvent.click(screen.getByRole('button', { name: /sponsorAuth\.signUpGoogle/ }))
    await waitFor(() => expect(screen.getByText('google down')).toBeTruthy())
    expect(google).toHaveBeenCalledTimes(1)
    expect(signUp).not.toHaveBeenCalled()
  })
})
