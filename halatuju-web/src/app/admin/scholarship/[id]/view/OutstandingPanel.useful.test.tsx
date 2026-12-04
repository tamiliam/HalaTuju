/**
 * @jest-environment jsdom
 *
 * Income S2: the reviewer sees a small "Useful" tag on a Useful ask, and no tag on an Important
 * one (the approved reviewer screen). Tone only: nothing else on the row moves. Synthetic data.
 */
import { render, screen } from '@testing-library/react'
import { OutstandingPanel } from './OutstandingPanel'
import type { AdminResolutionItem, AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}

const ITEM = (id: number, code: string, doc_type: string, weight?: 'important' | 'useful'): AdminResolutionItem => ({
  id, fact: 'income', code, params: {}, prompt: '', kind: 'doc', doc_type,
  status: 'open', source: 'check2', resolution_text: '',
  created_at: '2026-11-07T04:46:00.000Z', resolved_at: null, ...(weight ? { weight } : {}),
} as unknown as AdminResolutionItem)

const panel = (items: AdminResolutionItem[]) => {
  const app = { status: 'interviewing', resolution_items: items, officer_requests: 'closed', query_sla: {} }
  const noop = () => {}
  return render(<OutstandingPanel app={app as unknown as AdminScholarshipDetail} t={t as never}
    busy="" canWrite decisionReopened={false} queryingLocked={false} lockReason={null} infoNote=""
    setInfoNote={noop} doRaiseQuery={noop} doActionResolution={noop} reqCategory="" reqQualifier=""
    reqDocNote="" setReqDocNote={noop} reqResolved={null} onReqCategory={noop} onReqQualifier={noop}
    doRequestDoc={noop} requestError="" />)
}

describe('the Useful tag on the reviewer panel (income S2)', () => {
  it('tags a Useful ask and leaves the Important one untagged', () => {
    panel([
      ITEM(1, 'father_income_proof_missing', 'salary_slip', 'important'),
      ITEM(2, 'water_bill_recheck', 'water_bill', 'useful'),
    ])
    const tags = screen.getAllByText('Useful')
    expect(tags).toHaveLength(1)
    expect(tags[0].closest('li')?.textContent).toMatch(/water/i)
    expect(tags[0].getAttribute('title')).toBe(en.admin.scholarship.outstanding.usefulTip)
  })

  it('shows no tag for a payload that predates the field', () => {
    panel([ITEM(3, 'water_bill_recheck', 'water_bill')])
    expect(screen.queryByText('Useful')).toBeNull()
  })

  it('keeps the Delete control on a Useful ask (nothing else on the row moves)', () => {
    panel([ITEM(2, 'water_bill_recheck', 'water_bill', 'useful')])
    expect(screen.getByText(en.admin.scholarship.caveats.delete)).toBeTruthy()
  })

  it.each([['en', en], ['ms', ms], ['ta', ta]])('%s: the tag and its tip are worded', (_lang, cat) => {
    const o = (cat as unknown as { admin: { scholarship: { outstanding: Record<string, string> } } })
      .admin.scholarship.outstanding
    expect(o.useful).toBeTruthy()
    expect(o.usefulTip).toBeTruthy()
  })
})
