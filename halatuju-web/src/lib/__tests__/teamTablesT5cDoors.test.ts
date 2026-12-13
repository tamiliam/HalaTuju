/**
 * Team tables T5c P4 — THE WEB READS THE SERVER'S DOORS, AND NO MENU MOVED.
 *
 * Since P4a `GET admin/role/` serves `page_keys` (`staff_tables.page_keys`: the v2 keys the page doors ask).
 * P4 moves the menu rows and page guards of the P1/P2 doors onto `pageDoors.opensDoor`, which reads them
 * through a web copy of `staff_tables.DOOR_KEYS`. This file proves two things:
 *
 *  1. DRIFT: the web's `DOOR_KEYS` is the server's `DOOR_KEYS`, exactly (read from `staff_tables.py`).
 *  2. NOTHING MOVED: for every active shape of `test_team_tables_t5c_doors.py` (the access matrix's shapes +
 *     the T5c extras), the menu (three probe states), every registered route's guard (`mayOpen`), the
 *     landing, the Mentors tab and the converted in-page gates answer exactly what they answered BEFORE P4
 *     — once with the payload as the server serves it today (with `page_keys`), once as an older payload
 *     (without it, which keeps today's role rules for the menu, the route guards and the landing).
 *
 * TD-623 (owner 2026-11-15): the in-page gates and the Mentors tab read the served door ONLY (`holdsDoor`), so
 * on an older payload they all answer false — the one declared move (`td623OlderMoves` below).
 * NAVKEYS (2026-11-16): the menu rows and route guards on a door read it ONLY too, so on an older payload every
 * row with a door leaves the menus and its routes shut (`navkeysOlderMoves`). The served payload moves nothing.
 *
 * THE PAYLOADS (`fixtures/t5cServedPayloads.json`) are the server's own answers: `GET admin/role/` for each
 * active shape, built by `test_team_tables_t5c_doors.DoorParity.setUpTestData` on branch t5c (P4a ae27058d).
 * Inactive shapes get no payload (sign-in refuses them).
 *
 * HOW THE BEFORE MATRIX WAS MADE: `fixtures/t5cDoorsMenusBefore.json` was written by this file on P4a
 * (ae27058d, before any web change) with `T5C_WRITE_MATRIX=1 npx jest teamTablesT5cDoors`.
 */
import * as fs from 'fs'
import * as path from 'path'

import { NAV_ITEMS, NO_PROBES, activeItem, defaultRoute, effectiveRole, visibleNav, type ProbeState } from '@/lib/navigation'
import { DOOR_KEYS, opensDoor, type DoorName } from '@/lib/pageDoors'
import * as pageGuard from '@/lib/pageGuard'
import { holdsDoor, mayOpen, mayReadMentors } from '@/lib/pageGuard'
import { pyDictOfSeqs, readApi } from '@/test/apiSource'
import { t5cP5Moves } from '@/test/t5cP5Moves'
import { s1Moves, s1Served } from '@/test/s1Moves'
import { m2aMoves } from '@/test/m2aMoves'
import { s6eMoves } from '@/test/s6eMoves'

// TD-965 B1: the payloads now carry `settings.view` / `programmes.view` beside each `settings.edit` /
// `programmes.edit` — the views the server serves with them today (`with_implied_views`, A3).
const PAYLOADS = path.join(__dirname, 'fixtures', 't5cServedPayloads.json')
const BEFORE = path.join(__dirname, 'fixtures', 't5cDoorsMenusBefore.json')
const WRITE = !!process.env.T5C_WRITE_MATRIX

interface Payload {
  role: string
  is_super_admin?: boolean
  permissions: string[]
  mentoring?: boolean
  tables: string[]
  page_keys: string[]
}
const SHAPES = JSON.parse(fs.readFileSync(PAYLOADS, 'utf8')) as Record<string, Payload>

/** The in-page gates of the converted doors: the rule each page held before P4 (its role list). */
const ADMIN_WORK_ROLES = ['super', 'org_admin', 'admin']
const LEAD_ROLES = ['super', 'org_admin']
const PAGE_GATES: Record<string, readonly string[]> = {
  'announcements': ADMIN_WORK_ROLES,      // AnnouncementsAdmin POSTER_ROLES
  'surveys': ADMIN_WORK_ROLES,            // SurveysAdmin / SurveyResults / scholar Surveys tab, MAKER_ROLES
  'development': ADMIN_WORK_ROLES,        // DevelopmentAdmin / ModuleProgressView / scholar Growth tab
  'mentoring': ADMIN_WORK_ROLES,          // scholars list + detail, MENTORING_ROLES
  'sponsor_emails': ADMIN_WORK_ROLES,     // sponsors page CAN_EDIT_EMAILS
  'sources': ADMIN_WORK_ROLES,            // sources page canManage (its row's roles)
  'invitations': LEAD_ROLES,              // sources page canInvite
}

const isPlatform = (id: string) => NAV_ITEMS.find((i) => i.id === id)?.scope === 'platform'

const LIVE: Record<'requests' | 'billing', ProbeState> = { requests: 'live', billing: 'live' }

