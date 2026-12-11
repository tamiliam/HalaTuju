/**
 * @jest-environment jsdom
 *
 * Third results route S2b — finishing onboarding SENDS the results as one set: the exam, the
 * recorded completion, the WHOLE `completed_qualifications` list (the server REPLACES it on every
 * sync and ranks "highest" over it) and, for Matriculation / Asasi / Diploma, the CGPA, the
 * co-curriculum score (none for Diploma) and where a Diploma is from. Rendered, because the claim
 * is about what one click on the real page puts on the wire.
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import ProfileInputPage from './page'
import { getProfile, syncProfile } from '@/lib/api'
import {
  KEY_EXAM_TYPE, KEY_GRADES, KEY_HIGHER_CGPA, KEY_HIGHER_INSTITUTION, KEY_HIGHER_KOKO, KEY_PROFILE,
  KEY_RESULTS_EXAM_TYPE, KEY_SPM_PREREQ, KEY_STPM_CGPA, KEY_STPM_GRADES, KEY_KOKO_SCORE,
  KEY_STPM_KOKO_CONFIRMED, KEY_CLEAR_HELD_PENDING,
} from '@/lib/storage'
import { confirmSpmSwitch, markSpmSaved } from '@/lib/resultsSwitch'
import { setApplyReturn } from '@/lib/scholarship'
import { markResultsCleared, resultsClearFields } from '@/lib/resultsClears'

const push = jest.fn()

jest.mock('next/navigation', () => ({ useRouter: () => ({ push }) }))
let mockAuthProfile: Record<string, unknown> | null = null
const mockShowToast = jest.fn()
jest.mock('@/lib/i18n', () => ({
  useT: () => ({
    t: (k: string, p?: Record<string, string>) => (p?.route ? `${k}|${p.route}` : p?.button ? `${k}|${p.button}` : k),
    locale: 'en',
  }),
}))
jest.mock('@/lib/auth-context', () => ({
  useAuth: () => ({
    token: 'tkn', isAnonymous: false, refreshProfile: jest.fn(() => Promise.resolve()), profile: mockAuthProfile,
  }),
}))
jest.mock('@/components/ToastContext', () => ({ useToast: () => ({ showToast: mockShowToast }) }))
jest.mock('@/lib/api', () => ({
  getProfile: jest.fn(),
  syncProfile: jest.fn(() => Promise.resolve({})),
}))
jest.mock('@/components/BrandLogo', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/ProgressStepper', () => ({ __esModule: true, default: () => null }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
}))

const syncMock = syncProfile as jest.Mock
const SPM = { bm: 'A', eng: 'A', hist: 'B+', math: 'A' }

async function finish() {
  render(<ProfileInputPage />)
  await waitFor(() => expect(getProfile).toHaveBeenCalled())
  await act(async () => { await Promise.resolve() })
  await act(async () => {
    fireEvent.click(screen.getByRole('button', { name: /onboarding\.seeRecommendations/ }))
  })
  await waitFor(() => expect(syncMock).toHaveBeenCalled())
  return syncMock.mock.calls[0][0]
}

beforeEach(() => {
  jest.clearAllMocks()
  localStorage.clear()
  sessionStorage.clear()
  mockAuthProfile = null
  // Bumi coverage Sprint B: a Malaysian answers Bumiputera before continuing.
  ;(getProfile as jest.Mock).mockResolvedValue({ gender: 'female', bumiputera: false })
  localStorage.setItem(KEY_PROFILE, JSON.stringify({ gender: 'female', bumiputera: false }))
})

it("Data Safety S1 v2: the page's own save marks itself 'page' (written as typed)", async () => {
  localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
  const sent = await finish()
  expect(sent.sync_source).toBe('page')
})

it('Bumi coverage Sprint B: the Bumiputera answer travels with the demographics', async () => {
  ;(getProfile as jest.Mock).mockResolvedValue({ gender: 'female', nationality: 'malaysian', bumiputera: true })
  const sent = await finish()
  expect(sent).toMatchObject({ gender: 'female', nationality: 'malaysian', bumiputera: true })
})

it('an Asasi completion: CGPA, koko, MUET-free set and the full list [spm, asasi]', async () => {
  localStorage.setItem(KEY_EXAM_TYPE, 'asasi')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'asasi')
  localStorage.setItem(KEY_HIGHER_CGPA, '3.2')
  localStorage.setItem(KEY_HIGHER_KOKO, '7')
  localStorage.setItem(KEY_SPM_PREREQ, JSON.stringify(SPM))
  const sent = await finish()
  expect(sent).toMatchObject({
    exam_type: 'asasi', results_exam_type: 'asasi', higher_cgpa: 3.2, higher_koko: 7,
    higher_institution_type: '', completed_qualifications: ['spm', 'asasi'], spm_prereq_grades: SPM,
  })
})

it('a public Diploma: no co-curriculum score, the institution type sent', async () => {
  localStorage.setItem(KEY_EXAM_TYPE, 'diploma')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'diploma')
  localStorage.setItem(KEY_HIGHER_CGPA, '2.8')
  localStorage.setItem(KEY_HIGHER_INSTITUTION, 'public')
  localStorage.setItem(KEY_HIGHER_KOKO, '9')          // left over from an earlier Matriculation entry
  const sent = await finish()
  expect(sent).toMatchObject({
    higher_cgpa: 2.8, higher_koko: null, higher_institution_type: 'public',
    completed_qualifications: ['spm', 'diploma'],
  })
})

it('SPM and STPM completions send their whole list too, and nothing of the third route', async () => {
  localStorage.setItem(KEY_EXAM_TYPE, 'spm')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
  localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
  let sent = await finish()
  expect(sent.completed_qualifications).toEqual(['spm'])
  expect(sent).not.toHaveProperty('higher_cgpa')

  jest.clearAllMocks()
  document.body.innerHTML = ''
  localStorage.setItem(KEY_EXAM_TYPE, 'stpm')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'stpm')
  localStorage.setItem(KEY_STPM_GRADES, JSON.stringify({ PA: 'A', MATH_T: 'A', PHYSICS: 'B', CHEMISTRY: 'B' }))
  localStorage.setItem(KEY_STPM_CGPA, '3.5')
  sent = await finish()
  expect(sent.results_exam_type).toBe('stpm')
  expect(sent.completed_qualifications).toEqual(['spm', 'stpm'])
  expect(sent).not.toHaveProperty('higher_cgpa')
})

it('release safety: a 400 third_route_closed is retried ONCE without the third-route results', async () => {
  const closed = Object.assign(new Error('API error: 400'), {
    status: 400, fieldErrors: { error: ['third_route_closed'], higher_cgpa: ['not open'] },
  })
  syncMock.mockRejectedValueOnce(closed)
  const warn = jest.spyOn(console, 'warn').mockImplementation(() => {})
  localStorage.setItem(KEY_EXAM_TYPE, 'matric')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'matric')
  localStorage.setItem(KEY_HIGHER_CGPA, '3.5')
  localStorage.setItem(KEY_HIGHER_KOKO, '8')
  localStorage.setItem(KEY_SPM_PREREQ, JSON.stringify(SPM))
  await finish()
  await waitFor(() => expect(syncMock).toHaveBeenCalledTimes(2))
  const retry = syncMock.mock.calls[1][0]
  for (const k of ['exam_type', 'results_exam_type', 'completed_qualifications', 'higher_cgpa', 'higher_koko']) {
    expect(retry).not.toHaveProperty(k)
  }
  expect(retry.spm_prereq_grades).toEqual(SPM)            // the rest of the sync is not lost
  expect(retry.gender).toBe('female')
  expect(warn).toHaveBeenCalled()
  warn.mockRestore()
})

it('any other failure is not retried', async () => {
  syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
  localStorage.setItem(KEY_EXAM_TYPE, 'spm')
  localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
  await finish()
  await act(async () => { await Promise.resolve() })
  expect(syncMock).toHaveBeenCalledTimes(1)
})

// Step 3 sprint C: a sync that was tried and failed keeps the student here, with what she typed,
// and says so above the buttons. Before, the page moved on silently and the apply form showed the
// OLD results (it reads the server's).
describe('a failed save stays on the page and says so', () => {
  const fail = () => syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
  const button = () => screen.getByRole('button', { name: /onboarding\.seeRecommendations/ })

  it('the failure: a red alert above the buttons, no navigation, the button still pressable', async () => {
    fail()
    localStorage.setItem(KEY_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    await finish()
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('scholarship.resultsSaveFailed.title')
    expect(alert.textContent).toContain('scholarship.resultsSaveFailed.body|onboarding.seeRecommendations')
    expect(push).not.toHaveBeenCalled()
    expect((button() as HTMLButtonElement).disabled).toBe(false)
    expect(localStorage.getItem(KEY_GRADES)).toBe(JSON.stringify(SPM))      // what she typed is kept
  })

  it('a retry that saves clears the alert and moves on as normal', async () => {
    fail()
    await finish()
    await screen.findByRole('alert')
    await act(async () => { fireEvent.click(button()) })
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(syncMock).toHaveBeenCalledTimes(2)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('names the button it shows: back to the application', async () => {
    setApplyReturn()
    fail()
    render(<ProfileInputPage />)
    await waitFor(() => expect(getProfile).toHaveBeenCalled())
    await act(async () => { await Promise.resolve() })
    const back = screen.getByRole('button', { name: /onboarding\.saveReturnToApplication/ })
    await act(async () => { fireEvent.click(back) })
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('scholarship.resultsSaveFailed.body|onboarding.saveReturnToApplication')
    expect(push).not.toHaveBeenCalled()
  })

  it('a network failure (no status) stays with the alert too', async () => {
    syncMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await finish()
    expect((await screen.findByRole('alert')).textContent).toContain('scholarship.resultsSaveFailed.title')
    expect(push).not.toHaveBeenCalled()
  })

  it('a 400 (the server refused the values; a retry never helps) moves on as before, with no alert', async () => {
    syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 400'), {
      status: 400, fieldErrors: { higher_cgpa: ['out of range'] },
    }))
    await finish()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a 429 (too many requests; a retry can work) stays with the alert', async () => {
    syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 429'), { status: 429 }))
    await finish()
    expect((await screen.findByRole('alert')).textContent).toContain('scholarship.resultsSaveFailed.title')
    expect(push).not.toHaveBeenCalled()
  })

  // Review round 2: api/client throws the NRIC-required 403 as a plain Error with NO status, and
  // /profile/sync/ is not on the NRIC whitelist. Staying would trap a student with no NRIC for good.
  it('the NRIC-required error (no status) moves on as before, with no alert', async () => {
    syncMock.mockRejectedValueOnce(new Error('NRIC verification required'))
    await finish()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a bad 200 body (SyntaxError) moves on as before, with no alert', async () => {
    syncMock.mockRejectedValueOnce(new SyntaxError('Unexpected token < in JSON'))
    await finish()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('a save that works shows no alert', async () => {
    await finish()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

it('C4: a score just saved on the STPM step is sent as confirmed, once; a resend is not', async () => {
  localStorage.setItem(KEY_STPM_GRADES, JSON.stringify({ PA: 'A', MATH_T: 'A', PHYSICS: 'A', CHEMISTRY: 'B' }))
  localStorage.setItem(KEY_KOKO_SCORE, '8')
  localStorage.setItem(KEY_STPM_KOKO_CONFIRMED, '1')
  const sent = await finish()
  expect(sent).toMatchObject({ stpm_koko: 8, stpm_koko_confirmed: true })
  await waitFor(() => expect(localStorage.getItem(KEY_STPM_KOKO_CONFIRMED)).toBeNull())
})

it('C4: a stored score with no fresh STPM-step save carries no confirmation', async () => {
  localStorage.setItem(KEY_STPM_GRADES, JSON.stringify({ PA: 'A', MATH_T: 'A', PHYSICS: 'A', CHEMISTRY: 'B' }))
  localStorage.setItem(KEY_KOKO_SCORE, '8')
  const sent = await finish()
  expect(sent.stpm_koko).toBe(8)
  expect(sent.stpm_koko_confirmed).toBeUndefined()
})

// Pre-U sprint, review round 1 (finding 6): a refused clear is never silent, and this browser goes
// back to the results the server still holds.
describe('the switch to SPM at the sync', () => {
  const switchReady = () => {
    mockAuthProfile = { results_held: 'stpm', stpm_cgpa: 3.42 }
    localStorage.setItem(KEY_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    localStorage.setItem(KEY_STPM_GRADES, JSON.stringify({ PA: 'A' }))
    confirmSpmSwitch(sessionStorage)
    markSpmSaved(sessionStorage)
  }

  it('a taken clear: sent once, the local STPM copies removed, no message', async () => {
    switchReady()
    const sent = await finish()
    expect(sent.clear_held_results).toBe(true)
    expect(sent).not.toHaveProperty('stpm_grades')
    await waitFor(() => expect(localStorage.getItem(KEY_STPM_GRADES)).toBeNull())
    expect(sessionStorage.getItem(KEY_CLEAR_HELD_PENDING)).toBeNull()
    expect(localStorage.getItem(KEY_RESULTS_EXAM_TYPE)).toBe('spm')
    expect(mockShowToast).not.toHaveBeenCalled()
  })

  it("a refused clear tells the student in the dialog's words and restores the held route", async () => {
    switchReady()
    syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 400'), {
      status: 400, fieldErrors: { clear_held_results: ['Your application uses the results you hold.'] },
    }))
    await finish()
    await waitFor(() => expect(syncMock).toHaveBeenCalledTimes(2))
    expect(syncMock.mock.calls[1][0]).not.toHaveProperty('clear_held_results')
    await waitFor(() => expect(mockShowToast).toHaveBeenCalledWith('onboarding.switchSpmLocked|STPM', 'error'))
    expect(localStorage.getItem(KEY_EXAM_TYPE)).toBe('stpm')
    expect(localStorage.getItem(KEY_RESULTS_EXAM_TYPE)).toBe('stpm')
    expect(localStorage.getItem(KEY_STPM_GRADES)).not.toBeNull()          // kept: the server still holds them
    expect(sessionStorage.getItem(KEY_CLEAR_HELD_PENDING)).toBeNull()
  })

  it('no fresh yes: an SPM save sends no clear', async () => {
    mockAuthProfile = { results_held: 'stpm' }
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    sessionStorage.setItem(KEY_CLEAR_HELD_PENDING, JSON.stringify({ state: 'ready', at: Date.now() - 31 * 60 * 1000 }))
    const sent = await finish()
    expect(sent).not.toHaveProperty('clear_held_results')
  })
})

describe('Data Safety S2 (owner D2 a): a subject removed on purpose', () => {
  it('names its map in clear_fields once, and forgets it after the sync', async () => {
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    markResultsCleared('grades', 'phy')
    const sent = await finish()
    expect(sent.clear_fields).toEqual(['grades:phy'])
    await waitFor(() => expect(resultsClearFields(localStorage)).toEqual([]))
  })

  // Review round 2: a failure a retry can fix keeps the map, so the retry still names the removal.
  it('a retryable failure keeps the map, and the retry names it again', async () => {
    syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 500'), { status: 500 }))
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    markResultsCleared('grades', 'phy')
    await finish()
    await screen.findByRole('alert')
    expect(resultsClearFields(localStorage)).toEqual(['grades:phy'])
    const button = screen.getByRole('button', { name: /onboarding\.seeRecommendations/ })
    await act(async () => { fireEvent.click(button) })
    await waitFor(() => expect(syncMock).toHaveBeenCalledTimes(2))
    expect(syncMock.mock.calls[1][0].clear_fields).toEqual(['grades:phy'])
    await waitFor(() => expect(resultsClearFields(localStorage)).toEqual([]))
  })

  it('a failure a retry cannot fix (400) forgets the map', async () => {
    syncMock.mockRejectedValueOnce(Object.assign(new Error('API error: 400'), { status: 400, fieldErrors: {} }))
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, 'spm')
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    markResultsCleared('grades', 'phy')
    await finish()
    await waitFor(() => expect(push).toHaveBeenCalledWith('/dashboard'))
    expect(resultsClearFields(localStorage)).toEqual([])
  })

  it('a blank state is never sent over a saved one', async () => {
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    const sent = await finish()
    expect(sent).not.toHaveProperty('preferred_state')
  })

  it('no removal sends no clear', async () => {
    localStorage.setItem(KEY_GRADES, JSON.stringify(SPM))
    const sent = await finish()
    expect(sent).not.toHaveProperty('clear_fields')
  })
})
