/**
 * Sprint M2d (D1): THE GUARD on the Permissions tab's one layout (`lib/permissionLayout.ts`). A layout that
 * missed a key would hide a power, so every key the server can serve an Admin — the Admins table's keys
 * (`staff_tables.ADMIN_KEYS` less `manage_team`) and every v2 page key (`staff_permissions_v2.CATALOGUE_V2`) —
 * is placed EXACTLY ONCE or hidden by D3 (`NEVER_GRANTABLE`, or an alias: a v2 key an old key already MEANS,
 * `ALIASES`), never both. Read from the api's own source, so a key added there turns this red.
 * TD-965 B2: an alias View stored by itself (`VIEW_ALONE`) is drawn; an alias Change stored through today's key
 * (`EDIT_ALIAS_OLD`) is hidden, and its row draws today's key instead.
 */
import {
  EDIT_STORED_AS, PERMISSION_LAYOUT, LAYOUT_KEYS, SWITCH_ALSO, VIEW_BROUGHT_BY, boxKeys, controlKeys, layoutPlace,
} from '@/lib/permissionLayout'
import { TABLE_KEYS } from '@/components/admin/PermissionEditor'
import { pyDictOfSeqs, pyNamedDict, pySeq, readApi } from '@/test/apiSource'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k }) }))

const V2 = readApi('apps/courses/staff_permissions_v2.py')
const CATALOGUE = [...V2.matchAll(/^\s+'([a-z0-9_]+\.[a-z0-9_]+)':\s*\(\w+,\s*'[a-z0-9_]+',\s*\w+,\s*\w+\)/gm)].map((m) => m[1])
// Review fix (M2d): every dotted key in the CATALOGUE_V2 block, whatever its tuple looks like, so a row
// the strict pattern above cannot read fails the sanity test instead of slipping past the guard.
const V2_BLOCK = V2.slice(V2.indexOf('CATALOGUE_V2 = {'), V2.indexOf('\n}', V2.indexOf('CATALOGUE_V2 = {')))
const CATALOGUE_LOOSE = [...V2_BLOCK.matchAll(/^\s+'([a-z0-9_]+\.[a-z0-9_]+)':/gm)].map((m) => m[1])
const NEVER = pySeq(V2, 'NEVER_GRANTABLE')
const ALIAS = Object.values(pyDictOfSeqs(V2, 'ALIASES')).flat().filter((k) => CATALOGUE.includes(k))
// S2 / M4a, TD-965 A3: an alias View the editor may also STORE by itself (`VIEW_ALONE`: `payments.view`,
// `spending.view`) is drawn (its row's View), not hidden. An alias Change stored through today's key
// (`EDIT_ALIAS_OLD`: `spending.edit` -> `spending`) stays hidden: its row draws today's key.
const VIEW_ALONE = pyNamedDict(V2, 'VIEW_ALONE')
const EDIT_ALIAS_OLD = pyNamedDict(V2, 'EDIT_ALIAS_OLD')
const GRANTABLE_ALIAS = Object.keys(VIEW_ALONE)
const HIDDEN = new Set([...NEVER, ...ALIAS].filter((k) => !GRANTABLE_ALIAS.includes(k)))
const ADMIN_KEYS = pySeq(readApi('apps/courses/staff_tables.py'), 'ADMIN_KEYS').filter((k) => k !== 'manage_team')
const SERVED = [...ADMIN_KEYS, ...CATALOGUE]

it('reads the api (parse sanity)', () => {
  expect(CATALOGUE.length).toBeGreaterThanOrEqual(36)
  expect([...CATALOGUE].sort()).toEqual([...CATALOGUE_LOOSE].sort())   // no catalogue row escapes the strict read
  expect(NEVER).toEqual([])                                     // TD-965 A1: every power is givable
  expect(ALIAS.length).toBeGreaterThanOrEqual(8)
  expect(GRANTABLE_ALIAS).toEqual(['payments.view', 'spending.view'])
  expect(EDIT_ALIAS_OLD).toEqual({ 'spending.edit': ['spending'] })
  expect([...TABLE_KEYS.admins]).toEqual(ADMIN_KEYS)            // the editor's Admins keys are the server's
})

it('places every key the server serves exactly once, or hides it (D3) — never both', () => {
  const dupes = LAYOUT_KEYS.filter((k, i) => LAYOUT_KEYS.indexOf(k) !== i)
  expect(dupes).toEqual([])
  expect(SERVED.filter((k) => !LAYOUT_KEYS.includes(k) && !HIDDEN.has(k))).toEqual([])    // nothing missed
  expect(LAYOUT_KEYS.filter((k) => HIDDEN.has(k))).toEqual([])                             // nothing hidden drawn
  expect(LAYOUT_KEYS.filter((k) => !SERVED.includes(k))).toEqual([])                       // nothing invented
  expect(TABLE_KEYS.reviewers.filter((k) => LAYOUT_KEYS.includes(k))).toEqual([])          // D10: their own box
})

