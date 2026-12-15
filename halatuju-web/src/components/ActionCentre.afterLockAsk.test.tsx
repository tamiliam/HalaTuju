/**
 * @jest-environment jsdom
 *
 * Audit fix 2.1c: after the interview lock a paper WE asked for stays uploadable, for that person only
 * (the server serves `lock.open_asks`; the page never works the rule out). Everything else stays shut, and
 * "I do not have this" stays hidden. Also: an IC ask that names exactly one family member sends that member
 * with the upload (it used to send a blank person and the server answered 409).
 */
import { act, fireEvent, render, screen } from '@testing-library/react'

import ActionCentre from './ActionCentre'
import * as api from '@/lib/api'
import type { ResolutionItem } from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getResolutionItems: jest.fn(),
  resolveResolutionItem: jest.fn(),
  listDocuments: jest.fn(),
  signUploadDocument: jest.fn(),
  uploadFileToSignedUrl: jest.fn(),
  recordDocument: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => k, locale: 'en' }),
}))
jest.mock('./DocumentHelpCoach', () => ({ __esModule: true, default: () => null, CoachCard: () => null }))
jest.mock('./IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const ask = (members: string[], code = 'earner_ic_missing'): ResolutionItem => ({
  id: 5, fact: 'identity', code, params: { members }, prompt: '', kind: 'doc', doc_type: 'parent_ic',
  status: 'open', source: 'check2', resolution_text: '', created_at: '2026-11-01T09:00:00.000Z', resolved_at: null,
})
const OPEN = { doc_type: 'parent_ic', household_member: 'father', code: 'earner_ic_missing' }

function serve(item: ResolutionItem, lock: Record<string, unknown>) {
  mockApi.getResolutionItems.mockResolvedValue({ open: [item], resolved: [] })
  mockApi.listDocuments.mockResolvedValue({ documents: [], lock } as never)
}
async function page() {
  render(<ActionCentre token="tkn" studentName="Aina" applicationId={7} formLocked />)
  await screen.findByText('scholarship.actionCentre.toDo')
}
const input = () => (screen.queryByText('scholarship.actionCentre.upload')?.closest('label')?.querySelector('input[type=file]') ?? null) as HTMLInputElement | null
async function pick() {
  const el = input()!
  await act(async () => { fireEvent.change(el, { target: { files: [new File(['x'], 'ic.jpg', { type: 'image/jpeg' })] } }) })
}

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.signUploadDocument.mockResolvedValue({ upload_url: 'u', storage_path: 'p' } as never)
  mockApi.uploadFileToSignedUrl.mockResolvedValue(undefined as never)
  mockApi.recordDocument.mockResolvedValue({ match_verdict: 'ok' } as never)
})

it('locked, an ask is open for this paper and person: the upload shows, with the short note, and sends that person', async () => {
  serve(ask(['father']), { locked: true, open_doc_types: [], open_asks: [OPEN] })
  await page()
  expect(input()).not.toBeNull()
  expect(screen.getByText('documentsTab.actionCentre.lockedAskOpen')).toBeTruthy()
  await pick()
  expect(mockApi.recordDocument.mock.calls[0][0]).toMatchObject({ doc_type: 'parent_ic', household_member: 'father' })
})

it('locked, no ask open: the upload stays shut (control)', async () => {
  serve(ask(['father']), { locked: true, open_doc_types: [], open_asks: [] })
  await page()
  expect(input()).toBeNull()
  expect(screen.queryByText('documentsTab.actionCentre.lockedAskOpen')).toBeNull()
})

it('locked, the open ask is for another person: the upload stays shut', async () => {
  serve(ask(['mother']), { locked: true, open_doc_types: [], open_asks: [OPEN] })
  await page()
  expect(input()).toBeNull()
})

it('locked with an open ask: "I do not have this" stays hidden', async () => {
  serve(ask(['father']), { locked: true, open_doc_types: [], open_asks: [OPEN] })
  await page()
  expect(screen.queryByText('documentsTab.actionCentre.decline.button')).toBeNull()
})

it('an older server that serves no open_asks: still shut after the lock', async () => {
  serve(ask(['father']), { locked: true, open_doc_types: [] })
  await page()
  expect(input()).toBeNull()
})

it('unlocked, an IC ask naming exactly one person sends that person (was blank, then 409)', async () => {
  serve(ask(['father']), { locked: false, open_doc_types: [], open_asks: [] })
  await page()
  await pick()
  expect(mockApi.recordDocument.mock.calls[0][0]).toMatchObject({ household_member: 'father' })
})

it('unlocked, an IC ask naming two people sends no person (nothing to choose from)', async () => {
  serve(ask(['father', 'mother']), { locked: false, open_doc_types: [], open_asks: [] })
  await page()
  await pick()
  expect(mockApi.recordDocument.mock.calls[0][0]).toMatchObject({ household_member: '' })
})

it('an unreadable-IC ask naming one person sends that person too', async () => {
  serve(ask(['mother'], 'earner_ic_unreadable'), { locked: false, open_doc_types: [], open_asks: [] })
  await page()
  await pick()
  expect(mockApi.recordDocument.mock.calls[0][0]).toMatchObject({ household_member: 'mother' })
})
