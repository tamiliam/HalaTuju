/**
 * @jest-environment jsdom
 *
 * Request #88 Part 1, Fix 3 — the Action Centre switch to the STR route needs an STR document on
 * file. The server refuses it (400, code `str_not_on_file`); the switch says so in plain words
 * instead of the general "could not save" line. `t` echoes its key.
 */
import { act, fireEvent, render, screen } from '@testing-library/react'
import IncomeRouteSwitch from './IncomeRouteSwitch'
import * as api from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  switchIncomeRoute: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))

const mockApi = api as jest.Mocked<typeof api>
const S = 'scholarship.incomeRouteSwitch'
const refusal = (bodyCode: string) => Object.assign(new Error('refused'), { code: 'x', bodyCode })

async function switchToStr() {
  render(<IncomeRouteSwitch token="t" applicationId={7} onDone={() => {}} />)
  fireEvent.click(screen.getByText(`${S}.cta`))
  fireEvent.click(screen.getByText(`${S}.route.str`))
  fireEvent.click(screen.getByText(`${S}.member.mother`))
  await act(async () => { fireEvent.click(screen.getByText(`${S}.confirm`)) })
}

beforeEach(() => { jest.clearAllMocks() })

describe('request #88 — the switch to STR with no STR on file', () => {
  it('says to upload the STR first', async () => {
    mockApi.switchIncomeRoute.mockRejectedValueOnce(refusal('str_not_on_file'))
    await switchToStr()
    expect(screen.getByText('documentsTab.income.strNotOnFile')).toBeTruthy()
    expect(screen.queryByText(`${S}.error`)).toBeNull()
  })

  it('any other failure keeps the general line', async () => {
    mockApi.switchIncomeRoute.mockRejectedValueOnce(refusal('not_editable'))
    await switchToStr()
    expect(screen.getByText(`${S}.error`)).toBeTruthy()
  })
})
