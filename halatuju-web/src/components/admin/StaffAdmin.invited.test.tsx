/**
 * @jest-environment jsdom
 *
 * S6b: the People role cell for a never-signed-in invitee. An invitee is NOT a member (order: Invite >
 * Sign-in > Membership > Role), so their badge says what they were invited as and never "Member".
 */
import { render, screen, within } from '@testing-library/react'
import { StaffTable } from './StaffAdmin'
import type { AdminItem } from '@/lib/admin-api'
import en from '@/messages/en.json'

const say = (k: string, vars?: Record<string, string>): string => {
  const hit = k.split('.').reduce<unknown>((o, p) => (o as Record<string, unknown> | undefined)?.[p], en)
  const text = typeof hit === 'string' ? hit : k
  return Object.entries(vars ?? {}).reduce((acc, [n, v]) => acc.replace(`{${n}}`, v), text)
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string, v?: Record<string, string>) => say(k, v) }) }))

const row = (over: Partial<AdminItem>): AdminItem => ({
  id: 1, name: 'Someone', email: 's@example.test', is_super_admin: false,
  role: 'reviewer', is_active: true, org_name: null, created_at: '2026-06-01T00:00:00Z',
  ...over,
} as AdminItem)

const draw = (rows: AdminItem[]) => render(<StaffTable rows={rows} canAct={false} />)
const table = () => within(document.querySelector('[data-testid="table-scroller"]') as HTMLElement)

it('says "Invited as Reviewer" for a bare invitee, and never "Member"', () => {
  draw([row({ id: 1, name: 'Invitee Contoh', role: 'member', intended_role: 'reviewer' })])
  expect(table().getByText('Invited as Reviewer')).toBeTruthy()
  expect(screen.queryByText('Team member')).toBeNull()
  expect(screen.queryByText('Member')).toBeNull()
})

it('leaves a member row exactly as it was', () => {
  draw([row({ id: 2, name: 'Member Contoh', role: 'member', intended_role: null })])
  expect(table().getByText('Team member')).toBeTruthy()
  expect(screen.queryByText(/Invited as/)).toBeNull()
})

it('leaves a role-holding row exactly as it was when the field is absent', () => {
  draw([row({ id: 3, name: 'Reviewer Contoh', role: 'reviewer' })])
  expect(table().getByText('Reviewer')).toBeTruthy()
  expect(screen.queryByText(/Invited as/)).toBeNull()
})
