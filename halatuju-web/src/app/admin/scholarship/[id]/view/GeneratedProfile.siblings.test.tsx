/**
 * @jest-environment jsdom
 *
 * Family list P5: the officer's household block shows the sibling split (school / college now /
 * finished / moved out). Old cases (the split fields null) keep today's two-count display.
 */
import { render, screen } from '@testing-library/react'
import { StudentOwnWords } from './GeneratedProfile'
import { buildApplicationDetail } from '@/test/adminApplicationDetail'

const t = (k: string, p?: Record<string, string>) => (p ? `${k}${JSON.stringify(p)}` : k)

function open(extra: Record<string, unknown>) {
  const app = { ...buildApplicationDetail('interviewing'), siblings_in_school: 2, siblings_in_tertiary: 1, ...extra }
  render(<StudentOwnWords app={app as never} t={t as never} showOwnWords setShowOwnWords={jest.fn()} />)
}

it('a case with the split shows school, college now, finished and moved out', () => {
  open({ siblings_finished_tertiary: 3, siblings_finished_away: 2 })
  expect(screen.getByText('admin.scholarship.siblingsInSchool')).toBeTruthy()
  expect(screen.getByText('admin.scholarship.siblingsInTertiary')).toBeTruthy()
  expect(screen.getByText('scholarship.nextSteps.story.cardA.siblingsTertiaryFinished')).toBeTruthy()
  expect(screen.getByTestId('siblings-away').textContent).toBe('admin.scholarship.familyAnswers.siblingsAway{"n":"2"}')
})

it('an old case (split fields null) keeps the two counts and shows no finished / moved-out line', () => {
  open({ siblings_finished_tertiary: null, siblings_finished_away: null })
  expect(screen.getByText('admin.scholarship.siblingsInSchool')).toBeTruthy()
  expect(screen.queryByText('scholarship.nextSteps.story.cardA.siblingsTertiaryFinished')).toBeNull()
  expect(screen.queryByTestId('siblings-away')).toBeNull()
})
