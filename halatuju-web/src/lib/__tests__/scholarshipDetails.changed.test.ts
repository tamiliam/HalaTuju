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
// Review round 2: every story save carries the write-only family marker; `diff` shows the rest.
const sent = (edit: Partial<DetailsFormState>) =>
  changedDetailsPayload(buildDetailsPayload({ ...saved, ...edit }), buildDetailsPayload(saved))
const diff = (edit: Partial<DetailsFormState>) => {
  const { family_split_client: marker, ...rest } = sent(edit)
  expect(marker).toBe(true)
  return rest
}

it('an untouched form sends nothing, so an old tab never resends its answers', () => {
  expect(diff({})).toEqual({})
})

it('a story field she empties is sent blank and named in clear_fields; nothing else is sent', () => {
  expect(diff({ familyContext: '' })).toEqual({ family_context: '', clear_fields: ['family_context'] })
})

it('a changed answer is sent alone, with no clear', () => {
  expect(diff({ aspirations: 'To heal' })).toEqual({ aspirations: 'To heal' })
})

it('inside the roster only the changed key travels, so an old tab cannot resend the rest', () => {
  expect(diff({ motherName: 'SAMPLE MOTHER B' })).toEqual({ mother_name: 'SAMPLE MOTHER B' })
})

// Review round 2: the write-only marker tells a version 2 application this is the new page, so an added
// tertiary count is saved, not dropped as an old page's echo. The story page is always the new client.
it('every story save carries the new-client marker, a roster save and a story-only save alike', () => {
  expect(sent({ siblingsInTertiary: 2 })).toEqual({ siblings_in_tertiary: 2, family_split_client: true })
  expect(sent({ aspirations: 'To heal' })).toEqual({ aspirations: 'To heal', family_split_client: true })
  expect(sent({})).toEqual({ family_split_client: true })
})

it('the sibling split travels as a pair (the server reads them together)', () => {
  expect(diff({ siblingsFinishedTertiary: 2, siblingsFinishedAway: 0 }))
    .toEqual({ siblings_finished_tertiary: 2, siblings_finished_away: 0 })
})

it('an emptied funding note is named by its own key', () => {
  expect(diff({ fundingNote: '' })).toEqual({
    funding_need: { categories: ['fees'], funding_note: '', programme_months: 24 },
    clear_fields: ['funding_note'],
  })
})
