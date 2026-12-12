/**
 * @jest-environment jsdom
 *
 * The Scholars list (S6e part 1b-list). Pinned from the harm:
 *  * every filter, search, sort and page is the SERVER's (a page of 25 filtered in the browser misses the rest);
 *  * what each viewer sees is drawn from SERVED data (the row's keys, the Mentoring door), never a role name:
 *    admin = 7 columns + five dropdowns; a mentor = Scholar, Year, Course, Results, Next due + Last met, no Status
 *    and no Mentor filter, and Mentoring offers "Asked for help" alone;
 *  * a link from an Overview tile or a mentor's card (`?standing=below_minimum`, `?rhythm=…`) opens the list
 *    already filtered, shows a removable chip, and removing it asks the server again;
 *  * the whole row opens the file, and the prev/next record is written for it;
 *  * finance cannot open the page (the server refuses too).
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ScholarsPage from './page'
import * as api from '@/lib/admin-api'
import { SCHOLARS_LIST_NAV, readListNav } from '@/lib/listNav'
import { ProgrammeScopeProvider } from '@/lib/programmeScope'

jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, p?: Record<string, string>) => (p ? `${k}|${JSON.stringify(p)}` : k), locale: 'en' }),
}))
let mockRole: Record<string, unknown> = { role: 'org_admin', owning_org_id: 11 }
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => ({ token: 'tok', role: jest.requireActual('@/test/staffPresets').withServedKeys(mockRole) }),
}))
const mockPush = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: mockPush, replace: jest.fn() }) }))
jest.mock('@/lib/admin-api')
const mockApi = api as jest.Mocked<typeof api>

const ROW: api.ScholarListRow = {
  id: 104, name: 'NUR AISYAH', gift: { code: 'flag', name: 'Flagship' },
  course: 'Diploma in Accounting', institution: 'Politeknik Ungku Omar', status: 'awarded',
  maintenance_substate: 'probation', is_on_hold: false,
  latest_result: { cgpa: '2.85', semester: 'Sem 2', at: '2026-07-12T00:00:00Z' },
  standing: 'underperforming', next_due: '2026-12-15', mentor: 'Kavitha Raman', asked_for_help: true,
  intake: 2025, year: { number: 2, since: '2025-03' }, last_met: '2026-11-02',
}
const LIST: api.ScholarList = {
  summary: { in_programme: 65, on_hold: 1, probation: 5, ready_to_close: 0, closed: 2, below_minimum: 3, results_overdue: 4,
    no_mentor: 58, asked_for_help: 22 },
  count: 1, page: 1, page_size: 25, results: [ROW], scope: 'all', intakes: [2026, 2025], acts_as_mentor: false, mentee_ids: [],
}
/** A mentor's list as served: scope 'mentor', every row theirs. */
const MENTOR_LIST = (rows: api.ScholarListRow[]): api.ScholarList => ({
  ...LIST, results: rows, scope: 'mentor', acts_as_mentor: true, mentee_ids: rows.map((r) => r.id) })
/** A mentor's row: the server leaves status / substate / hold / pending off it (and adds a phone). */
const MENTOR_ROW: api.ScholarListRow = (() => {
  const { status: _s, maintenance_substate: _m, is_on_hold: _h, ...rest } = ROW
  return { ...rest, phone: '+60000000000' }
})()
const lastQuery = () => mockApi.getScholars.mock.calls[mockApi.getScholars.mock.calls.length - 1][0]

beforeEach(() => {
  jest.clearAllMocks()
  window.history.replaceState(null, '', '/admin/scholars')
  window.sessionStorage.clear()
  mockRole = { role: 'org_admin', owning_org_id: 11 }
  mockApi.getScholars.mockResolvedValue(LIST)
  mockApi.getMentors.mockResolvedValue({ mentors: [{ id: 7, name: 'Kavitha Raman' }] } as never)
})

