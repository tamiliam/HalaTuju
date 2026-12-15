/**
 * @jest-environment jsdom
 *
 * TD-065 (batch 20), item (5), the student's side: the read-back's single "Submit application" button
 * hands the click to `onSubmit`, once, and shows the parent's refusal. (The parent, `ScholarshipNextSteps`,
 * is tested for what `onSubmit` does in `ScholarshipNextSteps.confirm.test.tsx`.) `t` echoes its key.
 * Made-up fixtures only.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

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

async function show(over: { onSubmit?: () => void; submitting?: boolean; submitError?: string | null } = {}) {
  mockApi.listDocuments.mockResolvedValue({ documents: [] })
  mockApi.getConsentStatus.mockResolvedValue({ is_minor: false, consents: [] } as unknown as api.ConsentStatus)
  const onSubmit = over.onSubmit ?? jest.fn()
  render(
    <ScholarshipReview
      app={sandboxApplication as ScholarshipApplication}
      profile={sandboxProfileSpm as unknown as StudentProfile}
      token="sandbox-token"
      onEdit={jest.fn()}
      onBack={jest.fn()}
      onSubmit={onSubmit}
      submitting={over.submitting ?? false}
      submitError={over.submitError ?? null}
      canSubmit
      confirmed={false}
      t={(k: string) => k}
      lang="en"
    />,
  )
  await waitFor(() => expect(mockApi.getConsentStatus).toHaveBeenCalled())
  return onSubmit
}

describe('TD-065: the read-back submit button', () => {
  it('a click calls onSubmit once', async () => {
    const onSubmit = await show()
    fireEvent.click(screen.getByRole('button', { name: 'scholarship.summary.submit' }))
    expect(onSubmit).toHaveBeenCalledTimes(1)
  })

  it('while submitting it says so and a second click does not call onSubmit again', async () => {
    const onSubmit = await show({ submitting: true })
    expect(screen.queryByRole('button', { name: 'scholarship.summary.submit' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'scholarship.summary.submitting' }))
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it("the parent's refusal is printed beside the button", async () => {
    await show({ submitError: 'Made-up refusal text.' })
    expect(screen.getByText('Made-up refusal text.')).toBeTruthy()
  })
})
