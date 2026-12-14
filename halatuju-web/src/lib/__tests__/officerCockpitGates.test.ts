import {
  isClearAccept,
  isStuckAfterVerdict,
  verdictSaveOutcome,
  isQueryingLocked,
  isDecisionReady,
  decisionMissing,
  isApproveReady,
  verdictItemKey,
  headerTimeline,
  isPreSubmissionStage,
  showsDocumentsAndPredictionBoxes,
  showsPostSubmissionCards,
  rejectionTrail,
  type TimelineSource,
  type DecisionTrailInput,
} from '@/lib/officerCockpit'
import { fact } from '@/test/officerCockpitFixtures'
import type { AdminVerdictItem } from '@/lib/admin-api'
import enMessages from '@/messages/en.json'
import msMessages from '@/messages/ms.json'
import taMessages from '@/messages/ta.json'

// ── Officer-decision gates (lifted from page.tsx — TD audit 2026-06-14) ─────────

// ── isStuckAfterVerdict (the half-completed Approve) ──────────────────────────
//
// One Approve press saves the verdict and THEN submits the case. Saving the verdict is what
// locks the panel, so when the second half does not run the reviewer loses the button she needs
// — application 144, 1 to 7 September, freeable only by a super admin through Reopen, which is
// recorded as a correction against a reviewer who did nothing wrong (BrightPath #21).

describe('isStuckAfterVerdict', () => {
  const at = '2026-09-01T22:27:53Z'

  it('application 144: verdict recorded, never verified, still live → STUCK', () => {
    expect(isStuckAfterVerdict({
      status: 'interviewing', verdictDecidedAt: at, verifiedAt: null,
    })).toBe(true)
  })

  it('no verdict recorded → not stuck (nothing half-done)', () => {
    expect(isStuckAfterVerdict({
      status: 'interviewing', verdictDecidedAt: null, verifiedAt: null,
    })).toBe(false)
  })

  it('the accept DID run → not stuck, even while the status is still live', () => {
    // ⚠ KEYED ON `verified_at`, NOT THE STATUS: that field is the record of whether the second
    // half ever ran. A status-only check would unlock a case that moved on and came back.
    expect(isStuckAfterVerdict({
      status: 'interviewed', verdictDecidedAt: at, verifiedAt: '2026-09-07T07:27:29Z',
    })).toBe(false)
  })

  it('a rejected case is not live and stays locked', () => {
    expect(isStuckAfterVerdict({
      status: 'rejected', verdictDecidedAt: at, verifiedAt: null,
    })).toBe(false)
  })

  // ── The decline ROAD (BrightPath #24) ──
  //
  // ⚠ THIS PAIR REPLACES A FIXTURE THAT ASSERTED THE PAST. The old test called itself "a DECLINE
  // is untouched" and passed `status: 'rejected'` — the shape a reviewer's decline had until
  // 2026-07-19. Since then a decline goes to QC like a recommendation: status 'interviewed', and
  // `verified_at` is NEVER stamped on that road. So the old fixture could not reach the branch it
  // named, and every declined case awaiting QC read as stuck, telling the reviewer to press
  // Approve — which would have overwritten her decline with a recommendation.
  it('a DECLINE sent to QC is NOT stuck, even with no verified stamp', () => {
    // Application 32, live: declined 11 Sep, awaiting QC, verified_at null for ever.
    expect(isStuckAfterVerdict({
      status: 'interviewed', verdictDecidedAt: at, verifiedAt: null, outcome: 'decline',
    })).toBe(false)
  })

  it('a DECLINE whose submit never ran IS stuck — the reviewer keeps her button', () => {
    // The decline road has its own half-completed press: the verdict saved, submit-decline did
    // not run, so the case never reached 'interviewed'. She must be able to finish it herself —
    // the same protection application 144 was given.
    for (const s of ['shortlisted', 'profile_complete', 'interviewing']) {
      expect(isStuckAfterVerdict({
        status: s, verdictDecidedAt: at, verifiedAt: null, outcome: 'decline',
      })).toBe(true)
    }
  })

  it('an ACCEPT at awaiting-QC with no stamp is still stuck — the old rule survives', () => {
    // ⚠ The fix must not widen into "anything at interviewed is fine": on the RECOMMEND road the
    // stamp is exactly what proves the submit ran, and its absence is application 144's fault.
    expect(isStuckAfterVerdict({
      status: 'interviewed', verdictDecidedAt: at, verifiedAt: null, outcome: 'accept',
    })).toBe(true)
  })

  it('with no outcome recorded it behaves as before (keyed on the stamp)', () => {
    expect(isStuckAfterVerdict({
      status: 'interviewing', verdictDecidedAt: at, verifiedAt: null,
    })).toBe(true)
  })

  it('a decided case never reopens itself: recommended / awarded / closed are not stuck', () => {
    for (const s of ['recommended', 'awarded', 'active', 'maintenance', 'closed', 'withdrawn', 'expired']) {
      expect(isStuckAfterVerdict({ status: s, verdictDecidedAt: at, verifiedAt: null })).toBe(false)
    }
  })
})

