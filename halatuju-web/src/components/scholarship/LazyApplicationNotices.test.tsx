/** @jest-environment jsdom */
import { fireEvent, render, screen } from '@testing-library/react'
import LazyApplicationNotices from './LazyApplicationNotices'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))

it('draws the signed-out card, and its button signs in', async () => {
  const onSignIn = jest.fn()
  render(<LazyApplicationNotices kind="signin" onSignIn={onSignIn} />)
  fireEvent.click(await screen.findByText('scholarship.apply.signInButton'))
  expect(onSignIn).toHaveBeenCalledTimes(1)
})

it('draws the several-applications card and the received card', async () => {
  const { unmount } = render(<LazyApplicationNotices kind="several" count={3} />)
  expect(await screen.findByText('scholarship.application.multiple.title')).toBeTruthy()
  unmount()
  render(<LazyApplicationNotices kind="received" email="" />)
  expect(await screen.findByText('scholarship.application.receivedTitle')).toBeTruthy()
})