type Gate = (p: Partial<Payload>, door: string, roles: readonly string[]) => boolean
const legacyGate: Gate = (p, _door, roles) => roles.includes(effectiveRole(p))

function measure(p: Partial<Payload>, gate: Gate): Record<string, unknown> {
  const role = effectiveRole(p)
  // Built as a variable so an older NavContext (no `pageKeys`) still accepts it.
  const ctx = { role, probes: LIVE, permissions: p.permissions, mentoring: p.mentoring, tables: p.tables,
    pageKeys: p.page_keys }
  const ids = (groups: ReturnType<typeof visibleNav>) =>
    groups.flatMap((g) => g.items.map((i) => `${i.id}:${i.state}`))
  const cells: Record<string, unknown> = {
    menu: ids(visibleNav(ctx)),
    menuNoGift: ids(visibleNav({ ...ctx, programmeChosen: false })),
    menuNothingProbed: ids(visibleNav({ ...ctx, probes: NO_PROBES })),
    landing: defaultRoute(p),
    mentorsTab: mayReadMentors(p),
  }
  for (const item of NAV_ITEMS) {
    for (const href of [item.href, ...(item.match ?? [])]) cells[`open ${href}`] = mayOpen(href, p)
  }
  for (const [door, roles] of Object.entries(PAGE_GATES)) cells[`gate ${door}`] = gate(p, door, roles)
  return cells
}

describe('Team tables T5c P4: no menu, route or page gate moved', () => {
  if (WRITE) {
    it('writes the BEFORE matrix', () => {
      const out = Object.fromEntries(Object.entries(SHAPES).map(([k, p]) => [k, measure(p, legacyGate)]))
      fs.writeFileSync(BEFORE, JSON.stringify(out, null, 1) + '\n')
    })
    return
  }
  const before = JSON.parse(fs.readFileSync(BEFORE, 'utf8')) as Record<string, Record<string, unknown>>
  // TD-623: the page gates read the door only; the role list is ignored (it is the BEFORE rule, kept for WRITE).
  const doorGate: Gate = (p, door) => holdsDoor(p, door as DoorName)

  it('covers every served shape, and no other', () => {
    expect(Object.keys(before).sort()).toEqual(Object.keys(SHAPES).sort())
    expect(Object.keys(SHAPES)).toHaveLength(27)     // the doors test's 32, less its 5 inactive rows
  })

  // T5c P5's declared move (Programmes is a row and the landing again) — see `test/t5cP5Moves.ts`.
  // Sprint S1's declared move and served payload (the Scholars row asks `scholars`) — see `test/s1Moves.ts`.
  // Sprint M2a's declared move (Team's address is `/team`) — see `test/m2aMoves.ts`.
  // S6e part 1c-web's declared move (My students is gone) — see `test/s6eMoves.ts`.
  // TD-965 B2's declared move: the Mentors tab asks Team View (`mentors_read`), not `mentoring.view`, so a served
  // holder of `team.view` gains it. Nothing else moves (the Team row's `team_read` holders all held both keys).
  const b2Moves = (cells: Record<string, unknown>, shape: string): Record<string, unknown> =>
    ({ ...cells, mentorsTab: (served(shape).page_keys ?? []).includes('team.view') })
  const after = (shape: string) =>
    b2Moves(s6eMoves(m2aMoves(s1Moves(t5cP5Moves(before[shape], effectiveRole(SHAPES[shape]), isPlatform), shape))), shape)
  const served = (shape: string) => s1Served(shape, SHAPES[shape])

  it.each(Object.keys(SHAPES))('%s, served today (with page_keys): identical to before', (shape) => {
    expect(measure(served(shape), doorGate)).toEqual(after(shape))
  })

  /** TD-623's declared move: on an older payload every in-page gate and the Mentors tab answer false (no role
   *  fallback), and (review round) nothing waits for a gift. The menu, every route guard and the landing do not
   *  move. */
  const td623OlderMoves = (cells: Record<string, unknown>): Record<string, unknown> => {
    // TD-623 review: the gift door is the served `programmes.edit` key, so an older payload has none and the
    // rows that wait for a gift do not wait — the no-gift menu IS the menu.
    const out: Record<string, unknown> = { ...cells, mentorsTab: false, menuNoGift: cells.menu }
    for (const door of Object.keys(PAGE_GATES)) out[`gate ${door}`] = false
    return out
  }

  /** NAVKEYS's declared move: on an older payload a row with a door opens for nobody (no role fallback). The
   *  rows on a key (`perms`), a KIND or the platform, and the landing, do not move. A door row that ALSO lists
   *  the viewer's role (Programmes, the landing — NAVKEYS review) still admits that role, so it does not move. */
  const doorOnly = (item: (typeof NAV_ITEMS)[number] | undefined, role: string) =>
    !!item?.door && !item.roles?.includes(role as never)
  const doorRow = (id: string, role: string) => doorOnly(NAV_ITEMS.find((i) => i.id === id), role)
  const navkeysOlderMoves = (cells: Record<string, unknown>, role: string): Record<string, unknown> => {
    const out: Record<string, unknown> = { ...cells }
    for (const m of ['menu', 'menuNoGift', 'menuNothingProbed']) {
      out[m] = (cells[m] as string[]).filter((cell) => !doorRow(cell.slice(0, cell.indexOf(':')), role))
    }
    for (const cell of Object.keys(cells).filter((c) => c.startsWith('open '))) {
      if (doorOnly(activeItem(cell.slice(5)), role)) out[cell] = false
    }
    return out
  }

  it.each(Object.keys(SHAPES))('%s, an older payload (no page_keys): no door row or page gate opens; the rest as before', (shape) => {
    const { page_keys: _dropped, ...older } = served(shape)
    expect(measure(older, doorGate)).toEqual(navkeysOlderMoves(td623OlderMoves(after(shape)), effectiveRole(older)))
  })

  it('NAVKEYS: the older-payload move is real — some shape held a door row by its role before', () => {
    const held = Object.keys(SHAPES).filter((shape) =>
      (after(shape).menu as string[]).some((cell) =>
        doorRow(cell.slice(0, cell.indexOf(':')), effectiveRole(SHAPES[shape]))))
    expect(held.length).toBeGreaterThan(0)
  })

  it('TD-623: the older-payload move is real — some shape held a page gate by its role before', () => {
    const held = Object.keys(SHAPES).filter((shape) =>
      Object.keys(PAGE_GATES).some((door) => after(shape)[`gate ${door}`] === true) || after(shape).mentorsTab === true)
    expect(held.length).toBeGreaterThan(0)
  })
})

