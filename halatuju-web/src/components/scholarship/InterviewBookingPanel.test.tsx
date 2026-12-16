/**
 * @jest-environment jsdom
 *
 * TD-532: a booking refused because the case has closed answers `case_closed`. The student is
 * told so in plain words, never the code and never "Something went
 * wrong. Please try again." (trying again cannot help). The words live in the lazy documents slice
 * (`documentsTab.interviewBooking.caseClosed`), never in the scholarship slice both big student pages load.
 */
import * as fs from 'fs'
import * as path from 'path'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import en from '@/messages/en.json'
import InterviewBookingPanel from './InterviewBookingPanel'

let mockSuffix = ''   // lets a test change the words, as a language switch would
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k + mockSuffix }) }))

const mockGetInterview = jest.fn()
const mockBookSlot = jest.fn()
jest.mock('@/lib/api', () => ({
  getInterview: (...a: unknown[]) => mockGetInterview(...a),
  bookInterviewSlot: (...a: unknown[]) => mockBookSlot(...a),
  cancelInterview: jest.fn(),
  requestInterviewAlternatives: jest.fn(),
  sendInterviewMessage: jest.fn(),
}))

const K = 'scholarship.application.interview.'
const CLOSED = 'documentsTab.interviewBooking.caseClosed'

function refusal(code: string) {
  return Object.assign(new Error(code), { code })
}

beforeEach(() => {
  mockSuffix = ''
  mockGetInterview.mockClear()
  mockGetInterview.mockResolvedValue({
    enabled: true, status: '', start: null, meeting_url: '', meeting_provider: '',
    booked_slot_id: null, reschedule_cutoff_hours: 24, interview_duration_min: 30,
    slots: [{ id: 7, start: new Date(Date.now() + 3 * 86400000).toISOString(),
              duration_min: 30, is_active: true }],
  })
})

async function bookTheSlot() {
  render(<InterviewBookingPanel applicationId={1} token="tok" />)
  fireEvent.click(await screen.findByRole('radio'))
  fireEvent.click(screen.getByText(`${K}book`))
}

