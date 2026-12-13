/**
 * @jest-environment jsdom
 *
 * Sources page: two panels, one badge each (owner ruling, 2026-07-26).
 *
 * Organisations is the default and the registry is what you land on; Partner emails is a second
 * click. What these pin is the pair of choices that are easy to regress: the emails card must not
 * be MOUNTED until its badge is chosen (so each reveal re-reads the send log), and the registry
 * must be HIDDEN rather than unmounted (so a half-typed inline edit survives a trip and back).
 */
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import SourcesPage from './page'
import * as api from '@/lib/admin-api'
import { act as actA15 } from '@testing-library/react'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, vars?: Record<string, string>) =>
    vars ? `${k}|${Object.values(vars).join(',')}` : k }),
}))
let mockRole: { role: string; is_super_admin: boolean; page_keys?: string[] } = { role: 'org_admin', is_super_admin: false }
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => ({ token: 'tok', role: jest.requireActual('@/test/staffPresets').withServedPageKeys(mockRole) }),
}))
jest.mock('@/lib/admin-api')

const mockApi = api as jest.Mocked<typeof api>

const SOURCES = [
  {
    id: 1, code: 'smc', name: 'Sekolah Menengah Cheras', contact_person: 'Aina',
    contact_email: '', phone: '', show_in_apply: true, student_count: 4,
    gift_count: 2, gift_total: 2,
  },
] as unknown as api.SourceItem[]

const EMAILS = {
  comms_enabled: true,
  organisations: [
    { id: 1, code: 'smc', name: 'Sekolah Menengah Cheras', students: 4, qualifies: false, is_house_org: false },
  ],
  templates: [
    {
      kind: 'weekly_summary', enabled: false, subject: 'S', body: 'B',
      last_sent_at: null, last_sent_orgs: 0, updated_at: '2026-07-26T00:00:00Z', updated_by_email: '',
    },
  ],
} as unknown as api.PartnerEmailsPayload

beforeEach(() => {
  jest.clearAllMocks()
  mockRole = { role: 'org_admin', is_super_admin: false }
  mockApi.getSources.mockResolvedValue({ sources: SOURCES } as Awaited<ReturnType<typeof api.getSources>>)
  mockApi.getPartnerEmails.mockResolvedValue(EMAILS)
})

/** The registry's wrapper — found via a cell, since only the wrapper carries `hidden`. */
// Addressed by test id, not by a layout class: the element that carries `hidden` is the registry
// PANEL, and which class happens to sit on it is incidental — it moved when the table went into
// the shared TableFrame (the scrolling class is now on the frame's inner element).
const registryWrapper = () => screen.getByTestId('sources-registry')

describe('Sources page panels', () => {
  it('lands on Organisations with the emails card not yet mounted', async () => {
    render(<SourcesPage />)
    // getAllBy: each source renders TWICE — a phone card and a desktop table row. Which one
    // you SEE is a CSS breakpoint, and jsdom applies none.
    await waitFor(() => expect(screen.getAllByText('Sekolah Menengah Cheras').length).toBeGreaterThan(0))

    expect(registryWrapper()!.hasAttribute('hidden')).toBe(false)
    expect(screen.queryByText('admin.sources.emails.title')).toBeNull()
    // Not merely unrendered — never fetched, so the card costs nothing until it is asked for.
    expect(mockApi.getPartnerEmails).not.toHaveBeenCalled()
    expect(screen.getByRole('tab', { name: 'admin.sources.tabOrganisations' }).getAttribute('aria-selected')).toBe('true')
  })

  it('swaps to the emails card and hides the registry without unmounting it', async () => {
    render(<SourcesPage />)
    // getAllBy: each source renders TWICE — a phone card and a desktop table row. Which one
    // you SEE is a CSS breakpoint, and jsdom applies none.
    await waitFor(() => expect(screen.getAllByText('Sekolah Menengah Cheras').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByRole('tab', { name: 'admin.sources.tabEmails' }))
    await waitFor(() => expect(screen.getByText('admin.sources.emails.title')).toBeTruthy())

    // Still in the DOM (so an in-progress edit survives), but out of the layout and the a11y tree.
    expect(registryWrapper()!.hasAttribute('hidden')).toBe(true)
    expect(screen.getByRole('tab', { name: 'admin.sources.tabEmails' }).getAttribute('aria-selected')).toBe('true')
  })

  it('hides the add-a-source hint on the emails panel — there is nothing there to add', async () => {
    render(<SourcesPage />)
    // getAllBy: each source renders TWICE — a phone card and a desktop table row. Which one
    // you SEE is a CSS breakpoint, and jsdom applies none.
    await waitFor(() => expect(screen.getAllByText('Sekolah Menengah Cheras').length).toBeGreaterThan(0))
    expect(screen.queryByTestId('sources-add-hint')).toBeTruthy()

    fireEvent.click(screen.getByRole('tab', { name: 'admin.sources.tabEmails' }))
    await waitFor(() => expect(screen.getByText('admin.sources.emails.title')).toBeTruthy())
    expect(screen.queryByTestId('sources-add-hint')).toBeNull()
  })

  it('keeps a half-finished edit across a trip to the emails panel and back', async () => {
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getAllByText('Sekolah Menengah Cheras').length).toBeGreaterThan(0))

    fireEvent.click(screen.getByText('admin.sources.edit'))
    fireEvent.change(screen.getByDisplayValue('Aina'), { target: { value: 'halfway' } })

    fireEvent.click(screen.getByRole('tab', { name: 'admin.sources.tabEmails' }))
    await waitFor(() => expect(screen.getByText('admin.sources.emails.title')).toBeTruthy())
    fireEvent.click(screen.getByRole('tab', { name: 'admin.sources.tabOrganisations' }))

    expect(screen.getByDisplayValue('halfway')).toBeTruthy()
  })
})

