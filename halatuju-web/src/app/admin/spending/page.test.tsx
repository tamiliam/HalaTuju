/**
 * @jest-environment jsdom
 *
 * The officer's spending screen (S4, reorganised into tabs in S6).
 *
 * ⚠ THE TESTS THAT CARRY THIS FILE ARE WRITTEN FROM THE HARM:
 *
 *  * `the category control is a native select` — `TableFrame` establishes TWO clipping contexts,
 *    so a hand-rolled absolute dropdown inside a cell is sliced off at the table's edge. That is
 *    not hypothetical: it happened to the Intake years badge on 2026-09-08 and the owner reported
 *    a panel that opens and cannot be seen. A native `<select>` is drawn by the browser outside
 *    the document and cannot be clipped — so this asserts the ELEMENT, not the styling.
 *  * `a correction re-reads everything` — one change moves the shop, every payment at it, and all
 *    four headline figures. Patching the row in place would leave the percentage at the top
 *    disagreeing with the table beneath it, with nothing failing.
 *  * `finance cannot open this page` — the neighbouring Payments page admits finance and this one
 *    must not; `_b40_scope` promises a finance admin never sees student data beyond the Payments
 *    allowlist, and this screen carries names beside purchases.
 *  * `the figures do not move when you change tab` — they describe the whole page. A headline that
 *    changed under the tabs would be a headline nobody could quote.
 *  * `correcting from the Unsorted tab works too` — the shops list is ONE component drawn in two
 *    tabs, and the whole point of that is that neither tab can quietly lose the correction.
 *
 * ⚠ EVERY SHOP IS DRAWN TWICE — a phone card and a desktop row, both in the DOM because jsdom
 * applies no breakpoints. `getAllBy*` with a COUNT is the honest assertion; a singular query would
 * pass by reaching whichever copy comes first (StaffTable, 2026-09-09).
 */
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import SpendingPage from './page'
import * as api from '@/lib/admin-api'
import { canAccess as canAccessWith, type AdminRoleName } from '@/lib/navigation'
import { servedPermissions, servedPageKeys } from '@/test/staffPresets'
import { GiftScope, TWO_GIFTS } from '@/test/giftScope'
import { act as actA15 } from '@testing-library/react'

jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
// A mutable cell so the gift-gate tests can sign in as each role; every older test keeps `admin`.
let mockRole: Record<string, unknown> = { role: 'admin', owning_org_id: 11 }
jest.mock('@/lib/admin-auth-context', () => ({
  useAdminAuth: () => ({ token: 'tok', role: jest.requireActual('@/test/staffPresets').withServedKeys(mockRole) }),   // TD-623: the keys the server serves
}))
// The page redirects through the router since 2026-09-28 (`useGiftGate`).
const mockReplace = jest.fn()
jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn(), replace: mockReplace }),
}))
jest.mock('@/lib/admin-api')

const mockApi = api as jest.Mocked<typeof api>
afterEach(() => { mockRole = { role: 'admin', owning_org_id: 11 } })

const OVERVIEW: api.SpendingOverview = {
  totals: {
    spent: '10650.22', placed: '7467.89', unplaced: '3182.33',
    placed_pct: 70, merchants_to_check: 12,
  },
  merchants: [
    {
      // `inferred` with money held back by the RM20 ceiling — placed as food, yet some of its
      // ringgit are not. It must appear in BOTH tabs.
      merchant: 'AL HUDHA ENTERPRISE', category: 'food', decided_by: 'inferred',
      visits: 9, total: '259.20', last_seen: '2026-08-30', held_back: 1,
      decided_at: '2026-09-01T00:00:00Z', flagged: false,
    },
    {
      merchant: '99 SPEEDMART', category: 'groceries', decided_by: 'rule',
      visits: 15, total: '272.25', last_seen: '2026-08-23', held_back: 0,
      decided_at: '2026-08-20T00:00:00Z', flagged: false,
    },
    {
      merchant: 'GLASSEYE EYEWEAR TRADING', category: 'health', decided_by: 'owner',
      visits: 1, total: '130.00', last_seen: '2026-08-09', held_back: 0,
      decided_at: '2026-08-10T00:00:00Z', flagged: false,
    },
    {
      merchant: 'SHOPEE MARKETPLACE', category: 'unsorted', decided_by: 'ai',
      visits: 16, total: '401.03', last_seen: '2026-08-29', held_back: 0,
      decided_at: '2026-09-05T00:00:00Z', flagged: false,
    },
  ],
  students: [
    { application_id: 7, name: 'NURUL TEST', transactions: 24, spent: '400.00',
      unplaced: '20.00', paid: '600.00', balance: '200.00', duitnow_received: '0.00' },
    // ⚠ A NEGATIVE BALANCE IS REAL: the wallet is the student's own and a parent may top it
    // up, so they can spend more than we released. It must render, and it must not read as
    // an error — the officer is the person who should notice it and ask.
    { application_id: 8, name: 'AMIR TEST', transactions: 3, spent: '90.00',
      unplaced: '0.00', paid: '50.00', balance: '-40.00', duitnow_received: '75.00' },
  ],
  wallet_gaps: { unseen_students: [], shared_wallets: {}, data_to: '2026-08-31' },
  categories: [
    { code: 'food', label: 'Food & drink' },
    { code: 'groceries', label: 'Groceries' },
    { code: 'study', label: 'Books & study supplies' },
    { code: 'health', label: 'Health & pharmacy' },
    { code: 'unsorted', label: 'Not yet sorted' },
  ],
}

/** The tab label prefix, BUILT rather than written out, so this file never contains a literal
 *  that looks like an `admin.spending.*` key the page does not have. */
const KEY = `admin.spending.${'tab'}.`

/** Open one of the three tabs.
 *
 * ⚠ A REGEX, NOT AN EXACT NAME. Since S7 the tab's accessible name is the label PLUS its
 * count (the shops tab reads as its key with a 4 glued on), so an exact match finds nothing
 * and the failure
 * reads as "the tab is missing" rather than "its name grew". */
async function openTab(name: 'shops' | 'students' | 'unsorted') {
  fireEvent.click(await screen.findByRole('tab',
                                          { name: new RegExp(`tab\.${name}`) }))
}

