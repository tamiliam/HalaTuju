/**
 * @jest-environment jsdom
 *
 * A one-tap confirm sends the details its card SHOWED (`shown`). When the ask's details moved
 * since the page loaded, the server refuses with 409 params_changed: the card reloads the items
 * (so it shows the new details) and says, in one line, that they changed and must be confirmed
 * again. Synthetic data only.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

import ActionCentre from './ActionCentre'
import * as api from '@/lib/api'
import type { ResolutionItem } from '@/lib/api'
import en from '@/messages/en.json'

const lookup = (key: string, params?: Record<string, unknown>): string => {
  const v = key.split('.').reduce<unknown>(
    (node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), en)
  if (typeof v !== 'string') return key
  return v.replace(/\{(\w+)\}/g, (m, k) => (params && k in params ? String(params[k]) : m))
}

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getResolutionItems: jest.fn(),
  resolveResolutionItem: jest.fn(),
  listDocuments: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({ ...jest.requireActual('@/lib/i18n'), useT: () => ({ t: lookup, locale: 'en' }) }))
jest.mock('./DocumentHelpCoach', () => ({ __esModule: true, default: () => null, CoachCard: () => null }))
jest.mock('./IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>

const ASK = (params: Record<string, unknown>): ResolutionItem => ({
  id: 91, fact: 'income', code: 'household_size_confirm', params,
  prompt: '', kind: 'confirm', doc_type: '', status: 'open',
  source: 'check2' as ResolutionItem['source'], resolution_text: '',
  created_at: '2026-11-20T09:00:00.000Z', resolved_at: null,
} as ResolutionItem)

const YES = lookup('scholarship.actionCentre.confirmHouseholdSizeYes')

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.listDocuments.mockResolvedValue({ documents: [] })
})

it('sends the details the card showed, and only those', async () => {
  mockApi.getResolutionItems.mockResolvedValue({ open: [ASK({ described: 5, size: 2, last_confirmed_at: null })], resolved: [] })
  mockApi.resolveResolutionItem.mockResolvedValue({} as never)
  render(<ActionCentre token="test-token" studentName="Test Student" applicationId={7} />)
  fireEvent.click(await screen.findByRole('button', { name: YES }))
  await waitFor(() => expect(mockApi.resolveResolutionItem).toHaveBeenCalled())
  const args = mockApi.resolveResolutionItem.mock.calls[0]
  expect(args[0]).toBe(91)
  expect(args[1]).toBe('confirmed')
  expect(args[7]).toEqual({ described: 5, size: 2 })
})

it('on 409 params_changed reloads the items and asks the student to check and confirm again', async () => {
  mockApi.getResolutionItems
    .mockResolvedValueOnce({ open: [ASK({ described: 5, size: 2 })], resolved: [] })
    .mockResolvedValue({ open: [ASK({ described: 6, size: 2 })], resolved: [] })
  mockApi.resolveResolutionItem.mockRejectedValue(
    Object.assign(new Error('params_changed'), { code: 'params_changed', status: 409 }))
  render(<ActionCentre token="test-token" studentName="Test Student" applicationId={7} />)
  fireEvent.click(await screen.findByRole('button', { name: YES }))
  expect(await screen.findByText(lookup('scholarship.actionCentre.paramsChanged'))).toBeTruthy()
  await waitFor(() => expect(mockApi.getResolutionItems).toHaveBeenCalledTimes(2))
  expect(screen.queryByText(lookup('scholarship.actionCentre.sendError'))).toBeNull()
})

it('any other failure keeps the usual send error and does not reload', async () => {
  mockApi.getResolutionItems.mockResolvedValue({ open: [ASK({ described: 5, size: 2 })], resolved: [] })
  mockApi.resolveResolutionItem.mockRejectedValue(Object.assign(new Error('boom'), { code: '', status: 500 }))
  render(<ActionCentre token="test-token" studentName="Test Student" applicationId={7} />)
  fireEvent.click(await screen.findByRole('button', { name: YES }))
  expect(await screen.findByText(lookup('scholarship.actionCentre.sendError'))).toBeTruthy()
  expect(mockApi.getResolutionItems).toHaveBeenCalledTimes(1)
})
