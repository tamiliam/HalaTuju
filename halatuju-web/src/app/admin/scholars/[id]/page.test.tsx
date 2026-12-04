/**
 * @jest-environment jsdom
 *
 * One scholar's maintenance file (student maintenance Sprint 2). Pinned:
 *  * the header and the Results / Money / Contract cards read the server's payload;
 *  * S9: the Surveys card and the Surveys tab (its own chunk) for super / org_admin / admin only;
 *  * S10: the Growth tab (its own chunk) for the same three only;
 *  * S7b: the mentor card and the Mentoring tab (its own chunk) for super / org_admin / admin only;
 *  * "No contract on file" when there is none (owner ruling 2026-10-29);
 *  * the status is READ-ONLY here (no sub-state control, no Close) — "View application" goes to the
 *    cockpit, which keeps those controls until Sprint 3;
 *  * a file the server will not show is the neutral RecordState, never "does not exist".
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ScholarFilePage from './page'
import * as api from '@/lib/admin-api'
import * as dev from '@/lib/admin-api/development'
import { servedPageKeys } from '@/test/staffPresets'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, p?: Record<string, string>) => (p ? `${k}|${JSON.stringify(p)}` : k), locale: 'en' }),
}))
let mockRole: Record<string, unknown> = { role: 'org_admin', owning_org_id: 11 }
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => ({ token: 'tok', role: jest.requireActual('@/test/staffPresets').withServedKeys(mockRole) }),
}))
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
  useParams: () => ({ id: '104' }),
}))
jest.mock('@/components/ToastContext', () => ({ useToast: () => ({ showToast: jest.fn() }) }))
jest.mock('@/lib/admin-api')
const mockApi = api as jest.Mocked<typeof api>
jest.mock('@/lib/admin-api/development')
const mockDev = dev as jest.Mocked<typeof dev>

const FILE: api.ScholarFile = {
  id: 104, name: 'NUR AISYAH', gift: { code: 'flag', name: 'Flagship' },
  course: 'Diploma in Accounting', institution: 'Politeknik Ungku Omar', status: 'awarded',
  maintenance_substate: 'on_hold', is_on_hold: true, in_maintenance: true, has_file: true,
  closure_reason: '', awarded_at: '2026-06-01T00:00:00Z', vircle_activated_at: '2026-07-01T00:00:00Z',
  closed_at: null, latest_result: null, standing: 'no_result_yet',
  money: { award_amount: '2000.00', paid_to_date: '1200.00', remaining: '800.00',
    last_payment: { amount: '200.00', at: '2026-10-01T00:00:00Z' } },
  contract: { exists: false, status: null }, mentor: null, last_activity_at: null,
  letters: { count: 0, awaiting: 0, overdue: 0, latest: [] },
}

beforeEach(() => {
  jest.clearAllMocks()
  mockRole = { role: 'org_admin', owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(FILE)
  mockApi.getScholarActivity.mockResolvedValue({ count: 0, page: 1, page_size: 50, results: [] })
  // THANKS-SCHOLARS: the Overview's thank-you card reads its own endpoint. None yet: no card.
  mockApi.getScholarThanks.mockResolvedValue({ messages: [], may_decide: false })
})

// THANKS-SCHOLARS (owner 2026-11-16, "Thank yous are part of the scholar maintenance process."): the card
// lives on the scholar file's Overview; its controls follow the served `may_decide`, never a key or role.
it.each([[true, 1], [false, 0]] as const)('the Overview draws the waiting thank-you; may_decide=%s draws %i Approve', async (mayDecide, approves) => {
  mockApi.getScholarThanks.mockResolvedValue({ may_decide: mayDecide, messages: [{ id: 5, application: 104,
    ref: 'HT-ABC123', status: 'pending', raw_text: 'Thank you for everything.', scrubbed_text: '', scan_result: [],
    approved_by: '', review_note: '', created_at: '2026-11-15T09:00:00+08:00', reviewed_at: null }] })
  render(<ScholarFilePage />)
  expect(await screen.findByText('admin.scholarship.graduationThanks.title')).toBeTruthy()
  expect(mockApi.getScholarThanks).toHaveBeenCalledWith(104, { token: 'tok' })
  expect(screen.queryAllByRole('button', { name: 'admin.scholarship.graduationThanks.approve' })).toHaveLength(approves)
})

it('draws the header and the cards from the payload', async () => {
  render(<ScholarFilePage />)
  expect(await screen.findByRole('heading', { name: 'NUR AISYAH' })).toBeTruthy()
  expect(screen.getByTestId('file-substate').textContent).toBe('admin.maintenance.substate.on_hold')
  expect(screen.getByText('RM2,000.00')).toBeTruthy()
  expect(screen.getByText('RM800.00')).toBeTruthy()
  expect(screen.getByText('admin.scholars.file.noResult')).toBeTruthy()
  expect(screen.getByText('admin.scholars.contract.none')).toBeTruthy()
  expect(screen.getByTestId('card-surveys').textContent).toContain('admin.scholars.surveys.card')
  expect(screen.getByTestId('card-mentor').textContent).toContain('admin.scholars.mentoring.none.title')
  // S6b: Letters is no longer a "later" card — it reads the file's own letters summary.
  expect(screen.queryByText('admin.scholars.later.letters')).toBeNull()
  expect(screen.getByTestId('card-letters').textContent).toContain('admin.scholars.letters.empty')
  const view = screen.getByRole('link', { name: 'admin.scholars.file.viewApplication' })
  expect(view.getAttribute('href')).toBe('/admin/scholarship/104')
})

it('names when her next result is due (S4b), and nothing when no term is open', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, next_due: '2026-12-15' })
  const { unmount } = render(<ScholarFilePage />)
  expect((await screen.findByTestId('file-next-due')).textContent).toContain('admin.scholars.file.nextDue')
  unmount()
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, next_due: null })
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  expect(screen.queryByTestId('file-next-due')).toBeNull()
})

it('keeps the sub-state and Close controls in the cockpit (read-only here)', async () => {
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  expect(screen.queryByRole('combobox')).toBeNull()
  expect(screen.queryByText(/admin\.closure\.close/)).toBeNull()
})

it('shows the contract status when there is one, and switches tabs', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, contract: { exists: true, status: 'executed' } })
  render(<ScholarFilePage />)
  await screen.findByText('admin.scholars.contract.executed')
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.activity' }))
  expect(await screen.findByTestId('activity-empty')).toBeTruthy()
  expect(screen.queryByTestId('card-money')).toBeNull()
})

it('the money links open on THIS gift, and only for a viewer who may open them', async () => {
  render(<ScholarFilePage />)
  const pay = await screen.findByRole('link', { name: 'admin.scholars.money.openPayments' })
  expect(pay.getAttribute('href')).toBe('/admin/payments?programme=flag')
  expect(screen.getByRole('link', { name: 'admin.scholars.money.openSpending' })
    .getAttribute('href')).toBe('/admin/spending?programme=flag')
})

it('the Money and Contract tabs read their own endpoints (S5a)', async () => {
  mockApi.getScholarMoney.mockResolvedValue({ award_amount: '2000.00', paid_to_date: '1200.00', remaining: '800.00', releases: [] })
  mockApi.getScholarContract.mockResolvedValue({ exists: false })
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.money' }))
  expect((await screen.findByTestId('money-remaining')).textContent).toBe('RM800.00')
  expect(mockApi.getScholarMoney).toHaveBeenCalledWith(104, { token: 'tok' })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.contract' }))
  expect(await screen.findByTestId('contract-none')).toBeTruthy()
  expect(mockApi.getScholarContract).toHaveBeenCalledWith(104, { token: 'tok' })
})

it('a reviewer gets no money links (Payments and Spending are not theirs)', async () => {
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review', 'scholars'] }   // S1: the key opens it
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  expect(screen.queryByRole('link', { name: 'admin.scholars.money.openPayments' })).toBeNull()
  expect(screen.queryByRole('link', { name: 'admin.scholars.money.openSpending' })).toBeNull()
})

it('a closed file has no composer (closed is read-only)', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, status: 'closed', in_maintenance: false })
  render(<ScholarFilePage />)
  expect(await screen.findByTestId('activity-read-only')).toBeTruthy()
  expect(screen.queryByPlaceholderText('admin.scholars.activity.placeholder')).toBeNull()
})

it('a file the server will not show is the neutral not-found', async () => {
  mockApi.getScholarFile.mockRejectedValue(Object.assign(new Error('Not found'), { status: 404 }))
  render(<ScholarFilePage />)
  expect(await screen.findByTestId('record-not-found')).toBeTruthy()
})

it('S6b review 1: an API that still sends letters: [] (web deployed first) reads as no letters', async () => {
  const before = { ...FILE, letters: [] } as unknown as api.ScholarFile
  mockApi.getScholarFile.mockResolvedValue(before)
  const { unmount } = render(<ScholarFilePage />)
  expect((await screen.findByTestId('card-letters')).textContent).toContain('admin.scholars.letters.empty')
  unmount()
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, letters: undefined } as unknown as api.ScholarFile)
  render(<ScholarFilePage />)
  expect((await screen.findByTestId('card-letters')).textContent).toContain('admin.scholars.letters.empty')
})

it('S7b: the mentor card, the Asked-for-help chip and the lazy Mentoring tab', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, mentor: { name: 'Kavitha Raman', since: '2026-09-02T00:00:00Z',
    meetings: 3 }, asked_for_help: { university: true, scholarship: false, flagged: false } })
  mockApi.getScholarMentoring.mockResolvedValue({ current: null, history: [], meetings: [],
    asked_for_help: { university: true, scholarship: false, flagged: false }, assignable: [], can_act: true,
    file_closed: false, email_switch_on: true })
  render(<ScholarFilePage />)
  expect((await screen.findByTestId('card-mentor')).textContent).toContain('Kavitha Raman')
  expect(screen.getByTestId('file-asked-for-help').textContent).toContain('admin.scholars.mentoring.help.chip')
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  expect(await screen.findByTestId('scholar-mentoring')).toBeTruthy()
  expect(mockApi.getScholarMentoring).toHaveBeenCalledWith(104, { token: 'tok' })
})

it('S7b: a reviewer or QC sees no Mentoring tab and no mentor card', async () => {
  for (const r of ['reviewer', 'qc']) {
    mockRole = { role: r, owning_org_id: 11, permissions: [r === 'qc' ? 'qc' : 'review', 'scholars'] }   // S1
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    expect(screen.queryByRole('tab', { name: 'admin.scholars.tab.mentoring' })).toBeNull()
    expect(screen.queryByTestId('card-mentor')).toBeNull()
    unmount()
  }
  expect(mockApi.getScholarMentoring).not.toHaveBeenCalled()
})

it('S9: the Surveys tab reads the answers of this scholar, for super / org_admin / admin only', async () => {
  mockApi.getScholarSurveys.mockResolvedValue({ waiting: [], answered: [{ id: 7, title: 'Check-in', status: 'open',
    submitted_at: '2026-11-02T00:00:00Z', updated_at: '2026-11-02T00:00:00Z',
    answers: [{ question_id: 1, text: 'In a hostel?', kind: 'yes_no', value: true }] }] })
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.surveys' }))
  expect((await screen.findByTestId('scholar-survey-7')).textContent).toContain('admin.surveys.yes')
  expect(mockApi.getScholarSurveys).toHaveBeenCalledWith(104, { token: 'tok' })
})

it('S9: a reviewer or QC sees no Surveys tab and no Surveys card', async () => {
  for (const r of ['reviewer', 'qc']) {
    mockRole = { role: r, owning_org_id: 11, permissions: [r === 'qc' ? 'qc' : 'review', 'scholars'] }   // S1
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    expect(screen.queryByRole('tab', { name: 'admin.scholars.tab.surveys' })).toBeNull()
    expect(screen.queryByTestId('card-surveys')).toBeNull()
    unmount()
  }
  expect(mockApi.getScholarSurveys).not.toHaveBeenCalled()
})

it('S10: the Growth tab reads the modules of this scholar, for super / org_admin / admin only', async () => {
  mockDev.getScholarGrowth.mockResolvedValue({ modules: [{ id: 3, title: 'Managing your money', status: 'published',
    due_on: '2026-11-30', task_kind: 'reflection', lessons: 3, read: 1, done: false, late: true, task_sent_at: null,
    task_text: '', task_file: null, reviewed_at: null, review_comment: '' }] })
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.growth' }))
  expect((await screen.findByTestId('growth-row-3')).textContent).toContain('Managing your money')
  expect(screen.getByTestId('growth-late-3')).toBeTruthy()
  expect(mockDev.getScholarGrowth).toHaveBeenCalledWith(104, { token: 'tok' })
})

it('S10: a reviewer or QC sees no Growth tab', async () => {
  for (const r of ['reviewer', 'qc']) {
    mockRole = { role: r, owning_org_id: 11, permissions: [r === 'qc' ? 'qc' : 'review', 'scholars'] }   // S1
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    expect(screen.queryByRole('tab', { name: 'admin.scholars.tab.growth' })).toBeNull()
    unmount()
  }
  expect(mockDev.getScholarGrowth).not.toHaveBeenCalled()
})

it('sprint S1 (S1-h): a mentor reads every tab of its student\'s file and is offered no write', async () => {
  for (const who of [{ role: 'mentor', permissions: [] }, { role: 'reviewer', permissions: ['review'], mentoring: true }]) {
    mockRole = { ...who, owning_org_id: 11 }
    mockApi.getScholarFile.mockResolvedValue({ ...FILE, mentor_view: true, controls: { can_review_results: false,
      can_set_substate: false, can_hold: false, close_reasons: [], close_refusal: 'sponsorship_open' } })
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    expect(mockApi.getScholarFile).toHaveBeenCalledWith(104, { token: 'tok' })
    for (const tab of ['results', 'money', 'contract', 'letters', 'mentoring', 'surveys', 'growth', 'activity']) {
      expect(screen.getByRole('tab', { name: `admin.scholars.tab.${tab}` })).toBeTruthy()
    }
    expect(screen.queryByTestId('scholar-controls')).toBeNull()
    expect(screen.queryByRole('link', { name: 'admin.scholars.file.viewApplication' })).toBeNull()
    expect(screen.queryByRole('link', { name: 'admin.scholars.money.openPayments' })).toBeNull()
    expect(await screen.findByTestId('activity-read-only')).toBeTruthy()
    expect(screen.queryByPlaceholderText('admin.scholars.activity.placeholder')).toBeNull()
    unmount()
  }
})

it('sprint S1 (S1-h): staff who mentor open the page by their mentor record; without it, no key, no page', async () => {
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review'] }
  const { unmount } = render(<ScholarFilePage />)
  expect(screen.getByText('apiErrors.superAdminRequired')).toBeTruthy()
  expect(mockApi.getScholarFile).not.toHaveBeenCalled()
  unmount()
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review'], mentoring: true }
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: 'NUR AISYAH' })
})

it('sprint S1: the Growth task opens through the FILE\'s door; the Progress link only for who may open it', async () => {
  window.open = jest.fn(() => null) as unknown as typeof window.open
  mockDev.scholarTaskFileLink.mockResolvedValue({ url: 'https://storage.test/m', expires_in: 300 })
  mockDev.getScholarGrowth.mockResolvedValue({ modules: [{ id: 3, title: 'Managing your money', status: 'published',
    due_on: null, task_kind: 'upload', lessons: 3, read: 3, done: true, late: false, task_sent_at: '2026-10-01T00:00:00Z',
    task_text: '', task_file: { name: 'cv.pdf', type: 'application/pdf' }, reviewed_at: null, review_comment: '' }] })
  for (const [who, mentorView, progress] of [[{ role: 'org_admin' }, false, true],
    [{ role: 'mentor', permissions: [] }, true, false]] as const) {
    mockRole = { ...who, owning_org_id: 11 }
    mockApi.getScholarFile.mockResolvedValue({ ...FILE, mentor_view: mentorView })
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.growth' }))
    fireEvent.click(await screen.findByTestId('growth-file-3'))
    await waitFor(() => expect(mockDev.scholarTaskFileLink).toHaveBeenCalledWith(104, 3, { token: 'tok' }))
    expect(screen.queryAllByRole('link', { name: 'admin.scholars.growth.progress' }).length > 0).toBe(progress)
    mockDev.scholarTaskFileLink.mockClear()
    unmount()
  }
})

describe('TD-631: the Surveys and Growth tabs open on their `.view` key', () => {
  const growth = () => mockDev.getScholarGrowth.mockResolvedValue({ modules: [{ id: 3, title: 'Managing your money',
    status: 'published', due_on: null, task_kind: 'reflection', lessons: 3, read: 1, done: false, late: false,
    task_sent_at: null, task_text: '', task_file: null, reviewed_at: null, review_comment: '' }] })

  it('a `.view`-only reader opens both tabs and the Progress link', async () => {
    const drop = ['surveys.edit', 'development.edit']
    mockRole = { role: 'org_admin', owning_org_id: 11,
      page_keys: (servedPageKeys('org_admin') ?? []).filter((k) => !drop.includes(k)) }
    mockApi.getScholarSurveys.mockResolvedValue({ waiting: [], answered: [] })
    growth()
    render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.surveys' }))
    await waitFor(() => expect(mockApi.getScholarSurveys).toHaveBeenCalledWith(104, { token: 'tok' }))
    fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.growth' }))
    await screen.findByTestId('growth-row-3')
    expect(screen.queryAllByRole('link', { name: 'admin.scholars.growth.progress' }).length).toBeGreaterThan(0)
  })

  it('without the `.view` keys neither tab shows, and nothing is called', async () => {
    const drop = ['surveys.view', 'surveys.edit', 'development.view', 'development.edit']
    mockRole = { role: 'org_admin', owning_org_id: 11,
      page_keys: (servedPageKeys('org_admin') ?? []).filter((k) => !drop.includes(k)) }
    render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    expect(screen.queryByRole('tab', { name: 'admin.scholars.tab.surveys' })).toBeNull()
    expect(screen.queryByRole('tab', { name: 'admin.scholars.tab.growth' })).toBeNull()
    expect(screen.queryByTestId('card-surveys')).toBeNull()
    expect(mockApi.getScholarSurveys).not.toHaveBeenCalled()
    expect(mockDev.getScholarGrowth).not.toHaveBeenCalled()
  })
})

it('TD-631 review: a survey title links to its Results only for who may open them; a mentor sees plain text', async () => {
  mockApi.getScholarSurveys.mockResolvedValue({ waiting: [], answered: [{ id: 7, title: 'Check-in', status: 'open',
    submitted_at: '2026-11-02T00:00:00Z', updated_at: '2026-11-02T00:00:00Z',
    answers: [{ question_id: 1, text: 'In a hostel?', kind: 'yes_no', value: true }] }] })
  for (const [who, mentorView, link] of [[{ role: 'org_admin' }, false, true],
    [{ role: 'mentor', permissions: [] }, true, false]] as const) {
    mockRole = { ...who, owning_org_id: 11 }
    mockApi.getScholarFile.mockResolvedValue({ ...FILE, mentor_view: mentorView })
    const { unmount } = render(<ScholarFilePage />)
    await screen.findByRole('heading', { name: 'NUR AISYAH' })
    fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.surveys' }))
    await screen.findByTestId('scholar-survey-7')
    if (link) {
      expect(screen.getByTestId('scholar-survey-link-7').getAttribute('href')).toBe('/admin/programme/surveys/7')
      expect(screen.queryByTestId('scholar-survey-title-7')).toBeNull()
    } else {
      expect(screen.getByTestId('scholar-survey-title-7').textContent).toBe('Check-in')
      expect(screen.queryByTestId('scholar-survey-link-7')).toBeNull()
      expect(screen.queryByRole('link', { name: 'Check-in' })).toBeNull()
    }
    unmount()
  }
})

// Access S1 (serve, never derive): the activity box follows the served `controls.can_write_activity` — the
// activity door's own answer (a `scholars` holder on an open file) — never `in_maintenance` or a role.
describe('access S1: the activity box follows the served flag', () => {
  const CONTROLS = { can_review_results: false, can_set_substate: false, can_hold: false, close_reasons: [],
    close_refusal: '' as const }
  it.each([[true, true], [false, false], [undefined, false]] as const)(
    'can_write_activity=%s on an open file: composer %s', async (flag, composer) => {
      mockApi.getScholarFile.mockResolvedValue({ ...FILE, controls: { ...CONTROLS, can_write_activity: flag } })
      render(<ScholarFilePage />)
      fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.activity' }))
      await screen.findByTestId('activity-empty')
      expect(!!screen.queryByPlaceholderText('admin.scholars.activity.placeholder')).toBe(composer)
      expect(!!screen.queryByTestId('activity-read-only')).toBe(!composer)
    })
  // S5 (owner 3 Dec, Q3): the Staff only toggle follows the served `can_mark_staff_only` (off for a mentor).
  it.each([[true, true], [false, false], [undefined, false]] as const)(
    'can_mark_staff_only=%s: Staff only toggle %s', async (flag, toggle) => {
      mockApi.getScholarFile.mockResolvedValue({ ...FILE,
        controls: { ...CONTROLS, can_write_activity: true, can_mark_staff_only: flag } })
      render(<ScholarFilePage />)
      fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.activity' }))
      await screen.findByTestId('activity-empty')
      fireEvent.focus(screen.getByPlaceholderText('admin.scholars.activity.placeholder'))
      expect(!!screen.queryByRole('switch', { name: 'admin.scholars.activity.staffOnly' })).toBe(toggle)
    })
})
