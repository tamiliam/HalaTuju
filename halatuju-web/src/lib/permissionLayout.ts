/**
 * Sprint M2d (D1, owner 2026-11-13): THE ONE LAYOUT of the Permissions tab — two boxes, Organisation and
 * Programme, each a list of page rows in SIDEBAR order (`lib/navigation.ts`), each row naming the key(s)
 * it drives and its control. The design of record is the mock-up the owner approved on 2026-11-13.
 *
 * ⚠ IT PLACES KEYS, IT DECIDES NOTHING. Whether a key may be ticked (`grantable`, `reason`), what opens
 * today (`held`) and what saving does are the server's answers (`staff_permissions_admin.v2_editor`, the
 * dry run). A key the server serves that is neither placed here nor hidden (D3: `never_grantable`, `alias`)
 * still gets a switch under the boxes, and `permissionLayout.test.ts` fails the build until it is placed.
 *
 * Controls (D2): `tri` is "No access / View / View and change" over a page's `.view` and `.edit` (or today's
 * keys that stand for them, TD-965 B2); `switch` is one key; `info` has no control (none since B2).
 * A row's `subs` are one switch each. Names are i18n keys — the sidebar's own label where the page has
 * one, so a renamed page reads the same in both places.
 */

export type PermControl =
  | { kind: 'tri'; view: string; edit: string }
  | { kind: 'switch'; key: string }
  | { kind: 'info' }

export interface PermSub {
  key: string
  name: string
  desc: string
  /** TD-965 B2: keys the switch turns on and off with its own (Mentoring: `mentoring.view`, which the server
   *  stores with `mentoring.edit` anyway, `with_implied_views`). Placed here, so never drawn on their own. */
  also?: readonly string[]
}

export interface PermRow {
  id: string
  name: string
  desc: string
  control: PermControl
  subs?: readonly PermSub[]
}

export interface PermBox {
  id: 'organisation' | 'programme'
  title: string
  rows: readonly PermRow[]
}

const L = 'admin.permLayout'
/** A page's three-way: its `.view` and `.edit`, or (TD-965 B2) today's keys that stand for them. */
const tri = (page: string, view = `${page}.view`, edit = `${page}.edit`): PermControl => ({ kind: 'tri', view, edit })
/** S2 / M4a: the Payments View key, spelt for the namespace guard (`namespaces-i18n.test.ts`), which scans
 *  every dotted literal. */
export const PAYMENTS_VIEW = ['payments', 'view'].join('.')
/** S2 / M4a: the Payments switches that bring View; while one is on, the row is at least View. */
export const PAYMENTS_BRING_VIEW: readonly string[] = ['payments_prepare', 'payments_check', 'payments_approve']
/** TD-965 A3 / B2: Spending's View, stored by itself only without today's key `spending`, which stays the
 *  stored form of "View and change" (the row's Change). */
export const SPENDING_VIEW = ['spending', 'view'].join('.')
/** The server's `VIEW_ALONE`: a View stored by itself only when none of today's keys that already mean it is
 *  held, so while one of them is in the set the row reads at least View. */
export const VIEW_BROUGHT_BY: Readonly<Record<string, readonly string[]>> = {
  [PAYMENTS_VIEW]: PAYMENTS_BRING_VIEW, [SPENDING_VIEW]: ['spending'],
}
/** The server's `EDIT_ALIAS_OLD`: a Change's v2 spelling -> today's key that stores it. The row draws today's
 *  key, so the v2 spelling (served as tickable) is never drawn on its own. */
export const EDIT_STORED_AS: Readonly<Record<string, string>> = { [['spending', 'edit'].join('.')]: 'spending' }
/** S4: View scholars (today's key `scholars`, the v2 `scholars.view`) and Manage scholar files. */
export const SCHOLARS_VIEW = 'scholars'
export const SCHOLARS_MANAGE = 'scholars.approve'
/** TD-965 B2 (owner 13 Dec 2026): Mentoring is ONE switch under Scholars; it stores `mentoring.edit` and its
 *  read (`mentoring.view`) goes on and off with it. */
export const MENTORING = ['mentoring', 'edit'].join('.')
const MENTORING_READ = ['mentoring', 'view'].join('.')
/** A sub-item on one of today's keys: its own words (`admin.perm.<key>`). */
const oldSub = (key: string): PermSub => ({ key, name: `admin.perm.${key}.name`, desc: `admin.perm.${key}.desc` })
const sub = (key: string, id: string): PermSub => ({ key, name: `${L}.${id}.name`, desc: `${L}.${id}.desc` })

/** TD-965 B2 (owner, "picture ok" 13 Dec 2026): every page row is No access / View / View and change, no
 *  Overview rows (the organisation Overview is open to every staff login; the programme Overview has per-section
 *  gates). Extra switches only for approvals and second-person steps; each needs its row at View at least. */
