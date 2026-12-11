/**
 * @jest-environment jsdom
 *
 * TD-708 (STPM quiz): one step per answer. Picking an answer schedules an auto-advance after 300 ms;
 * on a phone the Next button can be tapped inside that window. Both used to fire, so the page moved
 * two steps and skipped a question. Next and Previous now cancel the pending advance, and it moves on
 * from the step the answer was given on. Fake timers; `t` echoes its key.
 */
import { act, fireEvent, render, screen } from '@testing-library/react'
import StpmQuizPage from './page'
import * as api from '@/lib/api'

// One stable object: a fresh `t` every render re-runs the page's effects forever (out of memory).
const mockT = { t: (k: string, p?: Record<string, string>) => (p ? `${k}|${JSON.stringify(p)}` : k), locale: 'en' }
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))
const mockAuth = { isAuthenticated: true, isLoading: false, showAuthGate: jest.fn(), token: 'tok' }
jest.mock('@/lib/auth-context', () => ({ useAuth: () => mockAuth }))
const mockRouter = { push: jest.fn(), replace: jest.fn() }
const mockParams = new URLSearchParams()
jest.mock('next/navigation', () => ({ useRouter: () => mockRouter, useSearchParams: () => mockParams }))
jest.mock('@/lib/api')
const mockApi = api as jest.Mocked<typeof api>

const opt = (text: string) => ({ text, icon: 'target_bullseye', signals: { field_x: 1 } })
const q = (id: string, prompt: string, a: string, b: string) => ({ id, prompt, options: [opt(a), opt(b)] })

beforeEach(() => {
  jest.resetAllMocks()
  jest.useFakeTimers()
  localStorage.setItem('halatuju_stpm_grades', JSON.stringify({ PHYSICS: 'A', CHEMISTRY: 'B' }))
  mockApi.getStpmQuizQuestions.mockResolvedValue({
    branch: 'science',
    questions: [q('q1', 'First?', 'A1', 'A2'), q('q2', 'Second?', 'B1', 'B2')],
    q5: q('q5', 'Fifth?', 'C1', 'C2'),
    trunk_remaining: [q('q7', 'Seventh?', 'D1', 'D2')],
  } as never)
})
afterEach(() => {
  jest.useRealTimers()
  localStorage.clear()
})

async function open() {
  render(<StpmQuizPage />)
  await act(async () => { await Promise.resolve() })
  expect(screen.queryByText('First?')).not.toBeNull()
}

describe('STPM quiz: one step per answer (TD-708)', () => {
  it('answer then Next at once lands on the next question, not two ahead', async () => {
    await open()
    fireEvent.click(screen.getByText('A1'))
    fireEvent.click(screen.getByTestId('quiz-next'))
    act(() => { jest.advanceTimersByTime(1000) })
    expect(screen.queryByText('Second?')).not.toBeNull()
  })

  it('answer then wait still auto-advances exactly one step', async () => {
    await open()
    fireEvent.click(screen.getByText('A1'))
    expect(screen.queryByText('First?')).not.toBeNull()
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText('Second?')).not.toBeNull()
    act(() => { jest.advanceTimersByTime(2000) })
    expect(screen.queryByText('Second?')).not.toBeNull()
  })

  it('answer then Previous does not jump forward later', async () => {
    await open()
    fireEvent.click(screen.getByText('A1'))
    fireEvent.click(screen.getByTestId('quiz-next'))
    expect(screen.queryByText('Second?')).not.toBeNull()
    fireEvent.click(screen.getByText('B1'))            // schedules an advance from step 2
    fireEvent.click(screen.getByText('quiz.previous'))
    act(() => { jest.advanceTimersByTime(2000) })
    expect(screen.queryByText('First?')).not.toBeNull()
  })
})

