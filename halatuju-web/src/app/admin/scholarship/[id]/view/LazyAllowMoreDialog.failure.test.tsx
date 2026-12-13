/**
 * @jest-environment jsdom
 *
 * The "Allow more uploads" box whose chunk cannot be fetched (#90 bundle trim, 2026-12-12): the person
 * pressed a button, so she is told, with a way out, and the case page is not thrown away. Its own file
 * because the module mock below throws for the whole file.
 */
import { fireEvent, render, screen } from '@testing-library/react'
import { LazyAllowMoreDialog } from './LazyAllowMoreDialog'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
jest.mock('./AllowMoreDialog', () => { throw new Error('ChunkLoadError: Loading chunk 3 failed.') })

it('says so in a small alert with a way out', async () => {
  const onClose = jest.fn()
  render(<LazyAllowMoreDialog appId={7} token="tok" slot={{} as never} data={{} as never} label="Sample"
    t={((k: string) => k) as never} onClose={onClose} onDone={() => {}} />)
  expect((await screen.findByRole('alertdialog')).textContent).toContain('errors.somethingWentWrong')
  fireEvent.click(screen.getByRole('button', { name: 'common.cancel' }))
  expect(onClose).toHaveBeenCalledTimes(1)
})
