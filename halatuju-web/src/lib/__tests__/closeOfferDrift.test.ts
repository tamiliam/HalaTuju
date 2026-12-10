/**
 * TD-352 — the cockpit's Close card offers exactly the reasons the api accepts, stage by stage.
 *
 * The rule (`closeOffer`) and its DRIFT half: the reasons-by-stage table is read from the api's
 * `closure.py`, so a change to what the server accepts turns this file red instead of leaving a
 * dropdown that answers `reason_not_allowed`.
 */
import {
  closeErrorKey, closeOffer, stageStatus, POST_AWARD_REASONS, POST_AWARD_STATUSES, PRE_AWARD_CLOSEABLE,
  PRE_AWARD_REASONS, PRE_AWARD_STATUSES,
} from '@/lib/closeOffer'
import { pyChoiceValues, pySeq, readApi } from '@/test/apiSource'

const sorted = (xs: readonly string[]) => [...xs].sort()

describe('closeOffer', () => {
  test.each(['submitted', 'recommended'])('%s → shown, pre-award, stalled + withdrawn only', (status) => {
    expect(closeOffer(status, true)).toEqual({ show: true, preAward: true, reasons: ['stalled', 'withdrawn'] })
  })
  // TD-488 (owner ruling 2026-11-07): close is extraordinary. At these stages the case is declined
  // (Reject, or the interview findings sent to QC), and the api answers `stage_not_closeable`.
  test.each(['shortlisted', 'profile_complete', 'interviewing', 'interviewed'])(
    '%s → no Close card, even for a super (TD-488)', (status) => {
      expect(closeOffer(status, true)).toEqual({ show: false, preAward: true, reasons: [] })
    })
  test('every pre-award stage is classified: closeable or not, nothing left over', () => {
    const shown = PRE_AWARD_STATUSES.filter((s) => closeOffer(s, true).show)
    expect(sorted(shown)).toEqual(sorted(PRE_AWARD_CLOSEABLE))
    for (const s of PRE_AWARD_CLOSEABLE) expect(PRE_AWARD_STATUSES).toContain(s)
  })
  test('awarded → no Close card: the offer is always out and nothing releases it (TD-366)', () => {
    expect(closeOffer('awarded', true)).toEqual({ show: false, preAward: false, reasons: [] })
  })
  test.each(['active', 'maintenance'])('%s → shown, the post-award list plus stalled', (status) => {
    expect(closeOffer(status, true)).toEqual({
      show: true, preAward: false,
      reasons: ['graduated', 'completed', 'withdrawn', 'lapsed', 'terminated', 'stalled'],
    })
  })
  test.each(PRE_AWARD_STATUSES)('%s, served flag false → no Close card (the api answers 403)', (status) => {
    expect(closeOffer(status, false)).toEqual({ show: false, preAward: true, reasons: [] })
  })
  // TD-921: a post-award close needs the served flag too (Manage applications), never key-blind.
  test.each(['active', 'maintenance'])('%s, served flag false → no Close card (the api answers 403)', (status) => {
    expect(closeOffer(status, false)).toEqual({ show: false, preAward: false, reasons: [] })
  })
  test('awarded stays hidden whatever the flag says', () => {
    expect(closeOffer('awarded', false).show).toBe(false)
  })
  test.each(['rejected', 'withdrawn', 'closed', 'expired', ''])('%s → no Close card', (status) => {
    expect(closeOffer(status, true).show).toBe(false)
    expect(closeOffer(status, true).reasons).toEqual([])
  })
})

