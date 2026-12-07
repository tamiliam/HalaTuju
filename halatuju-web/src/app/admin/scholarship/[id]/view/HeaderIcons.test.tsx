/**
 * @jest-environment jsdom
 *
 * The header's inline icons: decorative (hidden from a screen reader), one shape per name, and no
 * colour of their own (they follow the text colour).
 */
import { render } from '@testing-library/react'

import { HeaderIcon, type HeaderIconName } from './HeaderIcons'

const NAMES: HeaderIconName[] = ['card', 'pin', 'send', 'calendar', 'person', 'mail', 'pencil', 'phone', 'chevronLeft', 'chevronRight']

describe('HeaderIcon', () => {
  it.each(NAMES)('%s draws a hidden svg that takes the text colour', (name) => {
    const { container } = render(<HeaderIcon name={name} />)
    const svg = container.querySelector('svg')!
    expect(svg.getAttribute('aria-hidden')).toBe('true')
    expect(svg.getAttribute('stroke')).toBe('currentColor')
    expect(svg.querySelectorAll('path,rect,circle').length).toBeGreaterThan(0)
  })

  it('every icon is a different drawing', () => {
    const drawn = NAMES.map((n) => render(<HeaderIcon name={n} />).container.innerHTML)
    expect(new Set(drawn).size).toBe(NAMES.length)
  })

  it('takes a size class', () => {
    const { container } = render(<HeaderIcon name="pin" className="h-6 w-6" />)
    expect(container.querySelector('svg')!.getAttribute('class')).toContain('h-6 w-6')
  })
})