it('D3 hides exactly the never-grantable keys and the aliases', () => {
  expect([...HIDDEN].sort()).toEqual(['payments.approve', 'payments.check', 'payments.prepare', 'scholars.view',
    'spending.edit', 'sponsors.check', 'students.view'])
})

it('TD-965 B2: the web mirrors VIEW_ALONE and EDIT_ALIAS_OLD, each on the row that draws them', () => {
  expect(Object.fromEntries(Object.entries(VIEW_BROUGHT_BY).map(([k, v]) => [k, [...v]]))).toEqual(VIEW_ALONE)
  expect(Object.fromEntries(Object.entries(EDIT_STORED_AS).map(([k, v]) => [k, [v]]))).toEqual(EDIT_ALIAS_OLD)
  for (const [view, bringers] of Object.entries(VIEW_BROUGHT_BY)) {
    const row = layoutPlace(view)
    expect([view, row?.at]).toEqual([view, 'view'])
    // Every key that brings the View sits on the same row (its Change or an extra switch).
    expect(bringers.filter((k) => layoutPlace(k)?.row !== row?.row)).toEqual([])
  }
  for (const [v2Edit, old] of Object.entries(EDIT_STORED_AS)) {
    expect([v2Edit, layoutPlace(old)?.at, LAYOUT_KEYS.includes(v2Edit)]).toEqual([v2Edit, 'edit', false])
  }
})

it('TD-965 B2: every extra switch sits under a three-way (it needs its row at View)', () => {
  const rows = PERMISSION_LAYOUT.flatMap((b) => b.rows)
  expect(rows.filter((r) => r.control.kind !== 'tri').map((r) => r.id)).toEqual([])   // so every sub is under one
  // Mentoring is one switch: it stores mentoring.edit, and its read goes on and off with it.
  expect(SWITCH_ALSO).toEqual({ 'mentoring.edit': ['mentoring.view'] })
  expect(layoutPlace('mentoring.edit')?.row.id).toBe('scholars')
})

it('D1/D2: the rows in sidebar order, each with its control', () => {
  const shape = PERMISSION_LAYOUT.map((b) => [b.id, b.rows.map((r) => `${r.id}:${r.control.kind}:${controlKeys(r.control)
    .join('+')}${r.subs ? `>${r.subs.map((s) => s.key).join(',')}` : ''}`)])
  // TD-965 B2 (owner, "picture ok" 13 Dec 2026): no Overview rows; every row a three-way, some over today's keys.
  expect(shape).toEqual([
    ['organisation', ['invitations:tri:invitations.view+invitations.edit', 'team:tri:team.view+team.edit',
      'sources:tri:sources.view+sources.edit',
      'sponsors:tri:sponsors.view+sponsors.edit>sponsors.approve,sponsors.platform_approve',
      'billing:tri:billing.view+billing.edit>billing.approve',
      'requests:tri:requests.view+requests.edit>requests.approve', 'orgSettings:tri:settings.view+settings.edit']],
    ['programme', ['applications:tri:see_all+students.edit>students.approve,students.manage',
      'scholars:tri:scholars+scholars.approve>mentoring.edit,award_withdraw_request,award_withdraw_approve',
      'announcements:tri:announcements.view+announcements.edit', 'surveys:tri:surveys.view+surveys.edit',
      'development:tri:development.view+development.edit',
      'payments:tri:payments.view+payments_prepare>payments_check,payments_approve',
      'spending:tri:spending.view+spending', 'contracts:tri:contracts.view+contracts.edit',
      'programmeSettings:tri:programmes.view+programmes.edit']],
  ])
  expect(PERMISSION_LAYOUT.flatMap(boxKeys)).toEqual([...LAYOUT_KEYS])
})

it('every name and description is worded in all three languages', () => {
  const words = PERMISSION_LAYOUT.flatMap((b) => [b.title, ...b.rows.flatMap((r) =>
    [r.name, r.desc, ...(r.subs ?? []).flatMap((s) => [s.name, s.desc])])])
  const at = (m: unknown, key: string) => key.split('.').reduce<unknown>(
    (o, part) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[part] : undefined), m)
  for (const [lang, m] of [['en', en], ['ms', ms], ['ta', ta]] as const) {
    expect([lang, words.filter((w) => typeof at(m, w) !== 'string' || !(at(m, w) as string).trim())]).toEqual([lang, []])
  }
})

it('D4/D6: no "for now", no reason text and no old subtitle in the tab\'s English', () => {
  const admin = (en as { admin: Record<string, unknown> }).admin
  const tab = JSON.stringify([admin.permEditor, admin.permLayout, admin.permV2])
  expect(tab).not.toMatch(/for now/i)
  expect((admin.permV2 as Record<string, unknown>).reason).toBeUndefined()
  expect((admin.permEditor as Record<string, unknown>).subtitle).toBeUndefined()
})
