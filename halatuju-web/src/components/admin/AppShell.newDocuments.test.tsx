/**
 * @jest-environment jsdom
 *
 * Request #74: the bell's "New documents from {count} students" line, next to the new-note line. Hidden at 0
 * (or when an older API serves no count); one student is worded apart; the line links to the person's own cases.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'

import { AppShell } from './AppShell'
import * as adminApi from '@/lib/admin-api'

jest.mock('next/navigation', () => ({
  usePathname: () => '/admin/scholarship',
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
}))
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string, vars?: Record<string, string>) => (vars ? `${k}:${Object.values(vars).join('|')}` : k) }),
}))
jest.mock('@/lib/admin-auth-context', () => ({ useAdminAuth: () => ({ role: jest.requireActual('@/test/staffPresets').withServedPageKeys({ role: 'reviewer', admin_name: 'Test Person', is_super_admin: false }), token: 'test-token' }) }))
jest.mock('@/lib/admin-supabase', () => ({ adminSignOut: jest.fn() }))
jest.mock('@/lib/admin-api', () => ({
  getPendingSponsorCount: jest.fn(() => Promise.resolve({ count: 0 })),
  getOrgRequestCount: jest.fn(() => Promise.reject(new Error('404'))),
  getBillingUsage: jest.fn(() => Promise.reject(new Error('404'))),
  getAdminScopes: jest.fn(() => Promise.resolve({ organisations: [], programmes: [] })),
  getPaymentRuns: jest.fn(() => Promise.resolve({ runs: [] })),
  getSystemHealth: jest.fn(() => Promise.resolve({ overall: 'green', checked_at: new Date().toISOString(), rows: [] })),
  getNewNoteCount: jest.fn(),
}))

const counts = jest.mocked(adminApi.getNewNoteCount)
const A = 'admin.shell.attn'

async function openBell() {
  await waitFor(() => expect(counts).toHaveBeenCalled())
  fireEvent.click(screen.getByRole('button', { name: 'admin.shell.notifications' }))
  return screen.findByRole('menu', { name: 'admin.shell.notifications' })
}

beforeEach(() => counts.mockReset())

it('shows the line with the count of students, linking to the person\'s own cases', async () => {
  counts.mockResolvedValue({ from_reviewer: 0, from_org_admin: 0, new_documents: 3 })
  render(<AppShell>content</AppShell>)
  const bell = await openBell()
  const line = await within(bell).findByText(`${A}.newDocuments:3`)
  expect((line.closest('a') as HTMLAnchorElement).getAttribute('href')).toBe('/admin/scholarship?assigned=me')
})

it('words one student apart, and sits beside the note line', async () => {
  counts.mockResolvedValue({ from_reviewer: 0, from_org_admin: 2, new_documents: 1 })
  render(<AppShell>content</AppShell>)
  const bell = await openBell()
  expect(await within(bell).findByText(`${A}.newDocumentsOne:1`)).toBeTruthy()
  expect(within(bell).getByText(`${A}.notesFromOrgAdmin:2`)).toBeTruthy()
})

it('is hidden at 0 and when the API serves no count', async () => {
  counts.mockResolvedValue({ from_reviewer: 0, from_org_admin: 1, new_documents: 0 })
  const first = render(<AppShell>content</AppShell>)
  let bell = await openBell()
  await within(bell).findByText(`${A}.notesFromOrgAdminOne:1`)
  expect(within(bell).queryByText(/newDocuments/)).toBeNull()
  first.unmount()

  counts.mockResolvedValue({ from_reviewer: 0, from_org_admin: 1 })
  render(<AppShell>content</AppShell>)
  bell = await openBell()
  await within(bell).findByText(`${A}.notesFromOrgAdminOne:1`)
  expect(within(bell).queryByText(/newDocuments/)).toBeNull()
})
