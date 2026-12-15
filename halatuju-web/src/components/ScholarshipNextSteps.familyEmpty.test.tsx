/**
 * @jest-environment jsdom
 *
 * TD-932: a student who empties the family list of a submitted application is refused by the API
 * (400 on `other_family_members`). The form now says why (`documentsTab.familyEmpty`) instead of the
 * generic save error, but only when what it sent really had no parent and no member. `t` echoes its
 * key. Every name below is invented.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ScholarshipNextSteps from './ScholarshipNextSteps'
import { updateScholarshipDetails } from '@/lib/api'
import { sandboxApplication } from '@/sandbox/fixtures/scholarship'

const mockT = { t: (k: string) => k, locale: 'en' }
jest.mock('@/lib/i18n', () => ({ useT: () => mockT }))
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }))
jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a>,
}))
jest.mock('@/lib/api')
jest.mock('@/lib/messagesDocuments', () => ({}))
jest.mock('@/components/scholarship/LazyScholarshipDocuments', () => () => null)
jest.mock('@/components/ScholarshipConsent', () => () => null)
jest.mock('@/components/ScholarshipReview', () => () => null)
jest.mock('@/components/LazyActionCentre', () => () => null)
jest.mock('@/components/scholarship/LazyFamilyRosterFields', () => () => null)

const update = updateScholarshipDetails as jest.MockedFunction<typeof updateScholarshipDetails>

const FAMILY_KEYS = { father_name: '', father_occupation: '', mother_name: '', mother_occupation: '', other_family_members: [] }
const base = {
  ...sandboxApplication, status: 'shortlisted',
  completeness: { ...sandboxApplication.completeness, quiz_done: true, details_done: false },
} as typeof sandboxApplication

function refuse(fieldErrors: unknown) {
  update.mockRejectedValueOnce(Object.assign(new Error('400'), { fieldErrors }))
}
async function save(app: typeof sandboxApplication) {
  const { container } = render(<ScholarshipNextSteps initialApp={app} token="tok" />)
  fireEvent.submit(container.querySelector('form') as HTMLFormElement)
  await waitFor(() => expect(update).toHaveBeenCalled())
}

beforeEach(() => update.mockReset())

describe('TD-932: the family-empty refusal', () => {
  it('an empty family list refused on other_family_members shows the family-empty message', async () => {
    refuse({ other_family_members: ['Your family details cannot be left empty.'] })
    await save({ ...base, ...FAMILY_KEYS } as typeof sandboxApplication)
    expect(await screen.findByText('documentsTab.familyEmpty')).toBeTruthy()
    expect(screen.queryByText('scholarship.nextSteps.saveError')).toBeNull()
  })

  it('another failure keeps the generic save error', async () => {
    refuse({ detail: 'boom' })
    await save({ ...base, ...FAMILY_KEYS } as typeof sandboxApplication)
    expect(await screen.findByText('scholarship.nextSteps.saveError')).toBeTruthy()
    expect(screen.queryByText('documentsTab.familyEmpty')).toBeNull()
  })

  it('a refusal on other_family_members while a parent or member is listed (the name rule) keeps the generic error', async () => {
    refuse({ other_family_members: ['Enter the name of each family member you add.'] })
    await save(base)   // the fixture lists both parents and members
    expect(await screen.findByText('scholarship.nextSteps.saveError')).toBeTruthy()
    expect(screen.queryByText('documentsTab.familyEmpty')).toBeNull()
  })

  it('a save that goes through shows neither message', async () => {
    update.mockResolvedValueOnce({ ...base } as never)
    await save(base)
    await waitFor(() => expect(screen.queryByText('scholarship.nextSteps.saveError')).toBeNull())
    expect(screen.queryByText('documentsTab.familyEmpty')).toBeNull()
  })
})
