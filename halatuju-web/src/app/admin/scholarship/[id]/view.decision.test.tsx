/**
 * @jest-environment jsdom
 *
 * THE DECISION PANEL, RENDERED — the half of the cockpit BrightPath #21 and #24 both came out of.
 *
 * ⚠ THIS FILE REPLACES `src/lib/__tests__/approveLockoutGuard.test.ts`, which read this page's
 * SOURCE TEXT because "the officer cockpit has no test harness". It now has one. Two of that
 * guard's assertions are worth remembering, because they are why a text guard is not evidence:
 * one of them asserted that a key appears SOMEWHERE in the file — which it always did, including
 * with the fault re-injected — and another cried wolf on a CRLF line wrap. Everything below is
 * asserted from what a reviewer can SEE and PRESS.
 *
 * The two incidents, in one sentence each:
 *
 *  * **#21 — the half-completed Approve.** One press does two things: `record-verdict` saves the
 *    verdict, then `verify-accept` submits the case. Saving the verdict is what makes the panel
 *    read-only, so when the second half does not run the reviewer is left looking at a locked
 *    panel with no button she can press. Application 144 sat like that for six days. So: while
 *    the case is STUCK, the controls must STAY LIVE — `decisionLocked` exempts a stuck case.
 *  * **#24 — one sentence serving two outcomes.** `verified_at` is never written on the DECLINE
 *    road, so a rule that reads only the stamp calls every declined case stuck, the banner told
 *    the reviewer her verdict was not submitted, and the Save button offered to generate a final
 *    profile a decline does not produce. The wording must follow the RECORDED OUTCOME.
 */
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { buildApplicationDetail, buildInterviewSession } from '@/test/adminApplicationDetail'
import { AdminScholarshipDetailView } from './view'

installCockpitConsoleGuard()

/** The case has arrived — the first paint is the loading line, the payload comes by promise. */
const loaded = () => cockpitLoaded()

const button = (key: string) =>
  screen.getByRole('button', { name: `admin.scholarship.${key}` }) as HTMLButtonElement
/** Request #70: a not-ready Recommend / Decline is `aria-disabled` (focusable, clickable, never acts); busy stays `disabled`. */
const off = (b: HTMLButtonElement) => b.disabled || b.getAttribute('aria-disabled') === 'true'
const noButton = (key: string) =>
  screen.queryByRole('button', { name: `admin.scholarship.${key}` })

// ── Request #24: the decline road has its own words ──────────────────────────────────────────
/** TD-921: Reopen follows the served `can_reopen_decision`, never the role. */
const REOPENER = { can_write: true, can_cancel_decline: true, can_tranche: true, can_reopen_decision: true }

