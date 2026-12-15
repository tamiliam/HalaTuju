/**
 * @jest-environment jsdom
 *
 * THE OTHER END OF THE LIFECYCLE — a case that is off the review track for good.
 *
 * On 2026-08-18, 44 production records were found rendering a LIVE cockpit on a file nobody can
 * act on: a "Suggest interview questions" button (a billable Gemini call) on cases that never
 * held an interview, an editable justification and an Approve that would have stamped a verdict
 * and an award amount onto a rejected application, and a Check-2 box asserting "Nothing
 * outstanding — all student tasks are clear" on 43 records where nothing was ever asked.
 *
 * ⚠ THE RULE IS NOT "HIDE EVERYTHING ON A CLOSED CASE" — it is *hide a dead control, keep a
 * record*. A closed case that HOLDS an interview keeps the interview box; one that holds a
 * recorded verdict keeps the decision card, because that is the audit trail and it must survive.
 * Both halves are asserted below, because a test for only the first half would pass on a page
 * that deleted the evidence.
 *
 * ⚠ `closed` JOINED `CASE_CLOSED_STATES` on 2026-10-06 (TD-352). It used to be only the
 * successful end of a funded lifecycle; now an officer may close a STALLED case from any in-play
 * status, so a closed case may never have been decided. The same rule then applies to it: a
 * stalled close hides the dead controls, and a funded close keeps its records (the decision trail,
 * the interview) through the record arms — both halves are asserted at the bottom of this file.
 */
import { act, screen } from '@testing-library/react'

import { installCockpitConsoleGuard, renderCockpit, cockpitLoaded } from '@/test/renderCockpit'
import { buildInterviewSession } from '@/test/adminApplicationDetail'

installCockpitConsoleGuard()

const loaded = async () => {
  const student = await cockpitLoaded()
  await act(async () => { await import('./view/QcPanel'); await new Promise((r) => setTimeout(r, 0)) })
  return student
}

/** The panel headings, which are the honest signal for "is this whole card on the page". */
const DECISION = 'admin.scholarship.decision.title'
const INTERVIEW = 'admin.scholarship.interview.title'
/** TD-1131: the gap-spotter button's real labels (view/InterviewPanels.tsx:132-134). It used to look
 * for 'gaps.suggest', which is no key, so the absence checks could never fail. */
const GAPS_KEYS = ['gaps.button', 'gaps.more', 'gaps.running']

describe('an expired case — nothing was ever decided, so there is nothing to decide', () => {
  it('hides the decision and interview cards', async () => {
    // `expired` branches off `shortlisted`: the student never completed, the reminders lapsed and
    // the daily sweep closed the file. No verdict, no reviewer, no interview — so both cards are
    // pure dead control.
    renderCockpit({ role: 'super', writes: true, stage: 'expired' })
    await loaded()
    expect(screen.queryByText(DECISION)).toBeNull()
    expect(screen.queryByText(INTERVIEW)).toBeNull()
  })

  it('offers no live control anywhere in the review panel', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'expired' })
    await loaded()
    for (const key of ['recordVerdict.approve', 'recordVerdict.decline', 'recordVerdict.save',
                       ...GAPS_KEYS, 'interview.submit']) {
      expect(screen.queryByRole('button', { name: `admin.scholarship.${key}` })).toBeNull()
    }
  })

  it('says nothing about the student having no outstanding tasks', async () => {
    // "Nothing outstanding — all student tasks are clear" reads as an achievement. On 43 of the
    // 44 records nothing was outstanding because nothing was ever asked, and one of them was
    // rejected over the college named on their offer letter.
    renderCockpit({ role: 'super', writes: true, stage: 'expired' })
    await loaded()
    expect(screen.queryByText('admin.scholarship.outstanding.empty')).toBeNull()
  })

  it('but KEEPS a record that exists — a Check 2 box with items in it stays', async () => {
    // The mirror half. Hiding a record is a different mistake from hiding a dead control.
    renderCockpit({
      role: 'super', writes: true, stage: 'expired',
      build: { resolution_items: [{
        id: 900, fact: 'identity', code: 'ic_missing', params: {},
        prompt: 'Please upload your own IC.', kind: 'doc', doc_type: 'ic', status: 'open',
        source: 'officer', resolution_text: '', created_at: '2026-05-01T09:00:00.000Z',
        resolved_at: null,
      }] },
    })
    await loaded()
    expect(screen.getByText('admin.scholarship.outstanding.title')).toBeTruthy()
    expect(screen.queryByText('admin.scholarship.outstanding.empty')).toBeNull()
  })
})

