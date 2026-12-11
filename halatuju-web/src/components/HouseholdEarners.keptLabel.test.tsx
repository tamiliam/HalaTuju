/**
 * @jest-environment jsdom
 *
 * Job-list split, review round 1 (F2 and F3). A plain retired member of a case sent before go-live
 * whose old earner tick was kept is served as kind 'pension' with `kept_label`: both the Documents
 * tab list and the read-back show the OLD words ("Retired / pensioner", copied from prof.retired
 * before the split), never the new "Retired, gets a pension". Everyone else keeps the new words.
 * Also pins the exact new message strings in all three languages. Names are invented.
 */
import { render, screen, waitFor, within } from '@testing-library/react'

import HouseholdEarners from './ScholarshipDocuments/HouseholdEarners'
import ScholarshipReview from './ScholarshipReview'
import type { HouseholdEarner } from '@/lib/api/application'
import { sandboxApplication, sandboxProfileSpm } from '@/sandbox/fixtures/scholarship'
import type { ScholarshipApplication, StudentProfile } from '@/lib/api'
import * as api from '@/lib/api'
import { interpolateMessage } from '@/lib/branding'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  listDocuments: jest.fn(),
  getConsentStatus: jest.fn(),
}))
const mockApi = api as jest.Mocked<typeof api>

const t = (key: string, params?: Record<string, string>): string => {
  const value = key.split('.').reduce<unknown>(
    (node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), en)
  return typeof value === 'string' ? interpolateMessage(value, params) : key
}

const EARNERS: HouseholdEarner[] = [
  { role: 'father', name: 'Sample Name A', kind: 'pension', kept_label: true },
  { role: 'mother', name: 'Sample Name B', kind: 'pension' },
  { role: 'brother', name: 'Sample Name C', kind: 'work' },
]
const OLD_WORDS = 'Retired / pensioner'
const NEW_WORDS = 'Retired, gets a pension'

describe('HouseholdEarners (Documents tab)', () => {
  it('a flag of false reads the new words, as no flag does', () => {
    render(<HouseholdEarners earners={[{ ...EARNERS[1], kept_label: false }]} fallbackRoles={[]} t={t} />)
    const pills = within(screen.getByTestId('household-earners')).getAllByRole('listitem').map((li) => li.textContent)
    expect(pills).toEqual([`Mother · Sample Name B (${NEW_WORDS})`])
  })


  it('a kept tick reads the old words; a new pension reads the new words; a worker reads none', () => {
    render(<HouseholdEarners earners={EARNERS} fallbackRoles={[]} t={t} />)
    const pills = within(screen.getByTestId('household-earners')).getAllByRole('listitem').map((li) => li.textContent)
    expect(pills).toEqual([
      `Father · Sample Name A (${OLD_WORDS})`,
      `Mother · Sample Name B (${NEW_WORDS})`,
      'Brother · Sample Name C',
    ])
  })
})

describe('ScholarshipReview (read-back)', () => {
  it('a kept tick reads the old words; a new pension reads the new words', async () => {
    mockApi.listDocuments.mockResolvedValue({ documents: [] })
    mockApi.getConsentStatus.mockResolvedValue({ is_minor: false, consents: [] } as unknown as api.ConsentStatus)
    render(
      <ScholarshipReview
        app={{ ...sandboxApplication, income_route: 'salary', income_working_members: ['father'],
               household_earners: EARNERS } as unknown as ScholarshipApplication}
        profile={sandboxProfileSpm as unknown as StudentProfile}
        token="sandbox-token" onEdit={jest.fn()} onBack={jest.fn()} onSubmit={jest.fn()}
        submitting={false} submitError={null} canSubmit confirmed t={t as never} lang="en" />)
    await waitFor(() => expect(mockApi.listDocuments).toHaveBeenCalled())
    const label = t('scholarship.summary.field.workingMembers')
    const value = screen.getByText(label).parentElement?.textContent || ''
    expect(value).toContain(`Sample Name A (${OLD_WORDS})`)
    expect(value).toContain(`Sample Name B (${NEW_WORDS})`)
    expect(value).not.toContain(`Sample Name A (${NEW_WORDS})`)
    expect(value).not.toContain(`Sample Name C (`)
  })
})

describe('the new message strings, exact in every language', () => {
  const card = (m: unknown) => (m as { scholarship: { nextSteps: { story: { cardA: Record<string, unknown> } } } })
    .scholarship.nextSteps.story.cardA
  const reason = (m: unknown) => (m as { admin: { scholarship: { docsDrawer: { notUsable: { reason: Record<string, string> } } } } })
    .admin.scholarship.docsDrawer.notUsable.reason

  it('earnerPensionKept is the old "retired" words, character for character', () => {
    expect(card(en).earnerPensionKept).toBe('Retired / pensioner')
    expect(card(ms).earnerPensionKept).toBe('Pesara')
    expect(card(ta).earnerPensionKept).toBe('ஓய்வுபெற்றவர் / ஓய்வூதியதாரர்')
  })

  it('the too_old reason reads exactly as the owner set it', () => {
    expect(reason(en).too_old).toBe('older than 12 months')
    expect(reason(ms).too_old).toBe('lebih lama daripada 12 bulan')
    expect(reason(ta).too_old).toBe('12 மாதங்களுக்கு மேல் பழையது')
  })
})
