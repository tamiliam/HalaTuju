/**
 * @jest-environment jsdom
 *
 * TD-966 (owner, 12 Dec 2026): each organisation has its own copy of an email's wording. The editor
 * says plainly whose wording it is (the server's `wording`), and only an organisation's OWN copy
 * offers the way back to the platform default.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import PartnerTemplateEditor from './PartnerTemplateEditor'
import * as api from '@/lib/admin-api'

jest.mock('@/lib/admin-api')
const mockApi = api as jest.Mocked<typeof api>

const tpl = (wording?: 'own' | 'default' | 'platform') => ({
  kind: 'invite_admin',
  enabled: true,
  to_student: false,
  to_reviewer: false,
  subject: 'Subject',
  body: 'Dear {name}, {access} {login_link} {team_signoff}',
  placeholders: [],
  wording,
  updated_by_email: '',
  updated_at: null,
  last_sent_at: null,
  last_sent_orgs: 0,
})

const t = (k: string) => k
const P = 'admin.sources.emails'

const show = (wording?: 'own' | 'default' | 'platform', onSaved = jest.fn()) =>
  render(<PartnerTemplateEditor template={tpl(wording)} token="tok" onSaved={onSaved} onCancel={jest.fn()} t={t} />)

beforeEach(() => jest.clearAllMocks())

describe('whose wording it is', () => {
  it.each([
    ['own', 'wordingOwn'],
    ['default', 'wordingDefault'],
    ['platform', 'wordingPlatform'],
  ] as const)('%s reads as %s', (wording, key) => {
    show(wording)
    expect(screen.getByText(`${P}.${key}`)).toBeTruthy()
  })

  it('says nothing when the server sends no wording (an older server)', () => {
    show(undefined)
    expect(screen.queryByText(`${P}.wordingOwn`)).toBeNull()
    expect(screen.queryByText(`${P}.wordingDefault`)).toBeNull()
  })

  it.each(['own', 'default', 'platform', undefined] as const)(
    'never claims one wording is used for every organisation (%s)', (wording) => {
      show(wording)
      expect(screen.queryByText(`${P}.sharedNote`)).toBeNull()
    })
})

describe('going back to the platform default', () => {
  it('is offered only on the organisation’s own copy', () => {
    show('default')
    expect(screen.queryByText(`${P}.useDefault`)).toBeNull()
    show('platform')
    expect(screen.queryByText(`${P}.useDefault`)).toBeNull()
  })

  it('asks the server to reset and hands back what it answers', async () => {
    const back = { ...tpl('default'), body: 'The default' }
    mockApi.updatePartnerEmail.mockResolvedValue(back as unknown as api.PartnerEmailTemplate)
    const onSaved = jest.fn()
    show('own', onSaved)
    fireEvent.click(screen.getByText(`${P}.useDefault`))
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(back))
    expect(mockApi.updatePartnerEmail).toHaveBeenCalledWith('invite_admin', { reset: true }, { token: 'tok' })
  })

  it('says so when the reset fails', async () => {
    mockApi.updatePartnerEmail.mockRejectedValue(new Error('no'))
    show('own')
    fireEvent.click(screen.getByText(`${P}.useDefault`))
    await waitFor(() => expect(screen.getByText(`${P}.useDefaultFailed`)).toBeTruthy())
  })
})
