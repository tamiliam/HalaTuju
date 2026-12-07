/**
 * @jest-environment jsdom
 *
 * The decision-mail strip and the two cool-off strips, moved whole from the old header.
 */
import { fireEvent, render, screen } from '@testing-library/react'

import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { HeaderBanners } from './HeaderBanners'
import type { T } from './shared'

const t = ((k: string) => k) as unknown as T
const mk = (extra: Record<string, unknown> = {}) => ({ id: 1, ...extra }) as unknown as AdminScholarshipDetail

function show(extra: Record<string, unknown>, o: Partial<{ busy: string; canWrite: boolean; canCancelDecline: boolean }> = {}) {
  const doCancelDecline = jest.fn()
  const doHoldAward = jest.fn()
  render(<HeaderBanners app={mk(extra)} t={t} busy={o.busy ?? ''} canWrite={o.canWrite ?? true}
    canCancelDecline={o.canCancelDecline ?? true} doCancelDecline={doCancelDecline} doHoldAward={doHoldAward} />)
  return { doCancelDecline, doHoldAward }
}

describe('HeaderBanners', () => {
  it('shows nothing for a plain case', () => {
    const { container } = render(<HeaderBanners app={mk()} t={t} busy="" canWrite canCancelDecline doCancelDecline={jest.fn()} doHoldAward={jest.fn()} />)
    expect(container.innerHTML).toBe('')
  })

  it('decision mail: the no-address and the unsent words', () => {
    show({ decision_mail: 'no_address' })
    expect(screen.getByTestId('decision-mail-banner').textContent).toBe('admin.scholarship.untold.noAddress')
  })

  it('decision mail: any other served value reads as unsent', () => {
    show({ decision_mail: 'failed' })
    expect(screen.getByTestId('decision-mail-banner').textContent).toBe('admin.scholarship.untold.unsent')
  })

  it('decline cool-off: the button shows for the served flag only, and fires', () => {
    const a = show({ decline_due_at: '2026-12-20T00:00:00Z' })
    fireEvent.click(screen.getByText('admin.scholarship.cooloff.cancelDecline'))
    expect(a.doCancelDecline).toHaveBeenCalledTimes(1)
  })

  it('decline cool-off: no button without the flag', () => {
    show({ decline_due_at: '2026-12-20T00:00:00Z' }, { canCancelDecline: false, canWrite: true })
    expect(screen.queryByText('admin.scholarship.cooloff.cancelDecline')).toBeNull()
    expect(screen.getByText(/cooloff.declineScheduled/)).toBeTruthy()
  })

  it('award cool-off: Hold needs write, and fires', () => {
    const a = show({ award_due_at: '2026-12-20T00:00:00Z' })
    fireEvent.click(screen.getByText('admin.scholarship.cooloff.holdAward'))
    expect(a.doHoldAward).toHaveBeenCalledTimes(1)
  })

  it('award cool-off: no Hold for a viewer who cannot write', () => {
    show({ award_due_at: '2026-12-20T00:00:00Z' }, { canWrite: false })
    expect(screen.queryByText('admin.scholarship.cooloff.holdAward')).toBeNull()
  })

  it('the button is disabled while busy and is 44 px on a phone', () => {
    show({ decline_due_at: '2026-12-20T00:00:00Z' }, { busy: 'cooloff' })
    const b = screen.getByRole('button') as HTMLButtonElement
    expect(b.disabled).toBe(true)
    expect(b.className).toContain('max-md:min-h-11')
  })
})