describe('isClearAccept', () => {
  it('true when the profile is complete and the case is live', () => {
    expect(isClearAccept(true, 'interviewing')).toBe(true)
  })
  it('false when profile is not complete', () => {
    expect(isClearAccept(false, 'interviewing')).toBe(false)
  })
  it('false when status is not a live state', () => {
    expect(isClearAccept(true, 'active')).toBe(false)
  })

  // ── BrightPath #20 ────────────────────────────────────────────────────────────
  // The four Pass/Fail marks are the reviewer's scorecard OF THE AI (see audit.py:
  // "the 'how good is the AI' signal"). They must never gate the student's case.
  //
  // ⚠ WRITTEN FROM THE SHAPE OF PRODUCTION, NOT FROM THE CODE. This is application 73
  // exactly as it stood on 2026-08-24: identity/academic/pathway rated pass, income rated
  // FAIL (our payslip reading was poor — the reviewer was right to say so), overall accept,
  // profile complete, case at 'interviewing'. Under the old signature this returned false,
  // the submit was skipped in silence, and the case sat for fourteen days. There is now no
  // parameter through which a rating could reach this decision at all.
  it('ignores a Fail rating — application 73, the case that sat for fourteen days', () => {
    expect(isClearAccept(true, 'interviewing')).toBe(true)
  })
})

describe('verdictSaveOutcome', () => {
  const base = { acceptRequested: true, accepted: false, handoffReady: true, status: 'interviewing' }

  it('accepted when the submit went through', () => {
    expect(verdictSaveOutcome({ ...base, accepted: true })).toBe('accepted')
  })
  it('saved when no submit was asked for', () => {
    expect(verdictSaveOutcome({ ...base, acceptRequested: false })).toBe('saved')
  })
  it('names the outstanding steps when the profile is incomplete', () => {
    expect(verdictSaveOutcome({ ...base, handoffReady: false })).toBe('not_submitted_incomplete')
  })
  it('names the stage when the case is past submitting', () => {
    expect(verdictSaveOutcome({ ...base, status: 'active' })).toBe('not_submitted_status')
  })
  it('stays quiet when the submit itself threw — the caller has already shown that error', () => {
    // Asked for, allowed, still not accepted: verifyAcceptApplication rejected and setError
    // has spoken. A second, vaguer line here would bury the real one.
    expect(verdictSaveOutcome(base)).toBe('saved')
  })

  // ⚠ Application 73's shape again, one layer up: a Fail rating must no longer produce a
  // not-submitted outcome, because it no longer produces a skipped submit.
  it('does not report not-submitted for a case that is complete and live', () => {
    expect(verdictSaveOutcome({ ...base, accepted: true })).toBe('accepted')
  })
})