it('admin: seven columns, five dropdowns, the row and its link to the file', async () => {
  render(<ScholarsPage />)
  const links = await screen.findAllByRole('link', { name: /NUR AISYAH/ })
  expect(links.map((l) => l.getAttribute('href'))).toEqual(['/admin/scholars/104', '/admin/scholars/104'])
  const heads = Array.from(document.querySelectorAll('thead th')).map((th) => (th.textContent ?? '').replace(/[▲▼]/g, ''))
  expect(heads).toEqual(['admin.scholars.list.col.scholar', 'admin.scholars.list.col.year', 'admin.scholars.col.course',
    'admin.scholars.col.status', 'admin.scholars.list.col.results', 'admin.scholars.col.nextDue', 'admin.scholars.col.mentor'])
  for (const id of ['status', 'results', 'mentoring', 'mentor', 'intake']) expect(screen.getAllByTestId(`filter-${id}`).length).toBeGreaterThan(0)
  expect(screen.getByTestId('year-cell').textContent).toContain('admin.scholars.list.since|{"month":"03-2025"}')
  expect(screen.getByTestId('next-due').textContent).toBe('15-12-2026')
  expect(screen.getByTestId('mentor-cell').textContent).toBe('Kavitha Raman')
  expect(screen.getByTestId('scholars-count').textContent).toContain('"count":"1"')
  expect(screen.queryByText('admin.scholars.tile.inProgramme')).toBeNull()      // the old summary tiles are gone
  expect(screen.getAllByPlaceholderText('admin.scholars.list.searchAdmin')).toHaveLength(1)
})

it('a mentor (rows without status): no Status, no Mentor filter or column, Last met instead, Asked for help only', async () => {
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholars.mockResolvedValue(MENTOR_LIST([MENTOR_ROW]))
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  const heads = Array.from(document.querySelectorAll('thead th')).map((th) => (th.textContent ?? '').replace(/[▲▼]/g, ''))
  expect(heads).toEqual(['admin.scholars.list.col.scholar', 'admin.scholars.list.col.year', 'admin.scholars.col.course',
    'admin.scholars.list.col.results', 'admin.scholars.col.nextDue', 'admin.scholars.list.col.lastMet'])
  expect(screen.getByTestId('last-met').textContent).toBe('02-11-2026')
  expect(screen.queryByTestId('filter-status')).toBeNull()
  expect(screen.queryByTestId('filter-mentor')).toBeNull()
  const options = Array.from(screen.getAllByTestId('filter-mentoring')[0].querySelectorAll('option')).map((o) => o.getAttribute('value'))
  expect(options).toEqual(['', 'asked_for_help'])
  expect(screen.getAllByPlaceholderText('admin.scholars.list.searchMentor')).toHaveLength(1)
  expect(mockApi.getMentors).not.toHaveBeenCalled()
})

it('a mentor link that names a filter the server ignores does not ask for it (no Status, no Mentor)', async () => {
  window.history.replaceState(null, '', '/admin/scholars?substate=probation&mentoring=no_mentor&mentor=7&rhythm=meeting_due')
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholars.mockResolvedValue(MENTOR_LIST([MENTOR_ROW]))
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  expect(lastQuery()).toEqual(expect.objectContaining({ substate: '', mentoring: '', mentor: '', rhythm: 'meeting_due' }))
})

it('filters from the URL: asked for and shown as a removable chip, and removing it asks the server again', async () => {
  window.history.replaceState(null, '', '/admin/scholars?standing=below_minimum&rhythm=not_met&mentor=7&intake=2025&on_hold=1')
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  expect(lastQuery()).toEqual(expect.objectContaining({
    standing: 'below_minimum', rhythm: 'not_met', mentor: '7', intake: '2025', on_hold: true, closed: false, substate: '' }))
  expect((screen.getByTestId('filter-status') as HTMLSelectElement).value).toBe('on_hold')
  expect((screen.getByTestId('filter-mentor') as HTMLSelectElement).value).toBe('7')
  expect(screen.getByTestId('chip-standing')).toBeTruthy()
  expect(screen.getByTestId('chip-rhythm')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /removeFilter.*underperforming/ }))
  await waitFor(() => expect(lastQuery().standing).toBe(''))
  expect(screen.queryByTestId('chip-standing')).toBeNull()
  expect(window.location.search).not.toContain('standing')
  expect(window.location.search).toContain('rhythm=not_met')
})

