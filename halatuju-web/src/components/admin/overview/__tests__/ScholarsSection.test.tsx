/**
 * @jest-environment jsdom
 *
 * The Overview's Scholars section (S6e part 1b-list). Pinned from the harm: a tile opens the Scholars list with
 * EXACTLY the filter the server served for it (so the number and the list agree); Mentoring tiles are drawn only
 * when served; and a payload without `scholars` draws nothing (the section's presence is the permission).
 */
import { render, screen } from '@testing-library/react'
import { ScholarsSection } from '../ScholarsSection'
import { SECTION_RENDERERS } from '../OverviewSections'
import type { OverviewScholarTile, ProgrammeOverview } from '@/lib/admin-api'

const t = (k: string, p?: Record<string, string>) => (p ? `${k}|${JSON.stringify(p)}` : k)
const data = (scholars?: ProgrammeOverview['scholars']) => ({ scholars } as ProgrammeOverview)

const ROW1: OverviewScholarTile[] = [
  { key: 'in_programme', count: 65, filter: {} },
  { key: 'probation', count: 5, filter: { substate: 'probation', programme: 'flag', intake: 2025 } },
  { key: 'on_hold', count: 1, filter: { on_hold: '1' } },
  { key: 'below_minimum', count: 3, filter: { standing: 'below_minimum' } },
  { key: 'results_overdue', count: 4, filter: { standing: 'results_overdue' } },
]
const href = (key: string) => screen.getByTestId(`scholar-tile-${key}`).getAttribute('href')

it('is registered as the scholars section', () => expect(SECTION_RENDERERS.scholars).toBe(ScholarsSection))

it('draws nothing when the server did not serve it', () => {
  const { container } = render(<ScholarsSection data={data(undefined)} t={t} />)
  expect(container.firstChild).toBeNull()
})

it('row 1: each tile links to the list with its served filter; no Mentoring row without the read', () => {
  render(<ScholarsSection data={data({ scholars: ROW1 })} t={t} />)
  expect(href('in_programme')).toBe('/admin/scholars')
  expect(href('probation')).toBe('/admin/scholars?substate=probation&programme=flag&intake=2025')
  expect(href('on_hold')).toBe('/admin/scholars?on_hold=1')
  expect(href('below_minimum')).toBe('/admin/scholars?standing=below_minimum')
  expect(href('results_overdue')).toBe('/admin/scholars?standing=results_overdue')
  expect(screen.getByTestId('scholar-tile-probation').textContent).toContain('5')
  expect(screen.getByTestId('scholar-tile-below_minimum').textContent).toContain('admin.programmeOverview.scholars.tiles.below_minimum')
  expect(screen.getAllByTestId('scholar-tiles')).toHaveLength(1)
})

it('row 2: Mentoring tiles when served, each with its filter; "not met" says the days, or "on time" when null', () => {
  const tiles: OverviewScholarTile[] = [
    { key: 'no_mentor', count: 58, filter: { mentoring: 'no_mentor' } },
    { key: 'asked_for_help', count: 22, filter: { mentoring: 'asked_for_help' } },
    { key: 'mentor_concerned', count: 1, filter: { mentoring: 'mentor_concerned' } },
    { key: 'not_met', count: 9, filter: { rhythm: 'not_met' } },
  ]
  const { unmount } = render(<ScholarsSection data={data({ scholars: ROW1, mentoring: { days: 45, tiles } })} t={t} />)
  expect(screen.getAllByTestId('scholar-tiles')).toHaveLength(2)
  expect(href('no_mentor')).toBe('/admin/scholars?mentoring=no_mentor')
  expect(href('asked_for_help')).toBe('/admin/scholars?mentoring=asked_for_help')
  expect(href('mentor_concerned')).toBe('/admin/scholars?mentoring=mentor_concerned')
  expect(href('not_met')).toBe('/admin/scholars?rhythm=not_met')
  expect(screen.getByTestId('scholar-tile-not_met').textContent).toContain('not_met_days|{"days":"45"}')
  unmount()
  render(<ScholarsSection data={data({ scholars: ROW1, mentoring: { days: null, tiles } })} t={t} />)
  expect(screen.getByTestId('scholar-tile-not_met').textContent).toContain('admin.programmeOverview.scholars.tiles.not_met')
  expect(screen.getByTestId('scholar-tile-not_met').textContent).not.toContain('days')
})
