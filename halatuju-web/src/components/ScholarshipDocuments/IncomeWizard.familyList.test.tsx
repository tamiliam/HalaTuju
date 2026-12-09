/**
 * @jest-environment jsdom
 *
 * Family list P4 (replaces request #84's IncomeWizard.earnerTicks.test.tsx and EarnerTickCheck.test.tsx):
 * on the Documents tab the salary route no longer asks "who works" with tick boxes. It shows the
 * earner list from "Your story" (the served `household_earners`): each person with role and name, a
 * pension marked. The (i) tip opens on a tap and says that papers of a person who has left the list
 * are kept but not used. "Edit Your story" opens the Your story tab. The STR route is unchanged.
 * Real English words are used (en.json), so the sentences themselves are checked.
 */
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import IncomeWizard from './IncomeWizard'
import HouseholdEarners from './HouseholdEarners'
import type { ScholarshipApplication } from '@/lib/api'
import type { HouseholdEarner } from '@/lib/api/application'
import { sandboxApplication } from '@/sandbox/fixtures/scholarship'
import { interpolateMessage } from '@/lib/branding'
import en from '@/messages/en.json'
import * as api from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  updateScholarshipDetails: jest.fn(),
}))
jest.mock('../IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>

const t = (key: string, params?: Record<string, string>): string => {
  const value = key.split('.').reduce<unknown>(
    (node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), en)
  return typeof value === 'string' ? interpolateMessage(value, params) : key
}

const EARNERS: HouseholdEarner[] = [
  { role: 'father', name: 'Sample Name A', kind: 'work' },
  { role: 'mother', name: 'Sample Name B', kind: 'pension' },
  { role: 'brother', name: 'Sample Name C', kind: 'work' },
  { role: 'brother', name: 'Sample Name D', kind: 'work' },
]
const TIP_EXTRA = 'If a person is no longer in this list, we keep their documents, but we do not use them.'

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.updateScholarshipDetails.mockResolvedValue({} as never)
})

const wizard = (extra: Record<string, unknown>, onEditStory?: () => void) => render(
  <IncomeWizard
    app={{ ...sandboxApplication, income_route: 'salary', income_earner: 'father',
           income_working_members: ['father', 'brother'], ...extra } as unknown as ScholarshipApplication}
    token="sandbox-token" t={t} renderCard={() => null} docs={[]} lang="en" onEditStory={onEditStory}
  />,
)
const pills = () => within(screen.getByTestId('household-earners')).getAllByRole('listitem').map((li) => li.textContent)