// The Q2 answer used to vanish once Q3/Q4 came back: the lookup kept Q1/Q2 answers from the render
// before the Q2 tap, which had no Q2 answer. So the last page's "See results" stayed grey.
describe('STPM quiz: the Q2 answer survives the Q3/Q4 lookup', () => {
  async function flush() {
    await act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve() })
  }
  async function toQ2() {
    await open()
    fireEvent.click(screen.getByText('A1'))
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText('Second?')).not.toBeNull()
  }
  beforeEach(() => {
    mockApi.resolveStpmQuizQ3Q4.mockResolvedValue({ q3: q('q3', 'Third?', 'E1', 'E2'), q4: null } as never)
  })

  it('keeps the Q2 answer and moves on to Q3', async () => {
    await toQ2()
    fireEvent.click(screen.getByText('B1'))
    await flush()
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText('Third?')).not.toBeNull()
    expect(screen.queryByText('quiz.answered|{"count":"2"}')).not.toBeNull()
  })

  it('two quick taps on Q2 start one lookup and keep the last answer', async () => {
    await toQ2()
    fireEvent.click(screen.getByText('B1'))
    fireEvent.click(screen.getByText('B2'))
    await flush()
    expect(mockApi.resolveStpmQuizQ3Q4).toHaveBeenCalledTimes(1)
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText('quiz.answered|{"count":"2"}')).not.toBeNull()
    fireEvent.click(screen.getByText('quiz.previous'))
    expect(screen.getByText('B2').closest('button')!.className).toContain('border-info-500')
  })

  it('Previous during the lookup is not undone by the auto-advance', async () => {
    await toQ2()
    fireEvent.click(screen.getByText('B1'))
    fireEvent.click(screen.getByText('quiz.previous'))
    await flush()
    act(() => { jest.advanceTimersByTime(2000) })
    expect(screen.queryByText('First?')).not.toBeNull()
  })

  it('Next waits on a phone while the lookup runs', async () => {
    await toQ2()
    fireEvent.click(screen.getByText('B1'))
    expect((screen.getByTestId('quiz-next') as HTMLButtonElement).disabled).toBe(true)
    await flush()
    expect((screen.getByTestId('quiz-next') as HTMLButtonElement).disabled).toBe(false)
  })
})

