/**
 * @jest-environment jsdom
 */
/**
 * Bundle trim (chip S3 Phase B): the income Checks panel builder (`lib/incomePanel.ts`) is its own chunk,
 * fetched only when a salary slip, EPF statement or support document opens. While it loads the panel holds
 * the block's place with an aria-busy placeholder; a document of any other type never asks for it.
 */
import { render, screen, waitFor } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const mockBuilder = jest.fn()
jest.mock('@/lib/incomePanel', () => {
  const actual = jest.requireActual('@/lib/incomePanel')
  return { ...actual, incomeChecksFor: (...a: unknown[]) => { mockBuilder(...a); return actual.incomeChecksFor(...a) } }
})

const base = { household_member: 'father', original_filename: 'x.pdf', storage_path: 'x', uploaded_at: '2026-10-30T00:00:00Z',
  superseded_at: null, download_url: 'https://example.test/x.pdf', content_type: 'application/pdf', chips: [], chip_pill: 'verified' }
const slip = { ...base, id: 5, doc_type: 'salary_slip', figure_refused: false,
  income_proof_check: { name: 'SAMPLE EARNER SLIP', nric: '700101010001', member: 'father', ic_present: true,
    name_status: 'match', nric_status: 'match', points: [{ key: 'amount', value: '1500' }, { key: 'period', value: 'Jan 2001' }] } }
const resultsSlip = { ...base, id: 8, doc_type: 'results_slip' }

function open(doc: unknown) {
  const app = { name: 'SAMPLE STUDENT', father_name: 'SAMPLE FATHER', mother_name: '', other_family_members: [],
    income_route: 'salary', income_earner: '', documents: [doc], verdict: [] } as unknown as AdminScholarshipDetail
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  return viewer as unknown as ViewerDoc
}

beforeEach(() => mockBuilder.mockClear())

test('a salary slip: the panel holds its place, then the income checks appear', async () => {
  const { container } = render(<DocChecksPanel checks={open(slip).checks!} />)
  expect(container.querySelector('[data-income-checks-loading]')?.getAttribute('aria-busy')).toBe('true')
  expect(await screen.findByText('SAMPLE EARNER SLIP')).toBeTruthy()
  expect(container.querySelector('[data-income-checks]')).not.toBeNull()
  expect(container.querySelector('[data-income-checks-loading]')).toBeNull()
  expect(mockBuilder).toHaveBeenCalledTimes(1)
})

test('a non-income document never loads the income chunk', async () => {
  const checks = open(resultsSlip).checks!
  expect(checks.loadIncome).toBeUndefined()
  const { container } = render(<DocChecksPanel checks={checks} />)
  await waitFor(() => expect(container.querySelector('[data-checks-panel]')).not.toBeNull())
  expect(container.querySelector('[data-income-checks-loading]')).toBeNull()
  expect(mockBuilder).not.toHaveBeenCalled()
})

test('a loader that rejects shows the load-failed line and no income block', async () => {
  const checks = { chips: [], pill: 'verified', loadIncome: () => Promise.reject(new Error('chunk gone')) } as unknown as Parameters<typeof DocChecksPanel>[0]['checks']
  const { container } = render(<DocChecksPanel checks={checks} />)
  expect((await screen.findByRole('alert')).textContent).toBe(t('admin.sourceConsole.loadFailed'))
  expect(container.querySelector('[data-income-checks]')).toBeNull()
  expect(container.querySelector('[data-income-checks-loading]')).toBeNull()
})
