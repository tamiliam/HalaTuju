/**
 * @jest-environment jsdom
 *
 * Data Safety S1 v2 — the saved results arrive AFTER the page mounts (a sign-in on a new device,
 * a return after a sign-out). The STPM page, the third-route page and their shared SPM block used
 * to read the cache once, on mount, before the provider had copied the server's profile into it,
 * and never looked again: the student saw an empty form, and a save could then send the blanks up.
 *
 * The fix copies what the SPM page does: read once, but only after the provider says the cache
 * holds the server copy (`useSavedResultsReady`). Until then the page shows a loading line, so
 * there is nothing the student could have typed for the late read to overwrite.
 *
 * The REAL AuthProvider is mounted around the page, with `getProfile` held open until the test
 * lets it answer, so the order is the one a real browser runs.
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'

import StpmGradesPage from './stpm-grades/page'
import HigherGradesPage from './higher-grades/page'
import { AuthProvider } from '@/lib/auth-context'
import { KEY_SPM_PREREQ, KEY_STPM_STREAM } from '@/lib/storage'

const push = jest.fn()
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push, replace: jest.fn() }),
  usePathname: () => '/onboarding/stpm-grades',
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => k, locale: 'en', contentLocale: 'en' }),
}))

let answer: ((p: Record<string, unknown>) => void) | null = null
jest.mock('@/lib/api', () => ({
  calculateCgpa: jest.fn(() => Promise.resolve({
    cgpa: 3.75, counted: ['PA', 'PHYSICS', 'CHEMISTRY', 'BIOLOGY'], overall: 3.69, merit_percent: 92.25,
  })),
  calculateHigherCgpa: jest.fn(() => Promise.resolve({ cgpa: 3.3, academic_cgpa: 3.2, merit_percent: 82 })),
  getProfile: jest.fn(() => new Promise((resolve) => { answer = resolve })),
}))
jest.mock('@/lib/supabase', () => ({
  getSession: () => Promise.resolve({
    session: { access_token: 'tkn', user: { is_anonymous: false } },
  }),
  signInAnonymously: jest.fn(),
  getSupabase: () => ({
    auth: { onAuthStateChange: () => ({ data: { subscription: { unsubscribe: jest.fn() } } }) },
  }),
}))
jest.mock('@/components/BrandLogo', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/ProgressStepper', () => ({ __esModule: true, default: () => null }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children }: { children: React.ReactNode }) => <span>{children}</span>,
}))

const CORE = { bm: 'A', eng: 'A', hist: 'B+', math: 'A' }
/** Eight SPM grades: the four compulsory subjects and four science-stream ones. */
const PREREQ_8 = { ...CORE, phy: 'A', chem: 'B', bio: 'A-', addmath: 'B+' }

/** The four SPM aliran (stream) dropdowns, in render order. */
const aliranValues = () =>
  screen
    .queryAllByText('onboarding.selectSubject')
    .map((o) => (o.closest('select') as HTMLSelectElement).value)
    .slice(0, 4)
/** The three STPM main-subject dropdowns, in render order. */
const stpmSlotValues = () =>
  screen
    .queryAllByText('onboarding.stpmSelectSubject')
    .map((o) => (o.closest('select') as HTMLSelectElement).value)

/** Waits for the provider to ask for the profile, then answers it. */
async function arrive(profile: Record<string, unknown>) {
  await waitFor(() => expect(answer).not.toBeNull())
  await act(async () => { answer!({ nric: '030303-01-1234', ...profile }) })
}

beforeEach(() => {
  localStorage.clear()
  push.mockClear()
  answer = null
})