describe('isQueryingLocked', () => {
  it('locks once the interview is submitted, regardless of status', () => {
    expect(isQueryingLocked('shortlisted', 'submitted')).toBe(true)
  })
  it('locks on a terminal/decided status', () => {
    expect(isQueryingLocked('rejected', undefined)).toBe(true)
    expect(isQueryingLocked('recommended', 'draft')).toBe(true)
    expect(isQueryingLocked('maintenance', 'draft')).toBe(true)
  })
  it('open while still shortlisted with a draft (or no) interview', () => {
    expect(isQueryingLocked('shortlisted', 'draft')).toBe(false)
    expect(isQueryingLocked('profile_complete', undefined)).toBe(false)
  })
})

describe('isDecisionReady', () => {
  const all = { identity: 'pass', academic: 'fail', pathway: 'pass', income: 'pass' }
  it('true when interview submitted AND complete, all four facts pass/fail, and a reason is written', () => {
    expect(isDecisionReady('submitted', all, 'Solid case.', true)).toBe(true)
  })
  it('false until the interview is submitted', () => {
    expect(isDecisionReady('draft', all, 'Solid case.', true)).toBe(false)
  })
  it('⚠ TD-253: false on a SUBMITTED interview that leaves an agenda item unanswered (app #32)', () => {
    // The status word alone let an interview with findings = {} wake Approve and Decline.
    expect(isDecisionReady('submitted', all, 'Solid case.', false)).toBe(false)
  })
  it('false when a fact has no pass/fail yet', () => {
    expect(isDecisionReady('submitted', { ...all, pathway: '' }, 'reason', true)).toBe(false)
  })
  it('false when the reason is blank/whitespace', () => {
    expect(isDecisionReady('submitted', all, '   ', true)).toBe(false)
  })
})

describe('decisionMissing (request #70)', () => {
  const all = { identity: 'pass', academic: 'fail', pathway: 'pass', income: 'pass' }
  it('nothing missing when everything is done', () => {
    expect(decisionMissing('submitted', all, 'Solid case.', 0)).toEqual([])
  })
  it('findings not submitted, alone', () => {
    expect(decisionMissing('draft', all, 'x', 0)).toEqual([{ kind: 'findings_not_submitted' }])
    expect(decisionMissing(undefined, all, 'x', 0)).toEqual([{ kind: 'findings_not_submitted' }])
  })
  it('unanswered questions, alone, with the count', () => {
    expect(decisionMissing('submitted', all, 'x', 2)).toEqual([{ kind: 'findings_unanswered', count: 2 }])
  })
  it('unrated facts, alone, in the card order', () => {
    expect(decisionMissing('submitted', { ...all, income: '', academic: '' }, 'x', 0))
      .toEqual([{ kind: 'facts_unrated', facts: ['academic', 'income'] }])
  })
  it('empty or blank conclusion, alone', () => {
    expect(decisionMissing('submitted', all, '   ', 0)).toEqual([{ kind: 'conclusion_empty' }])
  })
  it('all together, in the page order: interview, AI rating, conclusion', () => {
    expect(decisionMissing('draft', {}, '', 3).map((i) => i.kind))
      .toEqual(['findings_not_submitted', 'facts_unrated', 'conclusion_empty'])
    expect(decisionMissing('submitted', {}, '', 3).map((i) => i.kind))
      .toEqual(['findings_unanswered', 'facts_unrated', 'conclusion_empty'])
  })
  it('isDecisionReady is exactly "nothing missing"', () => {
    for (const st of ['submitted', 'draft']) for (const n of [0, 1]) for (const r of ['', 'x'])
      for (const v of [all, {}]) {
        expect(isDecisionReady(st, v, r, n === 0)).toBe(decisionMissing(st, v, r, n).length === 0)
      }
  })
})

describe('isApproveReady', () => {
  it('requires decisionReady AND an assistance amount', () => {
    expect(isApproveReady(true, true)).toBe(true)
    expect(isApproveReady(true, false)).toBe(false)
    expect(isApproveReady(false, true)).toBe(false)
  })
})