/**
 * Request #6, widened by the owner to the whole console: a Save that would write nothing stays
 * inactive. ⚠ The dangerous direction is the OPPOSITE of the reported one — a button wrongly
 * disabled strands real work with no way to keep it — so the WAKING half is tested first and
 * matters more than the sleeping half.
 */
describe('the source Save reflects whether the row was edited', () => {
  const openEditor = async () => {
    render(<SourcesPage />)
    // getAllBy: each source renders TWICE — a phone card and a desktop table row. Which one
    // you SEE is a CSS breakpoint, and jsdom applies none.
    await waitFor(() => expect(screen.getAllByText('Sekolah Menengah Cheras').length).toBeGreaterThan(0))
    fireEvent.click(screen.getByText('admin.sources.edit'))
    return screen.getByText('admin.sources.save').closest('button') as HTMLButtonElement
  }

  it('WAKES when a field is genuinely changed', async () => {
    const btn = await openEditor()
    fireEvent.change(screen.getByDisplayValue('Aina'), { target: { value: 'Aina binti Rahman' } })
    expect(btn.disabled).toBe(false)
  })

  it('starts inactive on a freshly opened row', async () => {
    const btn = await openEditor()
    expect(btn.disabled).toBe(true)
    expect(btn.title).toBe('common.nothingToSave')
  })

  it('goes back to sleep when the edit is undone', async () => {
    const btn = await openEditor()
    const field = screen.getByDisplayValue('Aina')
    fireEvent.change(field, { target: { value: 'Aina binti Rahman' } })
    expect(btn.disabled).toBe(false)
    fireEvent.change(field, { target: { value: 'Aina' } })
    expect(btn.disabled).toBe(true)
  })

  it('does not send anything while it is inactive', async () => {
    const btn = await openEditor()
    fireEvent.click(btn)
    expect(mockApi.updateSource).not.toHaveBeenCalled()
  })
})


/**
 * Per-gift referral sources (2026-10-08). The gift picker is gone: each gift chooses its sources in
 * its own Configuration, and this page says how many have — on the phone card AND the table row,
 * since which one you see is a breakpoint jsdom does not apply. Switching a source ON puts it on no
 * form, so the page says where to go next.
 */
