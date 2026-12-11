/**
 * @jest-environment jsdom
 *
 * The facts line: NRIC, born, partner, then Submitted / Applied / Assigned as icons; the lifecycle's
 * text steps after a recommendation. On a phone: a compact grid, the reviewer beside Born, the partner
 * chip not in the grid (TD-963). Values are invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { HeaderFacts, PartnerChip } from './HeaderFacts'
import type { T, Vtip } from './shared'

const t = ((k: string) => k) as unknown as T
const none: Vtip = () => undefined
const mk = (extra: Record<string, unknown> = {}) => ({
  id: 1, status: 'shortlisted', nric: '000101015555', assigned_to_name: 'Sample Reviewer A',
  submitted_at: '2026-11-01T00:00:00Z', profile_completed_at: '2026-11-03T00:00:00Z',
  birth_state: { name: 'Perak', label: 'Born in: Perak (IC code 08)' },
  source: null, referral_source: null, ...extra,
}) as unknown as AdminScholarshipDetail
const names = () => screen.getAllByRole('button').map((b) => b.getAttribute('aria-label'))

describe('HeaderFacts', () => {
  it('names each icon: NRIC, Born, Submitted, Applied, Assigned reviewer', () => {
    render(<HeaderFacts app={mk()} t={t} vtip={none} />)
    expect(names()).toEqual(['admin.scholarship.header.nric', 'admin.scholarship.header.born',
      'admin.scholarship.submitted', 'admin.scholarship.applied', 'admin.scholarship.header.assignedTo'])
    expect(screen.getByText('Sample Reviewer A')).toBeTruthy()
  })

  it('born shows the state name alone, under its test id', () => {
    render(<HeaderFacts app={mk()} t={t} vtip={none} />)
    expect(screen.getByTestId('birth-state').textContent).toBe('Perak')
  })

  it('born with no state name shows the served line; with neither, nothing', () => {
    const { rerender } = render(<HeaderFacts app={mk({ birth_state: { name: '', label: 'Born outside Malaysia (IC code 71)' } })} t={t} vtip={none} />)
    expect(screen.getByTestId('birth-state').textContent).toBe('Born outside Malaysia (IC code 71)')
    rerender(<HeaderFacts app={mk({ birth_state: null })} t={t} vtip={none} />)
    expect(screen.queryByTestId('birth-state')).toBeNull()
  })

  it('a verified NRIC carries its tick; an unverified one does not', () => {
    const { rerender } = render(<HeaderFacts app={mk()} t={t} vtip={(f) => (f === 'nric' ? 'Matches sample card' : undefined)} />)
    expect(screen.getByRole('img', { name: 'Matches sample card' })).toBeTruthy()
    rerender(<HeaderFacts app={mk()} t={t} vtip={none} />)
    expect(screen.queryByRole('img')).toBeNull()
  })

  it('the partner chip shows for a source, in the facts line on a desktop only', () => {
    render(<HeaderFacts app={mk({ source: { id: 1, code: 'sample_org', name: 'Sample Org Name' }, referral_source: 'sample_org' })} t={t} vtip={none} />)
    // The hover title is the partner's full name (the old header's title).
    const chip = screen.getByTestId('partner-chip')
    expect(chip.getAttribute('title')).toBe('Sample Org Name')
    expect(chip.className).toContain('max-md:rounded-md')
    expect(chip.textContent).toContain('Sample Org Name')
    // TD-963: not in the phone grid (there it stretched into a big box beside Born). The phone copy is
    // CaseHeader's, beside the status chip.
    expect(chip.className).toContain('max-md:hidden')
    expect(screen.queryByTestId('partner-chip-phone')).toBeNull()
  })

  it('no partner chip without a source', () => {
    render(<HeaderFacts app={mk()} t={t} vtip={none} />)
    expect(screen.queryByTestId('partner-chip')).toBeNull()
  })

  it('PartnerChip for a phone reads the full name as text and hides on a desktop (TD-963, TD-480)', () => {
    const fixed = mk({ source: null, referral_source: 'social' })
    const { rerender } = render(<PartnerChip app={fixed} t={t} phone />)
    const chip = screen.getByTestId('partner-chip-phone')
    // A fixed choice: the short tag is "Social"; the phone reads the full served words.
    expect(chip.textContent).toBe('scholarship.apply.org.social')
    expect(chip.className).toContain('md:hidden')
    expect(chip.className).toContain('max-md:rounded-md')
    expect(chip.hasAttribute('title')).toBe(false)
    expect(screen.queryByTestId('partner-chip')).toBeNull()
    rerender(<PartnerChip app={mk()} t={t} phone />)
    expect(screen.queryByTestId('partner-chip-phone')).toBeNull()
  })

  it('on a phone the order is NRIC (full row), Born | Reviewer, then the dates (TD-963)', () => {
    // Regression: the reviewer sat alone on the last row under the dates. The DOM keeps the desktop
    // order; on a phone the dates carry `max-md:order-1`, so the reviewer comes up beside Born.
    const { container } = render(<HeaderFacts app={mk()} t={t} vtip={none} />)
    const fact = (label: string) => screen.getByRole('button', { name: label }).parentElement!
    expect(fact('admin.scholarship.submitted').className).toContain('max-md:order-1')
    expect(fact('admin.scholarship.applied').className).toContain('max-md:order-1')
    for (const first of ['admin.scholarship.header.born', 'admin.scholarship.header.assignedTo']) {
      expect(fact(first).className).not.toContain('order-')
    }
    const nric = fact('admin.scholarship.header.nric').parentElement!
    expect(nric.className).toContain('max-md:col-span-2')
    // A flex box on a phone, so the mono NRIC does not make its row higher than one line.
    expect(nric.className.split(' ')).toContain('max-md:flex')
    expect(nric.className).not.toContain('order-')
    // The compact phone grid of the board: 2 columns, rows 10 px apart, columns 12 px, 13 px text.
    const grid = container.firstElementChild!
    for (const cls of ['grid-cols-2', 'gap-y-2.5', 'gap-x-3', 'max-md:text-[13px]', 'max-md:leading-[18px]']) {
      expect(grid.className.split(' ')).toContain(cls)
    }
    // The desktop line is as before: a wrapping row, 12 px text.
    for (const cls of ['md:flex', 'md:flex-wrap', 'md:gap-x-5', 'md:gap-y-1', 'text-xs']) {
      expect(grid.className.split(' ')).toContain(cls)
    }
  })

  it('after a recommendation the text steps go after the reviewer on a phone too', () => {
    render(<HeaderFacts app={mk({ status: 'recommended', recommended_at: '2026-11-20T00:00:00Z', awarded_at: null })} t={t} vtip={none} />)
    expect(screen.getByText(/admin.scholarship.statuses.recommended/).className).toContain('max-md:order-1')
  })

  it('leaves out a date that is not there, and shows a dash for no reviewer', () => {
    render(<HeaderFacts app={mk({ submitted_at: null, profile_completed_at: null, assigned_to_name: '' })} t={t} vtip={none} />)
    expect(names()).toEqual(['admin.scholarship.header.nric', 'admin.scholarship.header.born', 'admin.scholarship.header.assignedTo'])
    expect(screen.getByText('—')).toBeTruthy()
  })

  it('after a recommendation the dates are text steps, with the reviewer icon kept', () => {
    render(<HeaderFacts app={mk({ status: 'recommended', recommended_at: '2026-11-20T00:00:00Z', awarded_at: null })} t={t} vtip={none} />)
    expect(screen.getByText(/admin.scholarship.statuses.recommended/)).toBeTruthy()
    expect(screen.getByText(/admin.scholarship.statuses.awarded/)).toBeTruthy()
    expect(names()).not.toContain('admin.scholarship.submitted')
    expect(names()).toContain('admin.scholarship.header.assignedTo')
  })
})
