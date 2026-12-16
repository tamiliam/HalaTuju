/**
 * @jest-environment jsdom
 *
 * TD-460(b) (audit A1.12, review L1-L3) — A FAILED ANSWER SAVE IS SHOWN, BY FIELD, WITH "TRY AGAIN".
 *
 * Every answer saves through `save()`. Its failure used to be swallowed, so a student on a bad
 * connection saw her answer while the server held the old one — and the household-income route
 * engine reads the server's. Now the failed values are kept per field (`failedSaves.tsx`): the
 * alert stays until every failed field is saved, and "Try again" re-sends those exact values. It
 * never asks for a repeat tap, because a repeated toggle un-ticks the member (review L1).
 *
 * NOT covered here, on purpose: part (a), the write-on-open of the pre-fill, waits on an owner
 * decision and is unchanged. `t` echoes its key, so text is found by its i18n key. Every answer is
 * already on the application in these fixtures, so the open-time pre-fill write does not fire.
 */
import { act, fireEvent, render, screen } from '@testing-library/react'
import IncomeWizard from './IncomeWizard'
import type { ApplicantDocument, ScholarshipApplication } from '@/lib/api'
import { sandboxApplication } from '@/sandbox/fixtures/scholarship'
import * as api from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  updateScholarshipDetails: jest.fn(),
}))
jest.mock('../IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const W = 'scholarship.docs.income.wizard'
const NOT_SAVED = `${W}.notSaved`
const offline = () => mockApi.updateScholarshipDetails.mockRejectedValueOnce(new Error('offline'))

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.updateScholarshipDetails.mockResolvedValue({} as never)
})

const wizard = (extra: Record<string, unknown>, docs: ApplicantDocument[] = []) => render(
  <IncomeWizard
    app={{ ...sandboxApplication, ...extra } as unknown as ScholarshipApplication}
    token="sandbox-token"
    t={(k: string) => k}
    renderCard={() => null}
    docs={docs}
    lang="en"
  />,
)
// Request #88 Part 1: "Yes" saves the STR route only with an STR document on file.
const STR_DOC = { id: 9, doc_type: 'str', household_member: '' } as unknown as ApplicantDocument
const strApp = { income_route: 'str', income_earner: 'father', income_working_members: ['father'] }
const salaryApp = { income_route: 'salary', income_earner: 'father', income_working_members: ['father'],
                    income_declared: { father: 300 } }

const click = async (key: string) => {
  await act(async () => { fireEvent.click(screen.getByText(`${W}.${key}`)) })
}
const lastPatch = () => mockApi.updateScholarshipDetails.mock.calls.at(-1)?.[1]