describe('verdictItemKey — STR-not-current resolves to a flat per-status key', () => {
  const item = (code: string, params: Record<string, string | number | string[]> = {}): AdminVerdictItem =>
    ({ code, params })
  it('maps str_not_current + status to the suffixed key (the custom t has no ICU select)', () => {
    expect(verdictItemKey(item('str_not_current', { status: 'wrong_type' }))).toBe('str_not_current_wrong_type')
    expect(verdictItemKey(item('str_not_current', { status: 'rejected' }))).toBe('str_not_current_rejected')
    expect(verdictItemKey(item('str_not_current', { status: 'stale' }))).toBe('str_not_current_stale')
    expect(verdictItemKey(item('str_not_current', { status: 'future' }))).toBe('str_not_current_future')
    expect(verdictItemKey(item('str_not_current', { status: 'unreadable' }))).toBe('str_not_current_unreadable')
    expect(verdictItemKey(item('str_not_current', { status: 'unconfirmed' }))).toBe('str_not_current_unconfirmed')
  })
  it('defaults a status-less str_not_current to the approved-but-dateless (unconfirmed) copy', () => {
    expect(verdictItemKey(item('str_not_current'))).toBe('str_not_current_unconfirmed')
  })
  it('request #62 review 2: one checked grade reads the singular copy, in all three locales', () => {
    expect(verdictItemKey(item('grades_verified', { count: 1 }))).toBe('grades_verified_one')
    expect(verdictItemKey(item('grades_verified', { count: 4 }))).toBe('grades_verified')
    for (const m of [enMessages, msMessages, taMessages]) {
      const items = (m as unknown as { admin: { scholarship: { verdict: { item: Record<string, string> } } } }).admin.scholarship.verdict.item
      expect(items.grades_verified_one).toBeTruthy()
      expect(items.grades_verified_one).not.toMatch(/\{count\}/)
    }
  })
  it('passes every other item code through unchanged', () => {
    expect(verdictItemKey(item('income_salary_probable', { amount: 4200 }))).toBe('income_salary_probable')
    expect(verdictItemKey(item('earner_ic_missing', { members: ['father'] }))).toBe('earner_ic_missing')
  })
})

describe('headerTimeline — the cockpit header lifecycle chips', () => {
  const src = (over: Partial<TimelineSource>): TimelineSource => ({
    status: 'submitted',
    submitted_at: '2026-01-01T00:00:00Z',
    recommended_at: '2026-02-01T00:00:00Z',
    awarded_at: '2026-03-01T00:00:00Z',
    active_at: '2026-04-01T00:00:00Z',
    maintenance_at: '2026-05-01T00:00:00Z',
    ...over,
  })

  it('returns null before recommendation (header keeps its default Submitted·Applied·Assigned line)', () => {
    for (const status of ['submitted', 'shortlisted', 'profile_complete', 'interviewing', 'interviewed', 'rejected']) {
      expect(headerTimeline(src({ status }))).toBeNull()
    }
  })

  it('shows Submitted·Recommended·Awarded once recommended (and while awarded)', () => {
    for (const status of ['recommended', 'awarded']) {
      const steps = headerTimeline(src({ status }))
      expect(steps?.map((s) => s.labelKey)).toEqual(['submitted', 'recommended', 'awarded'])
      expect(steps?.map((s) => s.at)).toEqual([
        '2026-01-01T00:00:00Z', '2026-02-01T00:00:00Z', '2026-03-01T00:00:00Z',
      ])
    }
  })

  it('pivots to Awarded·Active·Maintenance once active (and while maintenance/closed)', () => {
    for (const status of ['active', 'maintenance', 'closed']) {
      const steps = headerTimeline(src({ status }))
      expect(steps?.map((s) => s.labelKey)).toEqual(['awarded', 'active', 'maintenance'])
      expect(steps?.map((s) => s.at)).toEqual([
        '2026-03-01T00:00:00Z', '2026-04-01T00:00:00Z', '2026-05-01T00:00:00Z',
      ])
    }
  })

  it('leaves a not-yet-reached step pending (null date → the header renders "—")', () => {
    const steps = headerTimeline(src({ status: 'recommended', awarded_at: null }))
    expect(steps?.find((s) => s.labelKey === 'awarded')?.at).toBeNull()
  })
})