// Owner 2026-11-25: the quiz starts at "Question 1 of 9" with nine dots. Q3 and Q4 arrive after Q2, but
// their two slots are counted from the start. The mock set has the real 7 questions before Q3/Q4.
describe('STPM quiz: the total is nine from the first question', () => {
  async function flush() {
    await act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve() })
  }
  const dotCount = () => screen.getByTestId('quiz-dots').children.length
  const ofText = (cur: number, total: number) => `quiz.questionOf|${JSON.stringify({ current: String(cur), total: String(total) })}`
  beforeEach(() => {
    mockApi.getStpmQuizQuestions.mockResolvedValue({
      branch: 'science',
      questions: [q('q1', 'First?', 'A1', 'A2'), q('q2', 'Second?', 'B1', 'B2')],
      q5: q('q5', 'Fifth?', 'C1', 'C2'),
      trunk_remaining: [q('q7', 'Seventh?', 'D1', 'D2'), q('q8', 'Eighth?', 'F1', 'F2'), q('q9', 'Ninth?', 'G1', 'G2'), q('q10', 'Tenth?', 'H1', 'H2')],
    } as never)
  })

  it('shows 1 of 9 and nine dots before Q2 is answered', async () => {
    await open()
    expect(screen.queryByText(ofText(1, 9))).not.toBeNull()
    expect(dotCount()).toBe(9)
    expect(screen.getAllByTestId('quiz-dot-pending')).toHaveLength(2)
  })

  it('stays at nine after Q2 resolves with Q3 and Q4', async () => {
    mockApi.resolveStpmQuizQ3Q4.mockResolvedValue({ q3: q('q3', 'Third?', 'E1', 'E2'), q4: q('q4', 'Fourth?', 'E3', 'E4') } as never)
    await open()
    fireEvent.click(screen.getByText('A1'))
    act(() => { jest.advanceTimersByTime(300) })
    fireEvent.click(screen.getByText('B1'))
    await flush()
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText('Third?')).not.toBeNull()
    expect(screen.queryByText(ofText(3, 9))).not.toBeNull()
    expect(dotCount()).toBe(9)
    expect(screen.queryAllByTestId('quiz-dot-pending')).toHaveLength(0)
  })

  it('becomes seven when the lookup fails, and the quiz can still finish', async () => {
    mockApi.resolveStpmQuizQ3Q4.mockRejectedValue(new Error('down'))
    mockApi.submitStpmQuiz.mockResolvedValue({ student_signals: {}, branch: 'science' } as never)
    await open()
    fireEvent.click(screen.getByText('A1'))
    act(() => { jest.advanceTimersByTime(300) })
    fireEvent.click(screen.getByText('B1'))
    await flush()
    act(() => { jest.advanceTimersByTime(300) })
    expect(screen.queryByText(ofText(3, 7))).not.toBeNull()
    expect(dotCount()).toBe(7)
    for (const text of ['C1', 'D1', 'F1', 'G1', 'H1']) {
      fireEvent.click(screen.getByText(text))
      act(() => { jest.advanceTimersByTime(300) })
    }
    const done = screen.getByText('quiz.seeResults') as HTMLButtonElement
    expect(done.disabled).toBe(false)
    fireEvent.click(done)
    await flush()
    expect(mockApi.submitStpmQuiz).toHaveBeenCalledTimes(1)
  })

  it('is the real seven when the Q2 answer has no field signal, and the quiz can finish', async () => {
    mockApi.getStpmQuizQuestions.mockResolvedValue({
      branch: 'science',
      questions: [
        q('q1', 'First?', 'A1', 'A2'),
        { id: 'q2', prompt: 'Second?', options: [{ text: 'B1', icon: 'target_bullseye', signals: { other: 1 } }, opt('B2')] },
      ],
      q5: q('q5', 'Fifth?', 'C1', 'C2'),
      trunk_remaining: [q('q7', 'Seventh?', 'D1', 'D2'), q('q8', 'Eighth?', 'F1', 'F2'), q('q9', 'Ninth?', 'G1', 'G2'), q('q10', 'Tenth?', 'H1', 'H2')],
    } as never)
    mockApi.submitStpmQuiz.mockResolvedValue({ student_signals: {}, branch: 'science' } as never)
    await open()
    fireEvent.click(screen.getByText('A1'))
    act(() => { jest.advanceTimersByTime(300) })
    fireEvent.click(screen.getByText('B1'))
    await flush()
    expect(mockApi.resolveStpmQuizQ3Q4).not.toHaveBeenCalled()
    expect(dotCount()).toBe(7)
    expect(screen.queryAllByTestId('quiz-dot-pending')).toHaveLength(0)
    fireEvent.click(screen.getByTestId('quiz-next'))
    for (const text of ['C1', 'D1', 'F1', 'G1', 'H1']) {
      fireEvent.click(screen.getByText(text))
      act(() => { jest.advanceTimersByTime(300) })
    }
    expect(screen.queryByText(ofText(7, 7))).not.toBeNull()
    const done = screen.getByText('quiz.seeResults') as HTMLButtonElement
    expect(done.disabled).toBe(false)
    fireEvent.click(done)
    await flush()
    expect(mockApi.submitStpmQuiz).toHaveBeenCalledTimes(1)
  })
})

