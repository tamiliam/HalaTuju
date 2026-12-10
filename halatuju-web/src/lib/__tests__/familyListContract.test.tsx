/**
 * @jest-environment jsdom
 *
 * Family list P3, the STORY door and the shared roster screen: payload contract
 * (name key, stored finished count, moved-out kept / cleared / capped) and the steppers.
 */
import { useState } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import FamilyRosterFields, { type FamilyRosterForm } from '@/components/FamilyRosterFields'
import { buildDetailsPayload, emptyDetailsForm, applicationToDetailsForm, type DetailsFormState } from '@/lib/scholarshipDetails'
import { cleanOtherMembers, memberNameMissing, siblingSplitPayload } from '@/lib/familyRoster'
import type { ScholarshipApplication } from '@/lib/api'

const t = (k: string) => k.replace('scholarship.nextSteps.story.cardA.', '')
type P = Record<string, unknown>

describe('Story save payload', () => {
  it('sends finished as null (never 0) on an untouched old row, and moved-out null with it', () => {
    const p = buildDetailsPayload(emptyDetailsForm()) as P
    expect(p).toHaveProperty('siblings_finished_tertiary', null)
    expect(p).toHaveProperty('siblings_finished_away', null)
  })
  it('sends the stored finished number and the stored moved-out count', () => {
    const f = { ...emptyDetailsForm(), siblingsFinishedTertiary: 3, siblingsFinishedAway: 1 }
    const p = buildDetailsPayload(f) as P
    expect(p.siblings_finished_tertiary).toBe(3)
    expect(p.siblings_finished_away).toBe(1)
  })
  it('moved-out is cleared with finished (0 gives 0, null gives null) and never above finished', () => {
    expect(siblingSplitPayload(0, 5)).toEqual({ siblings_finished_tertiary: 0, siblings_finished_away: 0 })
    expect(siblingSplitPayload(null, 5)).toEqual({ siblings_finished_tertiary: null, siblings_finished_away: null })
    expect(siblingSplitPayload(2, 9)).toEqual({ siblings_finished_tertiary: 2, siblings_finished_away: 2 })
    expect(siblingSplitPayload(2, null)).toEqual({ siblings_finished_tertiary: 2, siblings_finished_away: 0 })
  })
  it('every member goes out with a name key, trimmed, empty when blank; an old member has none flagged', () => {
    const out = cleanOtherMembers([
      { role: 'brother', occupation: 'gov' }, { role: 'sister', occupation: 'gov', name: '  Sample Name A ' },
    ])
    expect(out).toEqual([{ role: 'brother', occupation: 'gov', name: '' }, { role: 'sister', occupation: 'gov', name: 'Sample Name A' }])
    expect(memberNameMissing({ role: 'brother', occupation: 'gov' })).toBe(false)
    expect(memberNameMissing({ role: 'brother', occupation: 'gov', name: ' ' })).toBe(true)
  })
  it('opening an old row reads null, not 0 (nothing is written by opening)', () => {
    const f = applicationToDetailsForm({ siblings_in_tertiary: 1 } as unknown as ScholarshipApplication)
    expect(f.siblingsFinishedTertiary).toBeNull()
    expect(f.siblingsFinishedAway).toBeNull()
    expect(buildDetailsPayload(f)).toHaveProperty('siblings_finished_tertiary', null)
  })
})

function Harness({ start, onForm }: { start: Partial<DetailsFormState>; onForm: (f: DetailsFormState) => void }) {
  const [form, setForm] = useState<DetailsFormState>({ ...emptyDetailsForm(), ...start })
  // Functional updates, exactly as the two real callers do (two updates in one click must both land).
  const set = (fn: (prev: DetailsFormState) => DetailsFormState) =>
    setForm((prev) => { const next = fn(prev); onForm(next); return next })
  return (
    <FamilyRosterFields form={form} t={t}
      onUpdate={(k, v) => set((f) => ({ ...f, [k]: v } as DetailsFormState))}
      onUpdateMember={(i, patch) => set((f) => ({ ...f, otherFamilyMembers: f.otherFamilyMembers.map((m, j) => (j === i ? { ...m, ...patch } : m)) }))}
      onAddMember={() => set((f) => ({ ...f, otherFamilyMembers: [...f.otherFamilyMembers, { role: 'brother', occupation: '', name: '' }] }))}
      onRemoveMember={() => {}} />
  )
}
const last = { current: null as DetailsFormState | null }
const mount = (start: Partial<DetailsFormState> = {}) => { last.current = null; render(<Harness start={start} onForm={(f) => { last.current = f }} />) }
const click = (name: string) => fireEvent.click(screen.getByLabelText(name))
const payload = () => buildDetailsPayload(last.current as DetailsFormState) as P

