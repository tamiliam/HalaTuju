/**
 * @jest-environment jsdom
 *
 * TD-965 B1 (owner 12 Dec 2026: every page is No access / View / View and change; a page's actions answer
 * to that page's own permission). The Spending page opens on Spending View (`spending_read`,
 * `spending.view`) and its writes — correct a category, flag / note / clear a shop — on Spending Change
 * (`spending_write`, `spending.edit`), as the server's doors (A3). Written from the harm:
 *
 *  * a View holder offered a category box or a Flag button would press into a 403;
 *  * a Change holder (the old key `spending` serves both keys) must keep every control it has today;
 *  * neither key: no page at all.
 */
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import SpendingPage from './page'
import * as api from '@/lib/admin-api'

let mockRole: Record<string, unknown> = {}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
jest.mock('@/lib/admin-auth-context', () => ({ useAdminAuth: () => ({ token: 'tok', role: mockRole }) }))
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn(), replace: jest.fn() }) }))
jest.mock('@/lib/admin-api')
const mockApi = api as jest.Mocked<typeof api>

const OVERVIEW: api.SpendingOverview = {
  totals: { spent: '20.00', placed: '20.00', unplaced: '0.00', placed_pct: 100, merchants_to_check: 0 },
  merchants: [{ merchant: 'WATCHED STALL', category: 'food', decided_by: 'rule', visits: 2, total: '20.00',
                last_seen: '2026-08-30', held_back: 0, decided_at: '2026-09-01T00:00:00Z', flagged: true }],
  students: [],
  wallet_gaps: { unseen_students: [], shared_wallets: {}, data_to: '2026-08-31' },
  categories: [{ code: 'food', label: 'Food & drink' }, { code: 'unsorted', label: 'Not yet sorted' }],
}
const LOG = { merchant: 'WATCHED STALL', flagged: true, notes: [
  { kind: 'open' as const, body: 'Looks like a person.', author: 'a@example.test', at: '2026-10-01T09:00:00Z' }] }

/** A team member with these served v2 keys (the label grants nothing; NAVKEYS). */
const member = (page_keys: string[]) => ({ role: 'reviewer', owning_org_id: 11, permissions: ['review'], page_keys })

const categoryBoxes = () => screen.queryAllByRole('combobox', {
  name: (n: string) => n.startsWith('admin.spending.col.countedAs'),
})
const flags = () => screen.findAllByRole('button', { name: (n: string) => n.startsWith('admin.spending.flag.col — ') })

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.getSpendingOverview.mockResolvedValue(OVERVIEW)
  mockApi.getMerchantFlag.mockResolvedValue(LOG)
})

describe('Spending View only (spending.view)', () => {
  beforeEach(() => { mockRole = member(['review', 'spending.view']) })

  it('sees the page and the category as text, with no box to correct it', async () => {
    render(<SpendingPage />)
    await waitFor(() => expect(mockApi.getSpendingOverview).toHaveBeenCalled())
    expect((await screen.findAllByTestId('merchant-category')).map((e) => e.textContent))
      .toEqual(['Food & drink', 'Food & drink'])
    expect(categoryBoxes()).toHaveLength(0)
  })

  it('opens the flag log read-only: no note box, no Flag / Save / Clear', async () => {
    render(<SpendingPage />)
    fireEvent.click((await flags())[0])
    expect(await screen.findByText('Looks like a person.')).toBeTruthy()
    expect(screen.queryByRole('textbox', { name: 'common.note' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'admin.spending.flag.clear' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'common.save' })).toBeNull()
    expect(screen.getByRole('button', { name: 'common.close' })).toBeTruthy()
    expect(mockApi.changeMerchantFlag).not.toHaveBeenCalled()
  })
})

describe('Spending Change (spending.edit, or the old key spending)', () => {
  beforeEach(() => { mockRole = member(['review', 'spending.view', 'spending.edit']) })

  it('sees the page with the category boxes', async () => {
    render(<SpendingPage />)
    await waitFor(() => expect(categoryBoxes().length).toBe(2))
    expect(screen.queryAllByTestId('merchant-category')).toHaveLength(0)
  })

  it('opens the flag dialog with the note box and its actions', async () => {
    render(<SpendingPage />)
    fireEvent.click((await flags())[0])
    expect(await screen.findByRole('textbox', { name: 'common.note' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'admin.spending.flag.clear' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'common.save' })).toBeTruthy()
  })
})

describe('neither key', () => {
  it('opens no page and reads nothing', async () => {
    mockRole = member(['review'])
    render(<SpendingPage />)
    expect(await screen.findByText('apiErrors.superAdminRequired')).toBeTruthy()
    expect(mockApi.getSpendingOverview).not.toHaveBeenCalled()
  })
})
