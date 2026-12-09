/**
 * @jest-environment jsdom
 *
 * IconFact: a tap names the icon in a small bubble; a second tap, a tap elsewhere, Escape or blur closes it.
 */
import { fireEvent, render, screen } from '@testing-library/react'

import { IconFact } from './IconFact'

const setup = () => render(<div><IconFact icon="pin" label="Born" testId="fact">Sample State</IconFact><p>elsewhere</p></div>)

describe('IconFact', () => {
  it('shows the value, and names the icon for a mouse (title) and a screen reader (aria-label)', () => {
    setup()
    const btn = screen.getByRole('button', { name: 'Born' })
    expect(btn.hasAttribute('title')).toBe(false)
    expect(btn.querySelector('span')!.getAttribute('title')).toBe('Born')
    expect(btn.getAttribute('aria-expanded')).toBe('false')
    expect(screen.getByTestId('fact').textContent).toBe('Sample State')
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('a tap opens the bubble and a second tap closes it', () => {
    setup()
    const btn = screen.getByRole('button', { name: 'Born' })
    fireEvent.click(btn)
    expect(screen.getByRole('tooltip').textContent).toBe('Born')
    expect(btn.getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(btn)
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('a tap elsewhere closes it, a tap inside the fact does not', () => {
    setup()
    fireEvent.click(screen.getByRole('button', { name: 'Born' }))
    fireEvent.pointerDown(screen.getByText('Sample State'))
    expect(screen.getByRole('tooltip')).toBeTruthy()
    fireEvent.pointerDown(screen.getByText('elsewhere'))
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('Escape closes it', () => {
    setup()
    fireEvent.click(screen.getByRole('button', { name: 'Born' }))
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('moving focus on closes it', () => {
    setup()
    const btn = screen.getByRole('button', { name: 'Born' })
    fireEvent.click(btn)
    fireEvent.blur(btn)
    expect(screen.queryByRole('tooltip')).toBeNull()
  })

  it('is a 44 px target on a phone that takes no room, and keeps the bubble inside a positioned box', () => {
    // TD-963 (owner 8 Dec 2026): a `min-h-11` box made every facts row 44 px high, so the header filled
    // half the phone screen. Now: a 16 px icon + 14 px padding each side = 44 px, and -14 px margins
    // cancel the padding (the same way as VerifiedTick). The row is one line of text high.
    setup()
    const btn = screen.getByRole('button', { name: 'Born' })
    expect(btn.className).toContain('max-md:p-[14px]')
    expect(btn.className).toContain('max-md:-m-[14px]')
    expect(btn.className).not.toContain('min-h-11')
    expect(btn.className).not.toContain('min-w-11')
    // 16 px icon on a phone: 16 + 14 + 14 = 44.
    expect(btn.querySelector('svg')!.getAttribute('class')).toContain('h-4 w-4')
    expect(screen.getByTestId('fact').className).toContain('relative')
  })

  it('takes extra classes for its own box (its place in the phone grid)', () => {
    render(<IconFact icon="send" label="Submitted" testId="placed" className="max-md:order-1">1 Nov 2026</IconFact>)
    expect(screen.getByTestId('placed').className).toContain('max-md:order-1')
    expect(screen.getByTestId('placed').className).toContain('relative')
  })
})
