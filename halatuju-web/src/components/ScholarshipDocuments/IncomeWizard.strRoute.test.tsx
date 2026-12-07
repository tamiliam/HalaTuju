/**
 * @jest-environment jsdom
 *
 * Request #88 Part 1, Fix 3 — Q1 "Do you have an STR document?" Yes only opens the STR upload; it
 * no longer saves income_route='str' by itself. The route is saved as 'str' once an STR document is
 * on file (the server refuses it before then: `income_route_guard`, code `str_not_on_file`).
 * An application already on 'str' keeps its route. `t` echoes its key.
 */
import { act, fireEvent, render, screen } from '@testing-library/react'
import IncomeWizard from './IncomeWizard'
import type { ApplicantDocument, ScholarshipApplication } from '@/lib/api'
import { sandboxApplication } from '@/sandbox/fixtures/scholarship'
import * as api from '@/lib/api'
import { routeSaveable, strOnFile } from './strRouteAnswer'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  updateScholarshipDetails: jest.fn(),
}))
jest.mock('../IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const W = 'scholarship.docs.income.wizard'
const STR_DOC = { id: 9, doc_type: 'str', household_member: '' } as unknown as ApplicantDocument

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.updateScholarshipDetails.mockResolvedValue({} as never)
})

const el = (extra: Record<string, unknown>, docs: ApplicantDocument[]) => (
  <IncomeWizard
    app={{ ...sandboxApplication, income_earner: 'father', income_working_members: ['father'], ...extra } as unknown as ScholarshipApplication}
    token="sandbox-token" t={(k: string) => k} renderCard={() => null} docs={docs} lang="en" />
)
const patches = () => mockApi.updateScholarshipDetails.mock.calls.map((c) => c[1] as Record<string, unknown>)
const routeSaves = () => patches().filter((p) => 'income_route' in p).map((p) => p.income_route)
const click = async (key: string) => {
  await act(async () => { fireEvent.click(screen.getByText(`${W}.${key}`)) })
}

describe('request #88 Fix 3 — Yes alone never saves the STR route', () => {
  it('Yes with no STR on file opens the STR questions but saves no route', async () => {
    render(el({ income_route: 'salary', receives_str: false }, []))
    await click('yes')
    expect(routeSaves()).toEqual([])
    expect(screen.getByText(`${W}.q2Str`)).toBeTruthy()        // the STR branch is open
  })

  it('Yes with an STR on file saves the STR route, as before', async () => {
    render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    expect(routeSaves()).toEqual(['str'])
  })

  it('an STR landing on file after Yes saves the STR route once', async () => {
    const { rerender } = render(el({ income_route: 'salary', receives_str: false }, []))
    await click('yes')
    expect(routeSaves()).toEqual([])
    await act(async () => { rerender(el({ income_route: 'salary', receives_str: false }, [STR_DOC])) })
    await act(async () => { rerender(el({ income_route: 'salary', receives_str: false }, [STR_DOC, { ...STR_DOC, id: 10 }])) })
    expect(routeSaves()).toEqual(['str'])
  })

  it('No always saves the salary route', async () => {
    render(el({ income_route: 'str', receives_str: true }, []))
    await click('no')
    expect(routeSaves()).toEqual(['salary'])
  })

  it('the open-time prefill no longer writes str; it is saved once the STR shows on file', async () => {
    const { rerender } = render(el({ income_route: '', income_earner: '', receives_str: true }, []))
    await act(async () => {})
    expect(routeSaves()).toEqual([])
    expect(patches()[0]).toEqual({ income_earner: 'father' })   // the earner default still persists
    await act(async () => { rerender(el({ income_route: '', income_earner: '', receives_str: true }, [STR_DOC])) })
    expect(routeSaves()).toEqual(['str'])
  })

  it('the open-time prefill still writes salary', async () => {
    render(el({ income_route: '', receives_str: false }, []))
    await act(async () => {})
    expect(routeSaves()).toEqual(['salary'])
  })

  it('a family already on the STR route keeps it: nothing is re-saved on open', async () => {
    render(el({ income_route: 'str', receives_str: true }, []))
    await act(async () => {})
    expect(routeSaves()).toEqual([])
    expect(screen.getByText(`${W}.q2Str`)).toBeTruthy()
  })
})

const refusal = () => Object.assign(new Error('STR not on file'), { bodyCode: 'str_not_on_file' })
const note = () => screen.queryByTestId('str-route-note')?.textContent

