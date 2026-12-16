/**
 * @jest-environment jsdom
 *
 * TD-065 (batch 20), item (5): the student's "Confirm & submit". `ScholarshipNextSteps.handleConfirm` is what the
 * read-back's Submit button runs: it POSTs `confirmScholarshipApplication(app.id, { token })` and, on success, hands
 * the updated application up through `onSubmitted`; on failure it prints `confirmError` and does not hand anything up.
 * The read-back is replaced by a stub whose one button is the Submit button, so these tests meet `handleConfirm`
 * through the real wiring (`onSubmit={handleConfirm}`). `t` echoes its key. Made-up fixtures only.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ScholarshipNextSteps from './ScholarshipNextSteps'
import { confirmScholarshipApplication } from '@/lib/api'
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
jest.mock('@/components/LazyActionCentre', () => () => null)
jest.mock('@/components/scholarship/LazyFamilyRosterFields', () => () => null)
jest.mock('@/components/ScholarshipReview', () => ({
  __esModule: true,
  default: (p: { onSubmit: () => void; submitError: string | null; submitting: boolean }) => (
    <div>
      <button type="button" onClick={p.onSubmit} disabled={p.submitting}>stub-submit</button>
      {p.submitError && <p>{p.submitError}</p>}
    </div>
  ),
}))

const confirm = confirmScholarshipApplication as jest.MockedFunction<typeof confirmScholarshipApplication>

const ready = {
  ...sandboxApplication, id: 321, status: 'shortlisted',
  completeness: { ...sandboxApplication.completeness, complete: true },
} as typeof sandboxApplication

beforeEach(() => {
  confirm.mockReset()
  window.scrollTo = jest.fn()
})

const openReview = () => {
  const onSubmitted = jest.fn()
  render(<ScholarshipNextSteps initialApp={ready} token="tok" onSubmitted={onSubmitted} />)
  fireEvent.click(screen.getByRole('button', { name: 'scholarship.nextSteps.reviewCta' }))
  return onSubmitted
}

describe('TD-065: the student Confirm & submit', () => {
  it('submit calls confirmScholarshipApplication with the application id and token, then hands the result up', async () => {
    const submitted = { ...ready, status: 'profile_complete' } as typeof sandboxApplication
    confirm.mockResolvedValueOnce(submitted as never)
    const onSubmitted = openReview()

    fireEvent.click(screen.getByRole('button', { name: 'stub-submit' }))

    await waitFor(() => expect(onSubmitted).toHaveBeenCalledTimes(1))
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(confirm).toHaveBeenCalledWith(321, { token: 'tok' })
    expect(onSubmitted).toHaveBeenCalledWith(submitted)
  })

  it('a refused confirm prints the confirm error and hands nothing up', async () => {
    confirm.mockRejectedValueOnce(new Error('boom'))
    const onSubmitted = openReview()

    fireEvent.click(screen.getByRole('button', { name: 'stub-submit' }))

    expect(await screen.findByText('scholarship.nextSteps.confirmError')).toBeTruthy()
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(onSubmitted).not.toHaveBeenCalled()
  })

  it('with no token nothing is sent', async () => {
    const onSubmitted = jest.fn()
    render(<ScholarshipNextSteps initialApp={ready} token={null as unknown as string} onSubmitted={onSubmitted} />)
    fireEvent.click(screen.getByRole('button', { name: 'scholarship.nextSteps.reviewCta' }))
    fireEvent.click(screen.getByRole('button', { name: 'stub-submit' }))
    await new Promise((r) => setTimeout(r, 0))
    expect(confirm).not.toHaveBeenCalled()
    expect(onSubmitted).not.toHaveBeenCalled()
  })
})

describe('TD-1041: the reason a Submit was refused', () => {
  const refuse = async (err: Error) => {
    confirm.mockRejectedValueOnce(err)
    const onSubmitted = openReview()
    fireEvent.click(screen.getByRole('button', { name: 'stub-submit' }))
    return onSubmitted
  }
  const coded = (bodyCode: string, code = 'Some human sentence') =>
    Object.assign(new Error('refused'), { bodyCode, code, status: 400 })

  it('round_finished shows the round-finished sentence', async () => {
    const onSubmitted = await refuse(coded('round_finished'))
    expect(await screen.findByText('scholarship.nextSteps.confirmRoundFinished')).toBeTruthy()
    expect(onSubmitted).not.toHaveBeenCalled()
  })

  it('incomplete_profile shows the incomplete sentence', async () => {
    await refuse(coded('incomplete_profile'))
    expect(await screen.findByText('scholarship.nextSteps.confirmIncomplete')).toBeTruthy()
  })

  it('an unknown code shows the general sentence', async () => {
    await refuse(coded('something_new'))
    expect(await screen.findByText('scholarship.nextSteps.confirmError')).toBeTruthy()
  })
})