describe('TD-460(b) — the income wizard shows a failed save', () => {
  it('a failed save shows the alert with Try again; a save that works shows nothing', async () => {
    wizard(strApp)
    await click('earner.guardian')
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
    offline()
    await click('earner.mother')
    expect(screen.getByRole('alert').textContent).toContain(NOT_SAVED)
    expect(screen.getByText(`${W}.tryAgain`)).toBeTruthy()
  })

  // Family list P4: the salary route's member ticks are gone (the earner list comes from "Your
  // story"), so L1 now pins the same promise on the salary route's remaining answer, the route:
  // Try again re-sends the exact failed value and the answer stays shown. The sample has an STR on
  // file: with none, "Yes" saves nothing and only opens the STR upload (request #88 Part 1, pinned
  // in IncomeWizard.strRoute.test.tsx), so there would be no save to fail.
  it('L1: a failed route answer on the salary route + Try again re-sends that exact value', async () => {
    wizard(salaryApp, [STR_DOC])
    offline()
    await click('yes')
    expect(lastPatch()).toEqual({ income_route: 'str' })
    expect(screen.getByText(NOT_SAVED)).toBeTruthy()
    await click('tryAgain')
    expect(lastPatch()).toEqual({ income_route: 'str' })   // re-sent as it was
    expect(screen.getByText(`${W}.q2Str`)).toBeTruthy()
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('L2: a later save of a DIFFERENT field does not clear the failed one', async () => {
    wizard(strApp)
    offline()
    await click('earner.mother')
    await click('no')                                       // income_route saves fine
    expect(lastPatch()).toEqual({ income_route: 'salary' })
    expect(screen.getByText(NOT_SAVED)).toBeTruthy()
    await click('tryAgain')
    expect(lastPatch()).toEqual({ income_earner: 'mother' })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('a later save of the SAME field (a newer value) clears that field', async () => {
    wizard(strApp)
    offline()
    await click('earner.mother')
    expect(screen.getByText(NOT_SAVED)).toBeTruthy()
    await click('earner.guardian')
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('an older answer failing late does not bring back its value', async () => {
    let failOld: (e: Error) => void = () => {}
    mockApi.updateScholarshipDetails.mockImplementationOnce(
      () => new Promise((_res, rej) => { failOld = rej }) as never)
    wizard(strApp)
    await click('earner.mother')                            // still in flight
    await click('earner.guardian')                          // newer value, saves
    await act(async () => { failOld(new Error('offline')) })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('Try again waits while a newer save of the same field is in flight, so the newer value wins', async () => {
    let finishNewer: (ok: boolean) => void = () => {}
    wizard(strApp)
    offline()
    await click('earner.mother')                            // A=1 fails
    mockApi.updateScholarshipDetails.mockImplementationOnce(() => new Promise((res, rej) => {
      finishNewer = (ok) => (ok ? res({} as never) : rej(new Error('offline')))
    }) as never)
    await click('earner.guardian')                          // A=2, still in flight
    const callsBefore = mockApi.updateScholarshipDetails.mock.calls.length
    expect((screen.getByText(`${W}.tryAgain`) as HTMLButtonElement).disabled).toBe(true)
    await click('tryAgain')                                 // must NOT re-send the stale mother
    expect(mockApi.updateScholarshipDetails.mock.calls.length).toBe(callsBefore)
    await act(async () => { finishNewer(true) })
    expect(lastPatch()).toEqual({ income_earner: 'guardian' })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('if that newer save fails too, Try again re-sends the NEWER value', async () => {
    let failNewer: (e: Error) => void = () => {}
    wizard(strApp)
    offline()
    await click('earner.mother')
    mockApi.updateScholarshipDetails.mockImplementationOnce(
      () => new Promise((_res, rej) => { failNewer = rej }) as never)
    await click('earner.guardian')
    await act(async () => { failNewer(new Error('offline')) })
    expect((screen.getByText(`${W}.tryAgain`) as HTMLButtonElement).disabled).toBe(false)
    await click('tryAgain')
    expect(lastPatch()).toEqual({ income_earner: 'guardian' })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('a retry that fails again keeps the alert and the payload', async () => {
    wizard(strApp)
    offline()
    await click('earner.mother')
    offline()
    await click('tryAgain')                                 // fails again
    expect(lastPatch()).toEqual({ income_earner: 'mother' })
    expect(screen.getByRole('alert').textContent).toContain(NOT_SAVED)
    await click('tryAgain')                                 // now it works
    expect(lastPatch()).toEqual({ income_earner: 'mother' })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })

  it('L3: a typed income that does not save shows the alert, and Try again re-sends the figure', async () => {
    wizard(salaryApp)
    const box = screen.getByPlaceholderText(`${W}.declared.placeholder`)
    offline()
    await act(async () => {
      fireEvent.change(box, { target: { value: '450' } })
      fireEvent.blur(box, { target: { value: '450' } })
    })
    expect(lastPatch()).toEqual({ income_declared: { father: 450 } })
    expect(screen.getByRole('alert').textContent).toContain(NOT_SAVED)
    await click('tryAgain')
    expect(lastPatch()).toEqual({ income_declared: { father: 450 } })
    expect(screen.queryByText(NOT_SAVED)).toBeNull()
  })
})

// TD-583: `saveDeclared` built the next map from the `ans` of the last render, so a second figure
// saved before the wizard re-rendered (two quick blurs) dropped the first, on the screen and in the
// request. Made-up figures; one untagged, read supporting letter counts for every earner who declared
// an amount, so each member's "income shown" cue reads the wizard's own state of that member's figure.
describe('TD-583 — two typed incomes saved back to back keep both', () => {
  const LETTER = { id: 21, doc_type: 'income_support_doc', household_member: '',
                   vision_fields: { student_verdict: 'ok' } } as unknown as ApplicantDocument
  const twoEarners = { income_route: 'salary', income_earner: 'father',
                       income_working_members: ['father', 'mother'], income_declared: {} }

  it('both figures are in the second request and in the wizard state', async () => {
    wizard(twoEarners, [LETTER])
    for (const door of screen.getAllByText(`${W}.declared.cantGet`)) {
      await act(async () => { fireEvent.click(door) })
    }
    const [fatherBox, motherBox] = screen.getAllByPlaceholderText(`${W}.declared.placeholder`)
    expect(screen.queryAllByText(`${W}.incomeShown`)).toHaveLength(0)
    // One act: no re-render between the two blurs, which is exactly the quick-blur case.
    await act(async () => {
      fireEvent.change(fatherBox, { target: { value: '450' } })
      fireEvent.blur(fatherBox, { target: { value: '450' } })
      fireEvent.change(motherBox, { target: { value: '600' } })
      fireEvent.blur(motherBox, { target: { value: '600' } })
    })
    const sent = mockApi.updateScholarshipDetails.mock.calls.map((c) => c[1])
    expect(sent).toEqual([{ income_declared: { father: 450 } },
                          { income_declared: { father: 450, mother: 600 } }])
    expect(screen.getAllByText(`${W}.incomeShown`)).toHaveLength(2)   // both figures held in state
  })

  it('a single save sends what it always sent', async () => {
    wizard({ ...twoEarners, income_declared: { father: 300 } }, [LETTER])
    const [fatherBox] = screen.getAllByPlaceholderText(`${W}.declared.placeholder`)
    await act(async () => {
      fireEvent.change(fatherBox, { target: { value: '450' } })
      fireEvent.blur(fatherBox, { target: { value: '450' } })
    })
    expect(mockApi.updateScholarshipDetails.mock.calls.map((c) => c[1]))
      .toEqual([{ income_declared: { father: 450 } }])
  })
})