describe('a rejected case with no verdict — the org-admin reject', () => {
  /** An org-admin rejected a stuck `shortlisted` applicant: immediate, irreversible, and with a
   *  written reason that is never emailed, so this screen is its whole audit surface. */
  const orgRejected = {
    status: 'rejected', rejection_category: 'incomplete',
    rejection_comments: 'No documents were supplied after four reminders.',
    rejected_by: 'orgadmin@example.test', rejected_by_name: 'Test Organisation Admin 06',
    rejected_at: '2026-06-01T09:00:00.000Z',
    officer_verdict: {}, verdict_reason: '', verdict_decided_at: null, verdict_decided_by: '',
    verdict_decided_by_name: '', interview_session: null, reporting_date: null,
  }

  it('hides the decision and interview cards', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'shortlisted', build: orgRejected })
    await loaded()
    expect(screen.queryByText(DECISION)).toBeNull()
    expect(screen.queryByText(INTERVIEW)).toBeNull()
  })

  it('shows the read-only record instead: the reason, who, and when', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'shortlisted', build: orgRejected })
    await loaded()
    expect(screen.getByText('admin.scholarship.orgReject.recordTitle')).toBeTruthy()
    expect(screen.getByText('No documents were supplied after four reminders.')).toBeTruthy()
    // The name and the date on ONE line: the header carries a submitted date too, so a
    // page-wide date query would pass on the wrong element.
    expect(screen.getByText(/Test Organisation Admin 06/).textContent).toContain('01/06/2026')
  })

  it('offers no way to reject it a second time', async () => {
    // `ORG_REJECT_FROM` is `shortlisted` only; a card rendered outside it is a button that 400s.
    renderCockpit({ role: 'org_admin', writes: true, stage: 'shortlisted', build: orgRejected })
    await loaded()
    expect(screen.queryByRole('button', { name: 'admin.scholarship.orgReject.start' })).toBeNull()
  })
})

describe('a rejected case WITH a verdict — the trail is the audit record and survives', () => {
  it('keeps the decision card and names BOTH people in order', async () => {
    // ⚠ A decline is a TWO-PERSON decision exactly like a recommend: the reviewer records it,
    // a QC upholds it. Rendering only "Declined by {rejected_by}" credited the whole decision to
    // the QC and erased the reviewer who interviewed the student (#56, owner 2026-07-25).
    renderCockpit({ role: 'super', writes: true, stage: 'rejected' })
    await loaded()
    expect(screen.getByText(DECISION)).toBeTruthy()
    const trail = screen.getAllByText(/admin\.scholarship\.(interviewedDeclinedBy|recordVerdict\.declineAcceptedBy)/)
    expect(trail).toHaveLength(2)
    expect(trail[0].textContent).toContain('admin.scholarship.interviewedDeclinedBy')
    expect(trail[0].textContent).toContain('Test Reviewer 01')
    expect(trail[1].textContent).toContain('admin.scholarship.recordVerdict.declineAcceptedBy')
    expect(trail[1].textContent).toContain('Test Quality Officer 02')
  })

  it('shows the frozen justification, and no box to edit it in', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'rejected' })
    await loaded()
    expect(screen.getByText('The evidence supports the conclusion recorded here.')).toBeTruthy()
    // Owner, 28 Nov 2026: the box has no "Justification and conclusion" heading.
    expect(screen.queryByText('admin.scholarship.recordVerdict.reasonLabel')).toBeNull()
    expect(screen.queryByPlaceholderText(
      'admin.scholarship.recordVerdict.reasonPlaceholder')).toBeNull()
    expect(screen.queryByRole('button',
      { name: 'admin.scholarship.recordVerdict.approve' })).toBeNull()
  })

  it('keeps the interview box, because the interview really happened', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'rejected' })
    await loaded()
    expect(screen.getByText(INTERVIEW)).toBeTruthy()
  })
})