describe('stageStatus — a closed case reads as post-award only with the milestone stamp', () => {
  const at = '2026-10-01T00:00:00Z'
  test('closed without the stamp reads as no stage', () => {
    expect(stageStatus({ status: 'closed', recommended_at: null }, 'recommended_at')).toBe('')
    expect(stageStatus({ status: 'closed', recommended_at: at, active_at: null }, 'active_at')).toBe('')
  })
  test('closed with it stays closed', () => {
    expect(stageStatus({ status: 'closed', recommended_at: at }, 'recommended_at')).toBe('closed')
    expect(stageStatus({ status: 'closed', active_at: at }, 'active_at')).toBe('closed')
  })
  test.each(['recommended', 'active', 'interviewed', 'rejected'])('%s is untouched, stamp or not', (status) => {
    expect(stageStatus({ status }, 'active_at')).toBe(status)
  })
  test('no application → no stage', () => {
    expect(stageStatus(null, 'active_at')).toBe('')
  })
})

describe('closeErrorKey', () => {
  test.each(['bad_reason', 'not_closeable', 'sponsorship_open', 'decline_pending', 'stage_not_closeable'])(
    '%s has its own sentence', (code) => {
      expect(closeErrorKey(code)).toBe(`admin.closure.error.${code}`)
    })
  test('reason_not_allowed shares the bad-reason sentence (a stale tab; no new en.json weight)', () => {
    expect(closeErrorKey('reason_not_allowed')).toBe('admin.closure.error.bad_reason')
  })
  test.each([undefined, '', 'Not found', 'forbidden', 'constructor'])('%s → generic', (code) => {
    expect(closeErrorKey(code)).toBe('admin.closure.error.generic')
  })
})

describe('drift — closure.py holds the same table', () => {
  const src = readApi('apps/scholarship/closure.py')

  test('the stage sets', () => {
    expect(sorted(pySeq(src, 'PRE_AWARD_STATUSES'))).toEqual(sorted(PRE_AWARD_STATUSES))
    expect(sorted(pySeq(src, 'POST_AWARD_STATUSES'))).toEqual(sorted(POST_AWARD_STATUSES))
    expect(sorted(pySeq(src, 'PRE_AWARD_CLOSEABLE'))).toEqual(sorted(PRE_AWARD_CLOSEABLE))
  })

  test('the reasons for each stage, in order', () => {
    expect(pySeq(src, 'PRE_AWARD_REASONS')).toEqual([...PRE_AWARD_REASONS])
    expect(pySeq(src, 'POST_AWARD_REASONS')).toEqual([...POST_AWARD_REASONS])
  })

  test('the two stages together are exactly the apply gate’s in-play set; the closeable pre-award stages plus post-award close', () => {
    // TD-488: CLOSEABLE_FROM is no longer the whole in-play set.
    expect(src).toMatch(/^CLOSEABLE_FROM = PRE_AWARD_CLOSEABLE \| POST_AWARD_STATUSES$/m)
    expect(src).not.toMatch(/^CLOSEABLE_FROM = IN_PLAY_STATUSES$/m)
    const inPlay = pySeq(readApi('apps/scholarship/services/apply_gate.py'), 'IN_PLAY_STATUSES')
    expect(inPlay.length).toBeGreaterThanOrEqual(9)
    expect(sorted([...PRE_AWARD_STATUSES, ...POST_AWARD_STATUSES])).toEqual(sorted(inPlay))
  })

  test('every reason offered is a model closure reason, and every model reason is offered somewhere', () => {
    const model = pyChoiceValues(readApi('apps/scholarship/models/application_choices.py'), 'CLOSURE_REASONS', false)
    expect(model.length).toBeGreaterThanOrEqual(6)
    expect(sorted(POST_AWARD_REASONS)).toEqual(sorted(model))
    for (const r of PRE_AWARD_REASONS) expect(model).toContain(r)
  })

  test('every refusal code the api raises has a sentence of its own kind, never the generic one', () => {
    const raised = [...src.matchAll(/ClosureError\('([a-z_]+)'/g)].map((m) => m[1])
    expect(raised.length).toBeGreaterThanOrEqual(4)
    // 'forbidden' never reaches the client as a code: the view answers it 403 (the role gate).
    for (const code of new Set(raised)) {
      if (code !== 'forbidden') expect(closeErrorKey(code)).not.toBe('admin.closure.error.generic')
    }
    expect(raised).toContain('forbidden')
  })
})