describe('a verdict saved but not yet submitted says which verdict it was', () => {
  it('a DECLINE recorded at interviewing gets the decline banner and the decline Save label',
     async () => {
    // `record-verdict` moves no status, so the case is still `interviewing` with the decline
    // written on it. Before #24 this read "your recommendation has not been submitted" and
    // offered "Save & generate final profile" — both describing the opposite decision.
    renderCockpit({ role: 'super', writes: true, stage: 'verdict_recorded', build: { outcome: 'decline' } })
    await loaded()
    expect(screen.getByText('admin.scholarship.recordVerdict.savedNotSubmittedDecline')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.recordVerdict.savedNotSubmitted')).toBeNull()
    expect(button('recordVerdict.saveDecline')).toBeTruthy()
    expect(noButton('recordVerdict.save')).toBeNull()
  })

  it('a RECOMMEND recorded at interviewing gets the recommend banner and the plain Save label',
     async () => {
    // The mirror case, asserted so the test above cannot pass by the page simply saying
    // "decline" everywhere.
    renderCockpit({ role: 'super', writes: true, stage: 'verdict_recorded', build: { outcome: 'recommend' } })
    await loaded()
    expect(screen.getByText('admin.scholarship.recordVerdict.savedNotSubmitted')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.recordVerdict.savedNotSubmittedDecline')).toBeNull()
    expect(button('recordVerdict.save')).toBeTruthy()
    expect(noButton('recordVerdict.saveDecline')).toBeNull()
  })

  it('⚠ A DECLINE AWAITING QC IS NOT STUCK — no banner, no live buttons', async () => {
    // THE DEFECT ITSELF. `submit-decline` leaves the case at `interviewed` and stamps NOTHING
    // else — no `verified_at` — so a stuck-check that reads only the stamp calls this stuck for
    // ever and invites the reviewer to press Approve, which would replace her decline with a
    // recommendation. The panel here is the FROZEN record, not a form.
    renderCockpit({ role: 'super', writes: true, stage: 'awaiting_qc', build: { outcome: 'decline' } })
    await loaded()
    expect(screen.queryByText('admin.scholarship.recordVerdict.savedNotSubmittedDecline')).toBeNull()
    expect(screen.queryByText('admin.scholarship.recordVerdict.savedNotSubmitted')).toBeNull()
    expect(noButton('recordVerdict.approve')).toBeNull()
    expect(noButton('recordVerdict.saveDecline')).toBeNull()
  })

  it('a RECOMMEND awaiting QC is not stuck either — verify-accept left its stamp', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    expect(screen.queryByText('admin.scholarship.recordVerdict.savedNotSubmitted')).toBeNull()
    expect(noButton('recordVerdict.approve')).toBeNull()
  })
})

// ── #21: the lock-out that stranded application 144 ──────────────────────────────────────────
describe('a half-completed Approve leaves the reviewer a button she can press', () => {
  it('⚠ STUCK AFTER A VERDICT: Recommend is on screen AND ENABLED', async () => {
    // The whole of BrightPath #21. `verdict_decided_at` is set and `verified_at` is not, so the
    // submit never ran; locking the panel on the first stamp is what left application 144 with
    // no exit but a super-only Reopen recorded against a reviewer who did nothing wrong.
    renderCockpit({ role: 'super', writes: true, stage: 'verdict_recorded', build: { outcome: 'recommend' } })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(false)
    expect(button('recordVerdict.save').disabled).toBe(false)
  })

  it('a reviewer the server lets write can press it — not only a super', async () => {
    // The page no longer works out who may write: the server's `can_write` decides (true for the
    // case's assigned reviewer while it is open), so this proves only that a writing reviewer's
    // button is live. Who gets `can_write` is the server's test (`may_write_case`).
    renderCockpit({ role: 'reviewer', writes: true, stage: 'verdict_recorded', build: { outcome: 'recommend' } })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(false)
  })

  it('NOT stuck and nothing recorded: the controls are there but asleep', async () => {
    // The ordinary mid-review case — an interview held, no verdict pressed, no conclusion
    // written. Approve must be visible (so the reviewer knows where she is going) and refused
    // (so she cannot skip the four facts). Without this the test above would also pass on a
    // page that simply never disables anything.
    renderCockpit({ role: 'super', writes: true, stage: 'interviewing' })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(true)
    expect(off(button('recordVerdict.decline'))).toBe(true)
    expect(button('recordVerdict.save').disabled).toBe(true)
  })

  it('NOT stuck and the decision recorded: the panel is read-only, with no controls at all',
     async () => {
    // The third state, and the one the lock exists FOR: once the case really has moved to QC
    // the verdict is frozen. A super may still Reopen it; nobody may edit it in place.
    renderCockpit({ role: 'super', writes: REOPENER, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    expect(noButton('recordVerdict.approve')).toBeNull()
    expect(noButton('recordVerdict.decline')).toBeNull()
    expect(button('recordVerdict.reopen')).toBeTruthy()
  })

  it('a reopened decision unlocks the panel again', async () => {
    // A super reopen re-opens the WHOLE case for revision, for the assigned reviewer too.
    renderCockpit({
      role: 'reviewer', writes: true, stage: 'awaiting_qc',
      build: { outcome: 'recommend', decision_reopened_at: '2026-06-03T09:00:00.000Z',
               decision_reopen_reason: 'The offer letter was superseded.' },
    })
    await loaded()
    expect(screen.getByText('admin.scholarship.recordVerdict.reopenedBanner')).toBeTruthy()
    expect(off(button('recordVerdict.approve'))).toBe(false)
  })
})

// ── TD-253: an interview with nothing in it does not wake Approve and Decline ───────────────
describe('every interview question needs an answer before the reviewer decides', () => {
  /** A case where EVERYTHING else is ready — four facts pressed, a conclusion written, the
   *  interview submitted — so the only thing that can hold the buttons is the agenda. */
  const ready = (findings: Record<string, { verdict: string; rationale: string }>, extra = {}) => ({
    officer_verdict: { identity: 'pass', academic: 'pass', income: 'pass', pathway: 'pass',
                       overall: '' },
    verdict_reason: 'The evidence supports it.',
    interview_agenda: [{ code: 'motivation_grit', kind: 'motivation' as const,
                         params: { seeded: false } }],
    interview_session: buildInterviewSession({ findings }),
    ...extra,
  })
  const ROLES = ['super', 'org_admin', 'reviewer', 'admin'] as const

  it('⚠ #32: a submitted interview with an unanswered item keeps both asleep, for every role',
     async () => {
    for (const role of ROLES) {
      const { unmount } = renderCockpit({ role, writes: true, stage: 'interviewing', build: ready({}) })
      await loaded()
      expect(off(button('recordVerdict.approve'))).toBe(true)
      expect(off(button('recordVerdict.decline'))).toBe(true)
      expect(screen.getByText('admin.scholarship.recordVerdict.missing.answerOne')).toBeTruthy()
      unmount()
    }
  })

  it('"See conclusion" is an answer: the same case wakes, for every role', async () => {
    for (const role of ROLES) {
      const { unmount } = renderCockpit({ role, writes: true, stage: 'interviewing', build: ready({
        'motivation:motivation_grit': { verdict: '', rationale: 'See conclusion' } }) })
      await loaded()
      expect(off(button('recordVerdict.approve'))).toBe(false)
      expect(off(button('recordVerdict.decline'))).toBe(false)
      expect(document.getElementById('decision-missing')).toBeNull()   // request #70: no "Still to do" list
      unmount()
    }
  })

  it('a DELETED item is not owed an answer', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({
      'motivation:motivation_grit': { verdict: 'deleted', rationale: '' } }) })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(false)
  })

  it('a decision recorded before the rule is not reached back over (the stuck Approve)',
     async () => {
    // A recorded APPROVE (overall 'accept') — `ready()` blanks the outcome, so it is put back.
    const base = ready({})
    renderCockpit({ role: 'reviewer', writes: true, stage: 'verdict_recorded', build: {
      outcome: 'recommend', ...base, officer_verdict: { ...base.officer_verdict, overall: 'accept' } } })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(false)
  })

  it('a REOPENED decision is the reviewer\'s again, so the rule binds', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'verdict_recorded', build: {
      outcome: 'recommend', ...ready({}), decision_reopened_at: '2026-06-03T09:00:00.000Z' } })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(true)
  })

  it('⚠ review F1: a HOLD on file is not a decision — the empty interview still holds the buttons',
     async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({}, {
      verdict_decided_at: '2026-06-01T09:00:00.000Z',
      officer_verdict: { identity: 'pass', academic: 'pass', income: 'pass', pathway: 'pass',
                         overall: 'hold' } }) })
    await loaded()
    expect(off(button('recordVerdict.approve'))).toBe(true)
    expect(off(button('recordVerdict.decline'))).toBe(true)
  })

  it('review F4: at QC\'s stage with no decision recorded, the rule does not reach', async () => {
    // Mirrors the api's `_REVIEWER_STAGE`: an `interviewed` case is QC's, not the reviewer's.
    renderCockpit({ role: 'super', writes: true, stage: 'interviewing', build: ready({}, { status: 'interviewed' }) })
    await loaded()
    expect(document.getElementById('decision-missing')).toBeNull()   // request #70: no "Still to do" list
  })

  it('review F5: the decision door\'s refusal is shown in words, and a Decline stops there',
     async () => {
    for (const choice of ['recordVerdict.approve', 'recordVerdict.decline']) {
      const { api, unmount } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({
        'motivation:motivation_grit': { verdict: 'resolved', rationale: '' } }) })
      await loaded()
      api.recordVerdict.mockRejectedValue(Object.assign(new Error('Every interview question…'), {
        code: 'interview_incomplete', body: { missing: ['a', 'b'] } }))
      fireEvent.click(button(choice))
      fireEvent.click(screen.getByRole('button', {
        name: choice.endsWith('decline') ? 'admin.scholarship.recordVerdict.saveDecline'
          : 'admin.scholarship.recordVerdict.save' }))
      expect((await screen.findAllByText('admin.scholarship.recordVerdict.findingsIncomplete'))
        .length).toBeGreaterThan(0)
      expect(screen.queryByText('Every interview question…')).toBeNull()
      expect(api.submitDeclineApplication).not.toHaveBeenCalled()
      unmount()
    }
  })

  // ── Request #61: "Save & generate final profile" that loses its answer ──────────────────────
  /** Approve, then the Save that records + finalises + submits. */
  const pressSaveAndFinalise = async () => {
    const { api, app, unmount, rerender } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({
      'motivation:motivation_grit': { verdict: 'resolved', rationale: '' } }) })
    await loaded()
    return { api, app, unmount, rerender, press: () => {
      fireEvent.click(button('recordVerdict.approve'))
      fireEvent.click(button('recordVerdict.save'))
    } }
  }

  it('#61: no answer from the server says the decision may already be saved, never "Load failed"',
     async () => {
    const { api, press } = await pressSaveAndFinalise()
    // The shape `adminMutate` throws when fetch itself rejects (asserted in adminFetchStatus).
    api.recordVerdict.mockRejectedValue(Object.assign(new Error('Load failed'), {
      code: 'network_failure', status: 0 }))
    press()
    expect((await screen.findAllByText('admin.scholarship.recordVerdict.mayAlreadyBeSaved'))
      .length).toBeGreaterThan(0)
    expect(screen.queryByText('Load failed')).toBeNull()
  })

  it('#61: an engine_error has its own line, not "Generate a draft profile first"', async () => {
    const { api, app, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app, completeness: { complete: true },
      finalise_result: { ok: false, code: 'engine_error' } } as never)
    // The submit half refuses with a real code, so the finalise line is the one that speaks.
    api.verifyAcceptApplication.mockRejectedValue(Object.assign(new Error('NRIC already in use'), {
      code: 'nric_clash', status: 409 }))
    press()
    expect(await screen.findByText('admin.scholarship.recordVerdict.finaliseEngineError'))
      .toBeTruthy()
    expect(screen.queryByText('admin.scholarship.recordVerdict.finaliseNoDraft')).toBeNull()
    // ⚠ A real server refusal with a code keeps its own words (unchanged by #61).
    expect(screen.getAllByText('NRIC already in use').length).toBeGreaterThan(0)
  })

  it('A2.1: a queued final profile says it is being written, not that it is done', async () => {
    const { api, app, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app, completeness: { complete: true },
      finalise_result: { ok: true, pending: true } } as never)
    api.verifyAcceptApplication.mockRejectedValue(Object.assign(new Error('NRIC already in use'), {
      code: 'nric_clash', status: 409 }))
    press()
    expect(await screen.findByText('admin.scholarship.recordVerdict.finalisePending')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.recordVerdict.finaliseOk')).toBeNull()
  })

  it('#81: an Approve the completeness gate holds back names the missing step, not the general line',
     async () => {
    const { api, app, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app,
      completeness: { ...app.completeness, quiz_done: false, complete: false },
      finalise_result: { ok: true } } as never)
    press()
    expect((await screen.findAllByText('admin.scholarship.decision.notSubmittedMissing')).length)
      .toBeGreaterThan(0)
    expect(screen.queryByText('admin.scholarship.decision.notSubmittedIncomplete')).toBeNull()
    expect(api.verifyAcceptApplication).not.toHaveBeenCalled()
  })

  it('owner 28 Nov: case 513 — the served hand-off is ready, so Approve submits though the quiz is gone',
     async () => {
    const { api, app, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app,
      completeness: { ...app.completeness, quiz_done: false, complete: false },
      handoff: { ready: true, missing: [] }, finalise_result: { ok: true } } as never)
    api.verifyAcceptApplication.mockResolvedValue({ ...app, status: 'interviewed' } as never)
    press()
    await waitFor(() => expect(api.verifyAcceptApplication).toHaveBeenCalled())
    expect(screen.queryByText('admin.scholarship.decision.notSubmittedMissing')).toBeNull()
  })

  it('owner 28 Nov: a served hand-off that is not ready holds Approve back, whatever completeness says',
     async () => {
    const { api, app, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app, completeness: { ...app.completeness, complete: true },
      handoff: { ready: false, missing: ['consent_done'] }, finalise_result: { ok: true } } as never)
    press()
    expect((await screen.findAllByText('admin.scholarship.decision.notSubmittedMissing')).length)
      .toBeGreaterThan(0)
    expect(api.verifyAcceptApplication).not.toHaveBeenCalled()
  })

  it('#75 re-check 4: a verdict message never follows the officer to the next case', async () => {
    const { api, app, press, rerender } = await pressSaveAndFinalise()
    api.recordVerdict.mockResolvedValue({ ...app, completeness: { complete: true },
      finalise_result: { ok: true, pending: true } } as never)
    api.verifyAcceptApplication.mockRejectedValue(Object.assign(new Error('Dummy refusal'), {
      code: 'nric_clash', status: 409 }))
    press()
    expect(await screen.findByText('admin.scholarship.recordVerdict.finalisePending')).toBeTruthy()
    api.getScholarshipApplication.mockResolvedValue(
      buildApplicationDetail('interviewing', { id: 8, name: 'Test Student 08' } as never))
    rerender(<AdminScholarshipDetailView applicationId={8} />)
    expect(await screen.findByText('Test Student 08')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.recordVerdict.finalisePending')).toBeNull()
    expect(screen.queryByText('Dummy refusal')).toBeNull()
  })

  it('#75 re-check 4: a verdict save that lands after Next says nothing on the next case', async () => {
    const { api, app, press, rerender } = await pressSaveAndFinalise()
    let arrive: (v: unknown) => void = () => {}
    api.recordVerdict.mockReturnValue(new Promise((res) => { arrive = res as (v: unknown) => void }))
    press()
    api.getScholarshipApplication.mockResolvedValue(
      buildApplicationDetail('interviewing', { id: 8, name: 'Test Student 08' } as never))
    rerender(<AdminScholarshipDetailView applicationId={8} />)
    expect(await screen.findByText('Test Student 08')).toBeTruthy()
    await act(async () => {
      arrive({ ...app, completeness: { complete: false }, finalise_result: { ok: true, pending: true } })
      await new Promise((r) => setTimeout(r, 30))
    })
    expect(screen.getByText('Test Student 08')).toBeTruthy()
    expect(screen.queryByText('Test Student 07')).toBeNull()
    expect(screen.queryByText('admin.scholarship.decision.notSubmittedIncomplete')).toBeNull()
    expect(screen.queryByText('admin.scholarship.recordVerdict.finalisePending')).toBeNull()
  })

  it('#61: a real server refusal of the save itself still shows its own message', async () => {
    const { api, press } = await pressSaveAndFinalise()
    api.recordVerdict.mockRejectedValue(Object.assign(new Error('Not your applicant.'), {
      code: 'not_reviewer', status: 403 }))
    press()
    expect((await screen.findAllByText('Not your applicant.')).length).toBeGreaterThan(0)
    expect(screen.queryByText('admin.scholarship.recordVerdict.mayAlreadyBeSaved')).toBeNull()
  })

  it('the submit refusal names how many are left, in words', async () => {
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({}, {
      interview_session: buildInterviewSession({ status: 'draft', findings: {} }) }) })
    await loaded()
    api.saveInterview.mockResolvedValue({} as never)
    api.submitInterview.mockRejectedValue(Object.assign(new Error('x'), {
      code: 'findings_incomplete', body: { missing: ['motivation:motivation_grit'] } }))
    fireEvent.click(button('interview.submit'))
    expect((await screen.findAllByText('admin.scholarship.interview.unanswered')).length)
      .toBeGreaterThan(0)
    expect(screen.queryByText('admin.scholarship.interview.submitError')).toBeNull()
  })

  it('⚠ case 254: the submit refusal is printed IN the Interview card, beside its button',
     async () => {
    // A reviewer pressed Submit, the refusal printed only at the foot of the right-hand Decision
    // card, and from where he stood nothing happened. It must be inside the interview section.
    const { api } = renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({}, {
      interview_session: buildInterviewSession({ status: 'draft', findings: {} }) }) })
    await loaded()
    api.saveInterview.mockResolvedValue({} as never)
    api.submitInterview.mockRejectedValue(Object.assign(new Error('x'), {
      code: 'findings_incomplete', body: { missing: ['motivation:motivation_grit'] } }))
    fireEvent.click(button('interview.submit'))
    const refusal = await screen.findByRole('alert')
    expect(refusal.textContent).toBe('admin.scholarship.interview.unanswered')
    expect(document.getElementById('interview-section')?.contains(refusal)).toBe(true)
    // …and once she answers, the stale refusal gives way (the answered agenda has nothing left).
    fireEvent.change(screen.getByPlaceholderText('admin.scholarship.interview.rationalePlaceholder'),
      { target: { value: 'See conclusion' } })
    expect(screen.queryByText('admin.scholarship.interview.unanswered')).toBeNull()
    expect(screen.queryByText('admin.scholarship.interview.stillToAnswer')).toBeNull()
  })

  it('case 254: the live count under Submit says how many are left BEFORE she presses',
     async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing', build: ready({}, {
      interview_session: buildInterviewSession({ status: 'draft', findings: {} }) }) })
    await loaded()
    expect(screen.getByText('admin.scholarship.interview.stillToAnswer')).toBeTruthy()
    // Resolved is an answer on its own — the line goes as soon as nothing is left.
    fireEvent.click(screen.getByRole('button', { name: 'admin.scholarship.interview.verdict.resolved' }))
    expect(screen.queryByText('admin.scholarship.interview.stillToAnswer')).toBeNull()
  })
})

