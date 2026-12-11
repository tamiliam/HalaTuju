/**
 * Data Safety S2 (owner D2): the story page's Save sends only what the student changed since the saved
 * copy, and names an answer she emptied on purpose in `clear_fields` (the server clears only optional ones).
 */
import { buildDetailsPayload, changedDetailsPayload, emptyDetailsForm, type DetailsFormState } from '@/lib/scholarshipDetails'

const saved: DetailsFormState = {
  ...emptyDetailsForm(),
  fatherName: 'SAMPLE FATHER', fatherOccupation: 'farmer', motherName: 'SAMPLE MOTHER', motherOccupation: 'homemaker',
  familyContext: 'We live with our grandmother', aspirations: 'To teach', plans: 'Diploma first',
  fears: 'Fees', dailyLife: 'School and chores', fundingCategories: ['fees'], fundingNote: 'Bus fare too',
  programmeMonths: '24', address: '1 Sample Road', postalCode: '10000', city: 'Sample Town',
}
const diff = (edit: Partial<DetailsFormState>) =>
  changedDetailsPayload(buildDetailsPayload({ ...saved, ...edit }), buildDetailsPayload(saved))

it('an untouched form sends nothing, so an old tab never resends its answers', () => {
  expect(diff({})).toEqual({})
})

it('a story field she empties is sent blank and named in clear_fields; nothing else is sent', () => {
  expect(diff({ familyContext: '' })).toEqual({ family_context: '', clear_fields: ['family_context'] })
})

it('a changed answer is sent alone, with no clear', () => {
  expect(diff({ aspirations: 'To heal' })).toEqual({ aspirations: 'To heal' })
})

it('the family roster travels whole when one of its fields changed', () => {
  const out = diff({ motherName: 'SAMPLE MOTHER B' })
  expect(out).toMatchObject({ father_name: 'SAMPLE FATHER', mother_name: 'SAMPLE MOTHER B', siblings_in_school: 0 })
  expect(out).not.toHaveProperty('aspirations')
  expect(out).not.toHaveProperty('clear_fields')
})

it('an emptied funding note is named by its own key', () => {
  expect(diff({ fundingNote: '' })).toEqual({
    funding_need: { categories: ['fees'], funding_note: '', programme_months: 24 },
    clear_fields: ['funding_note'],
  })
})