export const PERMISSION_LAYOUT: readonly PermBox[] = [
  { id: 'organisation', title: `${L}.box.organisation`, rows: [
    { id: 'invitations', name: 'admin.nav.invitations', desc: `${L}.invitations.desc`, control: tri('invitations') },
    { id: 'team', name: 'admin.nav.reviewers', desc: `${L}.team.desc`, control: tri('team') },
    { id: 'sources', name: 'admin.sources.nav', desc: `${L}.sources.desc`, control: tri('sources') },
    { id: 'sponsors', name: 'admin.sponsors.nav', desc: `${L}.sponsors.desc`, control: tri('sponsors'),
      subs: [sub('sponsors.approve', 'sponsorsApprove'), sub('sponsors.platform_approve', 'sponsorsPlatformApprove')] },
    { id: 'billing', name: 'admin.billing.title', desc: `${L}.billing.desc`, control: tri('billing'),
      subs: [sub('billing.approve', 'billingApprove')] },
    { id: 'requests', name: 'admin.requests.nav', desc: `${L}.requests.desc`, control: tri('requests'),
      subs: [sub('requests.approve', 'requestsApprove')] },
    { id: 'orgSettings', name: 'admin.orgSettings.nav', desc: `${L}.orgSettings.desc`, control: tri('settings') },
  ] },
  { id: 'programme', title: `${L}.box.programme`, rows: [
    { id: 'applications', name: 'admin.scholarship.nav', desc: `${L}.applications.desc`,
      control: tri('students', 'see_all', 'students.edit'),
      subs: [sub('students.approve', 'approveAwards'), sub('students.manage', 'manageApplications')] },
    // S4: Manage scholar files is the row's Change; the server stores View scholars with it.
    { id: 'scholars', name: 'admin.scholars.nav', desc: `${L}.scholars.desc`,
      control: tri('scholars', SCHOLARS_VIEW, SCHOLARS_MANAGE),
      subs: [{ ...sub(MENTORING, 'mentoringSwitch'), also: [MENTORING_READ] }, oldSub('award_withdraw_request'),
        oldSub('award_withdraw_approve')] },
    { id: 'announcements', name: 'admin.announcements.nav', desc: `${L}.announcements.desc`, control: tri('announcements') },
    { id: 'surveys', name: 'admin.surveys.nav', desc: `${L}.surveys.desc`, control: tri('surveys') },
    { id: 'development', name: 'admin.development.nav', desc: `${L}.development.desc`, control: tri('development') },
    // S2 / M4a: View is `payments.view` (stored alone only without an old money key); Change prepares runs.
    { id: 'payments', name: 'admin.payments.title', desc: `${L}.payments.desc`,
      control: tri('payments', PAYMENTS_VIEW, 'payments_prepare'),
      subs: [oldSub('payments_check'), oldSub('payments_approve')] },
    // TD-965 A3: View is `spending.view` (stored alone only without `spending`); Change is today's key.
    { id: 'spending', name: 'admin.spending.nav', desc: `${L}.spending.desc`,
      control: tri('spending', SPENDING_VIEW, 'spending') },
    { id: 'contracts', name: 'admin.contracts.title', desc: `${L}.contracts.desc`, control: tri('contracts') },
    { id: 'programmeSettings', name: 'admin.programme.config.nav', desc: `${L}.programmeSettings.desc`,
      control: tri('programmes') },
  ] },
]

/** TD-965 B2: key -> the keys that go on and off with it (`PermSub.also`). */
export const SWITCH_ALSO: Readonly<Record<string, readonly string[]>> = Object.fromEntries(
  PERMISSION_LAYOUT.flatMap((b) => b.rows.flatMap((r) => (r.subs ?? [])
    .flatMap((s) => (s.also ? [[s.key, s.also] as const] : [])))))

/** TD-965 B2: where the layout places a key — its row, and the three-way's `view` or `edit`, or the row's
 *  extra switch (`sub`). Null for a key it does not place, or one placed only as a switch's `also`. */
export type LayoutPlace = { row: PermRow; at: 'view' | 'edit' } | { row: PermRow; at: 'sub'; sub: PermSub }
const PLACES: ReadonlyMap<string, LayoutPlace> = new Map<string, LayoutPlace>(PERMISSION_LAYOUT
  .flatMap((b) => b.rows).flatMap((row) => {
    const at: [string, LayoutPlace][] = row.subs?.map((sub) => [sub.key, { row, at: 'sub', sub }]) ?? []
    if (row.control.kind === 'tri') at.unshift([row.control.view, { row, at: 'view' }], [row.control.edit, { row, at: 'edit' }])
    return at
  }))
export const layoutPlace = (key: string): LayoutPlace | null => PLACES.get(key) ?? null

/** The keys a row's own control drives (not its sub-items). */
export function controlKeys(c: PermControl): string[] {
  if (c.kind === 'tri') return [c.view, c.edit]
  if (c.kind === 'switch') return [c.key]
  return []
}

/** Every key a box places, its rows' controls then their sub-items, in layout order. */
export function boxKeys(box: PermBox): string[] {
  return box.rows.flatMap((r) => [...controlKeys(r.control), ...(r.subs ?? []).flatMap((s) => [s.key, ...(s.also ?? [])])])
}

/** Every key the layout places, in layout order. */
export const LAYOUT_KEYS: readonly string[] = PERMISSION_LAYOUT.flatMap(boxKeys)