/** A shop's two category boxes (phone card + desktop row), found by ROLE — since request #28's
 *  flag, the shop's name also labels a flag button, so a bare label search would find four. */
const boxes = (shop: RegExp) => screen.findAllByRole('combobox', { name: shop })

/** The DESKTOP table's data rows, in the order they are drawn. Phone cards are `div`s, so they
 *  are not rows and cannot be confused with these. */
const bodyRows = () => screen.getAllByRole('row').slice(1)

/** The shop names down the desktop table, in order. The first cell also carries the held-back
 *  note on a ceiling shop, so it is trimmed off rather than asserted around. */
const shopOrder = () => bodyRows().map((r) =>
  (within(r).getAllByRole('cell')[0].textContent || '').split('admin.spending')[0].trim())

/** What the four figures show before the overview arrives (`page.tsx` draws this, not a blank). */
const PLACEHOLDER = '—'

/**
 * The totals panel, once it holds FIGURES rather than placeholders (TD-275).
 *
 * ⚠ THE PANEL EXISTS FROM THE FIRST PAINT. `findByTestId('spending-totals')` therefore resolves
 * immediately, whether or not the data has landed — so anything that reads its text must wait for
 * the CONTENT, not for the element. That distinction is the whole of TD-275: on a loaded machine
 * the element was found in the placeholder state and the figures arrived a tick later.
 */
const settledTotals = async (): Promise<HTMLElement> => {
  await waitFor(() => {
    expect(screen.getByTestId('spending-totals').textContent).not.toContain(PLACEHOLDER)
  })
  return screen.getByTestId('spending-totals')
}

beforeEach(() => {
  jest.clearAllMocks()
  mockApi.getSpendingOverview.mockResolvedValue(OVERVIEW)
  mockApi.setSpendingCategory.mockResolvedValue({
    merchant: 'AL HUDHA ENTERPRISE', category: 'study', decided_by: 'owner', rows_changed: 9,
  })
})

describe('the three tabs', () => {
  it('opens on Shops, and offers exactly three', async () => {
    render(<SpendingPage />)
    // ⚠ WAIT FOR THE COUNTS, NOT FOR THE TABS (2026-09-28) — TD-275's shape again. The tabs are
    // drawn on the FIRST paint with no counts, so `findAllByRole('tab')` resolved before the data
    // on a loaded machine and read "shops" for "shops4". It failed once in a full `npm run gates`
    // run beside the api suite and passed three times alone; the cause is the first paint.
    await waitFor(() => expect(screen.getAllByRole('tab')[0].textContent).toBe(`${KEY}shops4`))
    const tabs = screen.getAllByRole('tab')
    // ⚠ ASSERTED AS LABEL + COUNT SEPARATELY, NOT AS ONE GLUED STRING.
    // Gluing the label and the count into one quoted string was the first attempt, and it
    // broke the i18n scanner: that guard greps the whole of `src/` for quoted keys under this
    // namespace and checks each resolves — and it does NOT skip comments, so even writing the
    // offending string in an explanation re-breaks it. A test must never mint a fake key, in
    // code or in prose.
    expect(tabs.map((b) => b.textContent)).toEqual([
      `${KEY}shops4`, `${KEY}students2`, `${KEY}unsorted2`,
    ])
    expect(tabs[0].getAttribute('aria-selected')).toBe('true')
  })

  it('shows one tab at a time — a student is not on the Shops tab', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    expect(screen.queryByText('NURUL TEST')).toBeNull()
    await openTab('students')
    expect(screen.getAllByText('NURUL TEST').length).toBeGreaterThan(0)
    expect(screen.queryByText('99 SPEEDMART')).toBeNull()
  })

  it('⚠ THE FOUR FIGURES DO NOT MOVE WHEN YOU CHANGE TAB', async () => {
    // They describe the whole page. A headline that changed under the tabs would be a headline
    // nobody could quote — and the "Not yet sorted" figure is exactly what the Unsorted tab is
    // there to explain, so it has to still be on screen when you get there.
    //
    // ⚠ WAIT FOR THE FIGURES, NOT FOR THE ELEMENT (TD-275, code health H16). This read the
    // `textContent` straight off `findByTestId('spending-totals')`, and that panel renders on the
    // FIRST paint with four em-dash placeholders, before the overview has arrived. Whether the
    // fetch had already flushed into state by the time the element was found depended on how busy
    // the machine was: idle, the numbers were there and the test passed; loaded — which is what
    // an unbounded `jest` produces and `--maxWorkers=2` does not — it captured "—— — —" as
    // `before`, the numbers arrived during the first `openTab`, and the comparison failed with
    // nothing wrong. It was filed as a parallelism flake; the cause is the placeholder, and it is
    // fixed by reading `before` only once the page has settled. No skip, no retry, no serial pin.
    render(<SpendingPage />)
    const totals = await settledTotals()
    const before = totals.textContent
    expect(before).not.toContain(PLACEHOLDER)     // the wait actually waited
    for (const tab of ['students', 'unsorted', 'shops'] as const) {
      await openTab(tab)
      expect(screen.getByTestId('spending-totals').textContent).toEqual(before)
    }
  })
})

describe('the report date', () => {
  it('⚠ PUTS THE REPORT DATE AT THE TOP, ONCE — not inside a section', async () => {
    // It was buried in the gap sentence, which made it read as a fact about that section. It is
    // a fact about the WHOLE page: every figure above and below stops on that day. And it is
    // DERIVED from the newest transaction we hold — a hardcoded date here would go stale the
    // first week nobody noticed (owner asked which it was, 2026-09-12).
    render(<SpendingPage />)
    expect((await screen.findByTestId('spending-data-to')).textContent)
      .toContain('admin.spending.dataTo')
    await openTab('students')
    // …and it is NOT repeated down in the gap list.
    expect(within(screen.getByTestId('wallet-gaps')).queryByTestId('spending-data-to')).toBeNull()
  })

  it('shows no report date at all before the first import', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      wallet_gaps: { unseen_students: [], shared_wallets: {}, data_to: null },
    })
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    expect(screen.queryByTestId('spending-data-to')).toBeNull()
  })
})


