/**
 * @jest-environment jsdom
 *
 * Audit fix 1.2: staff see the true reason an IC PDF could not be opened, for the person the task names.
 * Synthetic data.
 */
import { render } from '@testing-library/react'
import { OutstandingPanel } from './OutstandingPanel'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}

const panel = (members: string[], documents: unknown[]) => {
  const item = { id: 5, fact: 'income', code: 'earner_ic_unreadable', params: { members }, prompt: '', kind: 'doc',
    doc_type: 'parent_ic', status: 'open', resolved_by: '', source: 'check2', resolution_text: '',
    created_at: '2026-11-07T04:46:00.000Z', resolved_at: null }
  const app = { status: 'interviewing', resolution_items: [item], documents, officer_requests: 'closed', query_sla: {} }
  const noop = () => {}
  return render(<OutstandingPanel app={app as unknown as AdminScholarshipDetail} t={t as never}
    busy="" canWrite decisionReopened={false} queryingLocked={false} lockReason={null} infoNote=""
    setInfoNote={noop} doRaiseQuery={noop} doActionResolution={noop} reqCategory="" reqQualifier=""
    reqDocNote="" setReqDocNote={noop} reqResolved={null} onReqCategory={noop} onReqQualifier={noop}
    doRequestDoc={noop} requestError="" />).container.textContent ?? ''
}
const doc = (id: number, member: string, err: string) => ({ id, doc_type: 'parent_ic', household_member: member, vision_error: err, uploaded_at: `2026-12-0${id}` })

describe('staff outstanding list, IC could not be opened', () => {
  it('names the password lock for the person whose file is locked', () => {
    expect(panel(['mother'], [doc(1, 'father', ''), doc(2, 'mother', 'pdf_password')])).toContain(t('scholarship.actionCentre.item.earner_ic_pdf_locked.desc'))
  })
  it("the father's ticket does not borrow the mother's lock", () => {
    expect(panel(['father'], [doc(1, 'father', ''), doc(2, 'mother', 'pdf_password')])).not.toContain(t('scholarship.actionCentre.item.earner_ic_pdf_locked.desc'))
  })
})