describe('family list P4: the Documents earner list (salary route)', () => {
  it('shows the title and every earner with role and name; a pension is marked; a repeated role is listed twice', () => {
    wizard({ household_earners: EARNERS })
    expect(screen.getByText('Who in your household earns an income or pension?')).toBeTruthy()
    expect(pills()).toEqual([
      'Father · Sample Name A',
      'Mother · Sample Name B (Retired, gets a pension)',
      'Brother · Sample Name C',
      'Brother · Sample Name D',
    ])
  })

  it('has no tick boxes: the people are list items, not buttons, and nothing is saved', async () => {
    wizard({ household_earners: EARNERS })
    const list = screen.getByTestId('household-earners')
    expect(within(list).queryAllByRole('button')).toHaveLength(0)
    expect(within(list).queryAllByRole('checkbox')).toHaveLength(0)
    expect(screen.queryByText(/Who works/i)).toBeNull()
    expect(screen.queryAllByRole('button', { pressed: true })).toHaveLength(0)
    expect(mockApi.updateScholarshipDetails.mock.calls.filter(([, p]) => 'income_working_members' in p)).toHaveLength(0)
  })

  it('a null list (an older api) falls back to the roles alone, and does not crash', () => {
    wizard({ household_earners: null })
    expect(pills()).toEqual(['Father', 'Brother'])
  })

  it('does not crash without the removed request #84 keys (no earner_tick_conflicts or warnings)', () => {
    const app = { ...sandboxApplication } as unknown as Record<string, unknown>
    delete app.earner_tick_conflicts
    delete app.earner_tick_warnings
    expect(() => wizard({ ...app, income_route: 'salary', household_earners: EARNERS })).not.toThrow()
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('the (i) tip opens on a tap and carries the extra sentence', async () => {
    wizard({ household_earners: EARNERS })
    const tip = screen.getByRole('button', { name: /This list comes from Your story/ })
    fireEvent.click(tip)
    const bubble = await screen.findByRole('tooltip')
    expect(bubble.textContent).toContain('everyone there who works or gets a pension')
    expect(bubble.textContent).toContain(TIP_EXTRA)
  })

  it('"Edit Your story" is a real button that opens the Your story tab', async () => {
    const onEditStory = jest.fn()
    wizard({ household_earners: EARNERS }, onEditStory)
    expect(screen.getByText('Missing someone, or something wrong?', { exact: false })).toBeTruthy()
    const edit = screen.getByRole('button', { name: 'Edit Your story' })
    await act(async () => { fireEvent.click(edit) })
    expect(onEditStory).toHaveBeenCalledTimes(1)
  })

  it('the list is named by its title for a screen reader', () => {
    wizard({ household_earners: EARNERS })
    const list = screen.getByRole('list', { name: 'Who in your household earns an income or pension?' })
    expect(list).toBe(screen.getByTestId('household-earners'))
  })

  it('a served EMPTY list says so in one sentence, and the Edit Your story line still shows', () => {
    wizard({ household_earners: [], income_working_members: [] }, () => {})
    expect(screen.getByText('Your story lists nobody who works or gets a pension.')).toBeTruthy()
    expect(screen.queryByTestId('household-earners')).toBeNull()
    expect(screen.getByText('Missing someone, or something wrong?', { exact: false })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Edit Your story' })).toBeTruthy()
  })

  it('a served EMPTY list is used as it is: no payslip asked from a sibling the browser guessed', () => {
    const renderCard = jest.fn(() => null)
    const roster = { father_occupation: '', mother_occupation: '', income_working_members: [],
      other_family_members: [{ role: 'brother', name: 'Sample Name C', occupation: 'other' }] }
    const cardFor = (m: string) => (renderCard.mock.calls as unknown as [string, { member?: string }?][])
      .filter(([, o]) => o?.member === m)
    const view = (extra: Record<string, unknown>) => render(
      <IncomeWizard app={{ ...sandboxApplication, income_route: 'salary', ...roster, ...extra } as unknown as ScholarshipApplication}
        token="sandbox-token" t={t} renderCard={renderCard} docs={[]} lang="en" />)
    view({ household_earners: [] })
    expect(cardFor('brother')).toHaveLength(0)
    // Teeth: an older api (no list) still falls back to the browser's guess from the roster.
    view({ household_earners: undefined })
    expect(cardFor('brother').length).toBeGreaterThan(0)
  })

  it('the STR route is unchanged: whose STR, with no earner list', async () => {
    wizard({ income_route: 'str', household_earners: EARNERS })
    expect(screen.queryByTestId('household-earners')).toBeNull()
    expect(screen.queryByText('Who in your household earns an income or pension?')).toBeNull()
    const mother = screen.getByText(t('scholarship.docs.income.wizard.earner.mother'))
    await act(async () => { fireEvent.click(mother) })
    expect(mockApi.updateScholarshipDetails).toHaveBeenCalledWith(
      sandboxApplication.id, { income_earner: 'mother' }, { token: 'sandbox-token' })
  })
})

describe('HouseholdEarners on its own', () => {
  it('no Edit link when nothing can open Your story; an empty list draws no pills', () => {
    render(<HouseholdEarners earners={[]} fallbackRoles={[]} t={t} />)
    expect(screen.queryByRole('button', { name: 'Edit Your story' })).toBeNull()
    expect(screen.queryByTestId('household-earners')).toBeNull()
  })

  it('the "nobody" sentence is for a served empty list only, never for an older api (null)', () => {
    render(<HouseholdEarners earners={null} fallbackRoles={[]} t={t} />)
    expect(screen.queryByText('Your story lists nobody who works or gets a pension.')).toBeNull()
  })

  it('the tip is the shared InfoTip button: 18px look plus 13px padding each side = a 44px tap target', () => {
    render(<HouseholdEarners earners={EARNERS} fallbackRoles={[]} t={t} onEditStory={() => {}} />)
    const tip = screen.getByRole('button', { name: /This list comes from Your story/ })
    expect(tip.getAttribute('type')).toBe('button')
    expect(tip.className).toContain('p-[13px]')
  })
})
