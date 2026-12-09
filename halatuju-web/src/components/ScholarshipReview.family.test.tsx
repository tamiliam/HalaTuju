/**
 * @jest-environment jsdom
 *
 * Family list P5: the student's read-back shows the sibling split and the worked-out earner list
 * (from "Your story"), as the Documents tab and the officer view do. Old applications keep the
 * single sibling total and the role list. `t` echoes its key; names are invented.
 */
import { render, screen, waitFor } from '@testing-library/react'

import ScholarshipReview from './ScholarshipReview'
import { sandboxApplication, sandboxProfileSpm } from '@/sandbox/fixtures/scholarship'
import type { ScholarshipApplication, StudentProfile } from '@/lib/api'
import * as api from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  listDocuments: jest.fn(),
  getConsentStatus: jest.fn(),
}))
const mockApi = api as jest.Mocked<typeof api>
const CA = 'scholarship.nextSteps.story.cardA'

async function review(extra: Record<string, unknown>) {
  mockApi.listDocuments.mockResolvedValue({ documents: [] })
  mockApi.getConsentStatus.mockResolvedValue({ is_minor: false, consents: [] } as unknown as api.ConsentStatus)
  render(
    <ScholarshipReview
      app={{ ...sandboxApplication, income_route: 'salary', ...extra } as unknown as ScholarshipApplication}
      profile={sandboxProfileSpm as unknown as StudentProfile}
      token="sandbox-token" onEdit={jest.fn()} onBack={jest.fn()} onSubmit={jest.fn()}
      submitting={false} submitError={null} canSubmit confirmed
      t={((k: string, p?: Record<string, string>) => (p ? `${k}${JSON.stringify(p)}` : k)) as never} lang="en" />)
  await waitFor(() => expect(mockApi.listDocuments).toHaveBeenCalled())
}

it('with the split served: school, college now, finished and moved out are shown, not one total', async () => {
  await review({ siblings_in_school: 2, siblings_in_tertiary: 1, siblings_finished_tertiary: 3, siblings_finished_away: 2 })
  expect(screen.getByText(`${CA}.siblingsSchool`)).toBeTruthy()
  expect(screen.getByText(`${CA}.siblingsTertiaryNow`)).toBeTruthy()
  expect(screen.getByText(`${CA}.siblingsTertiaryFinished`)).toBeTruthy()
  expect(screen.getByText(`${CA}.siblingsFinishedAway`).parentElement?.textContent).toContain('2')
  expect(screen.queryByText('scholarship.summary.field.siblings')).toBeNull()
})

it('an old application (split null) keeps the single total', async () => {
  await review({ siblings_in_school: 2, siblings_in_tertiary: 1, siblings_finished_tertiary: null, siblings_finished_away: null })
  expect(screen.getByText('scholarship.summary.field.siblings').parentElement?.textContent).toContain('3')
  expect(screen.queryByText(`${CA}.siblingsFinishedAway`)).toBeNull()
})

it('the salary route lists the served earner list (role and name); a retired member is an earner too (owner ruling 8 Dec)', async () => {
  await review({ income_working_members: ['father'], household_earners: [
    { role: 'father', name: 'Sample Name A', kind: 'work' },
    { role: 'mother', name: 'Sample Name B', kind: 'pension' },
    { role: 'brother', name: 'Sample Name C', kind: 'work' },
  ] })
  const value = screen.getByText('scholarship.summary.field.workingMembers').parentElement?.textContent || ''
  expect(value).toContain(`${CA}.father · Sample Name A`)
  expect(value).toContain(`${CA}.role.brother · Sample Name C`)
  expect(value).toContain(`${CA}.mother · Sample Name B (${CA}.prof.retired_pension)`)
  expect(value).not.toContain(`Sample Name A (${CA}.prof.retired_pension)`)   // only the retired member carries the word
})

it('no served earner list (older api): the working roles are read as before', async () => {
  await review({ income_working_members: ['father'], household_earners: null })
  expect(screen.getByText('scholarship.summary.field.workingMembers').parentElement?.textContent)
    .toContain('scholarship.docs.income.wizard.member.father')
})