describe('Finished stepper on an old row (finished stored as null)', () => {
  it('(a) open and change another field: nothing written, the save sends null', () => {
    mount({ siblingsInTertiary: 1 })
    expect(last.current).toBeNull()                      // opening wrote nothing
    expect(screen.getByLabelText('siblingsTertiaryFinished -').parentElement?.textContent).toContain('0')
    click('siblingsSchool +')                            // another field
    expect(payload()).toMatchObject({ siblings_finished_tertiary: null, siblings_finished_away: null })
  })
  it('(b) changing only "now in college" sends finished = 0', () => {
    mount({ siblingsInTertiary: 1 })
    click('siblingsTertiaryNow +')
    expect(payload()).toMatchObject({ siblings_in_tertiary: 2, siblings_finished_tertiary: 0, siblings_finished_away: 0 })
  })
  it('(c) changing finished to 2 sends 2', () => {
    mount()
    click('siblingsTertiaryFinished +'); click('siblingsTertiaryFinished +')
    expect(payload()).toMatchObject({ siblings_finished_tertiary: 2 })
  })
  it('(d) a stored number is sent as it is', () => {
    mount({ siblingsFinishedTertiary: 4, siblingsFinishedAway: 1 })
    click('siblingsSchool +')
    expect(payload()).toMatchObject({ siblings_finished_tertiary: 4, siblings_finished_away: 1 })
  })
})

describe('moved-out follow-up', () => {
  it('is hidden while finished is 0 or unanswered, and shown above 0', () => {
    mount()
    expect(screen.queryByText('siblingsFinishedAway')).toBeNull()
    click('siblingsTertiaryFinished +')
    expect(screen.getByText('siblingsFinishedAway')).toBeTruthy()
    expect(screen.getByText('siblingsAwayTip')).toBeTruthy()
  })
  it('cannot go above the finished count (the + is switched off)', () => {
    mount({ siblingsFinishedTertiary: 1, siblingsFinishedAway: 0 })
    click('siblingsFinishedAway +')
    expect((screen.getByLabelText('siblingsFinishedAway +') as HTMLButtonElement).disabled).toBe(true)
    expect(last.current?.siblingsFinishedAway).toBe(1)
  })
  it('is lowered when finished drops below it', () => {
    mount({ siblingsFinishedTertiary: 3, siblingsFinishedAway: 3 })
    click('siblingsTertiaryFinished -')
    expect(last.current).toMatchObject({ siblingsFinishedTertiary: 2, siblingsFinishedAway: 2 })
  })
  it('steppers have a 44 px phone tap area', () => {
    mount()
    expect(screen.getByLabelText('siblingsSchool +').className).toContain('max-md:min-h-11')
    expect(screen.getByLabelText('siblingsSchool +').className).toContain('max-md:min-w-11')
  })
})

describe('member name input', () => {
  it('asks for a name on a new member, flags it when blank and keeps what is typed', () => {
    mount({ otherFamilyMembers: [{ role: 'brother', occupation: 'gov', name: '' }] })
    expect(screen.getByText('memberNameRequired')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('memberName'), { target: { value: 'Sample Name B' } })
    expect(last.current?.otherFamilyMembers[0].name).toBe('Sample Name B')
    expect(screen.queryByText('memberNameRequired')).toBeNull()
  })
  it('does not flag an old member saved before names were asked', () => {
    mount({ otherFamilyMembers: [{ role: 'brother', occupation: 'gov' }] })
    expect(screen.queryByText('memberNameRequired')).toBeNull()
  })
  it('shows the (i) tip beside + Add', () => {
    mount()
    expect(screen.getByLabelText('addMemberTip')).toBeTruthy()
  })
})
