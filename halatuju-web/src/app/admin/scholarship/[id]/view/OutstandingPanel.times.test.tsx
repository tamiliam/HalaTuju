/**
 * @jest-environment jsdom
 *
 * Request #74: each Outstanding item reads "Asked {time}", then "Uploaded {time}" (a document request) or
 * "Answered {time}" (a question, a confirm, a decline), from `answered_at`. Empty `answered_at` = "Asked" alone.
 */
import { render } from '@testing-library/react'
import { OutstandingPanel } from './OutstandingPanel'
import type { AdminResolutionItem, AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, vars?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_, k) => vars?.[k] ?? '') : key
}
const ITEM = (id: number, kind: string, answered_at: string | null, status = 'resolved', params: Record<string, unknown> = {}) => ({
  id, fact: 'income', code: 'x', params, prompt: 'Please say', kind, doc_type: 'salary_slip', status,
  source: 'officer', resolution_text: '', created_at: '2026-12-02T02:15:00Z', resolved_at: answered_at, answered_at,
}) as unknown as AdminResolutionItem

function lines(items: AdminResolutionItem[]) {
  const app = { status: 'interviewing', resolution_items: items, officer_requests: 'closed', query_sla: {} }
  const noop = () => {}
  const { container } = render(<OutstandingPanel app={app as unknown as AdminScholarshipDetail} t={t as never}
    busy="" canWrite decisionReopened={false} queryingLocked={false} lockReason={null} infoNote=""
    setInfoNote={noop} doRaiseQuery={noop} doActionResolution={noop} reqCategory="" reqQualifier=""
    reqDocNote="" setReqDocNote={noop} reqResolved={null} onReqCategory={noop} onReqQualifier={noop}
    doRequestDoc={noop} requestError="" />)
  return Array.from(container.querySelectorAll('[data-asked-line]')).map((n) => n.textContent)
}

it('an upload request reads Asked then Uploaded, in Malaysia time', () => {
  expect(lines([ITEM(1, 'doc', '2026-12-09T13:47:00Z')])[0]).toMatch(/^Asked 2 Dec(?: 2\d{3})?, 10:15 · Uploaded 9 Dec(?: 2\d{3})?, 21:47$/)
})
it('a question, a confirm and an "I do not have this" decline read Answered', () => {
  const out = lines([ITEM(1, 'clarify', '2026-12-09T13:47:00Z'), ITEM(2, 'confirm', '2026-12-09T13:47:00Z'),
    ITEM(3, 'doc', '2026-12-09T13:47:00Z')])
  expect(out[0]).toContain('· Answered ')
  expect(out[1]).toContain('· Answered ')
})
it('an open item, or one an admin or the system closed, shows Asked alone', () => {
  const out = lines([ITEM(1, 'doc', null, 'open'), ITEM(2, 'doc', null, 'resolved')])
  expect(out).toHaveLength(2)
  for (const o of out) { expect(o).toMatch(/^Asked 2 Dec/); expect(o).not.toMatch(/Uploaded|Answered/) }
})

it('an "I do not have this" decline on a document request reads Answered, not Uploaded', () => {
  const [out] = lines([ITEM(1, 'doc', '2026-12-09T13:47:00Z', 'resolved', { declined_reason: 'x' })])
  expect(out).toContain('Answered')
  expect(out).not.toContain('Uploaded')
})
it('a document request with no declined_reason (an upload that replaced a decline) reads Uploaded', () => {
  const [out] = lines([ITEM(1, 'doc', '2026-12-09T13:47:00Z', 'resolved', {})])
  expect(out).toContain('Uploaded')
})
