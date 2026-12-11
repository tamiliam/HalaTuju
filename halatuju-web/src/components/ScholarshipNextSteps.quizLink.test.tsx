/**
 * @jest-environment jsdom
 *
 * TD-706 — the application form's quiz step sent every student to the SPM-leaver quiz. An STPM
 * student now goes to the STPM quiz, decided by the results the server says she HOLDS
 * (`profile.results_held`, the source the form's results-edit link already trusts). Anything else —
 * SPM, a third route, a missing profile or value — keeps the SPM-leaver quiz. Both keep
 * `?return=application`, so the quiz sends her back to the form. `t` echoes its key.
 */
import { render, screen } from '@testing-library/react'
import ScholarshipNextSteps from './ScholarshipNextSteps'
import type { StudentProfile } from '@/lib/api'
import { quizPathFor } from '@/lib/qualification'
import { sandboxApplication } from '@/sandbox/fixtures/scholarship'

const mockT = { t: (k: string) => k, locale: 'en' }
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}))
jest.mock('@/lib/api')
jest.mock('@/components/scholarship/LazyScholarshipDocuments', () => () => null)
jest.mock('@/components/ScholarshipConsent', () => () => null)
jest.mock('@/components/ScholarshipReview', () => () => null)
jest.mock('@/components/LazyActionCentre', () => () => null)

const app = {
  ...sandboxApplication,
  status: 'shortlisted',
  completeness: { ...sandboxApplication.completeness, quiz_done: false },
} as typeof sandboxApplication

function quizHref(profile: Partial<StudentProfile> | null | undefined) {
  render(<ScholarshipNextSteps initialApp={app} token={null} profile={profile as StudentProfile | null | undefined} />)
  return screen.getByText('scholarship.nextSteps.step1Cta').closest('a')?.getAttribute('href')
}

describe('TD-706: the form\'s quiz link follows the results held', () => {
  it('an STPM student goes to the STPM quiz, never /quiz', () => {
    const href = quizHref({ exam_type: 'stpm', results_held: 'stpm' })
    expect(href).toBe('/stpm/quiz?return=application')
    expect(href).not.toMatch(/^\/quiz/)
  })

  it('an SPM student keeps the SPM-leaver quiz', () => {
    expect(quizHref({ exam_type: 'spm', results_held: 'spm' })).toBe('/quiz?return=application')
  })

  it('a Form Six student who declared STPM but holds only SPM results keeps the SPM-leaver quiz', () => {
    expect(quizHref({ exam_type: 'stpm', results_held: 'spm' })).toBe('/quiz?return=application')
  })

  it.each([
    ['no profile', null],
    ['no results_held', { exam_type: 'stpm' }],
    ['an empty results_held', { results_held: '' }],
  ] as const)('falls back to the SPM-leaver quiz with %s', (_what, profile) => {
    expect(quizHref(profile as Partial<StudentProfile> | null)).toBe('/quiz?return=application')
  })
})

describe('quizPathFor', () => {
  it.each([
    ['stpm', '/stpm/quiz'], ['STPM', '/stpm/quiz'],
    ['spm', '/quiz'], ['matric', '/quiz'], ['', '/quiz'], [undefined, '/quiz'], [null, '/quiz'], ['junk', '/quiz'],
  ])('%p → %s', (held, path) => {
    expect(quizPathFor(held)).toBe(path)
  })
})