// ── The in-flight attribution line ───────────────────────────────────────────────────────────
describe('the reviewer line names what she actually decided', () => {
  it('reads "declined by" on the decline road', async () => {
    // Owner, on the live screen, 2026-09-18: a DECLINED case awaiting QC read "Interviewed and
    // recommended by". Same family as the banner above — one sentence serving two outcomes.
    renderCockpit({ role: 'super', writes: true, stage: 'awaiting_qc', build: { outcome: 'decline' } })
    await loaded()
    const line = screen.getByText(/admin\.scholarship\.interviewed/)
    expect(line.textContent).toContain('admin.scholarship.interviewedDeclinedBy')
    expect(line.textContent).not.toContain('admin.scholarship.interviewedRecommendedBy')
    // …and it names the reviewer and the date, which is the point of the line.
    expect(line.textContent).toContain('Test Reviewer 01')
    expect(line.textContent).toContain('01/06/2026')
  })

  it('reads "recommended by" on the recommend road', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    const line = screen.getByText(/admin\.scholarship\.interviewed/)
    expect(line.textContent).toContain('admin.scholarship.interviewedRecommendedBy')
    expect(line.textContent).not.toContain('admin.scholarship.interviewedDeclinedBy')
  })
})

// ── Reopen asks why ──────────────────────────────────────────────────────────────────────────
describe('reopening a recorded decision', () => {
  it('demands a written reason before it will run', async () => {
    // A reopen asserts a reviewer error and is counted against her, so the reason is not
    // optional. Asserted through the button's own state, not through the handler.
    const { api } = renderCockpit({
      role: 'super', writes: REOPENER, stage: 'awaiting_qc', build: { outcome: 'recommend' } })
    await loaded()
    fireEvent.click(button('recordVerdict.reopen'))
    expect(button('recordVerdict.reopenConfirm').disabled).toBe(true)
    fireEvent.change(
      screen.getByPlaceholderText('admin.scholarship.recordVerdict.reopenPlaceholder'),
      { target: { value: 'The offer letter was superseded.' } })
    expect(button('recordVerdict.reopenConfirm').disabled).toBe(false)
    expect(api.reopenDecision).not.toHaveBeenCalled()
  })

  // TD-349: the api refuses to reopen a decline whose email is still embargoed (decline_pending).
  it('a PENDING decline offers its cancel in Reopen\'s place, never a Reopen', async () => {
    const { api, app } = renderCockpit({ role: 'super', writes: REOPENER, stage: 'rejected' })   // email embargoed
    api.cancelPendingDecline.mockResolvedValue(app)
    await loaded()
    expect(noButton('recordVerdict.reopen')).toBeNull()
    const cancels = screen.getAllByRole('button', { name: 'admin.scholarship.cooloff.cancelDecline' })
    expect(cancels).toHaveLength(2)                     // the header banner's, and the card's
    fireEvent.click(cancels[1])                                // asks first, in the site's dialog (TD-480)
    expect(api.cancelPendingDecline).not.toHaveBeenCalled()
    const dialog = screen.getByRole('alertdialog')
    await act(async () => {                                    // the cancel's state settles
      fireEvent.click(within(dialog).getByRole('button', { name: 'admin.scholarship.cooloff.cancelDecline' }))
    })
    expect(api.cancelPendingDecline).toHaveBeenCalledTimes(1)
    expect(api.reopenDecision).not.toHaveBeenCalled()
  })

  it('once the decline email has gone, Reopen is offered again', async () => {
    renderCockpit({ role: 'super', writes: REOPENER, stage: 'rejected',
                    build: { pending_rejection_category: '', decline_due_at: null } })
    await loaded()
    expect(button('recordVerdict.reopen')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'admin.scholarship.cooloff.cancelDecline' })).toBeNull()
  })

  // TD-358: an officer sees the student who was never emailed her decision.
  it('shows the no-email banner only when the decision email has not gone', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'rejected', build: { decision_mail: 'no_address' } })
    await loaded()
    expect(screen.getByTestId('decision-mail-banner').textContent).toBe('admin.scholarship.untold.noAddress')
  })

  it('shows no banner when she was told', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'rejected', build: { decision_mail: '' } })
    await loaded()
    expect(screen.queryByTestId('decision-mail-banner')).toBeNull()
  })
})
