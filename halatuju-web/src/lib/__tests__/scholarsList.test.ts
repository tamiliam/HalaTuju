/**
 * `lib/scholarsList` — the Scholars list's URL filters (S6e part 1b-list). Pinned from the harm: a tile's or a
 * card's link must open the list with the SAME filter the server counted, and a filter the viewer may not use
 * (a mentor's Status / Mentor, a non-mentoring admin's Mentoring) must never reach the server or draw a chip.
 */
import {
  NO_FILTERS, activeCount, allowedFilters, daysLate, dmy, listHref, monthYear, queryFor, readFilters, sortKeys, writeFilters,
} from '@/lib/scholarsList'

const ADMIN = { asMentor: false, seesMentors: true }
const MENTOR = { asMentor: true, seesMentors: true }
const PLAIN = { asMentor: false, seesMentors: false }

describe('readFilters / writeFilters', () => {
  it('reads every served tile and card filter', () => {
    expect(readFilters('?substate=probation')).toMatchObject({ status: 'probation' })
    expect(readFilters('?on_hold=1')).toMatchObject({ status: 'on_hold' })
    expect(readFilters('?substate=ready_to_close')).toMatchObject({ status: 'ready_to_close' })
    expect(readFilters('?standing=below_minimum')).toMatchObject({ standing: 'below_minimum' })
    expect(readFilters('?mentoring=asked_for_help&mentor=007&intake=2025&rhythm=not_met'))
      .toEqual({ ...NO_FILTERS, mentoring: 'asked_for_help', mentor: '7', intake: '2025', rhythm: 'not_met' })
  })

  it('ignores words the server does not know', () => {
    expect(readFilters('?substate=bogus&standing=x&mentoring=y&mentor=abc&intake=20x5&rhythm=z')).toEqual(NO_FILTERS)
  })

  it('writes them back, keeping other params and leaving defaults out', () => {
    expect(writeFilters('?programme=flag', { ...NO_FILTERS, status: 'closed', rhythm: 'meeting_due' }))
      .toBe('programme=flag&closed=1&rhythm=meeting_due')
    expect(writeFilters('?on_hold=1&standing=failing', NO_FILTERS)).toBe('')
  })
})

describe('what a viewer may use', () => {
  const all = { status: 'probation' as const, standing: 'failing', mentoring: 'no_mentor', mentor: '7', intake: '2025', rhythm: 'meeting_due' }
  it('a mentor loses Status, Mentor and every Mentoring value but asked_for_help', () => {
    expect(allowedFilters(all, MENTOR)).toEqual({ ...all, status: '', mentoring: '', mentor: '' })
    expect(allowedFilters({ ...all, mentoring: 'asked_for_help' }, MENTOR).mentoring).toBe('asked_for_help')
  })
  it('an admin without the Mentoring door loses Mentoring, Mentor and rhythm', () => {
    expect(allowedFilters(all, PLAIN)).toEqual({ ...all, mentoring: '', mentor: '', rhythm: '' })
  })
  it('an admin who sees mentors keeps everything', () => expect(allowedFilters(all, ADMIN)).toEqual(all))
  it('only a viewer who sees mentoring may sort by Last met', () => {
    expect(sortKeys(PLAIN)).not.toContain('met')
    expect(sortKeys(MENTOR)).toContain('met')
    // S6e 1c (e): the Status sort only where the server serves a status (scope 'all').
    expect(sortKeys(ADMIN)).toContain('status')
    expect(sortKeys(MENTOR)).not.toContain('status')
  })
  it('S6e 1c: the mentor path keeps its own ?mentor= and the rhythm with it, never the rhythm alone', () => {
    const own = { ...PLAIN, mentorsNow: true }
    expect(allowedFilters(all, own)).toEqual({ ...all, mentoring: '' })
    expect(allowedFilters({ ...all, mentor: '' }, own).rhythm).toBe('')
  })
})

describe('queryFor / activeCount', () => {
  it('maps the status dropdown to the server flags', () => {
    expect(queryFor({ ...NO_FILTERS, status: 'closed' })).toMatchObject({ closed: true, on_hold: false, substate: '' })
    expect(queryFor({ ...NO_FILTERS, status: 'on_hold' })).toMatchObject({ closed: false, on_hold: true, substate: '' })
    expect(queryFor({ ...NO_FILTERS, status: 'probation' })).toMatchObject({ closed: false, on_hold: false, substate: 'probation' })
    expect(activeCount({ ...NO_FILTERS, status: 'closed', intake: '2025' })).toBe(2)
  })
})

describe('listHref', () => {
  it('carries the served filter exactly, programme and intake included', () => {
    expect(listHref({ substate: 'probation', programme: 'flag', intake: 2025 })).toBe('/admin/scholars?substate=probation&programme=flag&intake=2025')
    expect(listHref({})).toBe('/admin/scholars')
    expect(listHref(undefined)).toBe('/admin/scholars')
  })
})

describe('dates (DD-MM-YYYY)', () => {
  it('formats by hand, no timezone shift', () => {
    expect(dmy('2026-12-15')).toBe('15-12-2026')
    expect(dmy('2026-07-12T23:30:00Z')).toBe('12-07-2026')
    expect(dmy(null)).toBe('')
    expect(monthYear('2025-03')).toBe('03-2025')
    expect(daysLate('2026-12-01', new Date(2026, 11, 11))).toBe(10)
    expect(daysLate('2027-01-01', new Date(2026, 11, 11))).toBe(0)
  })
})