describe('the Shops tab', () => {
  it('draws every shop with its money, in BOTH renderings', async () => {
    render(<SpendingPage />)
    expect(await screen.findAllByText('AL HUDHA ENTERPRISE')).toHaveLength(2)
    expect(screen.getAllByText('99 SPEEDMART')).toHaveLength(2)
    expect(screen.getAllByText('RM272.25')).toHaveLength(2)
  })

  it('groups the thousands without turning money into a number', async () => {
    render(<SpendingPage />)
    expect(await screen.findByText('RM10,650.22')).not.toBeNull()
  })

  it('shows the four figures the server computed', async () => {
    render(<SpendingPage />)
    const strip = await screen.findByTestId('spending-totals')
    expect(strip.textContent).toContain('70%')
    expect(strip.textContent).toContain('RM3,182.33')
    expect(strip.textContent).toContain('12')
  })

  it('says how each shop was decided, and marks yours differently', async () => {
    // ⚠ COUNTED INSIDE THE TABLE. Since S7 the same six words are also the options of the
    // "how we decided" FILTER, so a page-wide count of two is simply wrong — and it would
    // have been wrong in a way that still passed for a while.
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    const table = within(screen.getAllByRole('table')[0])
    expect(table.getAllByText('admin.spending.by.owner')).toHaveLength(1)
    expect(table.getAllByText('admin.spending.by.rule')).toHaveLength(1)
    expect(table.getAllByText('admin.spending.by.inferred')).toHaveLength(1)
  })

  it('names the payments the ceiling held back, and only where the ceiling ran', async () => {
    render(<SpendingPage />)
    // Four shops, one of them `inferred` with held_back 1 — one note per rendering, so two.
    expect(await screen.findAllByText('admin.spending.heldBack')).toHaveLength(2)
  })

  it('never renders a time of day', async () => {
    // ⚠ The hour is discarded at import so nothing downstream can show when a student ate.
    render(<SpendingPage />)
    await screen.findAllByText('AL HUDHA ENTERPRISE')
    expect(document.body.textContent).not.toMatch(/\d{1,2}:\d{2}/)
  })
})

describe('sorting a column', () => {
  it('starts on the biggest total, whichever order the server sent', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    expect(shopOrder()).toEqual([
      'SHOPEE MARKETPLACE', '99 SPEEDMART', 'AL HUDHA ENTERPRISE', 'GLASSEYE EYEWEAR TRADING',
    ])
  })

  it('reorders on a header click, and flips on a second', async () => {
    render(<SpendingPage />)
    const header = () => screen.getByRole('button', { name: /admin\.spending\.col\.shop/ })
    await waitFor(() => expect(header()).not.toBeNull())

    fireEvent.click(header())
    expect(shopOrder()).toEqual([
      '99 SPEEDMART', 'AL HUDHA ENTERPRISE', 'GLASSEYE EYEWEAR TRADING', 'SHOPEE MARKETPLACE',
    ])

    fireEvent.click(header())
    expect(shopOrder()).toEqual([
      'SHOPEE MARKETPLACE', 'GLASSEYE EYEWEAR TRADING', 'AL HUDHA ENTERPRISE', '99 SPEEDMART',
    ])
  })

  it('tells a screen reader which column is sorted and which way', async () => {
    // ⚠ `aria-sort` is the only thing announcing the order to somebody who cannot see the arrow.
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    // A header with NO `aria-sort` (the Flag column, request #28 follow-up) is not sortable at all,
    // so it is not "sorted" either — only an explicit direction counts.
    const sorted = screen.getAllByRole('columnheader')
      .filter((h) => ['ascending', 'descending'].includes(h.getAttribute('aria-sort') || ''))
    expect(sorted).toHaveLength(1)
    expect(sorted[0].textContent).toContain('admin.spending.col.total')
    expect(sorted[0].getAttribute('aria-sort')).toBe('descending')
  })

  it('sorts the students table on its own, without touching the shops', async () => {
    render(<SpendingPage />)
    await openTab('students')
    expect(bodyRows()[0].textContent).toContain('NURUL TEST')   // spent, descending
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.students\.name/ }))
    expect(bodyRows()[0].textContent).toContain('AMIR TEST')    // name, A→Z
  })
})

