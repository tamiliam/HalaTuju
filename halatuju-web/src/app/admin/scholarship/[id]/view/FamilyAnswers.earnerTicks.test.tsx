/**
 * @jest-environment jsdom
 *
 * Request #84 (2026-11-25): on the case page, a "working" tick the family details disagree with
 * shows a warning instead of a plain "Earns". The warnings are SERVED (`earner_tick_warnings`);
 * the card only looks them up. Every name below is invented.
 */
import { render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { FamilyAnswers } from './FamilyAnswers'
import type { T } from './shared'

const t = ((k: string, p?: Record<string, unknown>) => (p ? `${k}${JSON.stringify(p)}` : k)) as unknown as T

const CASE_84 = {
  father_name: 'ARUNAN', father_occupation: 'factory', mother_name: 'MEENA', mother_occupation: 'unemployed',
  other_family_members: [], income_route: 'salary',
  income_working_members: ['father', 'mother', 'guardian', 'brother', 'sister'],
}

function renderIt(extra: Record<string, unknown> = {}) {
  const app = { ...CASE_84, ...extra } as unknown as AdminScholarshipDetail
  return render(<FamilyAnswers app={app} t={t} />)
}

describe('#84: a disagreeing tick warns instead of "Earns"', () => {
  it('the mother (listed, unemployed) gets a warning, the father keeps "Earns"', () => {
    renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupation: 'unemployed' },
      { member: 'guardian', kind: 'not_listed' },
    ] })
    expect(screen.getByTestId('earner-tick-warning-mother').textContent).toContain(
      'admin.scholarship.familyAnswers.tickDisagrees{"status":"scholarship.nextSteps.story.cardA.prof.unemployed"}')
    // One "Earns" only: the father's. The mother's was replaced, not added to.
    expect(screen.getAllByText('admin.scholarship.familyAnswers.earns')).toHaveLength(1)
  })

  it('a ticked member the family details do not list gets its own line', () => {
    renderIt({ earner_tick_warnings: [{ member: 'guardian', kind: 'not_listed' }] })
    expect(screen.getByTestId('earner-tick-warning-guardian').textContent).toContain(
      'admin.scholarship.familyAnswers.tickNotListed{"role":"scholarship.nextSteps.story.cardA.role.guardian"}')
  })

  it('no served warnings (or an older api) = plain "Earns" for every listed ticked member', () => {
    renderIt()
    expect(screen.getAllByText('admin.scholarship.familyAnswers.earns')).toHaveLength(2)
    expect(screen.queryByTestId(/earner-tick-warning/)).toBeNull()
  })
})

describe('TD-755: the earners line and a role listed twice', () => {
  it('(a) the "Household earners" line marks each member the family details disagree with', () => {
    renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupation: 'unemployed', occupations: ['unemployed'] },
      { member: 'guardian', kind: 'not_listed' },
    ] })
    for (const m of ['mother', 'guardian']) {
      expect(screen.getByTestId(`earner-disagrees-${m}`).textContent).toContain('admin.scholarship.familyAnswers.earnerDisagrees')
    }
    // the father agrees: plain, unmarked
    expect(screen.queryByTestId('earner-disagrees-father')).toBeNull()
    expect(screen.queryByTestId('earner-disagrees-brother')).toBeNull()
  })

  it('(b) every served occupation is named; an older api\'s single occupation still reads', () => {
    renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupation: 'unemployed', occupations: ['unemployed', 'homemaker'] },
    ] })
    expect(screen.getByTestId('earner-tick-warning-mother').textContent).toContain(
      '{"status":"scholarship.nextSteps.story.cardA.prof.unemployed, scholarship.nextSteps.story.cardA.prof.homemaker"}')
  })
})

describe('TD-754: the officer sees whether the student confirmed the tick', () => {
  const CONFIRMED = 'admin.scholarship.familyAnswers.tickConfirmed'

  it('an unconfirmed warning reads as before, with no confirmed wording', () => {
    renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupations: ['unemployed'], confirmed: false },
      { member: 'guardian', kind: 'not_listed', confirmed: false },
    ] })
    expect(screen.getByTestId('earner-tick-warning-mother').textContent).not.toContain(CONFIRMED)
    expect(screen.getByTestId('earner-tick-warning-guardian').textContent).not.toContain(CONFIRMED)
  })

  it('a confirmed warning adds that the student confirmed this person works', () => {
    renderIt({ earner_tick_warnings: [
      { member: 'mother', kind: 'not_working', occupations: ['unemployed'], confirmed: true },
      { member: 'guardian', kind: 'not_listed', confirmed: true },
    ] })
    expect(screen.getByTestId('earner-tick-warning-mother').textContent).toContain(`; ${CONFIRMED}`)
    expect(screen.getByTestId('earner-tick-warning-guardian').textContent).toContain(`; ${CONFIRMED}`)
  })
})