describe('how many gift forms list each source', () => {
  const two = [
    SOURCES[0],
    { ...SOURCES[0], id: 2, code: 'tara', name: 'Tara Foundation', show_in_apply: false,
      gift_count: 0, gift_total: 2 },
  ] as unknown as api.SourceItem[]

  beforeEach(() => {
    mockApi.getSources.mockResolvedValue({ sources: two })
  })

  it('shows "On N of M gifts" or "On no gift form" in BOTH renderings, and no gift picker', async () => {
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('gift-line-row-smc')).toBeTruthy())
    for (const where of ['card', 'row']) {
      expect(screen.getByTestId(`gift-line-${where}-smc`).textContent).toBe('admin.sources.onGifts|2,2')
      expect(screen.getByTestId(`gift-line-${where}-tara`).textContent).toBe('admin.sources.onNoGift')
    }
    fireEvent.click(screen.getAllByText('admin.sources.edit')[0])
    expect(document.querySelector('select')).toBeNull()
  })

  it('after switching a source ON, says to switch it on in each gift — and not after OFF', async () => {
    mockApi.updateSource.mockResolvedValueOnce({ ...two[1], show_in_apply: true })
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('gift-line-row-tara')).toBeTruthy())
    const tara = screen.getByTestId('gift-line-row-tara').closest('tr') as HTMLElement
    fireEvent.click(tara.querySelector('[role="switch"]') as HTMLElement)
    await waitFor(() => expect(screen.getByText('admin.sources.nowPerGift')).toBeTruthy())
    expect(mockApi.updateSource).toHaveBeenCalledWith(2, { show_in_apply: true }, { token: 'tok' })

    mockApi.updateSource.mockResolvedValueOnce({ ...two[0], show_in_apply: false })
    const smc = screen.getByTestId('gift-line-row-smc').closest('tr') as HTMLElement
    fireEvent.click(smc.querySelector('[role="switch"]') as HTMLElement)
    await waitFor(() => expect(mockApi.updateSource).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(screen.queryByText('admin.sources.nowPerGift')).toBeNull())
  })
})

/**
 * Source sign-in S2 (2026-10-30). A source is ADDED by inviting its person on Invitations → Source
 * (the old POST answers 410), so the page has no Add form — only a link there, for the two roles
 * that may invite (owner: Admin does not). Once somebody has signed in for a source, its details
 * are its own: Edit gives way to "Managed by the source", and a Save that races the sign-in is
 * refused 409 `managed_by_source` with words that say why. The Active toggle stays.
 */
describe('inviting a source, and the edit lock once it has joined', () => {
  const three = [
    { ...SOURCES[0], sign_in: 'none', user_count: 0 },
    { ...SOURCES[0], id: 2, code: 'learnifi', name: 'LearnifAI', sign_in: 'invited', user_count: 1 },
    { ...SOURCES[0], id: 3, code: 'muet', name: 'MUETMyWay', contact_person: 'Meena',
      sign_in: 'joined', user_count: 1 },
  ] as unknown as api.SourceItem[]

  beforeEach(() => { mockApi.getSources.mockResolvedValue({ sources: three }) })

  it('offers no Add form and no invite link — a hint says a source is added on Invitations', async () => {
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('sign-in-muet')).toBeTruthy())
    expect(screen.getByTestId('sources-add-hint').textContent).toBe('admin.sources.addHint')
    expect(screen.queryByText(/admin\.sources\.invite/)).toBeNull()
    expect(document.querySelector('a[href*="kind=source"]')).toBeNull()
    expect(screen.queryByText(/admin\.sources\.add(?!Hint)/)).toBeNull()
    expect(screen.queryByLabelText(/admin\.sources\.code/)).toBeNull()
  })

  it('shows Admin no invite link at all — Admin does not invite sources', async () => {
    mockRole = { role: 'admin', is_super_admin: false }
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('sign-in-muet')).toBeTruthy())
    expect(screen.queryByText(/admin\.sources\.invite/)).toBeNull()
    expect(screen.queryByTestId('sources-add-hint')).toBeNull()
    // …but keeps the list, Edit and the switches.
    expect(screen.getAllByText('admin.sources.edit').length).toBe(2)
  })

  it('reads each source\'s sign-in state, and locks Edit only for the one that joined', async () => {
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('sign-in-muet')).toBeTruthy())
    expect(screen.getByTestId('sign-in-smc').textContent).toBe('admin.sources.signIn.none')
    expect(screen.getByTestId('sign-in-learnifi').textContent).toBe('admin.sources.signIn.invited')
    expect(screen.getByTestId('sign-in-muet').textContent).toBe('admin.sources.signIn.joined')

    const muet = screen.getByTestId('sign-in-muet').closest('tr') as HTMLElement
    expect(muet.textContent).toContain('admin.sources.managed')
    expect(muet.textContent).not.toContain('admin.sources.edit')
    // The organisation still switches it on or off for the apply form.
    expect(muet.querySelector('[role="switch"]')).not.toBeNull()
    expect(screen.getAllByText('admin.sources.edit')).toHaveLength(2)
    expect(screen.getByText('admin.sources.managedNote')).toBeTruthy()
  })

  it('says why when a Save meets a source that signed in meanwhile (409 managed_by_source)', async () => {
    mockApi.updateSource.mockRejectedValueOnce(
      Object.assign(new Error('x'), { status: 409, code: 'managed_by_source' }))
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('sign-in-learnifi')).toBeTruthy())
    const row = screen.getByTestId('sign-in-learnifi').closest('tr') as HTMLElement
    fireEvent.click(row.querySelector('button:not([role="switch"])') as HTMLElement)
    fireEvent.change(screen.getByDisplayValue('LearnifAI'), { target: { value: 'LearnifAI Sdn Bhd' } })
    fireEvent.click(screen.getByText('admin.sources.save'))
    await waitFor(() => expect(screen.getByText('admin.sources.managedRefused')).toBeTruthy())
    // It reads the list again, so the row shows its lock instead of a form.
    await waitFor(() => expect(mockApi.getSources).toHaveBeenCalledTimes(2))
  })
})