describe('paging a long list', () => {
  const shops = (total: (i: number) => number) => Array.from({ length: 30 }, (_, i) => ({
    merchant: `SHOP ${String(i).padStart(2, '0')}`, category: 'food', decided_by: 'rule',
    visits: 1, total: `${total(i)}.00`, last_seen: '2026-08-01', held_back: 0,
    decided_at: null, flagged: false,
  }))

  /** Money ranks the same way as the name, so the default view reads SHOP 00 … SHOP 29. */
  const many = shops((i) => 100 - i)

  /**
   * ⚠⚠ **ARRIVES IN THE SERVER'S OWN ORDER — BIGGEST TOTAL FIRST — AND NOT IN NAME ORDER. THAT IS
   * THE ENTIRE POINT OF THIS FIXTURE, AND THE FIRST VERSION OF IT DID NOT DO IT.**
   *
   * A bite-check proved that version worthless: with the rows arriving as SHOP 00 … SHOP 29,
   * "sort the whole list then take a page" and "take a page then sort it" BOTH yield SHOP 00 … 24,
   * so the deliberate fault passed every test. The discriminator is that the incoming order must
   * disagree with the sort being asked for, exactly as the live payload does (`spend_report`
   * returns `-total`, then name).
   */
  const scrambled = shops((i) => ((i * 7) % 30) + 1)
    .slice().sort((a, b) => Number(b.total) - Number(a.total))

  /** The list has arrived. Not keyed on a shop NAME: which shop is on page one depends on the
   *  fixture's money, and a test should not have to work that out to know the page loaded. */
  const loaded = () => waitFor(() => expect(bodyRows().length).toBeGreaterThan(0))

  it('shows no pager on a short list — four shops fit one page', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    expect(screen.queryAllByRole('button', { name: /admin\.next/ })).toHaveLength(0)
  })

  it('pages a long one, and the second page holds the rest', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, merchants: many })
    render(<SpendingPage />)
    await loaded()
    expect(bodyRows()).toHaveLength(25)
    expect(screen.queryByText('SHOP 29')).toBeNull()

    // ⚠ The pager renders a mobile AND a desktop copy, both in the DOM (docs/lessons.md,
    // 2026-07-28). `getAllBy` and click the first is the honest way to drive it.
    fireEvent.click(screen.getAllByRole('button', { name: /admin\.next/ })[0])
    expect(bodyRows()).toHaveLength(5)
    expect(screen.getAllByText('SHOP 29').length).toBeGreaterThan(0)
  })

  it('⚠ FILTERS THE WHOLE LIST, THEN PAGES — never pages first and filters the page', () => {
    // FOUND BY A BITE-CHECK THAT THE FOUR-SHOP FIXTURE COULD NOT SEE: with one page, "filter then
    // page" and "page then filter" are identical. It takes a list longer than a page, and a
    // search that matches rows on BOTH pages, to tell them apart.
    //
    // The harm is a first page with holes in it. Thirty shops named SHOP 00…29 arrive biggest
    // first; "SHOP 2" matches the ten from SHOP 20. Filtering first finds all ten. Paging first
    // takes SHOP 00…24 and then filters THOSE — five rows — while the screen still says it is
    // showing you everything that matched.
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, merchants: many })
    render(<SpendingPage />)
    return waitFor(() => expect(bodyRows().length).toBeGreaterThan(0)).then(() => {
      fireEvent.change(screen.getByLabelText('admin.spending.searchShops'),
                       { target: { value: 'SHOP 2' } })
      expect(bodyRows()).toHaveLength(10)
      expect(screen.getAllByText('SHOP 29')).toHaveLength(2)
    })
  })

  it('⚠ SORTS THE WHOLE LIST, THEN TAKES A PAGE — never the other way round', async () => {
    // The reversed order sorts one page at a time, so rows migrate between pages as you click and
    // the first page is whatever the SERVER's order put there. It looks like sorting works,
    // because page one is genuinely in order; only the rows that should have arrived from page
    // two are missing, and nobody counts.
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, merchants: scrambled })
    render(<SpendingPage />)
    await loaded()
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.col\.shop/ }))
    expect(shopOrder()).toEqual(
      Array.from({ length: 25 }, (_, i) => `SHOP ${String(i).padStart(2, '0')}`))
  })

  it('goes back to page one when the list under it changes', async () => {
    // Correcting a shop from the Unsorted tab shortens that list. A stale page number would show
    // an empty table and read as "you have finished", which is the opposite of true.
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, merchants: many })
    render(<SpendingPage />)
    await loaded()
    fireEvent.click(screen.getAllByRole('button', { name: /admin\.next/ })[0])
    expect(bodyRows()).toHaveLength(5)

    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, merchants: many.slice(0, 26) })
    // ⚠ BY LABEL, not by position. The filters are comboboxes too since S7, and the first one
    // on the page is now the category FILTER — changing that would silently test nothing.
    fireEvent.change(screen.getAllByRole('combobox', { name: /SHOP 2[0-9]/ })[0], { target: { value: 'study' } })
    await waitFor(() => expect(bodyRows()).toHaveLength(25))
  })
})

describe('searching and filtering', () => {
  const typeSearch = (value: string) =>
    fireEvent.change(screen.getByLabelText('admin.spending.searchShops'), { target: { value } })

  it('narrows the shops as you type, in BOTH renderings', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    typeSearch('speed')
    expect(screen.getAllByText('99 SPEEDMART')).toHaveLength(2)
    expect(screen.queryByText('SHOPEE MARKETPLACE')).toBeNull()
  })

  it('ignores case and surrounding spaces, because people paste', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    typeSearch('  ShOpEe  ')
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
    expect(screen.queryByText('99 SPEEDMART')).toBeNull()
  })

  it('filters by how we decided, which is what replaced the model list', async () => {
    // ⚠ THE WHOLE CASE FOR DELETING THAT SECTION. Picking "Model" here gives the same list it
    // gave — and this one you can correct from.
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    fireEvent.change(screen.getByLabelText('admin.spending.filter.decidedByLabel'),
                     { target: { value: 'ai' } })
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
    expect(screen.queryByText('99 SPEEDMART')).toBeNull()
    expect(screen.queryByText('GLASSEYE EYEWEAR TRADING')).toBeNull()
  })

  it('filters by category', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    fireEvent.change(screen.getByLabelText('admin.spending.filter.categoryLabel'),
                     { target: { value: 'groceries' } })
    expect(screen.getAllByText('99 SPEEDMART')).toHaveLength(2)
    expect(screen.queryByText('AL HUDHA ENTERPRISE')).toBeNull()
  })

  it('⚠ SAYS "NOTHING MATCHES", NOT "NO SPENDING RECORDED"', async () => {
    // Telling somebody their data is missing when they have merely typed a typo is the worst
    // wording available. The two empties mean opposite things.
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    typeSearch('zzzz')
    expect(screen.getAllByText('admin.spending.noMatch').length).toBeGreaterThan(0)
    expect(screen.queryByText('admin.spending.empty')).toBeNull()
  })

  it('clears back to the whole list', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    typeSearch('speed')
    fireEvent.click(screen.getByRole('button', { name: 'admin.spending.filter.clear' }))
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
  })

  it('shows no "clear" and no count until something is actually filtered', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    expect(screen.queryByRole('button', { name: 'admin.spending.filter.clear' })).toBeNull()
    expect(screen.queryByTestId('merchant-showing')).toBeNull()
  })

  it('⚠ THE TAB COUNT DOES NOT MOVE WHEN YOU FILTER', async () => {
    // The tab answers "how many are there", the count beside the search answers "how many am I
    // looking at". If the tab followed the filter, the first question would have no answer left
    // on screen.
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    const shopsTab = () => screen.getByRole('tab', { name: /admin\.spending\.tab\.shops/ })
    expect(shopsTab().textContent).toContain('4')
    typeSearch('speed')
    expect(shopsTab().textContent).toContain('4')
    expect(screen.getByTestId('merchant-showing')).not.toBeNull()
  })

  it('each tab filters on its own — the Unsorted search is not the Shops search', async () => {
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    typeSearch('speed')
    await openTab('unsorted')
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
  })

  it('searches the students by name, and can show only those with unsorted money', async () => {
    render(<SpendingPage />)
    await openTab('students')
    fireEvent.change(screen.getByLabelText('admin.spending.searchStudents'),
                     { target: { value: 'amir' } })
    expect(screen.getAllByText('AMIR TEST')).toHaveLength(2)
    expect(screen.queryByText('NURUL TEST')).toBeNull()

    fireEvent.change(screen.getByLabelText('admin.spending.searchStudents'),
                     { target: { value: '' } })
    fireEvent.click(screen.getByLabelText('admin.spending.filter.onlyUnplaced'))
    // ⚠ AMIR's `unplaced` is the STRING '0.00', which is truthy. A filter written on truthiness
    // would keep him and look completely broken to nobody.
    expect(screen.getAllByText('NURUL TEST')).toHaveLength(2)
    expect(screen.queryByText('AMIR TEST')).toBeNull()
  })
})

