/**
 * @jest-environment jsdom
 *
 * The chunk that cannot be fetched: the lazy boundary says so in place and does not throw.
 */
import { render, screen } from '@testing-library/react'
import LazyApplicationNotices from './LazyApplicationNotices'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))
jest.mock('./ApplicationNotices', () => {
  throw new Error('ChunkLoadError: Loading chunk 9046 failed.')
})

it('says so in place and does not throw', async () => {
  render(<LazyApplicationNotices kind="several" count={2} />)
  expect((await screen.findByRole('alert')).textContent).toBe('verifyEmail.networkError')
})
