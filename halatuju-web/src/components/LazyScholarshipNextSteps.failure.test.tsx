/**
 * @jest-environment jsdom
 *
 * The next-steps chunk that cannot be fetched (bundle trim, 2026-12-10).
 *
 * A student holding a tab open across a deploy asks for a chunk hash that no longer exists. The
 * wrapper owns its `import()` so the failure is said in place instead of a whole-page error. Its
 * own file because the module mock below throws for the whole file.
 */
import { render, screen } from '@testing-library/react'
import type { ScholarshipApplication } from '@/lib/api'
import LazyScholarshipNextSteps from './LazyScholarshipNextSteps'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('@/components/ScholarshipNextSteps', () => {
  throw new Error('ChunkLoadError: Loading chunk 6120 failed.')
})

const app = { id: 7, status: 'shortlisted' } as unknown as ScholarshipApplication

it('says so in place, draws no button, does not throw', async () => {
  const { container } = render(<LazyScholarshipNextSteps initialApp={app} token="tok" />)
  const alert = await screen.findByRole('alert')
  // An EXISTING string, on purpose (as LazyActionCentre): no new words in any catalogue.
  expect(alert.textContent).toBe('verifyEmail.networkError')
  expect(container.querySelectorAll('[role="alert"]')).toHaveLength(1)
  expect(screen.queryByRole('button')).toBeNull()
  expect(screen.queryByText('scholarship.apply.loading')).toBeNull()
})
