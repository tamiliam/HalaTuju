/**
 * @jest-environment jsdom
 *
 * TD-065 surface (13), the portal "complete your details" form: pre-fill, validation, the
 * register call and its payload, and the success and failure paths. Only the API layer is mocked.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import SponsorDetailsForm from './SponsorDetailsForm'
import { KEY_SPONSOR_PENDING, KEY_SPONSOR_REF } from '@/lib/storage'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('next/link', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <a>{children}</a> }))
const registerSponsor = jest.fn()
jest.mock('@/lib/api', () => ({ registerSponsor: (...a: unknown[]) => registerSponsor(...a) }))
const refreshAccount = jest.fn()
let auth: Record<string, unknown>
jest.mock('@/lib/sponsor-auth-context', () => ({ useSponsorAuth: () => auth }))

const submitBtn = () => screen.getByRole('button', { name: /sponsorAuth\.(submitDetails|submitting)/ }) as HTMLButtonElement
const nameBox = () => screen.getAllByRole('textbox')[0] as HTMLInputElement
const phoneBox = () => screen.getByPlaceholderText('sponsorAuth.phonePlaceholder') as HTMLInputElement

beforeEach(() => {
  registerSponsor.mockReset().mockResolvedValue({})
  refreshAccount.mockReset().mockResolvedValue(undefined)
  auth = { token: 'tok', account: null, session: null, refreshAccount }
  sessionStorage.clear()
})

function fillValid() {
  fireEvent.change(nameBox(), { target: { value: '  Made-up Sponsor  ' } })
  fireEvent.change(phoneBox(), { target: { value: '012-345 6789' } })
  fireEvent.change(screen.getByDisplayValue('sponsorAuth.sourcePlaceholder'), { target: { value: 'friend' } })
  fireEvent.click(screen.getByRole('checkbox'))
}

describe('TD-065 (13): SponsorDetailsForm', () => {
  it('is disabled until name, phone, source and consent are all given', () => {
    render(<SponsorDetailsForm />)
    expect(submitBtn().disabled).toBe(true)
    fireEvent.change(nameBox(), { target: { value: 'Made-up Sponsor' } })
    fireEvent.change(phoneBox(), { target: { value: '123456789' } })
    expect(submitBtn().disabled).toBe(true)
    fireEvent.change(screen.getByDisplayValue('sponsorAuth.sourcePlaceholder'), { target: { value: 'news' } })
    expect(submitBtn().disabled).toBe(true)
    fireEvent.click(screen.getByRole('checkbox'))
    expect(submitBtn().disabled).toBe(false)
  })

  it('shows the phone message for a too-short number, and strips non-digits as typed', () => {
    render(<SponsorDetailsForm />)
    fireEvent.change(phoneBox(), { target: { value: '12' } })
    expect(screen.getByText('sponsorAuth.phoneInvalid')).toBeTruthy()
    fireEvent.change(phoneBox(), { target: { value: '012-34a5 6789' } })
    expect(phoneBox().value).toBe('123456789')
    expect(screen.queryByText('sponsorAuth.phoneInvalid')).toBeNull()
  })

  it('pre-fills from the sign-up stash', () => {
    sessionStorage.setItem(KEY_SPONSOR_PENDING, JSON.stringify({ name: 'Made-up Stash', phone: '987654321', country: 'SG', source: 'event' }))
    render(<SponsorDetailsForm />)
    expect(nameBox().value).toBe('Made-up Stash')
    expect(phoneBox().value).toBe('987654321')
    expect(screen.getByDisplayValue('sponsorAuth.sourceOption.event')).toBeTruthy()
  })

  it('submits the trimmed name, stored phone, source and consent with the token, then clears the stash and refreshes', async () => {
    sessionStorage.setItem(KEY_SPONSOR_PENDING, '{}')
    sessionStorage.setItem(KEY_SPONSOR_REF, 'INVITE1')
    render(<SponsorDetailsForm />)
    fillValid()
    fireEvent.click(submitBtn())
    await waitFor(() => expect(refreshAccount).toHaveBeenCalledTimes(1))
    expect(registerSponsor).toHaveBeenCalledTimes(1)
    expect(registerSponsor).toHaveBeenCalledWith(
      { name: 'Made-up Sponsor', phone: '+60 123456789', source: 'friend', consent: true, ref: 'INVITE1' },
      { token: 'tok' },
    )
    expect(sessionStorage.getItem(KEY_SPONSOR_PENDING)).toBeNull()
    expect(sessionStorage.getItem(KEY_SPONSOR_REF)).toBeNull()
  })

  it('sends no ref key when there is no invite code', async () => {
    render(<SponsorDetailsForm />)
    fillValid()
    fireEvent.click(submitBtn())
    await waitFor(() => expect(registerSponsor).toHaveBeenCalledTimes(1))
    expect(registerSponsor.mock.calls[0][0]).not.toHaveProperty('ref')
  })

  it('a failed register prints registerFailed, does not refresh, and keeps the stash', async () => {
    registerSponsor.mockRejectedValue(new Error('boom'))
    sessionStorage.setItem(KEY_SPONSOR_PENDING, '{"name":"x"}')
    render(<SponsorDetailsForm />)
    fillValid()
    fireEvent.click(submitBtn())
    await waitFor(() => expect(screen.getByText('sponsorAuth.registerFailed')).toBeTruthy())
    expect(refreshAccount).not.toHaveBeenCalled()
    expect(sessionStorage.getItem(KEY_SPONSOR_PENDING)).toBe('{"name":"x"}')
    expect(submitBtn().disabled).toBe(false)
  })

  it('sends nothing without a token', () => {
    auth = { ...auth, token: null }
    render(<SponsorDetailsForm />)
    fillValid()
    fireEvent.submit(submitBtn().closest('form') as HTMLFormElement)
    expect(registerSponsor).not.toHaveBeenCalled()
  })
})
