/**
 * @jest-environment jsdom
 *
 * The shortlisted student's next-steps form is its own chunk (bundle trim, 2026-12-10): the
 * wrapper shows the page's "loading" line while the chunk is in the air, then the real form with
 * the same props; and the application page reaches the form ONLY through the wrapper, or its code
 * goes back into `/scholarship/application`'s first-load JS.
 */
import { readFileSync } from 'fs'
import { join } from 'path'
import { render, screen } from '@testing-library/react'
import type { ScholarshipApplication } from '@/lib/api'
import LazyScholarshipNextSteps from './LazyScholarshipNextSteps'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/components/ScholarshipNextSteps', () => ({
  __esModule: true,
  default: (p: { initialApp: { id: number }; token: string | null; studentName?: string }) => (
    <p>steps {p.initialApp.id} {p.token} {p.studentName}</p>
  ),
}))

const app = { id: 7, status: 'shortlisted' } as unknown as ScholarshipApplication

it('shows the loading line at first, then the form with the props it was given', async () => {
  render(<LazyScholarshipNextSteps initialApp={app} token="tok" studentName="Student" />)
  expect(screen.getByText('scholarship.apply.loading')).toBeTruthy()
  expect(await screen.findByText('steps 7 tok Student')).toBeTruthy()
  expect(screen.queryByText('scholarship.apply.loading')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('the application page reaches the form only through the wrapper', () => {
  const src = readFileSync(join(__dirname, '..', 'app', 'scholarship', 'application', 'page.tsx'), 'utf8')
  expect(src).toContain("from '@/components/LazyScholarshipNextSteps'")
  expect(src).not.toMatch(/from '@\/components\/ScholarshipNextSteps'/)
})

it('the wrapper owns a literal import() of the form', () => {
  const src = readFileSync(join(__dirname, 'LazyScholarshipNextSteps.tsx'), 'utf8')
  expect(src).toMatch(/import\((\/\* webpackChunkName: '[a-z]{2}' \*\/ )?'@\/components\/ScholarshipNextSteps'\)/)
})
