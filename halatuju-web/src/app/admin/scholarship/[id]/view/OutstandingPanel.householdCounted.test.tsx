/**
 * @jest-environment jsdom
 *
 * TD-1054: staff see who the household-size ask counted, under the detail, worded about the student.
 */
import { render, screen } from '@testing-library/react'
import { OutstandingPanel } from './OutstandingPanel'
import type { AdminResolutionItem, AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string, p?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_, k) => String(p?.[k] ?? '')) : key
}

const ITEM = (counted: unknown): AdminResolutionItem => ({
  id: 5, fact: 'income', code: 'household_size_confirm', params: { described: 4, size: 2 }, prompt: '',
  kind: 'confirm', doc_type: '', status: 'open', source: 'check2', resolution_text: '',
  created_at: '2026-11-07T04:46:00.000Z', resolved_at: null, counted,
} as unknown as AdminResolutionItem)

const panel = (item: AdminResolutionItem) => {
  const app = { status: 'interviewing', resolution_items: [item], officer_requests: 'closed', query_sla: {} }
  const noop = () => {}
  return render(<OutstandingPanel app={app as unknown as AdminScholarshipDetail} t={t as never}
    busy="" canWrite decisionReopened={false} queryingLocked={false} lockReason={null} infoNote=""
    setInfoNote={noop} doRaiseQuery={noop} doActionResolution={noop} reqCategory="" reqQualifier=""
    reqDocNote="" setReqDocNote={noop} reqResolved={null} onReqCategory={noop} onReqQualifier={noop}
    doRequestDoc={noop} requestError="" />)
}

it('shows who was counted, about the student', () => {
  panel(ITEM([{ who: 'you', n: 1 }, { who: 'mother', n: 1 }, { who: 'siblings', n: 2 }]))
  const el = screen.getByText('Who was counted: The student, Their mother, Brothers and sisters (in school, studying, or at home) (2)')
  expect(el.className).toContain('text-xs')
})

it('shows no line when counted is null', () => {
  panel(ITEM(null))
  expect(screen.queryByText(/Who was counted/)).toBeNull()
})