describe('request #88 — the line under Q1 (S1, N1)', () => {
  it('Yes with no STR on file shows the upload line; No hides it', async () => {
    render(el({ income_route: 'salary', receives_str: false }, []))
    expect(note()).toBeUndefined()
    await click('yes')
    expect(note()).toBe('documentsTab.income.strUploadBelow')
    await click('no')
    expect(note()).toBeUndefined()
  })

  it('a family that declared STR but has none on file sees the line on open', async () => {
    render(el({ income_route: '', income_earner: '', receives_str: true }, []))
    await act(async () => {})
    expect(note()).toBe('documentsTab.income.strUploadBelow')
  })

  it('no line once the route is saved as str', async () => {
    render(el({ income_route: 'str', receives_str: true }, []))
    expect(note()).toBeUndefined()
  })

  it('a server refusal shows the STR line, not "Not saved / Try again", and is not retried', async () => {
    mockApi.updateScholarshipDetails.mockImplementation(async (_id, patch) => {
      if ((patch as Record<string, unknown>).income_route === 'str') throw refusal()
      return {} as never
    })
    render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    expect(routeSaves()).toEqual(['str'])
    expect(note()).toBe('documentsTab.income.strNotOnFile')
    expect(screen.queryByText(`${W}.tryAgain`)).toBeNull()
    expect(screen.queryByText(`${W}.notSaved`)).toBeNull()
  })

  it('a refused STR save is tried again once only when a NEW STR shows on file', async () => {
    mockApi.updateScholarshipDetails.mockImplementation(async (_id, patch) => {
      if ((patch as Record<string, unknown>).income_route === 'str') throw refusal()
      return {} as never
    })
    const { rerender } = render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    await act(async () => { rerender(el({ income_route: 'salary', receives_str: false }, [STR_DOC])) })
    expect(routeSaves()).toEqual(['str'])                              // same docs: no loop
    mockApi.updateScholarshipDetails.mockResolvedValue({} as never)
    await act(async () => { rerender(el({ income_route: 'salary', receives_str: false }, [{ ...STR_DOC, id: 11 }])) })
    expect(routeSaves()).toEqual(['str', 'str'])
    expect(note()).toBeUndefined()
  })

  it('a refused retry does not re-save an answer the student changed while it was in flight', async () => {
    let refuse: (e: Error) => void = () => {}
    const replies: Array<() => Promise<never>> = [
      async () => { throw new Error('offline') },                      // Yes: the route fails
      async () => { throw new Error('offline') },                      // Mother: the earner fails
      () => new Promise<never>((_r, rej) => { refuse = rej }),         // Try again: held in flight
    ]
    mockApi.updateScholarshipDetails.mockImplementation(async () => (replies.shift() ?? (async () => ({} as never)))())
    render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    await click('earner.mother')
    await click('tryAgain')
    expect(patches().at(-1)).toEqual({ income_route: 'str', income_earner: 'mother' })
    await click('earner.guardian')                                     // a newer answer, saved
    await act(async () => { refuse(refusal()) })
    const earners = patches().filter((p) => 'income_earner' in p).map((p) => p.income_earner)
    expect(earners.at(-1)).toBe('guardian')                            // the old 'mother' is not re-sent
    expect(note()).toBe('documentsTab.income.strNotOnFile')
  })

  it('a refused retry still keeps an answer nothing newer replaced', async () => {
    let refuse: (e: Error) => void = () => {}
    const replies: Array<() => Promise<never>> = [
      async () => { throw new Error('offline') },
      async () => { throw new Error('offline') },
      () => new Promise<never>((_r, rej) => { refuse = rej }),
    ]
    mockApi.updateScholarshipDetails.mockImplementation(async () => (replies.shift() ?? (async () => ({} as never)))())
    render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    await click('earner.mother')
    await click('tryAgain')
    await act(async () => { refuse(refusal()) })
    expect(patches().at(-1)).toEqual({ income_earner: 'mother' })
  })

  it('any other failure still shows "Not saved / Try again"', async () => {
    mockApi.updateScholarshipDetails.mockRejectedValue(new Error('offline'))
    render(el({ income_route: 'salary', receives_str: false }, [STR_DOC]))
    await click('yes')
    expect(screen.getByText(`${W}.tryAgain`)).toBeTruthy()
    expect(note()).toBeUndefined()
  })
})

describe('strRouteAnswer helpers', () => {
  it('only a str route needs an STR on file', () => {
    expect(strOnFile([])).toBe(false)
    expect(strOnFile(undefined)).toBe(false)
    expect(strOnFile([STR_DOC])).toBe(true)
    expect(routeSaveable('salary', [])).toBe(true)
    expect(routeSaveable('str', [])).toBe(false)
    expect(routeSaveable('str', [STR_DOC])).toBe(true)
  })
})