describe('the decided date', () => {
  it('is a column on the shop row now, sortable, and blank when there is no verdict', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      merchants: [
        { ...OVERVIEW.merchants[0], merchant: 'NEWEST', decided_at: '2026-09-09T00:00:00Z' },
        { ...OVERVIEW.merchants[1], merchant: 'OLDEST', decided_at: '2026-01-01T00:00:00Z' },
        { ...OVERVIEW.merchants[2], merchant: 'NO VERDICT', decided_at: null },
      ],
    })
    render(<SpendingPage />)
    await screen.findAllByText('NEWEST')
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.col\.decidedAt/ }))
    // Newest first, and the shop with no verdict at the BOTTOM — not treated as 1970.
    expect(shopOrder()).toEqual(['NEWEST', 'OLDEST', 'NO VERDICT'])
  })
})

describe('the Average column (request #29) — total ÷ transactions, per shop', () => {
  const WITH_EMPTY = {
    ...OVERVIEW,
    merchants: [...OVERVIEW.merchants,
      { ...OVERVIEW.merchants[1], merchant: 'NO VISITS', visits: 0, total: '0.00' }],
  }

  it('shows each shop’s average in the money form Total uses, and a dash for no visits', async () => {
    mockApi.getSpendingOverview.mockResolvedValue(WITH_EMPTY)
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    // 259.20 ÷ 9, 272.25 ÷ 15, 401.03 ÷ 16 (25.064… → 25.06) — once per rendering, so two.
    expect(screen.getAllByText('RM28.80')).toHaveLength(2)
    expect(screen.getAllByText('RM18.15')).toHaveLength(2)
    expect(screen.getAllByText('RM25.06')).toHaveLength(2)
    const row = bodyRows().find((r) => (r.textContent || '').includes('NO VISITS')) as HTMLElement
    const cells = within(row).getAllByRole('cell')
    const header = screen.getAllByRole('columnheader')
      .findIndex((h) => (h.textContent || '').includes('admin.spending.col.average'))
    expect(header).toBeGreaterThan(-1)
    expect(cells[header].textContent).toBe('—')
    expect(document.body.textContent).not.toMatch(/NaN|Infinity/)
  })

  it('sorts on a header click — biggest average first — with no-visit shops last both ways', async () => {
    mockApi.getSpendingOverview.mockResolvedValue(WITH_EMPTY)
    render(<SpendingPage />)
    await screen.findAllByText('99 SPEEDMART')
    const header = () => screen.getByRole('button', { name: /admin\.spending\.col\.average/ })
    fireEvent.click(header())
    expect(shopOrder()).toEqual([
      'GLASSEYE EYEWEAR TRADING', 'AL HUDHA ENTERPRISE', 'SHOPEE MARKETPLACE', '99 SPEEDMART',
      'NO VISITS',
    ])
    fireEvent.click(header())
    expect(shopOrder()).toEqual([
      '99 SPEEDMART', 'SHOPEE MARKETPLACE', 'AL HUDHA ENTERPRISE', 'GLASSEYE EYEWEAR TRADING',
      'NO VISITS',
    ])
  })
})

describe('"checked, still unknown" (request #28)', () => {
  it('tells an untouched unsorted shop from one a person marked unsorted', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      merchants: [
        { ...OVERVIEW.merchants[3], merchant: 'NEVER LOOKED AT', decided_by: '' },
        { ...OVERVIEW.merchants[3], merchant: 'CHECKED BY A PERSON', decided_by: 'owner' },
      ],
    })
    render(<SpendingPage />)
    await screen.findAllByText('NEVER LOOKED AT')
    const rowOf = (name: string) =>
      bodyRows().find((r) => (r.textContent || '').includes(name)) as HTMLElement
    expect(within(rowOf('NEVER LOOKED AT')).getByText('admin.spending.by.none')).not.toBeNull()
    expect(within(rowOf('CHECKED BY A PERSON')).getByText('admin.spending.by.owner')).not.toBeNull()
  })

  it('lets a person choose "unsorted" deliberately, and offers Micro stall when the server does', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      categories: [...OVERVIEW.categories, { code: 'micro_stall', label: 'Micro stall' }],
    })
    render(<SpendingPage />)
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    expect(within(controls[0]).getByRole('option', { name: 'Micro stall' })).not.toBeNull()
    fireEvent.change(controls[0], { target: { value: 'unsorted' } })
    await waitFor(() => expect(mockApi.setSpendingCategory)
      .toHaveBeenCalledWith('AL HUDHA ENTERPRISE', 'unsorted', undefined, { token: 'tok' }))
  })
})

