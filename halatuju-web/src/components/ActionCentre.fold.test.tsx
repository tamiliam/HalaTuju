/**
 * @jest-environment jsdom
 *
 * Income Sprint 2b: the student Action Centre groups its asks. Important first, then the Useful
 * (optional) asks folded under "N optional items" as muted cards with ghost buttons, then Done.
 * Useful items stay out of the progress total (owner rule). Every document card keeps its sample
 * link in both groups (owner item B).
 */
import { render, screen, waitFor, within } from '@testing-library/react'

import ActionCentre from './ActionCentre'
import * as api from '@/lib/api'
import type { ResolutionItem } from '@/lib/api'

jest.mock('@/lib/api', () => ({
  __esModule: true,
  ...jest.requireActual('@/lib/api'),
  getResolutionItems: jest.fn(),
  resolveResolutionItem: jest.fn(),
  listDocuments: jest.fn(),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({
    t: (k: string, p?: Record<string, string>) => (p ? `${k}|${Object.entries(p).map(([a, b]) => `${a}=${b}`).join(',')}` : k),
    locale: 'en',
  }),
}))
jest.mock('./DocumentHelpCoach', () => ({ __esModule: true, default: () => null, CoachCard: () => null }))
jest.mock('./IncomeClusterCoach', () => ({ __esModule: true, default: () => null }))

const mockApi = api as jest.Mocked<typeof api>
const make = (over: Partial<ResolutionItem>): ResolutionItem => ({
  id: 1, fact: 'identity', code: 'ic_missing', params: {}, prompt: '', kind: 'doc', doc_type: 'ic',
  status: 'open', source: 'system', resolution_text: '', created_at: '2026-11-01T09:00:00.000Z', resolved_at: null,
  weight: 'important', ...over,
})
// The mock's shape: 4 Important open, 2 Important done, 2 Useful open -> "2 of 6" and 33%.
const OPEN = [
  make({ id: 1 }),
  make({ id: 2, code: 'offer_letter_missing', doc_type: 'offer_letter', fact: 'pathway' }),
  make({ id: 3, code: 'birth_cert_missing', doc_type: 'birth_certificate' }),
  make({ id: 4, code: 'results_slip_missing', doc_type: 'results_slip', fact: 'academic' }),
  make({ id: 5, code: 'water_bill_recheck', doc_type: 'water_bill', fact: 'income', source: 'check2', weight: 'useful' }),
  make({ id: 6, code: 'father_epf_missing', doc_type: 'epf', fact: 'income', source: 'check2', weight: 'useful',
    params: { household_member: 'father' } }),
]
const DONE = [
  make({ id: 7, code: 'parent_ic_missing', doc_type: 'parent_ic', status: 'resolved' }),
  make({ id: 8, code: 'semester_result_missing', doc_type: 'semester_result', source: 'check2', status: 'resolved' }),
]

const mount = async (open: ResolutionItem[], resolved: ResolutionItem[]) => {
  mockApi.getResolutionItems.mockResolvedValue({ open, resolved })
  mockApi.listDocuments.mockResolvedValue({ documents: [] } as never)
  render(<ActionCentre token="tkn" studentName="Test Student" applicationId={6} />)
  await waitFor(() => expect(mockApi.getResolutionItems).toHaveBeenCalled())
  await screen.findByText('scholarship.actionCentre.groupImportant')
}

beforeEach(() => { jest.clearAllMocks() })

describe('Important group, Useful fold, Done', () => {
  it('puts the four Important asks in the Important group, unmuted with filled Upload', async () => {
    await mount(OPEN, DONE)
    const important = screen.getByTestId('ac-group-important')
    expect(important.querySelectorAll('[data-muted]')).toHaveLength(0)
    expect(within(important).getAllByText('scholarship.actionCentre.toDo')).toHaveLength(4)
    expect(within(important).queryByText(/item\.water_bill_recheck/)).toBeNull()
  })

  it('folds the two Useful asks under "2 optional items", closed, as muted cards with no To do pill', async () => {
    await mount(OPEN, DONE)
    const useful = screen.getByTestId('ac-group-useful')
    expect(within(useful).getByText('scholarship.actionCentre.groupUseful')).toBeTruthy()
    expect(within(useful).getByText('scholarship.actionCentre.usefulFold|count=2')).toBeTruthy()
    const fold = useful.querySelector('details') as HTMLDetailsElement
    expect(fold.open).toBe(false)
    expect(fold.querySelectorAll('[data-muted="true"]')).toHaveLength(2)
    expect(within(fold).queryByText('scholarship.actionCentre.toDo')).toBeNull()
  })

  it('gives the Useful cards ghost upload buttons (no filled brand button)', async () => {
    await mount(OPEN, DONE)
    const fold = screen.getByTestId('ac-group-useful').querySelector('details') as HTMLElement
    const labels = Array.from(fold.querySelectorAll('label'))
    expect(labels.length).toBeGreaterThanOrEqual(4)
    labels.forEach((l) => expect(l.className).not.toContain('bg-brand-fill'))
    const important = screen.getByTestId('ac-group-important')
    expect(Array.from(important.querySelectorAll('label')).some((l) => l.className.includes('bg-brand-fill'))).toBe(true)
  })

  it('shows the sample link on document cards in BOTH groups (owner item B)', async () => {
    await mount(OPEN, DONE)
    const fold = screen.getByTestId('ac-group-useful').querySelector('details') as HTMLElement
    expect(fold.querySelector('[data-sample-link="water_bill"]')).not.toBeNull()
    expect(fold.querySelector('[data-sample-link="epf"]')).not.toBeNull()
    expect(screen.getByTestId('ac-group-important').querySelector('[data-sample-link="offer_letter"]')).not.toBeNull()
  })

  it('counts Important only: 2 of 6 done, 33%', async () => {
    await mount(OPEN, DONE)
    expect(screen.getByText('scholarship.actionCentre.progressDone|done=2,total=6')).toBeTruthy()
    expect(screen.getByText('scholarship.actionCentre.percentComplete|pct=33')).toBeTruthy()
  })

  it('draws Done after the fold', async () => {
    await mount(OPEN, DONE)
    const useful = screen.getByTestId('ac-group-useful')
    const doneHead = screen.getByText('documentsTab.actionCentre.section.done')
    expect(useful.compareDocumentPosition(doneHead) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('no Useful asks: no fold is drawn', async () => {
    await mount(OPEN.filter((i) => i.weight !== 'useful'), DONE)
    expect(screen.queryByTestId('ac-group-useful')).toBeNull()
  })
})

describe('profile links (owner item B)', () => {
  it('the household-size card links to the household section of the profile', async () => {
    await mount([make({ id: 11, code: 'household_size_confirm', kind: 'confirm', doc_type: '', fact: 'income', source: 'check2',
      params: { described: 4, size: 5 } })], [])
    const link = screen.getByText('scholarship.actionCentre.updateHouseholdOnProfile').closest('a') as HTMLAnchorElement
    expect(link.getAttribute('href')).toBe('/profile#household')
  })

  it('the undeclared-pathway card opens the pathway section of the profile', async () => {
    await mount([make({ id: 12, code: 'pathway_undeclared', kind: 'explanation', doc_type: '', fact: 'pathway', source: 'check2',
      params: { aliran_hint: 'sjkt' } })], [])
    const link = screen.getByText('scholarship.actionCentre.updatePathwayOnProfile').closest('a') as HTMLAnchorElement
    expect(link.getAttribute('href')).toBe('/profile?aliran=sjkt#pathway')
  })
})