describe('an open case — the justification box (owner, 28 Nov 2026)', () => {
  it('has no visible heading but keeps its accessible name', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'interviewing' })
    await loaded()
    const box = screen.getByLabelText('admin.scholarship.recordVerdict.reasonLabel')
    expect(box.tagName).toBe('TEXTAREA')
    const label = document.querySelector('label[for="verdict-reason"]')
    expect(label?.className).toContain('sr-only')
  })
})


describe('a closed case — TD-352: closed joined the off-ramps', () => {
  /** An officer closed a stalled case at `interviewing`: no verdict, no interview, no profile. */
  const stalled = {
    status: 'closed', closure_reason: 'stalled', closed_at: '2026-10-06T09:00:00.000Z',
    closed_by: 'officer@example.test', interview_session: null,
  }

  it('a stalled close at interviewing hides the decision and interview cards', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'interviewing', build: stalled })
    await loaded()
    expect(screen.queryByText(DECISION)).toBeNull()
    expect(screen.queryByText(INTERVIEW)).toBeNull()
    for (const key of ['recordVerdict.approve', 'recordVerdict.decline', 'recordVerdict.save',
                       ...GAPS_KEYS, 'interview.submit']) {
      expect(screen.queryByRole('button', { name: `admin.scholarship.${key}` })).toBeNull()
    }
  })

  it('a FUNDED close keeps its decision record and its interview — the audit trail survives', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'closed' })
    await loaded()
    expect(screen.getByText(DECISION)).toBeTruthy()
    expect(screen.getByText(INTERVIEW)).toBeTruthy()
    // …and the closed summary, as before.
    expect(screen.getByText('admin.closure.reason.graduated')).toBeTruthy()
  })
})

describe('closed before it was funded is not post-award (TD-352 review round 1, item 5)', () => {
  const RECOMMENDED_BY = /admin\.scholarship\.interviewedRecommendedBy/
  const WITNESS = 'admin.sources.witness.title'
  const sourceless = { source: null, referral_source: null }

  it('closed at interviewed on a DECLINE verdict: no "recommended by", no post-award chips, no witness card', async () => {
    renderCockpit({
      role: 'super', writes: true, stage: 'awaiting_qc',
      build: { outcome: 'decline', ...sourceless, status: 'closed', closure_reason: 'stalled',
               closed_at: '2026-10-06T09:00:00.000Z', closed_by: 'officer@example.test' },
    })
    await loaded()
    expect(screen.getByText(DECISION)).toBeTruthy()            // the recorded decline is the record
    expect(screen.queryByText(RECOMMENDED_BY)).toBeNull()
    expect(screen.queryByText('admin.scholarship.statuses.active')).toBeNull()
    expect(screen.queryByText('admin.scholarship.statuses.maintenance')).toBeNull()
    expect(screen.queryByText(WITNESS)).toBeNull()
  })

  it('a FUNDED close keeps all three', async () => {
    renderCockpit({ role: 'super', writes: true, stage: 'closed', build: sourceless })
    await loaded()
    expect(screen.getByText(RECOMMENDED_BY)).toBeTruthy()
    expect(screen.getByText('admin.scholarship.statuses.active')).toBeTruthy()
    expect(screen.getByText(WITNESS)).toBeTruthy()
  })
})

describe('TD-1131: the gap-spotter absence check can fail (positive control)', () => {
  it('a live interviewing case with an open (draft) interview DOES show the gap-spotter button, under a real key', async () => {
    // If GAPS_KEYS held a wrong key the absence checks above would pass for the wrong reason;
    // this shows the button is found, by one of those keys, where it should show.
    renderCockpit({ role: 'reviewer', writes: true, stage: 'interviewing',
                   build: { interview_session: buildInterviewSession({ status: 'draft', findings: {} }) } })
    await loaded()
    const found = GAPS_KEYS.filter((k) =>
      screen.queryByRole('button', { name: `admin.scholarship.${k}` }))
    expect(found.length).toBeGreaterThan(0)
  })
})
