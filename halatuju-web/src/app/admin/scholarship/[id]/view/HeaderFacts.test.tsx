/**
 * @jest-environment jsdom
 *
 * The facts line: NRIC, born, partner, then Submitted / Applied / Assigned as icons; the lifecycle's
 * text steps after a recommendation. Values are invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { HeaderFacts } from './HeaderFacts'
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

  it('the partner chip shows for a source, with the name as text on a phone', () => {
    render(<HeaderFacts app={mk({ source: { id: 1, code: 'sample_org', name: 'Sample Org Name' }, referral_source: 'sample_org' })} t={t} vtip={none} />)
    // The hover title is the partner's full name (the old header's title).
    const chip = screen.getByTestId('partner-chip')
    expect(chip.getAttribute('title')).toBe('Sample Org Name')
    expect(chip.className).toContain('max-md:rounded-md')
    expect(chip.textContent).toContain('Sample Org Name')
  })

  it('no partner chip without a source', () => {
    render(<HeaderFacts app={mk()} t={t} vtip={none} />)
    expect(screen.queryByTestId('partner-chip')).toBeNull()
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