describe('pre-submission stage gate (shortlisted card hiding)', () => {
  it('F1 / I-6: Documents and AI Prediction are hidden at submitted only', () => {
    expect(showsDocumentsAndPredictionBoxes('submitted')).toBe(false)
    for (const s of ['shortlisted', 'profile_complete', 'interviewing', 'rejected', 'awarded']) {
      expect(showsDocumentsAndPredictionBoxes(s)).toBe(true)
    }
  })

  it('only submitted and shortlisted count as pre-submission', () => {
    expect(isPreSubmissionStage('shortlisted')).toBe(true)
    expect(isPreSubmissionStage('submitted')).toBe(true)
    for (const s of ['profile_complete', 'interviewing', 'interviewed', 'recommended',
      'awarded', 'active', 'maintenance', 'closed', 'rejected', '']) {
      expect(isPreSubmissionStage(s)).toBe(false)
    }
    expect(isPreSubmissionStage(null)).toBe(false)
    expect(isPreSubmissionStage(undefined)).toBe(false)
  })

  it('hides the verdict-flow / projection / profile cards at shortlisted only', () => {
    expect(showsPostSubmissionCards('shortlisted')).toBe(false)
    expect(showsPostSubmissionCards('submitted')).toBe(false)
    expect(showsPostSubmissionCards('profile_complete')).toBe(true)
    expect(showsPostSubmissionCards('interviewed')).toBe(true)
    expect(showsPostSubmissionCards('active')).toBe(true)
  })

  it('is consistent with isDecisionReady: a shortlisted app can never be decision-ready', () => {
    // Submitting Step 2 is what leaves 'shortlisted', so there is no submitted interview —
    // the Recommendation buttons could never enable, which is why the card is hidden.
    const allPass = { identity: 'pass', academic: 'pass', pathway: 'pass', need: 'pass' } as never
    expect(isDecisionReady(undefined, allPass, 'a reason', true)).toBe(false)
    expect(showsPostSubmissionCards('shortlisted')).toBe(false)
  })
})