/**
 * Invitations I2 (owner ruling 2026-11-08): one person per source, shown on its row beside the
 * sign-in badge — and Remove for that person lives here now (it left the Invitations "Signed in"
 * table): the same confirm wording, the same endpoint (`revokeSourceUser`), a banner, then a re-read.
 */
describe('the source\'s person, and Remove (I2)', () => {
  const MEENA = { id: 42, name: 'Meena Lim', email: 'muet@example.org', joined_at: '2026-10-20T00:00:00Z',
    manageable: true, phone: '010-000 0000' }
  const rows = (person: Partial<api.SourcePerson> | null = MEENA) => [
    { ...SOURCES[0], sign_in: 'none', user_count: 0, person: null },
    { ...SOURCES[0], id: 3, code: 'muet', name: 'MUETMyWay', sign_in: 'joined', user_count: 1,
      person: person && { ...MEENA, ...person } },
  ] as unknown as api.SourceItem[]
  let confirm: jest.SpyInstance

  beforeEach(() => {
    mockApi.getSources.mockResolvedValue({ sources: rows() })
    mockApi.revokeSourceUser.mockResolvedValue({ id: 42, is_active: false, message: '' })
    confirm = jest.spyOn(window, 'confirm').mockReturnValue(true)
  })
  afterEach(() => confirm.mockRestore())

  const shown = async () => {
    render(<SourcesPage />)
    await waitFor(() => expect(screen.getByTestId('source-person-row-muet')).toBeTruthy())
  }
  const removeLink = () => within(screen.getByTestId('source-person-row-muet')).getByText('admin.sources.person.remove')

  it('names the person beside the badge — in the table row and the phone card — and nobody where none', async () => {
    await shown()
    for (const where of ['row', 'card']) {
      const block = screen.getByTestId(`source-person-${where}-muet`)
      expect(block.textContent).toContain('Meena Lim')
      expect(block.textContent).toContain('muet@example.org')
      expect(block.textContent).toContain('010-000 0000')
      expect(within(block).getByText('admin.sources.person.remove').className).toContain('text-critical-600')
    }
    expect(screen.getByTestId('sign-in-muet').textContent).toContain('admin.sources.signIn.joined')
    expect(screen.queryByTestId('source-person-row-smc')).toBeNull()
    expect(screen.queryByTestId('source-person-card-smc')).toBeNull()
  })

  it('Remove asks first with the same words, and does nothing when the answer is no', async () => {
    confirm.mockReturnValueOnce(false)
    await shown()
    fireEvent.click(removeLink())
    expect(confirm).toHaveBeenCalledWith('admin.sources.person.removeConfirm|Meena Lim,MUETMyWay')
    expect(mockApi.revokeSourceUser).not.toHaveBeenCalled()
  })

  it('Remove after a yes calls the source-user revoke, says so, and reads the list again', async () => {
    await shown()
    fireEvent.click(removeLink())
    await waitFor(() => expect(mockApi.revokeSourceUser).toHaveBeenCalledWith(42, { token: 'tok' }))
    expect(await screen.findByText('admin.sources.person.removed')).toBeTruthy()
    await waitFor(() => expect(mockApi.getSources).toHaveBeenCalledTimes(2))
  })

  it.each([
    ['not_active', 'admin.sources.person.notActive|Meena Lim'],
    ['surprise', 'admin.sources.person.removeFailed'],
  ])('a Remove refused %s says so in plain words, and re-reads', async (code, words) => {
    mockApi.revokeSourceUser.mockRejectedValueOnce(Object.assign(new Error(code), { code }))
    await shown()
    fireEvent.click(removeLink())
    expect(await screen.findByText(words)).toBeTruthy()
    await waitFor(() => expect(mockApi.getSources).toHaveBeenCalledTimes(2))
  })

  it('offers no Remove where the server says the person is not this viewer\'s to manage', async () => {
    mockApi.getSources.mockResolvedValue({ sources: rows({ manageable: false }) })
    await shown()
    expect(screen.getByTestId('source-person-row-muet').textContent).toContain('Meena Lim')
    expect(screen.queryByText('admin.sources.person.remove')).toBeNull()
  })

  // P1 (owner, 12 Dec 2026, TD-964 (ii)): Remove on THIS page answers to Sources Change (`sources.edit`),
  // no longer Invitations Change. The Admin preset holds Sources Change, so it now removes here.
  it('offers Admin — who holds Sources Change — the person and Remove', async () => {
    mockRole = { role: 'admin', is_super_admin: false }
    await shown()
    expect(within(screen.getByTestId('source-person-row-muet')).getByText('admin.sources.person.remove')).toBeTruthy()
  })

  it('offers no Remove to a viewer with Invitations Change but no Sources Change', async () => {
    // The page itself opens by Sources Change, so this viewer meets its refusal and never a Remove.
    mockRole = { role: 'org_admin', is_super_admin: false,
      page_keys: ['sources.view', 'invitations.view', 'invitations.edit'] }
    render(<SourcesPage />)
    expect(await screen.findByText('admin.sources.superRequired')).toBeTruthy()
    expect(screen.queryByText('admin.sources.person.remove')).toBeNull()
    expect(mockApi.revokeSourceUser).not.toHaveBeenCalled()
  })
})

