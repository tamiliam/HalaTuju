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

  it('is a 44 px target on a phone and keeps the bubble inside a positioned box', () => {
    setup()
    expect(screen.getByRole('button', { name: 'Born' }).className).toContain('max-md:min-h-11')
    expect(screen.getByTestId('fact').className).toContain('relative')
  })
})