it('the dropdowns ask the server (status, results incl. Overdue, mentoring, mentor, intake) and the bar follows', async () => {
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  fireEvent.change(screen.getByTestId('filter-status'), { target: { value: 'closed' } })
  await waitFor(() => expect(lastQuery()).toEqual(expect.objectContaining({ closed: true, substate: '', page: 1 })))
  fireEvent.change(screen.getByTestId('filter-status'), { target: { value: 'ready_to_close' } })
  await waitFor(() => expect(lastQuery()).toEqual(expect.objectContaining({ closed: false, substate: 'ready_to_close' })))
  fireEvent.change(screen.getByTestId('filter-results'), { target: { value: 'results_overdue' } })
  await waitFor(() => expect(lastQuery().standing).toBe('results_overdue'))
  fireEvent.change(screen.getByTestId('filter-mentoring'), { target: { value: 'mentor_concerned' } })
  await waitFor(() => expect(lastQuery().mentoring).toBe('mentor_concerned'))
  await screen.findByRole('option', { name: 'Kavitha Raman' })
  fireEvent.change(screen.getByTestId('filter-mentor'), { target: { value: '7' } })
  await waitFor(() => expect(lastQuery().mentor).toBe('7'))
  fireEvent.change(screen.getByTestId('filter-intake'), { target: { value: '2025' } })
  await waitFor(() => expect(lastQuery().intake).toBe('2025'))
  expect(window.location.search).toContain('substate=ready_to_close')
  expect(window.location.search).toContain('intake=2025')
})

it('sorts by the SERVER keys (year, results, next due, and status where the server serves it)', async () => {
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  fireEvent.click(screen.getByRole('button', { name: /admin\.scholars\.list\.col\.results/ }))
  await waitFor(() => expect(lastQuery().sort).toBe('-cgpa'))
  fireEvent.click(screen.getByRole('button', { name: /admin\.scholars\.list\.col\.year/ }))
  await waitFor(() => expect(lastQuery().sort).toBe('year'))
  // S6e 1c (e): the Status sort (scope 'all' only; a mentor's rows carry no status).
  fireEvent.click(screen.getByRole('button', { name: /admin\.scholars\.col\.status/ }))
  await waitFor(() => expect(lastQuery().sort).toBe('status'))
  expect(Array.from(document.querySelectorAll('option')).map((o) => o.getAttribute('value'))).toContain('status:asc')
  fireEvent.change(screen.getAllByPlaceholderText('admin.scholars.list.searchAdmin')[0], { target: { value: 'aisyah' } })
  await waitFor(() => expect(lastQuery().search).toBe('aisyah'))
})

it('the whole row opens the file, and the prev/next record carries the ids, the offset and the way back', async () => {
  window.history.replaceState(null, '', '/admin/scholars?intake=2025')
  mockApi.getScholars.mockResolvedValue({ ...LIST, count: 40, page: 2, results: [ROW, { ...ROW, id: 105 }] })
  render(<ScholarsPage />)
  const row = (await screen.findAllByTestId('scholar-row'))[0]
  fireEvent.click(row)
  expect(mockPush).toHaveBeenCalledWith('/admin/scholars/104')
  const rec = readListNav(SCHOLARS_LIST_NAV)
  expect(rec).toEqual(expect.objectContaining({
    ids: [104, 105], backHref: '/admin/scholars?intake=2025', labelKey: 'admin.scholars.list.back', offset: 25, listTotal: 40 }))
})