describe('Team tables T5c P4: the doors are really read', () => {
  const finance = JSON.parse(fs.readFileSync(PAYLOADS, 'utf8')).finance as Payload

  it('a converted row and gate follow page_keys, not the role (proof the matrix above is not vacuous)', () => {
    // Finance on today's payload reads Sponsors and makes no survey. Swap the keys and both follow them.
    const swapped = { ...finance, page_keys: ['surveys.view', 'surveys.edit'] }
    expect(mayOpen('/admin/sponsors', finance)).toBe(true)
    expect(mayOpen('/admin/sponsors', swapped)).toBe(false)
    expect(mayOpen('/admin/programme/surveys', swapped)).toBe(true)
    expect(holdsDoor(swapped, 'surveys')).toBe(true)
    expect(holdsDoor({ ...finance, page_keys: [] }, 'sponsors_read')).toBe(false)
    // TD-623: no role list can open a door any more.
    expect('opensDoorOr' in pageGuard).toBe(false)
  })

  it('opensDoor needs EVERY key of the door, and answers undefined with no page_keys', () => {
    // TD-965 review round 1 (owner 13 Dec 2026): the Team page on Team View alone; Invitations keeps both keys.
    expect(opensDoor({ page_keys: ['team.view'] }, 'team_read')).toBe(true)
    expect(opensDoor({ page_keys: ['team.view'] }, 'invitations_page')).toBe(false)
    expect(opensDoor({ page_keys: ['team.view', 'invitations.view'] }, 'invitations_page')).toBe(true)
    expect(opensDoor({}, 'team_read')).toBeUndefined()
    expect(opensDoor(null, 'team_read')).toBeUndefined()
  })

  it('exactly the P1/P2 rows ride a door; everything else keeps its own rule', () => {
    expect(NAV_ITEMS.filter((i) => i.door).map((i) => [i.id, i.door])).toEqual([
      // NAVKEYS review: Programmes (the landing) keeps its role list AND admits a holder of its page's door.
      // TD-965 B1: on the Programme Settings View door, as its menu row.
      ['programmes', 'programme_settings_read'],
      ['staff', 'invitations_page'], ['reviewers', 'team_read'],   // TD-965 review round 1: Invitations its own door
      ['sources', 'sources'], ['sponsors', 'sponsors_read'],
      // M3c (list W): the organisation admin's pages read their M3b doors.
      // TD-965 B1: Organisation Settings on its View door (`settings.view`).
      ['billing', 'billing_read'], ['requests', 'requests_read'], ['orgSettings', 'settings_read'],
      // TD-631: the engagement rows read their READ doors (`.view`); the writes stay on the `.edit` door.
      ['announcements', 'announcements_read'], ['surveys', 'surveys_read'], ['development', 'development_read'],
      // S2 / M4a: Payments reads its door (`payments.view`); the role no longer opens it.
      ['payments', 'payments_read'],
      // TD-965 B1: Spending and Programme Settings on their View doors (`spending.view`, `programmes.view`).
      ['spending', 'spending_read'],
      ['contracts', 'contracts_read'], ['programmeConfig', 'programme_settings_read'],
    ])
  })
})

describe('Team tables T5c P4: the web DOOR_KEYS is the server\'s', () => {
  const server = pyDictOfSeqs(readApi('apps/courses/staff_tables.py'), 'DOOR_KEYS')

  it('every door, every key, in the same order', () => {
    expect(Object.keys(server).length).toBeGreaterThanOrEqual(13)    // parse sanity: a reader that reads nothing
    expect(Object.fromEntries(Object.entries(DOOR_KEYS).map(([d, k]) => [d, [...k]]))).toEqual(server)
  })
})
