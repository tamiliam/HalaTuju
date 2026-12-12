/**
 * @jest-environment jsdom
 *
 * The scholar file (S6e part 1b-file, plan 3a section 3): a strong header and four tabs — Profile, Sponsorship,
 * Mentoring, Activity. Pinned: every tab and box from what the SERVER served (keys present, `mentor_view`, served
 * offers), never a role name; a mentor's payload opens Profile + Mentoring only and no hidden door is requested,
 * so no error can show; About only when served; the Payment run / Reference columns only when served; the
 * mentor's "Mark reviewed" calls the review door and shows its answer; the handover note on Change / End.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import ScholarFilePage from './page'
import * as api from '@/lib/admin-api'
import * as dev from '@/lib/admin-api/development'
import * as scholarsApi from '@/lib/admin-api/scholars'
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
jest.mock('@/lib/admin-api/scholars', () => ({
  ...jest.requireActual('@/lib/admin-api/scholars'), getScholarSponsors: jest.fn(),
}))
const mockSponsors = scholarsApi.getScholarSponsors as jest.Mock

const NAME = 'TEST SCHOLAR'
const HEADING = `${NAME} #104`
const CONTROLS: NonNullable<api.ScholarFile['controls']> = {
  can_review_results: true, can_set_substate: true, can_hold: true, close_reasons: [], close_refusal: null,
  can_write_activity: true, can_mark_staff_only: false,
} as unknown as NonNullable<api.ScholarFile['controls']>
const FILE: api.ScholarFile = {
  id: 104, name: NAME, gift: { code: 'flag', name: 'Flagship' },
  course: 'Diploma in Accounting', institution: 'Example Polytechnic', status: 'awarded',
  maintenance_substate: 'on_hold', is_on_hold: true, in_maintenance: true, has_file: true,
  closure_reason: '', awarded_at: '2026-06-01T00:00:00Z', vircle_activated_at: '2026-07-01T00:00:00Z',
  closed_at: null, latest_result: null, standing: 'no_result_yet',
  money: { award_amount: '2000.00', paid_to_date: '1200.00', remaining: '800.00',
    last_payment: { amount: '200.00', at: '2026-10-01T00:00:00Z' } },
  contract: { exists: false, status: null }, mentor: null, last_activity_at: null,
  asked_for_help: { university: true, scholarship: false, flagged: false },
  letters: { count: 0, awaiting: 0, overdue: 0, latest: [] }, mentor_view: false, controls: CONTROLS,
} as api.ScholarFile
/** Exactly `MENTOR_FILE_KEYS` + the contact + `mentor_view` and all-off controls (the server's mentor answer). */
const MENTOR_FILE = {
  id: 104, name: NAME, gift: { code: 'flag', name: 'Flagship' }, course: 'Diploma in Accounting',
  institution: 'Example Polytechnic', in_maintenance: true, has_file: true, latest_result: null,
  standing: 'no_result_yet', mentor: { name: 'Mentor One', since: '2026-08-01', meetings: 2 },
  asked_for_help: { university: false, scholarship: true, flagged: false }, next_due: '2027-01-31',
  last_met: '2026-11-20', anon_profile: '', phone: '+60 12-000 0000', email: 'scholar@example.invalid',
  is_your_mentee: true, mentor_view: true, controls: { can_review_results: false, can_set_substate: false, can_hold: false,
    close_reasons: [], close_refusal: null, can_write_activity: true, can_mark_staff_only: false },
} as unknown as api.ScholarFile
const MENTORING: api.ScholarMentoring = {
  current: { id: 9, mentor_id: 3, name: 'Mentor One', email: '', phone: '', area: '', languages: [], other_language: '',
    status: 'active', since: '2026-08-01', assigned_by: { email: '', name: 'Admin', role: 'admin' }, meetings: 0,
    last_meeting: null, emailed: false },
  history: [], meetings: [], asked_for_help: { university: false, scholarship: false, flagged: false },
  assignable: [{ id: 4, name: 'Mentor Two', area: '', languages: [], other_language: '', status: 'active', scholars_now: 1 }],
  can_act: true, file_closed: false, email_switch_on: false, concern: null, handover_note: '',
}
const GROWTH_ROW: dev.WorkRow = { id: 3, title: 'Managing your money', status: 'published', due_on: null,
  task_kind: 'reflection', lessons: 3, read: 3, done: true, late: false, task_sent_at: '2026-10-01T00:00:00Z',
  task_text: 'My plan', task_file: null, reviewed_at: null, review_comment: '' } as dev.WorkRow

