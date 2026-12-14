/**
 * @jest-environment jsdom
 *
 * WHO SEES WHICH PANEL — the cockpit is one screen serving five kinds of officer, and the
 * difference between them is a permission, not a preference.
 *
 * Two controls carry real consequences and are asserted here:
 *
 *  * **The QC gate.** A second pair of eyes accepts or reopens a case awaiting QC. The gate is
 *    worth nothing if the person who recorded the verdict can also uphold it, so the panel is
 *    hidden from the reviewer who holds the case — including a `qc` or `org_admin` who happens
 *    to be that reviewer. The backend recorder guard refuses it too; this is the half a person
 *    can see.
 *  * **The org-admin reject.** Immediate and IRREVERSIBLE — no cool-off, so no Cancel banner to
 *    undo it. Its role gate is deliberately narrower than every other per-application write
 *    ("rejection is a super feature; the org admin is the super of the organisation"), and its
 *    stage gate is `ORG_REJECT_FROM` — one status. A card rendered outside either is not a
 *    cosmetic bug: it is a button that looks live and answers 400 or 403.
 */
import { act, fireEvent, screen, waitFor } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded, ASSIGNED_ADMIN_ID } from '@/test/renderCockpit'
import { buildApplicationDetail } from '@/test/adminApplicationDetail'

installCockpitConsoleGuard()

const loaded = async () => {
  const student = await cockpitLoaded()
  await act(async () => { await import('./view/QcPanel'); await new Promise((r) => setTimeout(r, 0)) })
  return student
}
const qcPanel = () => screen.queryByText('admin.scholarship.qcDecision.title')
const rejectCard = () => screen.queryByRole('button', { name: 'admin.scholarship.orgReject.start' })
/** Access S1: the panel reads the served `can_qc` (`views_admin.base.may_qc`, the QC door's own key) and the
 *  served `qc_refusal` — each stated here as the server sends it, never worked out from the role. */
const QC = { can_qc: true }
const QC_WRITER = { can_write: true, can_cancel_decline: true, can_tranche: true, can_qc: true }