/**
 * Request #3. The card is titled "Partner emails" and every row but one goes to an organisation.
 * The exception goes to the STUDENT, so the screen has to say so — and it must not let the
 * platform-wide "partner emails are off" banner imply that row has stopped too, because it has not.
 */
describe('the row that goes to the student, not the partner', () => {
  const withStudentRow = (comms_enabled: boolean) => ({
    ...EMAILS,
    comms_enabled,
    templates: [
      { kind: 'assigned', enabled: true, to_student: false, subject: 'S', body: 'B',
        last_sent_at: null, last_sent_orgs: 0, updated_at: null, updated_by_email: '' },
      { kind: 'student_assigned', enabled: true, to_student: true, subject: 'S', body: 'B',
        last_sent_at: null, last_sent_orgs: 0, updated_at: null, updated_by_email: '' },
    ],
  }) as unknown as api.PartnerEmailsPayload

  const openEmails = async () => {
    render(<SourcesPage />)
    fireEvent.click(screen.getByRole('tab', { name: 'admin.sources.tabEmails' }))
    await screen.findByText('admin.sources.emails.kind.student_assigned')
  }

  it('labels its recipient, and only that row', async () => {
    mockApi.getPartnerEmails.mockResolvedValue(withStudentRow(true))
    await openEmails()
    expect(screen.getAllByText('admin.sources.emails.toStudent')).toHaveLength(1)
  })

  it('says it is STILL SENDING when partner emails are off platform-wide', async () => {
    mockApi.getPartnerEmails.mockResolvedValue(withStudentRow(false))
    await openEmails()
    expect(screen.getByText('admin.sources.emails.studentUnaffected')).toBeTruthy()
  })

  it('says nothing of the sort while partner emails are on — there is nothing to explain', async () => {
    mockApi.getPartnerEmails.mockResolvedValue(withStudentRow(true))
    await openEmails()
    expect(screen.queryByText('admin.sources.emails.studentUnaffected')).toBeNull()
  })
})

// A3.15: the loader reads the latest `t` through a ref instead of listing it (it used to carry a lint
// suppression). The mock above hands back a NEW `t` on every render, so a loader that listed `t`
// would read again on each re-render below; one that does not, reads exactly as often as before.
describe('the loader does not re-read when `t` changes identity (A3.15)', () => {
  it('getSources is called the same number of times after three more renders', async () => {
    const view = render(<SourcesPage />)
    await waitFor(() => expect(mockApi.getSources).toHaveBeenCalled())
    await actA15(async () => {})
    const before = mockApi.getSources.mock.calls.length
    view.rerender(<SourcesPage />)
    view.rerender(<SourcesPage />)
    view.rerender(<SourcesPage />)
    await actA15(async () => {})
    expect(mockApi.getSources).toHaveBeenCalledTimes(before)
  })
})