beforeEach(() => {
  jest.clearAllMocks()
  mockRole = { role: 'org_admin', owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(FILE)
  mockApi.getScholarActivity.mockResolvedValue({ count: 0, page: 1, page_size: 50, results: [] })
  mockApi.getScholarThanks.mockResolvedValue({ messages: [], may_decide: false })
  mockApi.getScholarResults.mockResolvedValue({ results: [] })
  mockApi.getScholarContract.mockResolvedValue({ exists: false } as unknown as api.ScholarContract)
  mockApi.getScholarMoney.mockResolvedValue({ award_amount: '2000.00', paid_to_date: '1200.00', remaining: '800.00',
    releases: [], disbursements: [{ date: '2026-10-01', amount: '200.00', status: 'released' }] })
  mockApi.getScholarMentoring.mockResolvedValue(MENTORING)
  mockApi.getScholarSurveys.mockResolvedValue({ waiting: [], answered: [] })
  mockDev.getScholarGrowth.mockResolvedValue({ modules: [GROWTH_ROW] })
  mockSponsors.mockResolvedValue({ sponsorships: [] })
})

const tabNames = () => screen.getAllByRole('tab').map((x) => x.textContent)

it('an admin gets Profile, Sponsorship, Mentoring and Activity, status pill, View application and Change status', async () => {
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(tabNames()).toEqual(['admin.scholars.tab.profile', 'admin.scholars.tab.sponsorship',
    'admin.scholars.tab.mentoring', 'admin.scholars.tab.activity'])
  expect(screen.getByTestId('file-status')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'admin.scholars.file.viewApplication' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'admin.scholars.file.logMeeting' })).toBeNull()
  expect(screen.getByTestId('profile-contract')).toBeTruthy()
  expect(screen.getByTestId('profile-letters')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'admin.scholars.file.changeStatus' }))
  expect(await screen.findByTestId('scholar-controls')).toBeTruthy()
})

it('a mentor gets Profile + Mentoring only, no status, no View application, and no hidden door is asked', async () => {
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(MENTOR_FILE)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(tabNames()).toEqual(['admin.scholars.tab.profile', 'admin.scholars.tab.mentoring'])
  expect(screen.queryByTestId('file-status')).toBeNull()
  expect(screen.queryByRole('link', { name: 'admin.scholars.file.viewApplication' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'admin.scholars.file.changeStatus' })).toBeNull()
  expect(screen.getByRole('button', { name: 'admin.scholars.file.logMeeting' })).toBeTruthy()
  expect(screen.getByTestId('file-contact').textContent).toContain('scholar@example.invalid')
  expect(screen.queryByTestId('profile-contract')).toBeNull()
  expect(screen.queryByTestId('profile-letters')).toBeNull()
  expect(screen.getByTestId('profile-help')).toBeTruthy()
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  await screen.findByTestId('scholar-mentoring')
  for (const door of [mockApi.getScholarMoney, mockApi.getScholarContract, mockApi.getScholarThanks,
    mockApi.getScholarActivity, mockSponsors]) expect(door).not.toHaveBeenCalled()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('About this scholar shows only when the server serves a published text', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...MENTOR_FILE, anon_profile: 'Studies accounting; likes chess.' })
  const { unmount } = render(<ScholarFilePage />)
  expect((await screen.findByTestId('profile-about')).textContent).toContain('admin.scholars.file.about.note')
  unmount()
  mockApi.getScholarFile.mockResolvedValue(FILE)        // the key absent
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(screen.queryByTestId('profile-about')).toBeNull()
})

