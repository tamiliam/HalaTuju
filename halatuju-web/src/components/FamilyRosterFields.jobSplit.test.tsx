/**
 * @jest-environment jsdom
 *
 * Job-list split (P6): the occupation select has two "not working" groups and 'other' as a plain
 * last option; one quiet hint for unemployed_recent; the reason/since panel for 'unemployed' only.
 */
import { render, screen } from '@testing-library/react'
import FamilyRosterFields, { type FamilyRosterForm } from '@/components/FamilyRosterFields'

const CA = 'scholarship.nextSteps.story.cardA'
const t = (k: string) => k
const base: FamilyRosterForm = {
  fatherName: 'Sample Name A', fatherOccupation: '', fatherOccupationOther: '',
  motherName: 'Sample Name B', motherOccupation: '', motherOccupationOther: '',
  otherFamilyMembers: [], siblingsInSchool: 0, siblingsInTertiary: 0,
  siblingsFinishedTertiary: 0, siblingsFinishedAway: 0,
}
const noop = () => {}
function show(over: Partial<FamilyRosterForm> = {}) {
  return render(
    <FamilyRosterFields form={{ ...base, ...over }} t={t} onUpdate={noop} onUpdateMember={noop}
      onAddMember={noop} onRemoveMember={noop} nonEarning={{}} onUpdateNonEarning={noop} />)
}
const HINT = `${CA}.recentUnemployedHint`

describe('the occupation select', () => {
  it('has the two new not-working groups, then Other as a group-less last option', () => {
    const { container } = show()
    const select = container.querySelectorAll('select')[0]
    const groups = Array.from(select.querySelectorAll('optgroup'))
    expect(groups.map((g) => g.getAttribute('label'))).toEqual([
      `${CA}.group.employed`, `${CA}.group.informal`,
      `${CA}.group.notWorkingIncome`, `${CA}.group.notWorkingNoIncome`,
    ])
    expect(Array.from(groups[2].querySelectorAll('option')).map((o) => o.value))
      .toEqual(['retired_pension', 'unable_allowance', 'unemployed_recent'])
    expect(Array.from(groups[3].querySelectorAll('option')).map((o) => o.value))
      .toEqual(['homemaker', 'retired', 'unemployed', 'unable', 'deceased', 'no_contact'])
    const last = select.lastElementChild as HTMLElement
    expect(last.tagName).toBe('OPTION')
    expect((last as HTMLOptionElement).value).toBe('other')
    expect(last.parentElement).toBe(select)
  })
})

describe('the recently-unemployed hint', () => {
  it('shows for a father with unemployed_recent', () => {
    show({ fatherOccupation: 'unemployed_recent' })
    expect(screen.getAllByText(HINT, { exact: false })).toHaveLength(1)
  })
  it('shows for an other member with unemployed_recent', () => {
    show({ otherFamilyMembers: [{ role: 'sister', occupation: 'unemployed_recent', name: 'Sample Name C' }] })
    expect(screen.getAllByText(HINT, { exact: false })).toHaveLength(1)
  })
  it.each(['unemployed', 'retired_pension', 'unable_allowance', 'retired', 'other', 'gov'])(
    'does not show for %s', (code) => {
      show({ motherOccupation: code })
      expect(screen.queryByText(HINT, { exact: false })).toBeNull()
    })
  it('shows without the nonEarning props too', () => {
    render(<FamilyRosterFields form={{ ...base, motherOccupation: 'unemployed_recent' }} t={t}
      onUpdate={noop} onUpdateMember={noop} onAddMember={noop} onRemoveMember={noop} />)
    expect(screen.getAllByText(HINT, { exact: false })).toHaveLength(1)
  })
})

describe('the unemployed reason / since panel', () => {
  const PANEL = `${CA}.unemployed.since`
  it('shows for unemployed only', () => {
    show({ fatherOccupation: 'unemployed' })
    expect(screen.getAllByText(PANEL)).toHaveLength(1)
  })
  it.each(['unemployed_recent', 'retired', 'unable', 'unable_allowance', 'retired_pension'])(
    'does not show for %s', (code) => {
      show({ fatherOccupation: code, otherFamilyMembers: [{ role: 'brother', occupation: code, name: 'Sample Name D' }] })
      expect(screen.queryByText(PANEL)).toBeNull()
    })
})