// ── The QC gate ──────────────────────────────────────────────────────────────────────────────
describe('the QC decision panel at AWAITING QC', () => {
  it.each(['super', 'reviewer', 'org_admin'] as const)('%s may act as the second pair of eyes',
    async (role) => {
      renderCockpit({ role, writes: QC, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
      await loaded()
      expect(qcPanel()).toBeTruthy()
      expect(screen.getByRole('button', { name: 'admin.scholarship.qcDecision.accept' })).toBeTruthy()
      expect(screen.getByRole('button', { name: 'admin.scholarship.qcDecision.reopen' })).toBeTruthy()
    })

  it.each(['reviewer', 'admin', 'partner'] as const)('%s does not', async (role) => {
    renderCockpit({ role, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    expect(qcPanel()).toBeNull()
  })

  // #39 Sprint 3: the panel reads the SERVED answer, not the role — so a saved custom set moves it.
  // Access S1: that answer is `can_qc`, the key `_require_qc` reads, served beside the case.
  it('an admin GIVEN qc may act; a qc whose set lost it may not', async () => {
    const admin = renderCockpit({ role: 'admin', adminId: 43, permissions: ['see_all', 'qc'], writes: QC,
      stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    expect(qcPanel()).toBeTruthy()
    admin.unmount()
    renderCockpit({ role: 'reviewer', permissions: ['see_all'],
      stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    expect(qcPanel()).toBeNull()
  })

  it('an admin GIVEN qc still never QCs the case they hold', async () => {
    renderCockpit({ role: 'admin', adminId: ASSIGNED_ADMIN_ID, permissions: ['see_all', 'qc'], writes: QC,
      stage: 'awaiting_qc', build: { outcome: 'recommend', qc_refusal: 'self_qc_forbidden' } })
    await loaded()
    expect(qcPanel()).toBeNull()
    expect(screen.getByTestId('qc-refusal')).toBeTruthy()
  })

  it('⚠ HIDES IT FROM THE QC WHO REVIEWED THE CASE — a gate of one is no gate', async () => {
    // Two-person control. Signed in as a `qc` whose own admin id IS the assignee's.
    // The server's separation rule answers it (`qc_refusal`); the cockpit shows that answer.
    renderCockpit({
      role: 'reviewer', adminId: ASSIGNED_ADMIN_ID, writes: QC,
      stage: 'awaiting_qc', build: { outcome: 'recommend', qc_refusal: 'self_qc_forbidden' },
    })
    await loaded()
    expect(qcPanel()).toBeNull()
    expect(screen.getByTestId('qc-refusal')).toBeTruthy()
  })

  it('reads CONFIRM DECLINE, not Accept, when the verdict is a decline', async () => {
    // A decline at QC confirms a REJECTION, not a recommendation (owner 2026-07-19). The red
    // primary button is the whole difference between upholding a decline and awarding a bursary.
    renderCockpit({ role: 'reviewer', writes: QC_WRITER, stage: 'awaiting_qc', build: { outcome: 'decline' } })
    await loaded()
    expect(screen.getByRole('button',
      { name: 'admin.scholarship.qcDecision.confirmDecline' })).toBeTruthy()
    expect(screen.queryByRole('button',
      { name: 'admin.scholarship.qcDecision.accept' })).toBeNull()
    // …and the secondary path is reopen-ONLY: offering "reject" again here is redundant.
    expect(screen.getByRole('button',
      { name: 'admin.scholarship.qcDecision.reopenOnly' })).toBeTruthy()
  })

  it('is not offered before the case reaches QC, nor after', async () => {
    for (const stage of ['interviewing', 'recommended'] as const) {
      const view = renderCockpit({ role: 'reviewer', writes: QC, stage })
      await loaded()
      expect(qcPanel()).toBeNull()
      view.unmount()
    }
  })

  it('accepting sends the QC decision, with no comment attached', async () => {
    const { api } = renderCockpit({ role: 'reviewer', writes: QC_WRITER, stage: 'awaiting_qc',
                                    build: { outcome: 'recommend' } })
    await loaded()
    api.recordQcDecision.mockResolvedValue(buildApplicationDetail('recommended'))
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.qcDecision.accept' }))
    expect(api.recordQcDecision).toHaveBeenCalledWith(
      7, { decision: 'accept', comments: undefined, override_reason: undefined },
      { token: 'test-token' })
    // The success state: the gate has closed behind them and the QC is now NAMED on the case.
    expect(await screen.findByText(/Test Quality Officer 02/)).toBeTruthy()
    expect(qcPanel()).toBeNull()
  })

  it('reopening refuses to send until the gaps are written down', async () => {
    // The comment is emailed to the reviewer and is the only thing telling her what to fix.
    const { api } = renderCockpit({ role: 'reviewer', writes: QC_WRITER, stage: 'awaiting_qc',
                                    build: { outcome: 'recommend' } })
    await loaded()
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.qcDecision.reopen' }))
    const confirm = screen.getByRole('button',
      { name: 'admin.scholarship.qcDecision.reopenConfirm' }) as HTMLButtonElement
    expect(confirm.disabled).toBe(true)
    fireEvent.click(confirm)
    expect(api.recordQcDecision).not.toHaveBeenCalled()

    fireEvent.change(
      screen.getByPlaceholderText('admin.scholarship.qcDecision.commentsPlaceholder'),
      { target: { value: 'The offer letter is not the final one.' } })
    api.recordQcDecision.mockResolvedValue(
      buildApplicationDetail('interviewing', { status: 'interviewing' }))
    fireEvent.click(screen.getByRole('button',
      { name: 'admin.scholarship.qcDecision.reopenConfirm' }))
    expect(api.recordQcDecision).toHaveBeenCalledWith(
      7, { decision: 'reopen', comments: 'The offer letter is not the final one.',
           override_reason: undefined },
      { token: 'test-token' })
    // The case has gone back to the reviewer, so the gate is no longer this officer's to hold.
    await waitFor(() => expect(qcPanel()).toBeNull())
  })
})

// ── The org-admin reject ─────────────────────────────────────────────────────────────────────
describe('rejecting a stuck applicant outright', () => {
  it.each(['org_admin', 'super'] as const)('%s is offered it at shortlisted', async (role) => {
    renderCockpit({ role, stage: 'shortlisted' })
    await loaded()
    expect(rejectCard()).toBeTruthy()
  })

  it.each(['reviewer', 'admin'] as const)('%s is not', async (role) => {
    renderCockpit({ role, stage: 'shortlisted' })
    await loaded()
    expect(rejectCard()).toBeNull()
  })

  it.each(['profile_complete', 'interviewing', 'recommended'] as const)(
    'is not offered at %s — ORG_REJECT_FROM is one status', async (stage) => {
      // KEEP IN SYNC with `services.ORG_REJECT_FROM`. Anywhere else the endpoint answers 400.
      renderCockpit({ role: 'org_admin', stage })
      await loaded()
      expect(rejectCard()).toBeNull()
    })

  it('⚠ TAKES THREE DELIBERATE STEPS, and the reason is mandatory at the second', async () => {
    // Unlike every other decline this one is IMMEDIATE and IRREVERSIBLE: there is no cool-off
    // and therefore no Cancel banner to undo it. The confirm step IS the safety net, so it is
    // in-page rather than a `window.confirm` the browser can suppress.
    const { api } = renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted' })
    await loaded()

    // 1 — idle → form
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.start' }))
    const submit = () => screen.getByRole('button',
      { name: 'admin.scholarship.orgReject.submit' }) as HTMLButtonElement
    expect(submit().disabled).toBe(true)

    // 2 — the written reason. It is never emailed, so this screen is its whole audit surface.
    fireEvent.change(screen.getByLabelText('admin.scholarship.orgReject.whyLabel'),
                     { target: { value: 'No documents after four reminders.' } })
    expect(submit().disabled).toBe(false)
    fireEvent.click(submit())

    // 3 — the confirm step, which must SAY what is about to happen before it happens
    expect(screen.getByText('admin.scholarship.orgReject.confirmTitle')).toBeTruthy()
    expect(api.orgRejectApplication).not.toHaveBeenCalled()

    api.orgRejectApplication.mockResolvedValue(buildApplicationDetail('shortlisted', {
      status: 'rejected', rejection_category: 'incomplete',
      rejection_comments: 'No documents after four reminders.',
      rejected_by_name: 'Test Officer 04', rejected_at: '2026-06-01T09:00:00.000Z',
    }))
    fireEvent.click(screen.getByRole('button',
      { name: 'admin.scholarship.orgReject.confirmYes' }))
    expect(api.orgRejectApplication).toHaveBeenCalledWith(
      7, 'No documents after four reminders.', { token: 'test-token' })

    // …and the screen settles into the read-only record of what was just done.
    expect(await screen.findByText('admin.scholarship.orgReject.recordTitle')).toBeTruthy()
    expect(screen.getByText('No documents after four reminders.')).toBeTruthy()
  })

  it('backing out of the confirm step keeps the typed reason', async () => {
    // A transient failure or a second thought must not cost the officer their sentence.
    renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted' })
    await loaded()
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.start' }))
    fireEvent.change(screen.getByLabelText('admin.scholarship.orgReject.whyLabel'),
                     { target: { value: 'No documents after four reminders.' } })
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.submit' }))
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.back' }))
    expect((screen.getByLabelText('admin.scholarship.orgReject.whyLabel') as HTMLTextAreaElement)
      .value).toBe('No documents after four reminders.')
  })

  it('the reject panel loads late: it opens after the click and keeps typed text', async () => {
    renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted' })
    await loaded()
    fireEvent.click(await screen.findByRole('button', { name: 'admin.scholarship.orgReject.start' }))
    fireEvent.change(screen.getByLabelText('admin.scholarship.orgReject.whyLabel'), { target: { value: 'Dummy reason' } })
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.submit' }))
    expect(screen.getByText('admin.scholarship.orgReject.confirmTitle')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.back' }))
    expect((screen.getByLabelText('admin.scholarship.orgReject.whyLabel') as HTMLTextAreaElement).value).toBe('Dummy reason')
  })

  it('a reason of spaces only is no reason — Continue stays disabled (TD-165)', async () => {
    // The endpoint refuses a blank reason (400 comments_required) after `.strip()`; the button
    // must refuse the same thing, or the officer reaches the confirm step with nothing to send.
    renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted' })
    await loaded()
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.start' }))
    fireEvent.change(screen.getByLabelText('admin.scholarship.orgReject.whyLabel'),
                     { target: { value: '   \u0009  ' } })
    expect((screen.getByRole('button', { name: 'admin.scholarship.orgReject.submit' }) as HTMLButtonElement)
      .disabled).toBe(true)
  })

  it('⚠ A FAILED REJECT KEEPS THE TYPED REASON and says why (TD-165)', async () => {
    // The action is irreversible and the reason is its only audit record; a transient server
    // failure must leave the officer on the confirm step with their sentence intact.
    const { api } = renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted' })
    await loaded()
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.start' }))
    fireEvent.change(screen.getByLabelText('admin.scholarship.orgReject.whyLabel'),
                     { target: { value: 'No documents after four reminders.' } })
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.submit' }))
    api.orgRejectApplication.mockRejectedValue(new Error('The server refused: try again.'))
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.confirmYes' }))

    expect(await screen.findByText('The server refused: try again.')).toBeTruthy()
    expect(screen.getByText('admin.scholarship.orgReject.confirmTitle')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.orgReject.recordTitle')).toBeNull()
    await waitFor(() => expect((screen.getByRole('button',
      { name: 'admin.scholarship.orgReject.confirmYes' }) as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.orgReject.back' }))
    expect((screen.getByLabelText('admin.scholarship.orgReject.whyLabel') as HTMLTextAreaElement)
      .value).toBe('No documents after four reminders.')
  })
})
