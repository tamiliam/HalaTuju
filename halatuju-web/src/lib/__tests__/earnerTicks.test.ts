/**
 * TD-754 review round 1: a "yes, they work" carries the disagreement its question SHOWED, so the api
 * stores it only while that is still the details' own (`earner_ticks.sync_confirmations`).
 */
import { confirmationOf, conflictOccupations } from '@/lib/earnerTicks'

describe('confirmationOf', () => {
  it('names every occupation the question showed, in order', () => {
    expect(confirmationOf('brother', { kind: 'not_working', occupation: 'unemployed', occupations: ['unemployed', 'homemaker'] }))
      .toEqual({ member: 'brother', kind: 'not_working', occupations: ['unemployed', 'homemaker'] })
  })

  it('reads an older api\'s single occupation as the list', () => {
    expect(confirmationOf('mother', { kind: 'not_working', occupation: 'retired' }))
      .toEqual({ member: 'mother', kind: 'not_working', occupations: ['retired'] })
  })

  it('a member the details do not list carries no occupations', () => {
    expect(confirmationOf('guardian', { kind: 'not_listed' })).toEqual({ member: 'guardian', kind: 'not_listed', occupations: [] })
  })
})

describe('conflictOccupations', () => {
  it('is empty when nothing is named', () => {
    expect(conflictOccupations({})).toEqual([])
  })
})
