/**
 * @jest-environment jsdom
 *
 * Family list P4 (replaces request #84's IncomeRouteSwitch.earnerTicks.test.tsx): after submission the
 * Action Centre's income-route switch no longer asks who works. The salary route sends the list from
 * "Your story" (the served `income_working_members`, or the people of the served
 * `household_earners` when that is empty), carried page -> Action Centre -> switch. No tick chips, no
 * question; the STR route is unchanged. Review round 1: the salary choice is never a dead end; with
 * no list it still confirms, sends [], and shows the api's "nobody works" refusal in plain words.
 */
import { act, fireEvent, render, screen } from '@testing-library/react'

import ActionCentre from './ActionCentre'
import * as api from '@/lib/api'
import type { ResolutionItem } from '@/lib/api'
import type { HouseholdEarner, WorkingMemberRole } from '@/lib/api/application'
import { readWeb } from '@/test/sourceGuard'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getResolutionItems: jest.fn(),
  resolveResolutionItem: jest.fn(),
  listDocuments: jest.fn(),
  switchIncomeRoute: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
jest.mock('./DocumentHelpCoach', () => ({ __esModule: true, default: () => null, CoachCard: () => null }))
jest.mock('./IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const S = 'scholarship.incomeRouteSwitch'

const INCOME_TASK: ResolutionItem = {
  id: 41, fact: 'income', code: 'income_doc_missing', params: {},
  prompt: '', kind: 'doc', doc_type: 'salary_slip', status: 'open',
  source: 'check2' as ResolutionItem['source'], resolution_text: '',
  created_at: '2026-11-25T09:00:00.000Z', resolved_at: null,
}

const EARNERS: HouseholdEarner[] = [
  { role: 'father', name: 'Sample Name A', kind: 'work' },
  { role: 'mother', name: 'Sample Name B', kind: 'pension' },
  { role: 'brother', name: 'Sample Name C', kind: 'work' },
  { role: 'brother', name: 'Sample Name D', kind: 'work' },
]

/** A submitted student with an open income task; the switch is opened. */
async function openSwitch(salaryMembers: WorkingMemberRole[] | null, householdEarners: HouseholdEarner[] | null) {
  mockApi.getResolutionItems.mockResolvedValue({ open: [INCOME_TASK], resolved: [] })
  mockApi.listDocuments.mockResolvedValue({ documents: [] })
  mockApi.switchIncomeRoute.mockResolvedValue({ income_route: 'salary', requirements: { route: 'salary', members: [], compulsory: [], optional: [] } })
  render(<ActionCentre token="test-token" applicationId={7} formLocked
    salaryMembers={salaryMembers} householdEarners={householdEarners} />)
  fireEvent.click(await screen.findByText(`${S}.cta`))
}
const confirmButton = () => screen.getByText(`${S}.confirm`) as HTMLButtonElement

beforeEach(() => { jest.clearAllMocks() })

describe('family list P4: the switch sends who works from "Your story"', () => {
  it('the salary route shows no tick chips and no question', async () => {
    await openSwitch(['father'], EARNERS)
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    expect(screen.queryByText(`${S}.membersQ`)).toBeNull()
    expect(screen.queryByText(`${S}.member.father`)).toBeNull()
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('the served list is what the salary route sends', async () => {
    await openSwitch(['father', 'brother'], EARNERS)
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    expect(confirmButton().disabled).toBe(false)
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(mockApi.switchIncomeRoute).toHaveBeenCalledWith(
      7, { income_route: 'salary', income_working_members: ['father', 'brother'] }, { token: 'test-token' })
  })

  it('an empty served list falls back to the served earners, each role once (a retired member is an earner too, owner ruling 8 Dec)', async () => {
    await openSwitch([], EARNERS)
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(mockApi.switchIncomeRoute).toHaveBeenCalledWith(
      7, { income_route: 'salary', income_working_members: ['father', 'mother', 'brother'] }, { token: 'test-token' })
  })

  it('no list yet (the STR route serves none): Confirm is enabled, [] is sent, the api decides', async () => {
    await openSwitch(null, null)
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    expect(confirmButton().disabled).toBe(false)
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(mockApi.switchIncomeRoute).toHaveBeenCalledWith(
      7, { income_route: 'salary', income_working_members: [] }, { token: 'test-token' })
    // Nothing was refused, so neither message is on screen and the switch closed (back to its link).
    expect(screen.queryByText(`${S}.nobodyWorks`)).toBeNull()
    expect(screen.queryByText(`${S}.error`)).toBeNull()
    expect(mockApi.switchIncomeRoute).toHaveBeenCalledTimes(1)
    expect(screen.queryByText(`${S}.confirm`)).toBeNull()
  })

  it('nobody who works: the api refusal (400 on income_working_members) is shown in plain words', async () => {
    await openSwitch(null, null)
    const refusal = Object.assign(new Error('API error: 400'), {
      status: 400, fieldErrors: { income_working_members: ['Your family details list no one who works.'] } })
    mockApi.switchIncomeRoute.mockRejectedValueOnce(refusal)
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(screen.getByText(`${S}.nobodyWorks`)).toBeTruthy()
    expect(screen.queryByText(`${S}.error`)).toBeNull()
    expect(confirmButton().disabled).toBe(false)                     // she can try again after Your story
  })

  it('any other failure keeps the general error', async () => {
    await openSwitch(['father'], EARNERS)
    mockApi.switchIncomeRoute.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
    expect(screen.queryByText(`${S}.nobodyWorks`)).toBeNull()
  })

  it.each([
    ['a 403', { status: 403 }],
    ['a 400 on another field', { status: 400, fieldErrors: { income_route: ['Not allowed.'] } }],
  ])('%s shows the general error, not the nobody-works sentence', async (_n, extra) => {
    await openSwitch(null, null)
    mockApi.switchIncomeRoute.mockRejectedValueOnce(Object.assign(new Error('API error'), extra))
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
    expect(screen.queryByText(`${S}.nobodyWorks`)).toBeNull()
  })

  it('choosing the other route clears an error that is showing', async () => {
    await openSwitch(['father'], EARNERS)
    mockApi.switchIncomeRoute.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
    fireEvent.click(screen.getByText(`${S}.route.str`))
    expect(screen.queryByText(`${S}.error`)).toBeNull()
  })

  it('clicking the route that is already chosen keeps an error that is showing', async () => {
    await openSwitch(['father'], EARNERS)
    mockApi.switchIncomeRoute.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
    fireEvent.click(screen.getByText(`${S}.route.salary`))
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
  })

  it('the STR route is unchanged: whose name, then it sends that earner', async () => {
    await openSwitch(['father'], EARNERS)
    fireEvent.click(screen.getByText(`${S}.route.str`))
    expect(screen.getByText(`${S}.earnerQ`)).toBeTruthy()
    expect(confirmButton().disabled).toBe(true)
    fireEvent.click(screen.getByText(`${S}.member.mother`))
    await act(async () => { fireEvent.click(confirmButton()) })
    expect(mockApi.switchIncomeRoute).toHaveBeenCalledWith(
      7, { income_route: 'str', income_earner: 'mother' }, { token: 'test-token' })
  })
})

it('the application page hands the served lists to the (locked) Action Centre, and no tick conflicts', () => {
  const page = readWeb('src/app/scholarship/application/page.tsx', 'the page that mounts the post-submit Action Centre')
  expect(page).toContain('salaryMembers={app.income_working_members}')
  expect(page).toContain('householdEarners={app.household_earners}')
  expect(page).not.toContain('earner_tick_conflicts')
})