it('the Payment run and Reference columns appear only when the Money door serves them', async () => {
  const { unmount } = render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.sponsorship' }))
  await screen.findByTestId('money-disbursements')
  expect(screen.queryByTestId('col-run')).toBeNull()
  expect(screen.queryByTestId('col-reference')).toBeNull()
  unmount()
  mockApi.getScholarMoney.mockResolvedValue({ award_amount: '2000.00', paid_to_date: '1200.00', remaining: '800.00',
    releases: [], disbursements: [{ date: '2026-10-01', amount: '200.00', status: 'released',
      payment_run: { id: 1, name: 'RUN-OCT' }, reference: 'REF-1' }] })
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.sponsorship' }))
  const table = await screen.findByTestId('money-disbursements')
  expect(screen.getByTestId('col-run')).toBeTruthy()
  expect(within(table).getByText('RUN-OCT')).toBeTruthy()
  expect(within(table).getByText('REF-1')).toBeTruthy()
})

it('Sponsorship reads the sponsors narrowed to this scholar; a refused door draws no block and no error', async () => {
  mockSponsors.mockResolvedValue({ sponsorships: [{ id: 1, status: 'active', amount: '1000.00', offered_at: null,
    decided_at: '2026-06-02T00:00:00Z', sponsor: { id: 2, name: 'Sponsor A', email: 'a@example.invalid' } }] })
  const { unmount } = render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.sponsorship' }))
  expect((await screen.findByTestId('sponsorship-sponsors')).textContent).toContain('Sponsor A')
  expect(mockSponsors).toHaveBeenCalledWith(104, { token: 'tok' })
  expect(mockApi.getScholarThanks).toHaveBeenCalledWith(104, { token: 'tok' })
  unmount()
  mockSponsors.mockRejectedValue(new Error('403'))
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.sponsorship' }))
  await screen.findByTestId('money-disbursements')
  await waitFor(() => expect(mockSponsors).toHaveBeenCalled())
  expect(screen.queryByTestId('sponsorship-sponsors')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

it("the mentor's Mark reviewed calls the review door and shows its answer", async () => {
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(MENTOR_FILE)
  mockDev.reviewScholarGrowth.mockResolvedValue({ modules: [{ ...GROWTH_ROW, reviewed_at: '2026-12-12T00:00:00Z',
    review_comment: 'Well done.' }] })
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  const box = await screen.findByTestId('growth-review-3')
  fireEvent.change(within(box).getByRole('textbox'), { target: { value: 'Well done.' } })
  fireEvent.click(within(box).getByRole('button', { name: 'admin.scholars.growth.review.mark' }))
  await waitFor(() => expect(mockDev.reviewScholarGrowth).toHaveBeenCalledWith(104, 3, 'Well done.', { token: 'tok' }))
  expect(await screen.findByText('admin.scholars.growth.review.done')).toBeTruthy()
})

it('an admin sees no Mark reviewed (their review door is the module Progress page)', async () => {
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  await screen.findByTestId('growth-row-3')
  expect(screen.queryByTestId('growth-review-3')).toBeNull()
})

it('Change and End carry the handover note; a served note shows to the new mentor', async () => {
  mockApi.endMentoring.mockResolvedValue({ ...MENTORING, current: null })
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  fireEvent.click(await screen.findByRole('button', { name: 'admin.scholars.mentoring.change' }))
  expect(screen.getByTestId('mentoring-handover-field')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'admin.scholars.mentoring.cancel' }))
  fireEvent.click(screen.getByRole('button', { name: 'admin.scholars.mentoring.end.open' }))
  const form = screen.getByTestId('mentoring-end-form')
  fireEvent.change(within(screen.getByTestId('mentoring-handover-field')).getByRole('textbox'),
    { target: { value: 'Prefers video calls.' } })
  fireEvent.click(within(form).getByRole('button', { name: 'admin.scholars.mentoring.end.confirm' }))
  await waitFor(() => expect(mockApi.endMentoring).toHaveBeenCalledWith(104,
    { reason: '', handover_note: 'Prefers video calls.' }, { token: 'tok' }))
})

it('the rhythm strip and a served handover note', async () => {
  mockApi.getScholarMentoring.mockResolvedValue({ ...MENTORING, handover_note: 'Prefers video calls.',
    meetings: [{ id: 1, met_on: '2026-11-20', mode: 'video', minutes: 30, notes: 'Talked.', next_step: 'Send the CV',
      mentor_name: 'Mentor One', logged_by: { email: '', name: 'Mentor One', role: 'mentor' }, created_at: '2026-11-20' }] })
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  expect((await screen.findByTestId('mentoring-handover-note')).textContent).toContain('Prefers video calls.')
  expect(screen.getByTestId('mentoring-rhythm').textContent).toContain('Send the CV')
})

it('Activity is drawn only when served; an empty log renders cleanly', async () => {
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.activity' }))
  await waitFor(() => expect(mockApi.getScholarActivity).toHaveBeenCalled())
  expect(screen.queryByRole('alert')).toBeNull()
})

it('without the `.view` keys neither Growth nor Surveys shows, and nothing is called', async () => {
  const drop = ['surveys.view', 'surveys.edit', 'development.view', 'development.edit']
  mockRole = { role: 'org_admin', owning_org_id: 11,
    page_keys: (servedPageKeys('org_admin') ?? []).filter((k) => !drop.includes(k)) }
  render(<ScholarFilePage />)
  fireEvent.click(await screen.findByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  await screen.findByTestId('scholar-mentoring')
  expect(mockApi.getScholarSurveys).not.toHaveBeenCalled()
  expect(mockDev.getScholarGrowth).not.toHaveBeenCalled()
})

it("prev / next read the Scholars list's record: the place in the WHOLE list; no record, no steps", async () => {
  const { unmount } = render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(document.querySelector('[data-list-nav="position"]')).toBeNull()
  unmount()
  window.sessionStorage.setItem('halatuju_list_nav:scholars', JSON.stringify({
    ids: [103, 104, 105], backHref: '/admin/scholars?page=2', labelKey: 'admin.scholars.list.back',
    offset: 30, listTotal: 65 }))
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  await waitFor(() => expect(document.querySelector('[data-list-nav="position"]')?.textContent)
    .toBe('admin.scholars.file.position|{"n":"32","m":"65"}'))
  expect(document.querySelector('[data-list-nav="back"]')?.getAttribute('href')).toBe('/admin/scholars?page=2')
  expect((document.querySelector('[data-list-nav="prev"]') as HTMLButtonElement).disabled).toBe(false)
  window.sessionStorage.clear()
})

it('a file the server will not show is the neutral not-found', async () => {
  mockApi.getScholarFile.mockRejectedValue(new Error('404'))
  render(<ScholarFilePage />)
  expect(await screen.findByTestId('record-not-found')).toBeTruthy()
})

it('staff who mentor open the page by their mentor record; without it, no key, no page', async () => {
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review'] }
  const { unmount } = render(<ScholarFilePage />)
  expect(screen.getByText('apiErrors.superAdminRequired')).toBeTruthy()
  expect(mockApi.getScholarFile).not.toHaveBeenCalled()
  unmount()
  mockRole = { role: 'reviewer', owning_org_id: 11, permissions: ['review'], mentoring: true }
  mockApi.getScholarFile.mockResolvedValue(MENTOR_FILE)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
})

it("S6e 1c (i): a mentor's file offers a POST-only note in Mentoring and never reads the Activity list", async () => {
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(MENTOR_FILE)
  mockApi.getScholarMentoring.mockResolvedValue({ ...MENTORING, can_act: false, can_log_meeting: true })
  mockApi.addScholarActivity.mockResolvedValue({} as never)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  const box = await screen.findByTestId('mentor-note-box')
  fireEvent.change(within(box).getByLabelText('admin.scholars.activity.addLabel'), { target: { value: 'Met at the library.' } })
  fireEvent.click(within(box).getByRole('button', { name: 'admin.scholars.activity.save' }))
  await waitFor(() => expect(mockApi.addScholarActivity).toHaveBeenCalledWith(104,
    { kind: 'note', body: 'Met at the library.', internal: false }, { token: 'tok' }))
  expect(mockApi.getScholarActivity).not.toHaveBeenCalled()
})

it('S6e 1c (i): no note box where the Activity tab is served (the admin writes in Activity)', async () => {
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  await screen.findByTestId('scholar-mentoring')
  expect(screen.queryByTestId('mentor-note-box')).toBeNull()
})

it("S6e 1c (f): the mentor's Log a meeting posts to the Scholars Mentoring sessions door", async () => {
  mockRole = { role: 'mentor', permissions: [], owning_org_id: 11 }
  mockApi.getScholarFile.mockResolvedValue(MENTOR_FILE)
  mockApi.logMentoringMeeting.mockResolvedValue(null as never)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  fireEvent.click(screen.getByRole('button', { name: 'admin.scholars.file.logMeeting' }))
  const sheet = await screen.findByTestId('log-meeting-sheet')
  fireEvent.change(within(sheet).getByTestId('log-meeting-date'), { target: { value: '01-12-2026' } })
  fireEvent.change(within(sheet).getByTestId('log-meeting-notes'), { target: { value: 'Talked about exams.' } })
  fireEvent.click(within(sheet).getByRole('button', { name: 'admin.scholars.mentoring.meetings.save' }))
  await waitFor(() => expect(mockApi.logMentoringMeeting).toHaveBeenCalledWith(104, expect.objectContaining({
    met_on: '2026-12-01', notes: 'Talked about exams.', concern: false }), { token: 'tok' }))
})

it('S6e 1c (g): intake, next meeting due and the concern pill come from the served file', async () => {
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, intake: 2025, next_meeting_due: '2027-01-15',
    mentor_concerned: true } as api.ScholarFile)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  const facts = screen.getByTestId('file-facts').textContent ?? ''
  expect(facts).toContain('admin.scholars.file.intake|{"year":"2025"}')
  expect(facts).toContain('admin.scholars.file.nextMeetingDue|{"date":"15/01/2027"}')
  expect(screen.getByText('admin.scholars.file.mentorConcerned')).toBeTruthy()
  expect(screen.queryByTestId('file-contact')).toBeNull()
})