describe('"Checked – still unknown" (request #28 follow-up — the dropdown fix)', () => {
  // ⚠ THE BUG: an untouched shop is ALREADY "Not yet sorted", and a native select fires no change
  // when you choose the value it already shows — so every shop on the Unsorted tab could never be
  // marked as checked. jsdom fires `change` regardless, so a test that re-chose "Not yet sorted"
  // would pass against the bug. What decides the real browser is the STRUCTURAL pair asserted
  // here: the checked option has a value DIFFERENT from the one selected, and choosing it sends
  // `unsorted` (the sentinel itself never reaches the server).
  const TWO = {
    ...OVERVIEW,
    merchants: [
      { ...OVERVIEW.merchants[3], merchant: 'NEVER LOOKED AT', decided_by: '' },
      { ...OVERVIEW.merchants[3], merchant: 'CHECKED BY A PERSON', decided_by: 'owner' },
    ],
  }
  const boxesOf = (shop: string) => screen.findAllByRole('combobox', { name: new RegExp(shop) })
  const selected = (box: HTMLElement) => (box as HTMLSelectElement).selectedOptions[0].textContent

  it('from an UNTOUCHED unsorted row, choosing it sends `unsorted` — in both renderings', async () => {
    for (const index of [0, 1]) {
      jest.clearAllMocks()
      mockApi.getSpendingOverview.mockResolvedValue(TWO)
      const view = render(<SpendingPage />)
      const box = (await boxesOf('NEVER LOOKED AT'))[index]
      expect(selected(box)).toBe('Not yet sorted')
      const option = within(box).getByRole('option', { name: 'admin.spending.checked' }) as HTMLOptionElement
      expect(option.value).not.toBe((box as HTMLSelectElement).value)   // a REAL change
      fireEvent.change(box, { target: { value: option.value } })
      await waitFor(() => expect(mockApi.setSpendingCategory)
        .toHaveBeenCalledWith('NEVER LOOKED AT', 'unsorted', undefined, { token: 'tok' }))
      view.unmount()
    }
  })

  it('a row a person already checked shows it selected, and no plain "Not yet sorted"', async () => {
    mockApi.getSpendingOverview.mockResolvedValue(TWO)
    render(<SpendingPage />)
    const boxes = await boxesOf('CHECKED BY A PERSON')
    expect(boxes).toHaveLength(2)
    for (const box of boxes) {
      expect(selected(box)).toBe('admin.spending.checked')
      const labels = within(box).getAllByRole('option').map((o) => o.textContent)
      expect(labels).not.toContain('Not yet sorted')
      expect(labels.filter((l) => l === 'admin.spending.checked')).toHaveLength(1)
    }
    // …while the untouched row is offered both.
    const untouched = (await boxesOf('NEVER LOOKED AT'))[0]
    expect(within(untouched).getAllByRole('option').map((o) => o.textContent))
      .toEqual(expect.arrayContaining(['Not yet sorted', 'admin.spending.checked']))
  })
})

describe('the Unsorted tab', () => {
  it('lists only the shops with money we could not place', async () => {
    render(<SpendingPage />)
    await openTab('unsorted')
    // SHOPEE is `unsorted`; AL HUDHA reads `food` but the ceiling holds one of its payments.
    // 99 SPEEDMART and GLASSEYE are fully placed and must not be here.
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
    expect(screen.getAllByText('AL HUDHA ENTERPRISE')).toHaveLength(2)
    expect(screen.queryByText('99 SPEEDMART')).toBeNull()
    expect(screen.queryByText('GLASSEYE EYEWEAR TRADING')).toBeNull()
  })

  it('⚠ CORRECTING FROM THIS TAB WORKS — it is the same list, not a read-only copy', async () => {
    render(<SpendingPage />)
    await openTab('unsorted')
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    expect(controls).toHaveLength(2)
    fireEvent.change(controls[0], { target: { value: 'study' } })
    await waitFor(() => expect(mockApi.setSpendingCategory)
      .toHaveBeenCalledWith('AL HUDHA ENTERPRISE', 'study', undefined, { token: 'tok' }))
  })

  it('says so plainly when nothing is left to place', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      merchants: OVERVIEW.merchants.filter((m) => m.decided_by === 'owner'),
    })
    render(<SpendingPage />)
    await openTab('unsorted')
    expect(screen.getAllByText('admin.spending.unplaced.empty').length).toBeGreaterThan(0)
  })

  it('⚠ HOLDS THE SHOPS AND NOTHING ELSE — the model list and the wallets have gone', async () => {
    // The model list was DELETED (it duplicated this table and could not be acted on) and the
    // wallets MOVED to Students (a wallet is a fact about a student). Asserting their absence
    // here is what stops either quietly coming back.
    render(<SpendingPage />)
    await openTab('unsorted')
    expect(screen.queryByTestId('model-decisions')).toBeNull()
    expect(screen.queryByTestId('wallet-gaps')).toBeNull()
    expect(screen.getAllByText('SHOPEE MARKETPLACE')).toHaveLength(2)
  })
})

describe('the correction', () => {
  it('the category control is a native select, so the table cannot clip it', async () => {
    // ⚠ THE HARM: TableFrame clips. A custom absolute panel inside a cell is sliced off at the
    // table's edge — the Intake years defect, 2026-09-08. Assert the ELEMENT.
    render(<SpendingPage />)
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    expect(controls).toHaveLength(2)          // the phone card AND the desktop row
    for (const control of controls) expect(control.tagName).toBe('SELECT')
  })

  it('offers exactly the categories the server sent, never a hard-coded list', async () => {
    render(<SpendingPage />)
    const controls = await boxes(/99 SPEEDMART/)
    for (const control of controls) {
      expect(Array.from(control.querySelectorAll('option')).map((o) => o.textContent))
        .toEqual(OVERVIEW.categories.map((c) => c.label))
    }
  })

  it('sends the change with the shop it belongs to, from EITHER rendering', async () => {
    for (const index of [0, 1]) {
      jest.clearAllMocks()
      mockApi.getSpendingOverview.mockResolvedValue(OVERVIEW)
      mockApi.setSpendingCategory.mockResolvedValue({
        merchant: 'AL HUDHA ENTERPRISE', category: 'study', decided_by: 'owner', rows_changed: 9,
      })
      const view = render(<SpendingPage />)
      const controls = await boxes(/AL HUDHA ENTERPRISE/)
      fireEvent.change(controls[index], { target: { value: 'study' } })
      await waitFor(() => expect(mockApi.setSpendingCategory)
        .toHaveBeenCalledWith('AL HUDHA ENTERPRISE', 'study', undefined, { token: 'tok' }))
      view.unmount()
    }
  })

  it('re-reads everything afterwards, so the figures cannot disagree with the table', async () => {
    // ⚠ One change moves the shop, every payment at it, and all four headline figures.
    render(<SpendingPage />)
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    expect(mockApi.getSpendingOverview).toHaveBeenCalledTimes(1)
    fireEvent.change(controls[0], { target: { value: 'study' } })
    await waitFor(() => expect(mockApi.getSpendingOverview).toHaveBeenCalledTimes(2))
  })

  it('says so when the change did not save', async () => {
    mockApi.setSpendingCategory.mockRejectedValue(new Error('unknown_merchant'))
    render(<SpendingPage />)
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    fireEvent.change(controls[0], { target: { value: 'study' } })
    expect((await screen.findByRole('alert')).textContent).toContain('admin.spending.error.unknown_merchant')
  })

  it('falls back to a plain failure message for a code it does not know', async () => {
    mockApi.setSpendingCategory.mockRejectedValue(new Error('Admin API error: 500'))
    render(<SpendingPage />)
    const controls = await boxes(/AL HUDHA ENTERPRISE/)
    fireEvent.change(controls[0], { target: { value: 'study' } })
    expect((await screen.findByRole('alert')).textContent).toContain('admin.spending.saveFailed')
  })

  it('promises, in words, that a correction is kept — on both tabs that offer one', async () => {
    render(<SpendingPage />)
    expect(await screen.findByText('admin.spending.kept')).not.toBeNull()
    await openTab('unsorted')
    expect(screen.getByText('admin.spending.kept')).not.toBeNull()
  })
})

