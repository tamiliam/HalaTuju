/**
 * @jest-environment jsdom
 *
 * TD-352 — AN OFFICER CLOSES A STALLED APPLICATION (owner ruling, option A, 2026-10-06).
 *
 * An application in play stops the student starting another. A case that stopped moving would
 * hold her place for ever, so the Close card shows with the reasons the api accepts at that stage
 * (`lib/closeOffer`, drift-tested against `closure.py`): before an award only "No movement" and
 * "Withdrawn"; at active / maintenance, the funded list plus "No movement"; at awarded, none (the
 * offer is always out — TD-366).
 * TD-488 (owner ruling 2026-11-07): before an award the card shows at SUBMITTED and RECOMMENDED
 * only, with the owner-approved explainer (`close-guide`). At shortlisted / profile_complete /
 * interviewing / AWAITING QC it is hidden: the case is declined there (Reject, or the interview
 * findings for QC), and the api answers `stage_not_closeable`.
 * A finished case shows no card. The api's `sponsorship_open` refusal (a live offer or paid money)
 * is answered by the server and shown in the card.
 */
import { act, fireEvent, screen, within } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'

installCockpitConsoleGuard()

const loaded = () => cockpitLoaded()
/** Access S1: the served flags of a writer the close door lets close BEFORE the award (`can_close_pre_award`,
 *  the server's `may_write_case` and `surface_gates.may_decide`) — stated, never worked out from the role. */
const CLOSER = { can_write: true, can_cancel_decline: true, can_tranche: true, can_close_pre_award: true }
const TITLE = 'admin.closure.title'

/** The Close card — the element holding its heading. */
const card = () => screen.getByText(TITLE).parentElement as HTMLElement
/** The reason codes the dropdown offers, in order (the first option is the "choose" prompt). */
const reasons = () => within(card()).getAllByRole('option').slice(1)
  .map((o) => (o as HTMLOptionElement).value)

/** The two clicks: "Close the file", then the same words inside the "Are you sure?" row. */
async function confirmClose() {
  fireEvent.click(within(card()).getByRole('button', { name: 'admin.closure.close' }))
  await act(async () => {
    fireEvent.click(within(screen.getByTestId('close-confirm'))
      .getByRole('button', { name: 'admin.closure.close' }))
  })
}

describe('before an award — stalled and withdrawn only', () => {
  it.each([
    ['submitted', {}],
    ['recommended', {}],
  ] as const)('a %s case shows the Close card with No movement and Withdrawn', async (stage, build) => {
    renderCockpit({ role: 'super', writes: CLOSER, stage, build })
    await loaded()
    expect(reasons()).toEqual(['stalled', 'withdrawn'])
    // The owner-approved explainer: a heading, then short lines naming the two stages.
    const guide = within(card()).getByTestId('close-guide')
    for (const key of ['heading', 'use', 'stages', 'submitted', 'recommended', 'otherStages', 'email']) {
      expect(within(guide).getByText(`admin.closure.guide.${key}`)).toBeTruthy()
    }
    expect(within(card()).queryByText('admin.closure.note')).toBeNull()
    // The funded offboarding checklist is not a pre-award question.
    expect(within(card()).queryByText('admin.closure.checklist.finalDisbursement')).toBeNull()
  })

  it('closes with the chosen reason', async () => {
    const { api, app } = renderCockpit({ role: 'super', writes: CLOSER, stage: 'recommended' })
    await loaded()
    api.closeApplication.mockResolvedValue({ ...app, status: 'closed', closure_reason: 'stalled' })
    fireEvent.change(within(card()).getByRole('combobox'), { target: { value: 'stalled' } })
    await confirmClose()
    expect(api.closeApplication).toHaveBeenCalledWith(app.id, 'stalled', { token: 'test-token' })
    expect(await screen.findByText('admin.closure.reason.stalled')).toBeTruthy()
  })

  it.each([
    ['shortlisted', {}],
    ['profile_complete', {}],
    ['assigned', {}],
    ['interviewing', {}],
    ['awaiting_qc', { outcome: 'recommend' }],
    ['awaiting_qc', { outcome: 'decline' }],
  ] as const)('TD-488: a %s case shows no Close card, even to a super', async (stage, build) => {
    renderCockpit({ role: 'super', writes: CLOSER, stage, build })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
    expect(screen.queryByTestId('close-guide')).toBeNull()
  })

  it('shows the stage refusal in the card if the api answers stage_not_closeable', async () => {
    const { api } = renderCockpit({ role: 'super', writes: CLOSER, stage: 'submitted' })
    await loaded()
    api.closeApplication.mockRejectedValue(new Error('stage_not_closeable'))
    fireEvent.change(within(card()).getByRole('combobox'), { target: { value: 'stalled' } })
    await confirmClose()
    expect(within(card()).getByText('admin.closure.error.stage_not_closeable')).toBeTruthy()
  })

  it('shows the sponsorship refusal in the card (e.g. money paid at recommended)', async () => {
    const { api } = renderCockpit({ role: 'super', writes: CLOSER, stage: 'recommended' })
    await loaded()
    api.closeApplication.mockRejectedValue(new Error('sponsorship_open'))
    fireEvent.change(within(card()).getByRole('combobox'), { target: { value: 'stalled' } })
    await confirmClose()
    expect(within(card()).getByText('admin.closure.error.sponsorship_open')).toBeTruthy()
  })
})

