/** Data Safety S2 (F16): the /profile Save sends only what changed, and names deliberate blanks. */
import { EMPTY_FAMILY, EMPTY_PATHWAY } from '@/components/profile/profileFields'
import { buildProfilePayload, changedPayload, isBlank, type ProfileValues } from './profilePayload'

const BASE: ProfileValues = {
  name: 'TEST STUDENT', gender: 'female', nationality: 'malaysian', bumiputera: false, state: 'Selangor',
  address: '1 Jalan Contoh', postalCode: '43000', city: 'Kajang', email: '', householdIncome: '2000',
  householdSize: '5', colorblind: false, disability: false, angkaGiliran: '', school: 'SMK CONTOH',
  preUStudiedAt: '', contactEmail: 'sample@example.com', contactPhone: '0123456789', whatsappOptIn: true,
  family: { ...EMPTY_FAMILY, fatherName: 'SAMPLE A', fatherOccupation: 'factory' },
  pathwayForm: { ...EMPTY_PATHWAY, uncertaintyNote: 'Unsure' },
}
const OPTS = { nameEditable: true, application: false }
const diff = (edit: Partial<ProfileValues>) =>
  changedPayload(buildProfilePayload({ ...BASE, ...edit }, OPTS), buildProfilePayload(BASE, OPTS))

test('nothing changed sends nothing', () => {
  expect(diff({})).toEqual({})
})

test('one changed field is sent alone, with no clear', () => {
  expect(diff({ city: 'Bangi' })).toEqual({ city: 'Bangi' })
})

test('a field emptied on purpose is sent and named in clear_fields', () => {
  expect(diff({ contactEmail: '' })).toEqual({ contact_email: '', clear_fields: ['contact_email'] })
})

test('the family list travels whole when one of its fields changed', () => {
  const out = diff({ family: { ...BASE.family, motherName: 'SAMPLE B' } })
  expect(out).toMatchObject({ mother_name: 'SAMPLE B', father_name: 'SAMPLE A', father_occupation: 'factory' })
  expect(out).not.toHaveProperty('city')
  expect(out).not.toHaveProperty('clear_fields')
})

test('the pathway travels whole, and an emptied note is named', () => {
  const out = diff({ pathwayForm: { ...BASE.pathwayForm, uncertaintyNote: '' } })
  expect(out).toMatchObject({ uncertainty_note: '', pathway_certainty: '', clear_fields: ['uncertainty_note'] })
})

test('isBlank matches the server: 0 and false are answers', () => {
  for (const v of [null, undefined, '', '  ', [], {}]) expect(isBlank(v)).toBe(true)
  for (const v of [0, false, 'x', [1], { a: 1 }]) expect(isBlank(v)).toBe(false)
})

test('the builder keeps the snake shape and trims a parent\'s other job', () => {
  const p = buildProfilePayload({ ...BASE, family: { ...BASE.family, fatherOccupation: 'other',
    fatherOccupationOther: ' Driver ' }, pathwayForm: { ...EMPTY_PATHWAY, pathwayCertainty: 'sure',
    chosenPathway: 'degree', preUTrack: 'x' } }, OPTS)
  expect(p).toMatchObject({ father_occupation_other: 'Driver', household_size: 5, household_income: 2000,
    pathway_certainty: 'sure', chosen_pathway: 'degree', pre_u_track: 'x', pathways_considered: [] })
  expect(p).not.toHaveProperty('nric')
})
