/**
 * @jest-environment jsdom
 *
 * TD-065 (batch 20): the two interview-box buttons no test used to press.
 *
 *  - the gap-spotter (`doSuggestGaps`, view/InterviewPanels.tsx:130 via view/useInterview.ts:40):
 *    one click is ONE api call that APPENDS (`append = true`), and the refreshed detail it returns
 *    is what the page draws, so the new AI question joins the agenda (the "gap-to-findings
 *    merge") and the button changes from "Suggest" to "More".
 *  - Save draft (`interview.saveDraft`): one click saves the typed findings, rubric and note,
 *    and nothing is submitted.
 *
 * The api is mocked (renderCockpit automocks `@/lib/admin-api`). All data here is made up.
 */
import { fireEvent, screen, waitFor } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { buildInterviewSession } from '@/test/adminApplicationDetail'

installCockpitConsoleGuard()

const button = (key: string) =>
  screen.getByRole('button', { name: `admin.scholarship.${key}` }) as HTMLButtonElement

const GAP = { code: 'gap_test_1', question: 'Test gap: who pays the rent?', why: 'Made-up reason.' }

describe('TD-065: the gap-spotter button', () => {
  it('one click calls the api once, appending, and the returned gap joins the agenda', async () => {
    const { api, app } = renderCockpit({
      role: 'reviewer', writes: true, stage: 'interviewing',
      build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) },
    })
    await cockpitLoaded()
    // Nothing suggested yet: the button says "button" (not "more") and the gap is not drawn.
    expect(screen.queryByText(GAP.question)).toBeNull()
    api.suggestInterviewGaps.mockResolvedValue({
      ...app, interview_gaps: [GAP], interview_gaps_run_at: '2026-12-16T09:00:00.000Z',
    } as never)

    fireEvent.click(button('gaps.button'))

    await waitFor(() => expect(screen.getByText(GAP.question)).toBeTruthy())
    expect(api.suggestInterviewGaps).toHaveBeenCalledTimes(1)
    expect(api.suggestInterviewGaps).toHaveBeenCalledWith(
      7, undefined, { token: 'test-token' }, true)
    // The case now holds a gap, so the same button offers MORE, and the AI badge marks the line.
    expect(button('gaps.more')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'admin.scholarship.gaps.button' })).toBeNull()
    expect(screen.getAllByText('admin.scholarship.gaps.aiBadge').length).toBeGreaterThan(0)
  })

  it('a failed call shows the gaps error and draws no gap', async () => {
    const { api } = renderCockpit({
      role: 'reviewer', writes: true, stage: 'interviewing',
      build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) },
    })
    await cockpitLoaded()
    api.suggestInterviewGaps.mockRejectedValue(new Error('boom'))

    fireEvent.click(button('gaps.button'))

    expect((await screen.findAllByText('admin.scholarship.gaps.error')).length).toBeGreaterThan(0)
    expect(screen.queryByText(GAP.question)).toBeNull()
  })

  it('a case that already holds a gap offers MORE from the start', async () => {
    renderCockpit({
      role: 'reviewer', writes: true, stage: 'interviewing',
      build: { interview_gaps: [GAP],
               interview_session: buildInterviewSession({ status: 'draft', findings: {} }) },
    })
    await cockpitLoaded()
    expect(screen.getByText(GAP.question)).toBeTruthy()
    expect(button('gaps.more')).toBeTruthy()
  })
})

describe('TD-065: the interview Save draft button', () => {
  it('saves the typed findings, rubric and note, once, and submits nothing', async () => {
    const { api } = renderCockpit({
      role: 'reviewer', writes: true, stage: 'interviewing',
      build: {
        interview_agenda: [{ code: 'motivation_grit', kind: 'motivation' as const,
                             params: { seeded: false } }],
        interview_session: buildInterviewSession({ status: 'draft', findings: {}, rubric: {},
                                                   overall_note: '' }),
      },
    })
    await cockpitLoaded()
    api.saveInterview.mockResolvedValue({} as never)

    fireEvent.change(screen.getByPlaceholderText('admin.scholarship.interview.rationalePlaceholder'),
      { target: { value: 'Made-up answer.' } })
    fireEvent.change(screen.getByPlaceholderText('admin.scholarship.interview.notePlaceholder'),
      { target: { value: 'Made-up note.' } })
    fireEvent.click(button('interview.saveDraft'))

    await waitFor(() => expect(api.saveInterview).toHaveBeenCalledTimes(1))
    expect(api.saveInterview).toHaveBeenCalledWith(
      7,
      {
        findings: { 'motivation:motivation_grit': { verdict: '', rationale: 'Made-up answer.' } },
        rubric: {},
        overall_note: 'Made-up note.',
      },
      { token: 'test-token' })
    expect(api.submitInterview).not.toHaveBeenCalled()
    expect(await screen.findByText('admin.scholarship.interview.saved')).toBeTruthy()
  })

  it('a failed save prints the save error beside the button', async () => {
    const { api } = renderCockpit({
      role: 'reviewer', writes: true, stage: 'interviewing',
      build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) },
    })
    await cockpitLoaded()
    api.saveInterview.mockRejectedValue(new Error('boom'))

    fireEvent.click(button('interview.saveDraft'))

    expect((await screen.findAllByText('admin.scholarship.interview.saveError')).length)
      .toBeGreaterThan(0)
    expect(api.submitInterview).not.toHaveBeenCalled()
  })
})