describe('closing is final — the button asks twice (review round 1, item 7)', () => {
  it('the first click only asks; "Go back" asks nothing and closes nothing', async () => {
    const { api } = renderCockpit({ role: 'super', writes: CLOSER, stage: 'submitted' })
    await loaded()
    expect(within(card()).getByTestId('close-guide')).toBeTruthy()
    fireEvent.change(within(card()).getByRole('combobox'), { target: { value: 'stalled' } })
    fireEvent.click(within(card()).getByRole('button', { name: 'admin.closure.close' }))
    const ask = screen.getByTestId('close-confirm')
    expect(within(ask).getByText('admin.scholarship.orgReject.confirmTitle')).toBeTruthy()
    expect(api.closeApplication).not.toHaveBeenCalled()
    fireEvent.click(within(ask).getByRole('button', { name: 'admin.scholarship.orgReject.back' }))
    expect(screen.queryByTestId('close-confirm')).toBeNull()
    expect(api.closeApplication).not.toHaveBeenCalled()
  })
})

describe('the confirm row stays until the request settles (review round 2)', () => {
  it('shows the loading label while the close is in flight, then goes', async () => {
    const { api, app } = renderCockpit({ role: 'super', writes: CLOSER, stage: 'submitted' })
    await loaded()
    let settle: (v: unknown) => void = () => {}
    api.closeApplication.mockReturnValue(new Promise((r) => { settle = r }) as never)
    fireEvent.change(within(card()).getByRole('combobox'), { target: { value: 'stalled' } })
    fireEvent.click(within(card()).getByRole('button', { name: 'admin.closure.close' }))
    await act(async () => {
      fireEvent.click(within(screen.getByTestId('close-confirm'))
        .getByRole('button', { name: 'admin.closure.close' }))
    })
    const ask = screen.getByTestId('close-confirm')
    expect(within(ask).getByText('common.loading')).toBeTruthy()
    await act(async () => { settle({ ...app, status: 'closed', closure_reason: 'stalled' }) })
    expect(screen.queryByTestId('close-confirm')).toBeNull()
    expect(screen.getByText('admin.closure.reason.stalled')).toBeTruthy()
  })
})

describe('who — a pre-award close follows the served can_close_pre_award (the api answers 403 to anyone else)', () => {
  it('an org_admin sees the pre-award Close card', async () => {
    renderCockpit({ role: 'org_admin', writes: CLOSER, stage: 'recommended' })
    await loaded()
    expect(reasons()).toEqual(['stalled', 'withdrawn'])
  })

  it('a qc (who may write, served can_close_pre_award false) sees no Close card before an award', async () => {
    renderCockpit({ role: 'reviewer', writes: true, stage: 'recommended' })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
  })

  // Student maintenance S3: a FUNDED close moved to the scholar file (`ScholarControls`); the
  // cockpit keeps the pre-award close only. Nobody — a qc included — is offered it here now.
  it('a qc is not offered a funded close here — it is on the scholar file', async () => {
    renderCockpit({ role: 'reviewer', stage: 'active' })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
  })
})

describe('an awarded case — no Close card (TD-366: no door releases it; the api always refuses)', () => {
  it('shows none, even to a super', async () => {
    renderCockpit({ role: 'super', writes: CLOSER, stage: 'awarded' })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
  })
})

describe('a funded case — the close moved to the scholar file (maintenance S3)', () => {
  it('an active case has no Close card in the cockpit, even for a super', async () => {
    renderCockpit({ role: 'super', writes: CLOSER, stage: 'active' })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
  })
})

describe('a finished case — no Close card', () => {
  it.each(['rejected', 'expired'] as const)('a %s case shows none', async (stage) => {
    renderCockpit({ role: 'super', writes: CLOSER, stage })
    await loaded()
    expect(screen.queryByText(TITLE)).toBeNull()
  })

  it('a closed case shows the closed summary, not a control', async () => {
    renderCockpit({ role: 'super', writes: CLOSER, stage: 'closed' })
    await loaded()
    expect(screen.getByText(TITLE)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'admin.closure.close' })).toBeNull()
  })
})