describe('the Students tab', () => {
  it('lists each student and what they spent, in both renderings', async () => {
    render(<SpendingPage />)
    await openTab('students')
    expect(screen.getAllByText('NURUL TEST')).toHaveLength(2)
    expect(screen.getAllByText('RM400.00')).toHaveLength(2)
  })

  it('shows a BALANCE of what we released minus what they spent', async () => {
    render(<SpendingPage />)
    await openTab('students')
    // NURUL: paid 600, spent 400 → 200 left in the wallet.
    expect(screen.getAllByText('RM200.00').length).toBeGreaterThan(0)
  })

  it('⚠ A NEGATIVE BALANCE RENDERS AS -RM40.00, NEVER RM-40.00', async () => {
    // The money formatter groups thousands and knows nothing about a minus sign, so the naive
    // `RM${rm(v)}` produces `RM-40.00` — which reads as a typo rather than as a number, on the
    // one column where the sign is the whole point.
    render(<SpendingPage />)
    await openTab('students')
    expect(screen.getAllByText('-RM40.00').length).toBeGreaterThan(0)
    expect(screen.queryByText('RM-40.00')).toBeNull()
  })

  it('sorts the balance SMALLEST first, unlike every other money column', async () => {
    // A balance is scanned for who has run their wallet down or gone under — not for who has
    // the most left. AMIR is -40.00, NURUL is 200.00.
    render(<SpendingPage />)
    await openTab('students')
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.students\.balance/ }))
    expect(bodyRows()[0].textContent).toContain('AMIR TEST')
  })

  it('has a DuitNow column straight after Balance (spending item 5)', async () => {
    render(<SpendingPage />)
    await openTab('students')
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent || '')
    const balance = headers.findIndex((h) => h.includes('admin.spending.students.balance'))
    expect(balance).toBeGreaterThan(-1)
    expect(headers[balance + 1]).toContain('admin.spending.students.duitnow')
    expect(headers).toHaveLength(balance + 2)   // the last column: nothing after it
  })

  it('shows DuitNow received in the money format, and a zero as RM0.00', async () => {
    render(<SpendingPage />)
    await openTab('students')
    const nurul = bodyRows().find((r) => (r.textContent || '').includes('NURUL TEST'))!
    const amir = bodyRows().find((r) => (r.textContent || '').includes('AMIR TEST'))!
    const last = (r: HTMLElement) => within(r).getAllByRole('cell').slice(-1)[0].textContent
    expect(last(nurul)).toBe('RM0.00')
    expect(last(amir)).toBe('RM75.00')
  })

  it('lists DuitNow as one more item on each phone card', async () => {
    render(<SpendingPage />)
    await openTab('students')
    const cards = within(screen.getByTestId('student-cards'))
    expect(cards.getAllByText(/admin\.spending\.students\.duitnow/)).toHaveLength(2)
    expect(cards.getByText('RM75.00')).not.toBeNull()
  })

  it('shows RM0.00 when a row carries no DuitNow figure (an older API), table and card', async () => {
    // Review round 1, nit 5: a missing field must read as none, never "RMNaN" or a blank.
    const { duitnow_received: _gone, ...older } = OVERVIEW.students[0]
    // The cast stands for a server that does not send the field, which the type says it always does.
    const row = { ...older, unplaced: '5.00', balance: '10.00' } as (typeof OVERVIEW.students)[number]
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, students: [row] })
    render(<SpendingPage />)
    await openTab('students')
    const shown = bodyRows().find((r) => (r.textContent || '').includes('NURUL TEST'))!
    expect(within(shown).getAllByRole('cell').slice(-1)[0].textContent).toBe('RM0.00')
    const cards = within(screen.getByTestId('student-cards'))
    expect(cards.getAllByText('RM0.00')).toHaveLength(1)
  })

  it('sorts by DuitNow received, largest first', async () => {
    render(<SpendingPage />)
    await openTab('students')
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.students\.duitnow/ }))
    expect(bodyRows()[0].textContent).toContain('AMIR TEST')
    fireEvent.click(screen.getByRole('button', { name: /admin\.spending\.students\.duitnow/ }))
    expect(bodyRows()[0].textContent).toContain('NURUL TEST')
  })

  it('says so when nobody has spent anything', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({ ...OVERVIEW, students: [] })
    render(<SpendingPage />)
    await openTab('students')
    expect(screen.getAllByText('admin.spending.students.empty').length).toBeGreaterThan(0)
  })
})