it('Back from a file keeps the page, the sort and the search (they are in the address bar and the way back)', async () => {
  window.history.replaceState(null, '', '/admin/scholars?intake=2025&page=2&sort=-cgpa&q=aisyah')
  mockApi.getScholars.mockResolvedValue({ ...LIST, count: 40, page: 2, results: [ROW] })
  render(<ScholarsPage />)
  await screen.findAllByTestId('scholar-row')
  expect(lastQuery()).toEqual(expect.objectContaining({ page: 2, sort: '-cgpa', search: 'aisyah' }))
  const back = new URLSearchParams(readListNav(SCHOLARS_LIST_NAV)!.backHref.split('?')[1])
  expect(back.get('intake')).toBe('2025')
  expect(back.get('page')).toBe('2')
  expect(back.get('sort')).toBe('-cgpa')
  expect(back.get('q')).toBe('aisyah')
})

it('Overdue is drawn in red with its days, from the server\'s not_submitted standing', async () => {
  mockApi.getScholars.mockResolvedValue({ ...LIST, results: [{ ...ROW, standing: 'not_submitted', next_due: '2020-01-01' }] })
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  expect(screen.getAllByTestId('overdue-pill')[0].textContent).toContain('admin.scholars.list.overdueDays')
})

it('S7b/S7c: the row chips for Asked for help and Mentor concerned', async () => {
  mockApi.getScholars.mockResolvedValue({ ...LIST, results: [{ ...ROW, mentor_concerned: true }] })
  render(<ScholarsPage />)
  await screen.findAllByText(/NUR AISYAH/)
  expect(screen.getAllByTestId('asked-for-help')).toHaveLength(2)          // phone row + desktop row
  expect(screen.getAllByTestId('mentor-concerned')).toHaveLength(2)
})

it('a role that does not see mentors (served keys absent) gets no Mentor column, filter or Mentoring dropdown', async () => {
  mockRole = { role: 'qc', owning_org_id: 11, permissions: ['qc', 'scholars'] }   // S1: Scholars asks its own key
  const { mentor: _m, asked_for_help: _a, ...bare } = ROW
  mockApi.getScholars.mockResolvedValue({ ...LIST, results: [bare] })
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  expect(screen.queryByTestId('mentor-cell')).toBeNull()
  expect(screen.queryByTestId('filter-mentor')).toBeNull()
  expect(screen.queryByTestId('filter-mentoring')).toBeNull()
  expect(screen.queryByTestId('asked-for-help')).toBeNull()
  expect(mockApi.getMentors).not.toHaveBeenCalled()
})

it('says so when nothing matches', async () => {
  mockApi.getScholars.mockResolvedValue({ ...LIST, count: 0, results: [] })
  render(<ScholarsPage />)
  expect(await screen.findByTestId('scholars-empty')).toBeTruthy()
})

it('finance cannot open the page', () => {
  mockRole = { role: 'finance', owning_org_id: 11 }
  render(<ScholarsPage />)
  expect(screen.getByText('apiErrors.superAdminRequired')).toBeTruthy()
  expect(mockApi.getScholars).not.toHaveBeenCalled()
})

it('sprint S1 (S1-h): a mentor login and staff who mentor open the list (the server lists their students)', async () => {
  for (const who of [{ role: 'mentor', permissions: [] }, { role: 'reviewer', permissions: ['review'], mentoring: true }]) {
    mockRole = { ...who, owning_org_id: 11 }
    const { unmount } = render(<ScholarsPage />)
    expect(await screen.findAllByRole('link', { name: /NUR AISYAH/ })).toHaveLength(2)
    expect(screen.queryByText('apiErrors.superAdminRequired')).toBeNull()
    unmount()
  }
  mockApi.getScholars.mockClear()
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review'], mentoring: false }
  render(<ScholarsPage />)
  expect(screen.getByText('apiErrors.superAdminRequired')).toBeTruthy()
  expect(mockApi.getScholars).not.toHaveBeenCalled()
})