// TD-706: the scholarship form links an STPM student here with ?return=application. The page now
// sends the token (so the result is saved to the profile) and goes back to the form, as /quiz does.
describe('STPM quiz: saved to the profile, and back to the application (TD-706)', () => {
  async function flush() {
    await act(async () => { for (let i = 0; i < 5; i++) await Promise.resolve() })
  }
  async function answerAll() {
    await open()
    for (const text of ['A1', 'B1', 'C1', 'D1']) {
      fireEvent.click(screen.getByText(text))
      await flush()
      act(() => { jest.advanceTimersByTime(300) })
    }
  }
  beforeEach(() => {
    mockApi.resolveStpmQuizQ3Q4.mockRejectedValue(new Error('down'))   // the short path: 4 questions
    mockApi.submitStpmQuiz.mockResolvedValue({ student_signals: { riasec_seed: {} }, branch: 'science' } as never)
  })
  afterEach(() => {
    mockParams.delete('return')
    mockAuth.token = 'tok'
  })

  it('sends the token when signed in', async () => {
    await answerAll()
    fireEvent.click(screen.getByText('quiz.seeResults'))
    await flush()
    expect(mockApi.submitStpmQuiz.mock.calls[0][4]).toEqual({ token: 'tok' })
    expect(mockRouter.push).toHaveBeenCalledWith('/dashboard')
  })

  it('still submits with no token, sending none', async () => {
    mockAuth.token = null as unknown as string
    await answerAll()
    fireEvent.click(screen.getByText('quiz.seeResults'))
    await flush()
    expect(mockApi.submitStpmQuiz).toHaveBeenCalledTimes(1)
    expect(mockApi.submitStpmQuiz.mock.calls[0][4]).toBeUndefined()
    expect(mockRouter.push).toHaveBeenCalledWith('/dashboard')
  })

  it('return=application: the button says so and goes back to the application', async () => {
    mockParams.set('return', 'application')
    await answerAll()
    expect(screen.queryByText('quiz.seeResults')).toBeNull()
    fireEvent.click(screen.getByText('quiz.returnToApplication'))
    await flush()
    expect(mockRouter.push).toHaveBeenCalledWith('/scholarship/application')
  })

  it.each(['https://evil.example', '/admin', 'dashboard'])('ignores any other return value (%s)', async (value) => {
    mockParams.set('return', value)
    await answerAll()
    fireEvent.click(screen.getByText('quiz.seeResults'))
    await flush()
    expect(mockRouter.push).toHaveBeenCalledWith('/dashboard')
    expect(mockRouter.push).not.toHaveBeenCalledWith(value)
  })

  // Review round 1 (should-fix): the server now holds the STPM set, so a main-quiz copy in this
  // browser is stale; the sign-in sync would send it back up over the STPM set.
  it('a successful submit drops the stale main-quiz browser copy', async () => {
    localStorage.setItem('halatuju_quiz_signals', JSON.stringify({ field_interest: { field_mechanical: 3 } }))
    await answerAll()
    fireEvent.click(screen.getByText('quiz.seeResults'))
    await flush()
    expect(localStorage.getItem('halatuju_quiz_signals')).toBeNull()
    expect(JSON.parse(localStorage.getItem('halatuju_stpm_quiz_signals') as string)).toEqual({ riasec_seed: {} })
  })

  it('a failed submit leaves the main-quiz browser copy alone', async () => {
    const saved = JSON.stringify({ field_interest: { field_mechanical: 3 } })
    localStorage.setItem('halatuju_quiz_signals', saved)
    mockApi.submitStpmQuiz.mockRejectedValue(new Error('down'))
    await answerAll()
    fireEvent.click(screen.getByText('quiz.seeResults'))
    await flush()
    expect(localStorage.getItem('halatuju_quiz_signals')).toBe(saved)
    expect(mockRouter.push).not.toHaveBeenCalled()
  })
})

// Review round 1, follow-up (a): with no STPM grades in this browser the quiz sends the student to the
// grades step first. The way back to the form must survive that detour, through a fixed path only.
describe('STPM quiz: the grades detour keeps the way back to the application (TD-706)', () => {
  afterEach(() => { mockParams.delete('return') })

  it('no grades + return=application: the grades step is told to come back', async () => {
    localStorage.removeItem('halatuju_stpm_grades')
    mockParams.set('return', 'application')
    render(<StpmQuizPage />)
    await act(async () => { await Promise.resolve() })
    expect(mockRouter.push).toHaveBeenCalledWith('/onboarding/stpm-grades?return=application')
    expect(mockApi.getStpmQuizQuestions).not.toHaveBeenCalled()
  })

  it('too few subjects + return=application: the same', async () => {
    localStorage.setItem('halatuju_stpm_grades', JSON.stringify({ PHYSICS: 'A' }))
    mockParams.set('return', 'application')
    render(<StpmQuizPage />)
    await act(async () => { await Promise.resolve() })
    expect(mockRouter.push).toHaveBeenCalledWith('/onboarding/stpm-grades?return=application')
  })

  it('no grades and no return: the plain grades step, as before', async () => {
    localStorage.removeItem('halatuju_stpm_grades')
    render(<StpmQuizPage />)
    await act(async () => { await Promise.resolve() })
    expect(mockRouter.push).toHaveBeenCalledWith('/onboarding/stpm-grades')
  })

  it.each(['https://evil.example', '/admin', 'dashboard', 'application/../admin'])(
    'drops any other return value on the detour (%s)', async (value) => {
      localStorage.removeItem('halatuju_stpm_grades')
      mockParams.set('return', value)
      render(<StpmQuizPage />)
      await act(async () => { await Promise.resolve() })
      expect(mockRouter.push).toHaveBeenCalledTimes(1)
      expect(mockRouter.push).toHaveBeenCalledWith('/onboarding/stpm-grades')
    })
})