describe('the wallet faults', () => {
  it('says the unmatched wallet is emailed rather than shown', async () => {
    // ⚠ A wallet matching NO student is never stored, so it CANNOT be shown here. Saying so on
    // the page is what stops a reader assuming an empty section means "nothing is wrong".
    render(<SpendingPage />)
    await openTab('students')
    expect(screen.getByText('admin.spending.gaps.note')).not.toBeNull()
  })

  it('names the students whose spending we cannot see, and says up to WHEN', async () => {
    mockApi.getSpendingOverview.mockResolvedValue({
      ...OVERVIEW,
      wallet_gaps: {
        unseen_students: [{ application_id: 42, name: 'RAJAN A/L MUNIANDY',
                            paid: '600.00', spent: '0.00' }],
        shared_wallets: { '8000400170001': [7, 8] }, data_to: '2026-08-31' },
    })
    render(<SpendingPage />)
    await openTab('students')
    const gaps = within(screen.getByTestId('wallet-gaps'))
    // ⚠ THE NAME, not the number (owner, 2026-09-12). A list of application ids is not a
    // list of people; the officer had to look every one of them up before they could act.
    expect(gaps.getByText('RAJAN A/L MUNIANDY')).not.toBeNull()
    // ⚠ AND THE EVIDENCE BESIDE THE NAME: paid RM600, spent nothing. The zero is the whole
    // reason the row is on this list, so showing it turns an accusation into a fact.
    expect(gaps.getByText('RM600.00')).not.toBeNull()
    expect(gaps.getByText('RM0.00')).not.toBeNull()
    expect(gaps.getByText(/8000400170001/)).not.toBeNull()
  })
})

describe('who may open it', () => {
  // NAVKEYS: each role on the keys the server serves it (the row asks `spending`; Payments its keys).
  const canAccess = (href: string, role: AdminRoleName) =>
    canAccessWith(href, role, servedPermissions(role), false, servedPageKeys(role))
  it('admits the officer roles', () => {
    for (const role of ['super', 'org_admin', 'admin'] as const) {
      expect(canAccess('/admin/spending', role)).toBe(true)
    }
  })

  it('refuses finance, unlike the Payments page next door', () => {
    // ⚠ `_b40_scope` promises a finance admin never sees student data beyond the Payments
    // allowlist. This screen carries names beside purchases, so the pair must stay apart.
    expect(canAccess('/admin/payments', 'finance')).toBe(true)
    expect(canAccess('/admin/spending', 'finance')).toBe(false)
  })

  it('refuses a reviewer and a partner', () => {
    expect(canAccess('/admin/spending', 'reviewer')).toBe(false)
    expect(canAccess('/admin/spending', 'partner')).toBe(false)
  })
})

/**
 * ── You enter a gift first (owner, 2026-09-28) ── Payments and Spending move together (TD-241),
 * so this page is gated exactly as Payments is: several gifts and none chosen never draws every
 * gift's spending. A role with a door to the gifts is sent to the Programmes page; `admin` (the
 * only other role here — finance may not open Spending at all) has no gift cards there, so is
 * asked on the page.
 */
describe('several gifts and none chosen', () => {
  const inScope = (choices = TWO_GIFTS, settled = true) => render(
    <GiftScope choices={choices} settled={settled}><SpendingPage /></GiftScope>)

  it('an org_admin is REDIRECTED to the Programmes page, and no figure is drawn', async () => {
    mockRole = { role: 'org_admin', owning_org_id: 11 }
    inScope()
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/admin/organisation/programmes'))
    expect(mockReplace).toHaveBeenCalledTimes(1)
    expect(screen.queryByTestId('spending-totals')).toBeNull()
    expect(screen.queryByTestId('choose-programme')).toBeNull()
    expect(mockApi.getSpendingOverview).not.toHaveBeenCalled()
  })

  it('an admin is ASKED here — no redirect, no tabs, no figures', async () => {
    inScope()
    expect(await screen.findByTestId('choose-programme')).toBeTruthy()
    expect(mockReplace).not.toHaveBeenCalled()
    expect(screen.queryByTestId('spending-totals')).toBeNull()
    expect(screen.queryAllByRole('tab')).toHaveLength(0)
    expect(mockApi.getSpendingOverview).not.toHaveBeenCalled()
  })

  it('answering loads THAT gift’s spending', async () => {
    inScope()
    fireEvent.click(await screen.findByRole('button', { name: 'Sabah Bursary 2026' }))
    await waitFor(() => expect(mockApi.getSpendingOverview).toHaveBeenCalledWith(
      'bpb-sabah-2026', { token: 'tok' }))
    expect(await screen.findByTestId('spending-totals')).toBeTruthy()
  })

  it('the list not yet loaded: no redirect, nothing drawn', async () => {
    mockRole = { role: 'org_admin', owning_org_id: 11 }
    inScope(TWO_GIFTS, false)
    expect(screen.getByTestId('gift-wait')).toBeTruthy()
    await new Promise((r) => setTimeout(r, 20))
    expect(mockReplace).not.toHaveBeenCalled()
    expect(mockApi.getSpendingOverview).not.toHaveBeenCalled()
  })

  it('with ONE gift: no box, no redirect, the page exactly as before', async () => {
    mockRole = { role: 'org_admin', owning_org_id: 11 }
    inScope([TWO_GIFTS[0]])
    await screen.findAllByText('99 SPEEDMART')
    expect(mockReplace).not.toHaveBeenCalled()
    expect(mockApi.getSpendingOverview).toHaveBeenCalledWith('brightpath-flagship', { token: 'tok' })
  })
})

describe('when it will not load', () => {
  it('says so rather than showing an empty screen that looks like no spending', async () => {
    mockApi.getSpendingOverview.mockRejectedValue(new Error('nope'))
    render(<SpendingPage />)
    expect((await screen.findByRole('alert')).textContent).toContain('admin.spending.loadFailed')
  })
})

// A3.15: the loader reads the latest `t` through a ref instead of listing it (it used to carry a lint
// suppression). The mock above hands back a NEW `t` on every render, so a loader that listed `t`
// would read again on each re-render below; one that does not, reads exactly as often as before.
describe('the loader does not re-read when `t` changes identity (A3.15)', () => {
  it('getSpendingOverview is called the same number of times after three more renders', async () => {
    const view = render(<SpendingPage />)
    await waitFor(() => expect(mockApi.getSpendingOverview).toHaveBeenCalled())
    await actA15(async () => {})
    const before = mockApi.getSpendingOverview.mock.calls.length
    view.rerender(<SpendingPage />)
    view.rerender(<SpendingPage />)
    view.rerender(<SpendingPage />)
    await actA15(async () => {})
    expect(mockApi.getSpendingOverview).toHaveBeenCalledTimes(before)
  })
})