it('sprint S1 (S1-h): anyone viewing as a mentor never waits on the gift gate; a `scholars` reader does', async () => {
  const asMentor: { role: string; permissions: string[]; mentoring?: boolean }[] = [
    { role: 'mentor', permissions: [] },                                    // a mentor login
    { role: 'reviewer', permissions: ['review'], mentoring: true },          // staff who mentor
    { role: 'admin', permissions: ['see_all'], mentoring: true },            // an admin without Scholars
  ]
  const readers = [
    { role: 'org_admin', permissions: ['scholars'] },                       // NAVKEYS: the key, not the label
    { role: 'admin', permissions: ['see_all', 'scholars'], mentoring: true },  // the key wins over mentoring
  ]
  for (const who of [...asMentor, ...readers]) {
    mockRole = { ...who, owning_org_id: 11 }
    const { unmount } = render(
      <ProgrammeScopeProvider choices={[]} settled={false}><ScholarsPage /></ProgrammeScopeProvider>)
    if (asMentor.includes(who)) expect(await screen.findAllByRole('link', { name: /NUR AISYAH/ })).toHaveLength(2)
    else expect(screen.getByTestId('gift-wait')).toBeTruthy()      // staff still wait for the scopes
    unmount()
  }
})

it('S6e 1c (d): the view follows the SERVED scope, never the role name; the Intake dropdown offers the served intakes', async () => {
  // A seat holding the Scholars key that the server answers in the mentor scope is drawn as a mentor ...
  mockRole = { role: 'org_admin', permissions: ['scholars'], owning_org_id: 11 }
  mockApi.getScholars.mockResolvedValue(MENTOR_LIST([MENTOR_ROW]))
  const { unmount } = render(<ScholarsPage />)
  await waitFor(() => expect(screen.getByTestId('last-met').textContent).toBe('02-11-2026'))
  expect(screen.queryByTestId('filter-status')).toBeNull()
  expect(screen.queryByRole('button', { name: /admin\.scholars\.col\.status/ })).toBeNull()
  expect(Array.from(document.querySelectorAll('option')).map((o) => o.getAttribute('value'))).not.toContain('status:asc')
  unmount()
  // ... and a mentor login answered in scope 'all' is drawn from what was served (status column, no Last met).
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholars.mockResolvedValue(LIST)
  render(<ScholarsPage />)
  await waitFor(() => expect(screen.queryByTestId('last-met')).toBeNull())
  expect(screen.getByTestId('filter-status')).toBeTruthy()
  const years = Array.from(screen.getByTestId('filter-intake').querySelectorAll('option')).map((o) => o.getAttribute('value'))
  expect(years).toEqual(['', '2026', '2025'])
})

it('S6e 1c (b): a Scholars-key seat that mentors (no Mentoring read) keeps its own card filter and sees Last met', async () => {
  window.history.replaceState(null, '', '/admin/scholars?mentor=31&rhythm=meeting_due')
  mockRole = { role: 'qc', permissions: ['qc', 'scholars'], owning_org_id: 11, mentoring: true }
  const { mentor: _m, ...own } = ROW
  // `acts_as_mentor` false on purpose: the columns never follow it (it moves with the page and filters).
  mockApi.getScholars.mockResolvedValue({ ...LIST, results: [own], acts_as_mentor: false, mentee_ids: [104] })
  render(<ScholarsPage />)
  await screen.findAllByText('NUR AISYAH')
  expect(lastQuery()).toEqual(expect.objectContaining({ mentor: '31', rhythm: 'meeting_due' }))
  expect(screen.getByTestId('last-met').textContent).toBe('02-11-2026')
  expect(screen.queryByTestId('mentor-cell')).toBeNull()
})
