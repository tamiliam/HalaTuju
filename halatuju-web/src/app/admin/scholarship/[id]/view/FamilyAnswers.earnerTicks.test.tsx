/**
 * @jest-environment jsdom
 *
 * Family list P5 (replaces request #84's tests "the mother (listed, unemployed) gets a warning, the
 * father keeps Earns", "a ticked member the family details do not list gets its own line" and "no
 * served warnings (or an older api) = plain Earns for every listed ticked member"): the list of who
 * works is worked out from "Your story", so the card never shows a tick warning, even if an older
 * api still sends `earner_tick_warnings`. The closing "Household earners" line names only the
 * earners not already shown above with an "Earns" chip. Every name below is invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { FamilyAnswers } from './FamilyAnswers'
import type { T } from './shared'

const t = ((k: string, p?: Record<string, unknown>) => (p ? `${k}${JSON.stringify(p)}` : k)) as unknown as T
const FA = 'admin.scholarship.familyAnswers'

const CASE_84 = {
  father_name: 'Sample Name A', father_occupation: 'factory', mother_name: 'Sample Name B', mother_occupation: 'unemployed',
  other_family_members: [], income_route: 'salary',
  income_working_members: ['father', 'mother'],
}

function renderIt(extra: Record<string, unknown> = {}) {
  const app = { ...CASE_84, ...extra } as unknown as AdminScholarshipDetail
  return render(<FamilyAnswers app={app} t={t} />)
}

describe('P5: no tick warning, and no earner shown twice', () => {
  it('never shows warning text, even when an older api still sends the removed warnings', () => {
    const { container } = renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupation: 'unemployed' },
      { member: 'guardian', kind: 'not_listed' },
    ] })
    expect(screen.queryByTestId(/earner-tick-warning/)).toBeNull()
    expect(container.textContent).not.toContain('tickDisagrees')
    expect(container.textContent).not.toContain('tickNotListed')
    expect(screen.getAllByText(`${FA}.earns`)).toHaveLength(2)
  })

  it('earners already shown above with an Earns chip are not listed again', () => {
    renderIt()
    expect(screen.queryByText(`${FA}.earners`, { exact: false })).toBeNull()
  })

  it('an earner who is not shown above is named on the closing line', () => {
    renderIt({ income_working_members: ['father', 'guardian'] })
    const line = screen.getByText(`${FA}.earners`, { exact: false }).parentElement as HTMLElement
    expect(line.textContent).toContain('scholarship.nextSteps.story.cardA.role.guardian')
    expect(line.textContent).not.toContain('cardA.father')
  })

  it('nobody earning at all keeps the plain "No one named" line', () => {
    renderIt({ income_working_members: [] })
    expect(screen.getByText(`${FA}.noEarner`)).toBeTruthy()
  })
})