it('S6e 1c: a seat on the mentor path (served is_your_mentee, no Mentoring read) logs a meeting and sees Growth', async () => {
  mockRole = { role: 'qc', permissions: ['qc', 'scholars'], owning_org_id: 11, mentoring: true }
  mockApi.getScholarFile.mockResolvedValue({ ...FILE, last_met: null, next_meeting_due: null,
    mentor_concerned: false, is_your_mentee: true } as unknown as api.ScholarFile)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(screen.getByRole('button', { name: 'admin.scholars.file.logMeeting' })).toBeTruthy()
  expect(tabNames()).toContain('admin.scholars.tab.mentoring')
})

// S6e 1c round 2 (M1): the mentor's controls come from the served `is_your_mentee`, never from the served rhythm and
// this screen's own door mirror. A Mentoring reader is served `next_meeting_due` too; with `page_keys` missing the
// mirror says "no door", which the old guess read as "your mentee".
const READER_FILE = { ...FILE, next_meeting_due: '2027-01-15', mentor_concerned: false, is_your_mentee: false,
  mentor: { name: 'Mentor One', since: '2026-08-01', meetings: 2 } } as unknown as api.ScholarFile

it('S6e 1c round 2: a Mentoring reader without page_keys gets no mentor-only control when is_your_mentee is false', async () => {
  mockRole = { role: 'org_admin', owning_org_id: 11, page_keys: undefined }
  mockApi.getScholarFile.mockResolvedValue(READER_FILE)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(screen.queryByRole('button', { name: 'admin.scholars.file.logMeeting' })).toBeNull()
  expect(tabNames()).not.toContain('admin.scholars.tab.mentoring')     // so no Mark reviewed and no note box
  expect(screen.queryByTestId('log-meeting-sheet')).toBeNull()
  expect(mockDev.getScholarGrowth).not.toHaveBeenCalled()
})

it('S6e 1c round 2: a Mentoring reader who is not the mentor gets no Log a meeting, Mark reviewed or note box', async () => {
  // No Activity list served but the note offered: the shape that drew the note box before round 2.
  const noActivity: Record<string, unknown> = { ...READER_FILE }
  delete noActivity.last_activity_at
  mockApi.getScholarFile.mockResolvedValue(noActivity as unknown as api.ScholarFile)
  render(<ScholarFilePage />)
  await screen.findByRole('heading', { name: HEADING })
  expect(screen.queryByRole('button', { name: 'admin.scholars.file.logMeeting' })).toBeNull()
  fireEvent.click(screen.getByRole('tab', { name: 'admin.scholars.tab.mentoring' }))
  await screen.findByTestId('growth-row-3')
  expect(screen.queryByTestId('growth-review-3')).toBeNull()
  expect(screen.queryByTestId('mentor-note-box')).toBeNull()
})
