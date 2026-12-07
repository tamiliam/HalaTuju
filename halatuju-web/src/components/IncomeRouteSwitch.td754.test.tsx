/**
 * @jest-environment jsdom
 *
 * TD-754 (2026-12-06): the Action Centre's "change how you prove income" panel sends the
 * student's "yes, they work" answers with the switch, so the officer's case page can say the
 * student confirmed a disagreeing tick. Only members still ticked at Confirm are sent, each with the
 * disagreement its question showed (review round 1: the api stores it only while that is current).
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

import IncomeRouteSwitch from './IncomeRouteSwitch'

const switchIncomeRoute = jest.fn()
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/lib/api', () => ({ switchIncomeRoute: (...a: unknown[]) => switchIncomeRoute(...a) }))

const S = 'scholarship.incomeRouteSwitch'
const ASK = 'scholarship.docs.income.wizard.earnerCheck'

function openSalary() {
  render(<IncomeRouteSwitch token="tok" applicationId={7} onDone={jest.fn()}
    earnerTickConflicts={{ mother: { kind: 'not_working', occupation: 'unemployed', occupations: ['unemployed', 'retired'] },
      guardian: { kind: 'not_listed' } }} />)
  fireEvent.click(screen.getByText(`${S}.cta`))
  fireEvent.click(screen.getByText(`${S}.route.salary`))
}

beforeEach(() => { switchIncomeRoute.mockReset(); switchIncomeRoute.mockResolvedValue({}) })

it('a "yes" to a disagreeing tick is sent with the switch', async () => {
  openSalary()
  fireEvent.click(screen.getByText(`${S}.member.father`))
  fireEvent.click(screen.getByText(`${S}.member.mother`))
  fireEvent.click(screen.getByText(`${ASK}.confirm`))
  fireEvent.click(screen.getByText(`${S}.confirm`))
  await waitFor(() => expect(switchIncomeRoute).toHaveBeenCalled())
  expect(switchIncomeRoute.mock.calls[0][1]).toEqual({
    income_route: 'salary', income_working_members: ['father', 'mother'],
    earner_tick_confirmed: [{ member: 'mother', kind: 'not_working', occupations: ['unemployed', 'retired'] }] })
})

it('a confirmed member unticked again before Confirm is not sent', async () => {
  openSalary()
  fireEvent.click(screen.getByText(`${S}.member.father`))
  fireEvent.click(screen.getByText(`${S}.member.guardian`))
  fireEvent.click(screen.getByText(`${ASK}.confirm`))
  fireEvent.click(screen.getByText(`${S}.member.guardian`))   // untick
  fireEvent.click(screen.getByText(`${S}.confirm`))
  await waitFor(() => expect(switchIncomeRoute).toHaveBeenCalled())
  expect(switchIncomeRoute.mock.calls[0][1]).toEqual({
    income_route: 'salary', income_working_members: ['father'], earner_tick_confirmed: [] })
})

it('a member confirmed twice is sent once, with the latest question it was shown', async () => {
  openSalary()
  fireEvent.click(screen.getByText(`${S}.member.guardian`))
  fireEvent.click(screen.getByText(`${ASK}.confirm`))
  fireEvent.click(screen.getByText(`${S}.member.guardian`))   // untick
  fireEvent.click(screen.getByText(`${S}.member.guardian`))   // asked again
  fireEvent.click(screen.getByText(`${ASK}.confirm`))
  fireEvent.click(screen.getByText(`${S}.confirm`))
  await waitFor(() => expect(switchIncomeRoute).toHaveBeenCalled())
  expect(switchIncomeRoute.mock.calls[0][1].earner_tick_confirmed).toEqual([{ member: 'guardian', kind: 'not_listed', occupations: [] }])
})
