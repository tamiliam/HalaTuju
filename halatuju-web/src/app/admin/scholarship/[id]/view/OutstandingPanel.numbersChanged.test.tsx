/**
 * @jest-environment jsdom
 *
 * Item 9: a household-size answer the student gave on numbers that have since changed stays in the
 * answered list, with one grey note and no tick. Synthetic data.
 */
import { render, screen } from '@testing-library/react'
import { OutstandingPanel } from './OutstandingPanel'
import type { AdminResolutionItem, AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}

const NOTE = 'The household numbers changed after the student confirmed these.'

const ITEM = (numbersChanged: boolean | undefined): AdminResolutionItem => ({
  id: 5, fact: 'income', code: 'household_size_confirm', params: { described: 5, size: 2 }, prompt: '',
  kind: 'confirm', doc_type: '', status: 'resolved', resolved_by: 'student', source: 'check2',
  resolution_text: 'confirmed', created_at: '2026-11-07T04:46:00.000Z', resolved_at: '2026-11-08T04:46:00.000Z',
  numbers_changed: numbersChanged,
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

describe('a household-size answer on numbers that changed', () => {
  it('shows the grey note and no tick', () => {
    panel(ITEM(true))
    expect(t('admin.scholarship.outstanding.numbersChanged')).toBe(NOTE)
    expect(screen.getByText(NOTE)).toBeTruthy()
    expect(screen.queryByLabelText('Answered')).toBeNull()
    expect(screen.getByLabelText('Numbers changed')).toBeTruthy()
  })

  it.each([[false], [undefined]])('numbers_changed=%s: the usual tick and no note', (flag) => {
    panel(ITEM(flag))
    expect(screen.queryByText(NOTE)).toBeNull()
    expect(screen.getByLabelText('Answered')).toBeTruthy()
  })
})
