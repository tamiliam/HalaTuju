/**
 * Sprint S1 (TD-618): WHEN EACH OVERVIEW OPENS, pinned to the server's own source, so a changed door turns this
 * red instead of leaving the words about it wrong. TD-965 B2 (owner, 13 Dec 2026): the Permissions tab has no
 * Overview rows any more (the organisation Overview is open to every staff login; the programme Overview has
 * per-section gates), so the row sentences went; the facts below stay pinned for the Guide and FAQ.
 *
 *  * The landing opens for `my_programmes.lands` = `sees_every_gift` or the Reviewers table or a mentor, and
 *    `sees_every_gift` holds for anyone at the Admins table (`staff_tables.in_admins`), which a team member
 *    reaches with any old Admins key (`admin_keys`) or any stored grantable v2 page key (`stored_v2`).
 *  * `may_open_overview` opens every gift for `sees_every_gift`, and otherwise a named gift only where the
 *    caller has review work.
 *  * EVERY key the layout gives a control is an Admins key or a grantable v2 key, so switching any one of
 *    them on seats the person at Admins and so opens both Overviews in full.
 */
import { PERMISSION_LAYOUT, LAYOUT_KEYS } from '@/lib/permissionLayout'
import { pyDictOfSeqs, pyNamedDict, pySeq, readApi } from '@/test/apiSource'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const TABLES = readApi('apps/courses/staff_tables.py')
const V2 = readApi('apps/courses/staff_permissions_v2.py')
const PROGRAMMES = readApi('apps/scholarship/views_admin/my_programmes.py')
const OVERVIEW = readApi('apps/scholarship/views_admin/overview.py')
const PENDING = readApi('apps/scholarship/views_admin/my_pending.py')

const V2_BLOCK = V2.slice(V2.indexOf('CATALOGUE_V2 = {'), V2.indexOf('\n}', V2.indexOf('CATALOGUE_V2 = {')))
const CATALOGUE = [...V2_BLOCK.matchAll(/^\s+'([a-z0-9_]+\.[a-z0-9_]+)':/gm)].map((m) => m[1])
const NEVER = pySeq(V2, 'NEVER_GRANTABLE')
const ALIAS = new Set(Object.values(pyDictOfSeqs(V2, 'ALIASES')).flat())
/** `staff_permissions_v2.GRANTABLE_V2`, recomputed from its parts (its own definition is pinned below).
 *  S2 / M4a, TD-965 A3: an alias View stored by itself (`VIEW_ALONE`: `payments.view`, `spending.view`) is
 *  grantable although it is an alias. */
const VIEW_ALONE = Object.keys(pyNamedDict(V2, 'VIEW_ALONE'))
const GRANTABLE = CATALOGUE.filter((k) => VIEW_ALONE.includes(k) || (!NEVER.includes(k) && !ALIAS.has(k)))
const ADMIN_KEYS = pySeq(TABLES, 'ADMIN_KEYS')

/** The body of a top-level `def name(` in `src`, up to the next top-level line. Throws if absent. */
function pyDef(src: string, name: string): string {
  const at = src.indexOf(`\ndef ${name}(`)
  if (at < 0) throw new Error(`drift test: def ${name} has moved`)
  const next = src.slice(at + 1).search(/\n(?=\S)/)
  return src.slice(at + 1, next < 0 ? undefined : at + 1 + next)
}

const row = (id: string) => PERMISSION_LAYOUT.flatMap((b) => b.rows.map((r) => ({ box: b.id, ...r })))
  .find((r) => r.id === id)

it('reads the api (parse sanity)', () => {
  expect(CATALOGUE.length).toBeGreaterThanOrEqual(36)
  expect(ADMIN_KEYS.length).toBeGreaterThanOrEqual(9)
  expect(GRANTABLE.length).toBeGreaterThanOrEqual(20)
  expect(LAYOUT_KEYS.length).toBeGreaterThanOrEqual(30)
  // The recomputed set is the server's: its definition is exactly these three parts.
  expect(VIEW_ALONE).toEqual(['payments.view', 'spending.view'])
  expect(V2.replace(/\s+/g, ' ')).toContain('GRANTABLE_V2 = tuple(k for k in CATALOGUE_V2 '
    + 'if k in VIEW_ALONE or (k not in NEVER_GRANTABLE and k not in ALIAS_V2))')
})

describe('the Overviews open as the server says', () => {
  it('TD-965 B2: there are no Overview rows, and their sentences are gone in all three languages', () => {
    expect([row('orgOverview'), row('programmeOverview')]).toEqual([undefined, undefined])
    expect(PERMISSION_LAYOUT.flatMap((b) => b.rows).filter((r) => r.control.kind === 'info')).toEqual([])
    for (const lang of [en, ms, ta] as const) {
      const layout = lang.admin.permLayout as Record<string, unknown>
      expect([layout.orgOverview, layout.programmeOverview]).toEqual([undefined, undefined])
    }
  })

  it('every switch on the tab seats its holder at Admins (an Admins key or a grantable v2 key)', () => {
    const neither = LAYOUT_KEYS.filter((k) => !ADMIN_KEYS.includes(k) && !GRANTABLE.includes(k))
    expect(neither).toEqual([])
    // S6b (owner order, Invite > Sign-in > Membership > Role): Admins is a JOIN (an open `admin` membership
    // row), no longer read off the keys; the keys still decide what the member may DO, not who is listed.
    expect(pyDef(TABLES, 'in_admins')).toContain("return _holds(admin, 'admin')")
    expect(pyDef(V2, 'stored_v2')).toContain('return tuple(k for k in GRANTABLE_V2 if k in held)')
    expect(pyDef(TABLES, 'admin_keys')).toContain('return tuple(k for k in ADMIN_KEYS if k in held)')
  })

  it('a seat at Admins sees every gift, and seeing every gift opens the landing (the Organisation row)', () => {
    expect(pyDef(PROGRAMMES, 'sees_every_gift')).toContain(
      "return b40_scope == 'all' or staff_tables.in_admins(admin)")
    expect(pyDef(PROGRAMMES, 'lands')).toMatch(/return \(sees_every_gift\(admin, b40_scope\) or /)
    // The landing and its pending cards both ask `lands`.
    expect(PENDING).toContain('if not lands(admin, scope):')
    expect(PROGRAMMES).toContain('if not lands(admin, scope):')
  })

  it('the Programme Overview opens every gift for sees_every_gift, else only gifts with review work', () => {
    const rule = pyDef(PROGRAMMES, 'may_open_overview')
    expect(rule).toMatch(/if sees_every_gift\(admin, b40_scope\):\n\s+return True\n\s+if programme is not None:\n\s+return has_review_work\(admin, programme\.pk\)/)
    expect(OVERVIEW).toContain('if not may_open_overview(admin, self._b40_scope(admin), programme, cohort):')
  })
})