describe('rejectionTrail — a decline names the reviewer AND the QC', () => {
  function rejected(over: Partial<DecisionTrailInput> = {}): DecisionTrailInput {
    return {
      officer_verdict: {},
      verdict_decided_by: '',
      verdict_decided_by_name: '',
      verdict_decided_at: null,
      recommended_by: '',
      recommended_by_name: '',
      recommended_at: null,
      rejected_by: 'reviewerb@example.com',
      rejected_by_name: 'Reviewer Contoh B',
      rejected_at: '2026-07-23T00:00:00Z',
      last_decision_reopen: null,
      ...over,
    }
  }

  // The #56 case: Reviewer Contoh A interviewed and recorded the decline, Reviewer B QC-accepted it. Before
  // this, the card read a lone "Declined by Reviewer B" — the reviewer had vanished from the record.
  it('shows reviewer-declined then QC-accepted-the-decline (the #56 case)', () => {
    const steps = rejectionTrail(rejected({
      officer_verdict: { overall: 'decline' },
      verdict_decided_by: 'reviewera@example.com',
      verdict_decided_by_name: 'Reviewer Contoh A',
      verdict_decided_at: '2026-07-22T00:00:00Z',
    }))
    expect(steps).toEqual([
      { kind: 'reviewerDeclined', name: 'Reviewer Contoh A', date: '2026-07-22T00:00:00Z' },
      { kind: 'qcAcceptedDecline', name: 'Reviewer Contoh B', date: '2026-07-23T00:00:00Z' },
    ])
  })

  it('collapses to one step when the same person recorded and confirmed (a super)', () => {
    const steps = rejectionTrail(rejected({
      officer_verdict: { overall: 'decline' },
      verdict_decided_by: 'ReviewerB@Example.com',   // case-insensitive match
      verdict_decided_by_name: 'Reviewer Contoh B',
      verdict_decided_at: '2026-07-22T00:00:00Z',
    }))
    expect(steps.map((s) => s.kind)).toEqual(['reviewerDeclined', 'declined'])
  })

  it('keeps the one-line record for a rejection with no recorded verdict', () => {
    // Engine buckets (merit/need/ineligible) and the org-admin reject at shortlisted.
    expect(rejectionTrail(rejected())).toEqual([
      { kind: 'declined', name: 'Reviewer Contoh B', date: '2026-07-23T00:00:00Z' },
    ])
  })

  it('threads a QC reopen of a RECOMMEND: recommended → reopened (with reason) → declined', () => {
    const steps = rejectionTrail(rejected({
      officer_verdict: { overall: 'accept' },
      verdict_decided_by: 'reviewerc@example.com',
      verdict_decided_by_name: 'Reviewer Contoh C',
      verdict_decided_at: '2026-07-22T00:00:00Z',
      last_decision_reopen: {
        reopened_by: 'reviewerb@example.com',
        reopened_by_name: 'Reviewer Contoh B',
        reviewer_name: 'Reviewer Contoh C',
        reason: 'Merit is 5A-, not selected.',
        created_at: '2026-07-23T00:00:00Z',
      },
    }))
    expect(steps.map((s) => s.kind)).toEqual(['reviewerRecommended', 'reopened', 'declined'])
    // A reopened case's reviewer line carries NO date — verdict_decided_at is the latest
    // re-record, not the recommendation the reopen refers to.
    expect(steps[0].date).toBeNull()
    expect(steps[1]).toMatchObject({ reason: 'Merit is 5A-, not selected.' })
  })

  it('threads a reopened DECLINE: declined → reopened → QC accepted the decline', () => {
    const steps = rejectionTrail(rejected({
      officer_verdict: { overall: 'decline' },
      verdict_decided_by: 'reviewera@example.com',
      verdict_decided_by_name: 'Reviewer Contoh A',
      verdict_decided_at: '2026-07-22T00:00:00Z',
      last_decision_reopen: {
        reopened_by: 'reviewerb@example.com', reopened_by_name: 'Reviewer Contoh B',
        reviewer_name: 'Reviewer Contoh A', reason: 'Confirm with the student first.',
        created_at: '2026-07-22T06:00:00Z',
      },
    }))
    expect(steps.map((s) => s.kind)).toEqual(['reviewerDeclined', 'reopened', 'qcAcceptedDecline'])
  })

  it('keeps the recommend trail on a post-award contractual decline', () => {
    const steps = rejectionTrail(rejected({
      officer_verdict: { overall: 'accept' },
      verdict_decided_by: 'reviewerd@example.com',
      verdict_decided_by_name: 'Reviewer Contoh D',
      verdict_decided_at: '2026-07-22T00:00:00Z',
      recommended_by: 'reviewerb@example.com',
      recommended_by_name: 'Reviewer Contoh B',
      recommended_at: '2026-07-23T00:00:00Z',
    }))
    expect(steps.map((s) => s.kind)).toEqual([
      'reviewerRecommended', 'qcAcceptedRecommendation', 'declined',
    ])
  })

  it('falls back to the email, then an em dash, when no name is resolved', () => {
    expect(rejectionTrail(rejected({ rejected_by_name: '' }))[0].name).toBe('reviewerb@example.com')
    expect(rejectionTrail(rejected({ rejected_by_name: '', rejected_by: '' }))[0].name).toBe('—')
  })
})
