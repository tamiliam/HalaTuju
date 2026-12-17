/**
 * TD-1458 (owner, request #1219, 17 Dec 2026): a utility bill in another person's name is
 * information only. The anomaly stays in the served list (the drawer's grey chip is the officer's
 * quiet note) but it is never an interview question, so it is never owed an answer and never holds
 * the interview open. The api leaves it off the same way (`interview_completeness.QUIET_ANOMALIES`).
 */
import { deriveCockpit } from './deriveCockpit'
import { ANOMALY_CHECK2_OWNER } from './shared'
import { QUIET_ANOMALIES } from '@/lib/interviewCompleteness'
import { buildApplicationDetail } from '@/test/adminApplicationDetail'

const t = (key: string) => key

function derive(codes: string[]) {
  const app = buildApplicationDetail('interviewing', {
    anomalies: codes.map((code) => ({ code, params: { name: 'X' } })),
    interview_agenda: [],
    interview_gaps: [],
  })
  return deriveCockpit(app, t, {}, {}, '')
}

describe('a QUIET anomaly is a note, not an interview question (TD-1458)', () => {
  it('the bill in another person\'s name is quiet and no longer bridged to Check 2', () => {
    expect(QUIET_ANOMALIES.has('utility_holder_unknown')).toBe(true)
    expect(ANOMALY_CHECK2_OWNER).not.toHaveProperty('utility_holder_unknown')
  })

  it('is left off the agenda while an ordinary flag stays on it', () => {
    const codes = derive(['utility_holder_unknown', 'household_size_one']).agendaItems.map((i) => i.code)
    expect(codes).not.toContain('utility_holder_unknown')
    expect(codes).toContain('household_size_one')
  })

  it('a case with only this note has nothing left to answer', () => {
    const c = derive(['utility_holder_unknown'])
    expect(c.agendaItems).toEqual([])
    expect(c.interviewUnansweredCount).toBe(0)
  })
})
