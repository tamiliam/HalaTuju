/**
 * @jest-environment jsdom
 *
 * TD-1054: a household-size ask shows who was counted, under its description; no line when the server sends none.
 */
import { render, screen } from '@testing-library/react'

import ActionCentre from './ActionCentre'
import * as api from '@/lib/api'
import type { ResolutionItem } from '@/lib/api'
import en from '@/messages/en.json'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getResolutionItems: jest.fn(),
  listDocuments: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({
    t: (key: string, p?: Record<string, string>) => {
      const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
      return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_, k) => String(p?.[k] ?? '')) : key
    },
    locale: 'en',
  }),
}))
jest.mock('./DocumentHelpCoach', () => ({ __esModule: true, default: () => null, CoachCard: () => null }))
jest.mock('./IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const item = (counted: unknown, code = 'household_size_confirm'): ResolutionItem => ({
  id: 9, fact: 'income', code, params: { described: 5, size: 3 }, prompt: '', kind: 'confirm',
  doc_type: '', status: 'open', source: 'check2', resolution_text: '', created_at: '2026-11-01T09:00:00.000Z', resolved_at: null,
  counted,
} as unknown as ResolutionItem)

async function page(it: ResolutionItem) {
  mockApi.getResolutionItems.mockResolvedValue({ open: [it], resolved: [] })
  mockApi.listDocuments.mockResolvedValue({ documents: [] } as never)
  render(<ActionCentre token="tkn" studentName="Aina" applicationId={7} />)
  await screen.findByText('To do')
}

it('shows who we counted under the description', async () => {
  await page(item([{ who: 'you', n: 1 }, { who: 'father', n: 1 }, { who: 'siblings', n: 3 }]))
  expect(screen.getByText('Who we counted: You, Your father, Brothers and sisters (in school, studying, or at home) (3)').className).toContain('text-sm text-ground-500')
})

it('shows no extra line when the server sends null', async () => {
  await page(item(null))
  expect(screen.queryByText(/Who we counted/)).toBeNull()
})

it('shows who we counted on the "Who else lives in your household?" ask too (TD-1310)', async () => {
  await page(item([{ who: 'you', n: 1 }, { who: 'mother', n: 1 }], 'household_roster_undercount'))
  expect(screen.getByText('Who we counted: You, Your mother')).toBeTruthy()
})