describe('a refused booking says why, in words', () => {
  it('case_closed shows the caseClosed message, not the code or the generic error', async () => {
    mockBookSlot.mockRejectedValue(refusal('case_closed'))
    await bookTheSlot()
    expect(await screen.findByText(CLOSED)).toBeTruthy()
    expect(screen.queryByText(`${K}error`)).toBeNull()
    expect(screen.queryByText(/case_closed/)).toBeNull()
  })

  it('bad_slot shows the badSlot message and fetches the times again (TD-1125)', async () => {
    mockBookSlot.mockRejectedValue(refusal('bad_slot'))
    await bookTheSlot()
    expect(await screen.findByText('documentsTab.interviewBooking.badSlot')).toBeTruthy()
    expect(screen.queryByText(`${K}error`)).toBeNull()
    expect(screen.queryByText(/bad_slot/)).toBeNull()
    await waitFor(() => expect(mockGetInterview).toHaveBeenCalledTimes(2))
  })

  it('after bad_slot the Book button waits for a new pick (TD-1125)', async () => {
    mockBookSlot.mockRejectedValue(refusal('bad_slot'))
    const slot = (id: number) => ({ id, start: new Date(Date.now() + 3 * 86400000).toISOString(),
                                    duration_min: 30, is_active: true })
    const base = await mockGetInterview()
    mockGetInterview.mockClear()
    mockGetInterview.mockResolvedValueOnce(base)
      .mockResolvedValue({ ...base, slots: [slot(8)] })
    await bookTheSlot()
    expect(await screen.findByText('documentsTab.interviewBooking.badSlot')).toBeTruthy()
    await waitFor(() => expect(mockGetInterview).toHaveBeenCalledTimes(2))
    await waitFor(() => expect((screen.getByText(`${K}book`) as HTMLButtonElement).disabled).toBe(true))
    fireEvent.click(await screen.findByRole('radio'))
    expect((screen.getByText(`${K}book`) as HTMLButtonElement).disabled).toBe(false)
  })

  it('bad_slot then a reload with no times left still shows the badSlot words (TD-1125)', async () => {
    mockBookSlot.mockRejectedValue(refusal('bad_slot'))
    const base = await mockGetInterview()
    mockGetInterview.mockClear()
    mockGetInterview.mockResolvedValueOnce(base)
      .mockResolvedValue({ ...base, slots: [] })
    await bookTheSlot()
    await waitFor(() => expect(mockGetInterview).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('documentsTab.interviewBooking.badSlot')).toBeTruthy()
  })

  it('bad_slot then a reload with no times shows only the badSlot words, not allPassed (TD-1125)', async () => {
    mockBookSlot.mockRejectedValue(refusal('bad_slot'))
    const base = await mockGetInterview()
    mockGetInterview.mockClear()
    mockGetInterview.mockResolvedValueOnce(base)
      .mockResolvedValue({ ...base, slots: [] })
    await bookTheSlot()
    await waitFor(() => expect(mockGetInterview).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('documentsTab.interviewBooking.badSlot')).toBeTruthy()
    expect(screen.queryByText(`${K}allPassed`)).toBeNull()
  })

  it('allPassed stays hidden after bad_slot even if the words change (flag, not text match)', async () => {
    mockBookSlot.mockRejectedValue(refusal('bad_slot'))
    const base = await mockGetInterview()
    mockGetInterview.mockClear()
    mockGetInterview.mockResolvedValueOnce(base)
      .mockResolvedValue({ ...base, slots: [] })
    const view = render(<InterviewBookingPanel applicationId={1} token="tok" />)
    fireEvent.click(await screen.findByRole('radio'))
    fireEvent.click(screen.getByText(`${K}book`))
    await waitFor(() => expect(mockGetInterview).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('documentsTab.interviewBooking.badSlot')).toBeTruthy()
    mockSuffix = '.ms'
    view.rerender(<InterviewBookingPanel applicationId={1} token="tok" />)
    expect(screen.queryByText(`${K}allPassed.ms`)).toBeNull()
  })

  it('a first load whose times have all passed still shows allPassed (guard)', async () => {
    const base = await mockGetInterview()
    mockGetInterview.mockClear()
    mockGetInterview.mockResolvedValue({ ...base, slots: [{ ...base.slots[0], start: new Date(Date.now() - 86400000).toISOString() }] })
    render(<InterviewBookingPanel applicationId={1} token="tok" />)
    expect(await screen.findByText(`${K}allPassed`)).toBeTruthy()
  })

  it('an unknown code still falls back to the generic error', async () => {   // guard
    mockBookSlot.mockRejectedValue(refusal('something_else'))
    await bookTheSlot()
    expect(await screen.findByText(`${K}error`)).toBeTruthy()
  })

  it('the English words exist for the key, outside the scholarship slice', () => {
    const file = en as unknown as {
      documentsTab: { interviewBooking: Record<string, string> }
      scholarship: { application: { interview: Record<string, string> } }
    }
    const words = file.documentsTab.interviewBooking.caseClosed
    expect(file.documentsTab.interviewBooking.badSlot).toMatch(/no longer available/i)
    expect(file.scholarship.application.interview).not.toHaveProperty('badSlot')
    expect(words).toMatch(/closed/i)
    expect(words).not.toMatch(/case_closed/)
    // Zero growth on /scholarship/apply and /scholarship/application (their first load holds it).
    expect(file.scholarship.application.interview).not.toHaveProperty('caseClosed')
  })

  it('the panel loads the documents slice its words live in', () => {
    const src = fs.readFileSync(path.join(__dirname, 'InterviewBookingPanel.tsx'), 'utf8')
    expect(src).toMatch(/^import '@\/lib\/messagesDocuments'$/m)
  })
})
