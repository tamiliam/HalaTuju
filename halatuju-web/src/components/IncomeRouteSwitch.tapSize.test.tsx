/**
 * @jest-environment jsdom
 *
 * TD-929: the route switch's Cancel and Confirm buttons are at least 44 px tall (`min-h-11` is 2.75rem,
 * 44 px). Only the tap size is pinned; the words and the logic are covered by the other switch tests.
 */
import { fireEvent, render, screen } from '@testing-library/react'

import IncomeRouteSwitch from './IncomeRouteSwitch'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))

describe('IncomeRouteSwitch tap size (TD-929)', () => {
  it('Cancel and Confirm carry the 44 px minimum height class', () => {
    render(<IncomeRouteSwitch token="t" applicationId={1} onDone={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'scholarship.incomeRouteSwitch.cta' }))
    const cancel = screen.getByRole('button', { name: 'scholarship.incomeRouteSwitch.cancel' })
    const confirm = screen.getByRole('button', { name: 'scholarship.incomeRouteSwitch.confirm' })
    expect(cancel.className).toContain('min-h-11')
    expect(confirm.className).toContain('min-h-11')
  })
})