describe('the STPM page, saved results arriving after mount', () => {
  it('shows a loading line first, then derives the stream and fills every saved slot', async () => {
    render(<AuthProvider><StpmGradesPage /></AuthProvider>)
    expect(screen.getByRole('status').textContent).toBe('common.loading')
    expect(screen.queryByText('onboarding.stpmSubjects')).toBeNull()

    // No stream key anywhere: the server has no stream column.
    await arrive({
      exam_type: 'stpm', results_exam_type: 'stpm',
      stpm_grades: { PA: 'A', PHYSICS: 'A', CHEMISTRY: 'B+', BIOLOGY: 'A-' },
      muet_band: 4, stpm_koko: 8,
      spm_prereq_grades: PREREQ_8, spm_elective_subjects: [],
    })

    await waitFor(() => expect(screen.getByText('onboarding.stpmSubjects')).toBeTruthy())
    expect(localStorage.getItem(KEY_STPM_STREAM)).toBeNull()       // derived, not stored until saved
    const science = screen.getByText('onboarding.stpmScience').closest('button') as HTMLButtonElement
    expect(science.className).toContain('bg-brand-fill')
    expect(stpmSlotValues()).toEqual(['PHYSICS', 'CHEMISTRY', 'BIOLOGY'])
    // …and the SPM block's four aliran slots are refilled from the eight saved grades.
    expect(aliranValues()).toEqual(['phy', 'chem', 'bio', 'addmath'])
  })

  it('a mixed set (one science, two arts) never shows a blank slot', async () => {
    render(<AuthProvider><StpmGradesPage /></AuthProvider>)
    await arrive({
      exam_type: 'stpm',
      stpm_grades: { PA: 'A', PHYSICS: 'B', ECONOMICS: 'A', ACCOUNTING: 'A-' },
    })
    await waitFor(() => expect(screen.getByText('onboarding.stpmSubjects')).toBeTruthy())
    expect(stpmSlotValues()).toEqual(['PHYSICS', 'ECONOMICS', 'ACCOUNTING'])
  })

  it('a stale stream pill on this device loses to the saved subjects (review round 1)', async () => {
    localStorage.setItem(KEY_STPM_STREAM, 'science')          // an older save on this device
    render(<AuthProvider><StpmGradesPage /></AuthProvider>)
    await arrive({
      exam_type: 'stpm',
      stpm_grades: { PA: 'A', ECONOMICS: 'A', ACCOUNTING: 'B+', GEOGRAFI: 'A-' },
    })
    await waitFor(() => expect(screen.getByText('onboarding.stpmSubjects')).toBeTruthy())
    const arts = screen.getByText('onboarding.stpmArts').closest('button') as HTMLButtonElement
    expect(arts.className).toContain('bg-brand-fill')
    expect(stpmSlotValues()).toEqual(['ECONOMICS', 'ACCOUNTING', 'GEOGRAFI'])
  })

  it('five saved subjects: every one shows in a row, so none is saved unseen (review round 1)', async () => {
    render(<AuthProvider><StpmGradesPage /></AuthProvider>)
    await arrive({
      exam_type: 'stpm',
      stpm_grades: { PA: 'A', MATH_T: 'A', PHYSICS: 'A', CHEMISTRY: 'B', BIOLOGY: 'B+', ECONOMICS: 'A-' },
    })
    await waitFor(() => expect(screen.getByText('onboarding.stpmSubjects')).toBeTruthy())
    const elective = (screen.getByText('onboarding.stpmElective').closest('select') as HTMLSelectElement).value
    expect([...stpmSlotValues(), elective].sort())
      .toEqual(['BIOLOGY', 'CHEMISTRY', 'ECONOMICS', 'MATH_T', 'PHYSICS'])
  })

  it('a save after the late load sends every saved SPM grade back, none dropped', async () => {
    render(<AuthProvider><StpmGradesPage /></AuthProvider>)
    await arrive({
      exam_type: 'stpm', results_exam_type: 'stpm',
      stpm_grades: { PA: 'A', PHYSICS: 'A', CHEMISTRY: 'B+', BIOLOGY: 'A-' },
      muet_band: 4, stpm_koko: 8,
      spm_prereq_grades: PREREQ_8, spm_elective_subjects: [],
    })
    const button = await waitFor(() => {
      const b = screen.getByText('common.continue').closest('button') as HTMLButtonElement
      expect(b.disabled).toBe(false)
      return b
    })
    fireEvent.click(button)
    await waitFor(() => expect(push).toHaveBeenCalled())
    expect(JSON.parse(localStorage.getItem(KEY_SPM_PREREQ) as string)).toEqual(PREREQ_8)
    expect(localStorage.getItem(KEY_STPM_STREAM)).toBe('science')
  })
})

describe('the third-route page, saved results arriving after mount', () => {
  it('shows a loading line first, then the saved CGPA and the four aliran slots', async () => {
    render(<AuthProvider><HigherGradesPage /></AuthProvider>)
    expect(screen.getByRole('status').textContent).toBe('common.loading')

    await arrive({
      exam_type: 'matric', results_exam_type: 'matric',
      higher_cgpa: 3.2, higher_koko: 8, muet_band: 4,
      spm_prereq_grades: PREREQ_8, spm_elective_subjects: [],
    })

    await waitFor(() => expect(screen.getByLabelText('onboarding.higherCgpa')).toBeTruthy())
    expect((screen.getByLabelText('onboarding.higherCgpa') as HTMLInputElement).value).toBe('3.2')
    expect(aliranValues()).toEqual(['phy', 'chem', 'bio', 'addmath'])
  })
})
