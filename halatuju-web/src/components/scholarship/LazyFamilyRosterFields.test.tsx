/**
 * @jest-environment jsdom
 *
 * The family list on the application's "Your story" step is its own chunk (family list gate fix,
 * 2026-12): one plain loading line first, then the REAL list, and it still works — the values the
 * student changes come back to the page, the +/- taps keep their 44 px area. The step reaches the
 * list ONLY through the wrapper, or its weight goes back into `/scholarship/application`'s first load.
 */
import { readFileSync } from 'fs'
import { join } from 'path'
import { useState } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import LazyFamilyRosterFields from './LazyFamilyRosterFields'
import { emptyDetailsForm, type DetailsFormState } from '@/lib/scholarshipDetails'

const mockT = { t: (k: string) => k.replace('scholarship.nextSteps.story.cardA.', ''), locale: 'en' }
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))

const seen = { current: null as DetailsFormState | null }

function Harness() {
  const [form, setForm] = useState<DetailsFormState>({ ...emptyDetailsForm(), fatherName: 'Sample Name A' })
  const set = (fn: (prev: DetailsFormState) => DetailsFormState) =>
    setForm((prev) => { const next = fn(prev); seen.current = next; return next })
  return (
    <LazyFamilyRosterFields form={form} t={mockT.t}
      onUpdate={(k, v) => set((f) => ({ ...f, [k]: v } as DetailsFormState))}
      onUpdateMember={(i, patch) => set((f) => ({ ...f, otherFamilyMembers: f.otherFamilyMembers.map((m, j) => (j === i ? { ...m, ...patch } : m)) }))}
      onAddMember={() => set((f) => ({ ...f, otherFamilyMembers: [...f.otherFamilyMembers, { role: 'brother', occupation: '', name: '' }] }))}
      onRemoveMember={(i) => set((f) => ({ ...f, otherFamilyMembers: f.otherFamilyMembers.filter((_, j) => j !== i) }))} />
  )
}

beforeEach(() => { seen.current = null })

it('shows one loading line first, then the real family list', async () => {
  render(<Harness />)
  expect(screen.getByText('common.loading')).toBeTruthy()
  expect(screen.queryByLabelText('siblingsSchool +')).toBeNull()
  expect(await screen.findByLabelText('siblingsSchool +')).toBeTruthy()
  expect(screen.queryByText('common.loading')).toBeNull()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('after the load the list carries the values it was given and the page gets the changes back', async () => {
  render(<Harness />)
  const plus = await screen.findByLabelText('siblingsSchool +')
  expect(screen.getByDisplayValue('Sample Name A')).toBeTruthy()
  fireEvent.click(plus)
  expect(seen.current?.siblingsInSchool).toBe(1)
  fireEvent.click(screen.getByLabelText('siblingsSchool -'))
  expect(seen.current?.siblingsInSchool).toBe(0)
})

it('adding and removing a member still reaches the page, and the taps keep their 44 px phone area', async () => {
  render(<Harness />)
  await screen.findByLabelText('siblingsSchool +')
  expect(screen.getByLabelText('siblingsSchool +').className).toContain('max-md:min-h-11')
  expect(screen.getByLabelText('siblingsSchool +').className).toContain('max-md:min-w-11')
  fireEvent.click(screen.getByRole('button', { name: /^\+ addMember$/ }))
  expect(seen.current?.otherFamilyMembers).toHaveLength(1)
  fireEvent.change(screen.getByLabelText('memberName'), { target: { value: 'Sample Name B' } })
  expect(seen.current?.otherFamilyMembers[0].name).toBe('Sample Name B')
  fireEvent.click(screen.getByLabelText('remove'))
  expect(seen.current?.otherFamilyMembers).toHaveLength(0)
})

it('the Story step reaches the family list only through the wrapper, which owns a literal import()', () => {
  const step = readFileSync(join(__dirname, '..', 'ScholarshipNextSteps.tsx'), 'utf8')
  expect(step).toContain("from '@/components/scholarship/LazyFamilyRosterFields'")
  expect(step).not.toMatch(/from '@\/components\/FamilyRosterFields'/)
  const lazy = readFileSync(join(__dirname, 'LazyFamilyRosterFields.tsx'), 'utf8')
  expect(lazy).toMatch(/import\((\/\* webpackChunkName: '[a-z]{2}' \*\/ )?'@\/components\/FamilyRosterFields'\)/)
})
