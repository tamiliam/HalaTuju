/**
 * @jest-environment jsdom
 *
 * TD-1315: "Allow more uploads" for a served slot no row draws. A live copy's row and a Missing row carry their
 * own slots (TD-1154); a slot an officer's request opened, a former earner's parent IC or STR slot, an optional
 * photo removed at its limit and a household-level income paper beside a member's Missing row have no row, so
 * the drawer lists them in one "Other upload slots" block: one line each, each named by its paper and member
 * (a request also by the officer's words), no two the same, and each grant posts exactly the slot it names.
 */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import * as adminApi from '@/lib/admin-api'
import type { AdminScholarshipDetail, AllowMoreSlots } from '@/lib/admin-api'
import en from '@/messages/en.json'
import { clip } from './AllowMoreOther'

jest.mock('@/lib/admin-api')
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t: (k: string) => k, locale: 'en' }) }))
const api = adminApi as jest.Mocked<typeof adminApi>

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_m, k) => params?.[k] ?? `{${k}}`) : key
}
const L = (key: string, params?: Record<string, string>) => t(`admin.scholarship.allowMore.${key}`, params)
const TYPE = (dt: string) => t(`admin.scholarship.docsDrawer.type.${dt}`)
const MEMBER = (m: string) => t(`scholarship.docs.income.wizard.member.${m}`)
const OF = (m: string, dt: string) => t('admin.scholarship.docsDrawer.ofMember', { member: MEMBER(m), doc: TYPE(dt) })

const slot = (over: Record<string, unknown> = {}) => ({ doc_type: 'ic', household_member: '', request_code: '',
  uploads: 4, granted: 0, allowed_left: 0, grants: [], grant_open: true, can_grant: true, ...over })
const served = (...s: Record<string, unknown>[]): AllowMoreSlots =>
  ({ grant_max_each: 4, grant_max_total: 8, slots: s.map(slot) } as unknown as AllowMoreSlots)
const ask = (code: string, prompt: string, doc_type = 'other') => ({ id: 1, fact: 'other', code, params: {}, prompt, kind: 'doc',
  doc_type, status: 'open', source: 'officer', resolution_text: '', created_at: '2026-12-01T10:00:00+08:00', resolved_at: null })

function drawer(extra: Record<string, unknown>) {
  const app = { id: 7, documents: [], verdict: [], income_route: 'salary', ...extra }
  render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy="" token="tok"
    canWrite={false} canGrantUploads setViewerDoc={() => {}} doReRunVision={() => {}} />)
}
const ALLOW = new RegExp(`^${L('button')}`)
const settled = async () => { await waitFor(() => expect(api.getAllowMoreSlots).toHaveBeenCalled()); await Promise.resolve() }
const missingRows = () => Array.from(document.querySelectorAll('[data-testid^="required-missing-"]'))
const grant = async (link: HTMLElement) => {
  fireEvent.click(link)
  const dialog = await screen.findByTestId('allow-more-dialog')
  fireEvent.click(within(dialog).getAllByRole('radio')[0])
  fireEvent.change(within(dialog).getByLabelText(L('reason')), { target: { value: 'Opened again after a removal.' } })
  fireEvent.click(dialog.querySelector('button[type="submit"]') as HTMLButtonElement)
  return dialog
}

beforeEach(() => {
  jest.resetAllMocks()
  api.allowMoreUploads.mockResolvedValue({ granted: 1, extra: 1, uploads: 4, allowed_left: 1, grant_max_each: 4, grant_max_total: 8 })
})

/** One case per kind of slot the TD-1315 body names: [label, served slot, case fields, test id, line name]. */
const ORPHANS: [string, Record<string, unknown>, Record<string, unknown>, string, () => string][] = [
  ['an officer request\'s slot', { doc_type: 'other', request_code: 'officer_3' },
    { resolution_items: [ask('officer_3', 'Please upload your sister\'s IC.')] }, 'other-officer_3',
    () => L('paperOf', { doc: TYPE('other'), paper: L('requestOf', { what: 'Please upload your sister\'s IC.' }) })],
  ['a former earner\'s parent IC slot', { doc_type: 'parent_ic', household_member: 'father' },
    { required_doc_rows: [{ card: 'income', doc_type: 'parent_ic', member: 'mother', state: 'missing' }] }, 'parent_ic-father',
    () => t('admin.scholarship.docsDrawer.parentIcOf', { member: MEMBER('father') })],
  ['a former earner\'s STR slot after consent', { doc_type: 'str', household_member: 'father' },
    { income_route: 'str', income_earner: 'mother', profile_completed_at: '2026-12-01T10:00:00+08:00',
      required_doc_rows: [{ card: 'income', doc_type: 'str', state: 'missing' }] }, 'str-father', () => OF('father', 'str')],
  ['an optional photo removed at its limit', { doc_type: 'photo' }, {}, 'photo', () => TYPE('photo')],
  ['a household income letter beside a member\'s evidence row', { doc_type: 'income_support_doc' },
    { required_doc_rows: [{ card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] },
    'income_support_doc', () => TYPE('income_support_doc')],
]

describe('a served slot with no row of its own gets one named line in "Other upload slots"', () => {
  it.each(ORPHANS)('%s', async (_label, over, app, id, name) => {
    api.getAllowMoreSlots.mockResolvedValue(served(over))
    drawer(app)
    const block = await screen.findByTestId('allow-more-other')
    expect(within(block).getByText(L('otherTitle'))).toBeTruthy()
    const links = within(block).getAllByRole('button', { name: ALLOW })
    expect(links.map((l) => l.getAttribute('data-testid'))).toEqual([`allow-more-link-${id}`])
    expect(within(block).getByTestId(`allow-more-paper-${id}`).textContent).toBe(name())
    expect(links[0].getAttribute('aria-label')).toBe(L('linkFor', { doc: name() }))
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(1)
    missingRows().forEach((row) => expect(row.contains(links[0])).toBe(false))
  })

  it.each(ORPHANS)('%s: the grant posts exactly that slot', async (_label, over, app, _id, name) => {
    api.getAllowMoreSlots.mockResolvedValue(served(over))
    drawer(app)
    const block = await screen.findByTestId('allow-more-other')
    const dialog = await grant(within(block).getByRole('button', { name: ALLOW }))
    expect(dialog.textContent).toContain(name())
    const s = slot(over)
    await waitFor(() => expect(api.allowMoreUploads).toHaveBeenCalledWith(7, { doc_type: s.doc_type,
      household_member: s.household_member, request_code: s.request_code, extra: 1, reason: 'Opened again after a removal.' },
    { token: 'tok' }))
  })
})

describe('no two lines read the same', () => {
  it('requests with the same type and member are told apart by the officer\'s words, then numbered', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served(
      { doc_type: 'other', request_code: 'officer_3' }, { doc_type: 'other', request_code: 'officer_4' },
      { doc_type: 'other', request_code: 'officer_5' }, { doc_type: 'other', request_code: 'officer_6' },
      { doc_type: 'other', request_code: 'officer_7' }, { doc_type: 'other', request_code: 'officer_8' },
      { doc_type: 'parent_ic', household_member: 'father' }, { doc_type: 'parent_ic', household_member: 'mother' },
      { doc_type: 'parent_ic', household_member: 'mother', request_code: 'officer_9' }))
    drawer({ resolution_items: [ask('officer_3', 'Your sister\'s IC'), ask('officer_4', 'Your brother\'s IC'),
      ask('officer_5', 'The same words'), ask('officer_6', 'The same words'), ask('officer_9', 'A clearer copy', 'parent_ic')] })
    const block = await screen.findByTestId('allow-more-other')
    const links = within(block).getAllByRole('button', { name: ALLOW })
    expect(links).toHaveLength(9)
    const names = links.map((l) => l.getAttribute('aria-label'))
    expect(new Set(names).size).toBe(9)
    const heads = Array.from(block.querySelectorAll('[data-testid^="allow-more-paper-"]')).map((p) => p.textContent)
    expect(new Set(heads).size).toBe(9)
    const same = L('paperOf', { doc: TYPE('other'), paper: L('requestOf', { what: 'The same words' }) })
    expect(heads[2]).toBe(L('nth', { doc: same, n: '1' }))
    expect(heads[3]).toBe(L('nth', { doc: same, n: '2' }))
    const bare = L('paperOf', { doc: TYPE('other'), paper: L('request') })   // officer_7 and officer_8: no request served
    expect(heads[4]).toBe(L('nth', { doc: bare, n: '1' }))
    expect(heads[5]).toBe(L('nth', { doc: bare, n: '2' }))
    expect(heads[8]).toBe(L('paperOf', { doc: t('admin.scholarship.docsDrawer.parentIcOf', { member: MEMBER('mother') }),
      paper: L('requestOf', { what: 'A clearer copy' }) }))
  })

  it('a long request is cut to one short line', async () => {
    const long = 'Please upload a clear copy of the letter from your father\'s employer that states his monthly pay.'
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'other', request_code: 'officer_3' }))
    drawer({ resolution_items: [ask('officer_3', long)] })
    const head = await screen.findByTestId('allow-more-paper-other-officer_3')
    expect(head.textContent!.endsWith('…')).toBe(true)
    expect(head.textContent!.length).toBeLessThan(long.length)
  })

  it('two accepted requests of one paper read apart by their served words (the case detail has dropped them)', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served(
      { doc_type: 'salary_slip', household_member: 'father', request_code: 'officer_1', prompt: 'The March payslip' },
      { doc_type: 'salary_slip', household_member: 'father', request_code: 'officer_2', prompt: 'The April payslip' }))
    drawer({ resolution_items: [] })
    const block = await screen.findByTestId('allow-more-other')
    const heads = Array.from(block.querySelectorAll('[data-testid^="allow-more-paper-"]')).map((p) => p.textContent)
    expect(heads).toEqual([
      L('paperOf', { doc: OF('father', 'salary_slip'), paper: L('requestOf', { what: 'The March payslip' }) }),
      L('paperOf', { doc: OF('father', 'salary_slip'), paper: L('requestOf', { what: 'The April payslip' }) })])
  })

  it('the served words come first, the open request second', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'other', request_code: 'officer_3', prompt: 'Served words' }))
    drawer({ resolution_items: [ask('officer_3', 'Detail words')] })
    const head = await screen.findByTestId('allow-more-paper-other-officer_3')
    expect(head.textContent).toBe(L('paperOf', { doc: TYPE('other'), paper: L('requestOf', { what: 'Served words' }) }))
  })

  it('the numbered line grants its own request', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'other', request_code: 'officer_5' }, { doc_type: 'other', request_code: 'officer_6' }))
    drawer({ resolution_items: [ask('officer_5', 'The same words'), ask('officer_6', 'The same words')] })
    await grant(await screen.findByTestId('allow-more-link-other-officer_6'))
    await waitFor(() => expect(api.allowMoreUploads).toHaveBeenCalledWith(7, expect.objectContaining(
      { doc_type: 'other', household_member: '', request_code: 'officer_6' }), { token: 'tok' }))
  })
})

describe('a slot is drawn once', () => {
  it('a slot its Missing row carries is not listed again', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}, { doc_type: 'salary_slip', household_member: 'father' }))
    drawer({ required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'missing' },
      { card: 'income', doc_type: 'income_evidence', member: 'father', state: 'missing' }] })
    expect(await screen.findByTestId('allow-more-link-salary_slip-father')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(2)
    expect(screen.queryByTestId('allow-more-other')).toBeNull()
  })

  it('a slot a live copy carries is not listed again', async () => {
    const doc = { id: 11, doc_type: 'photo', household_member: '', original_filename: 'x.jpg', content_type: 'image/jpeg',
      download_url: null, verification_status: 'pending', vision_fields: null }
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'photo' }))
    drawer({ documents: [doc] })
    expect(await screen.findByTestId('allow-more-link-photo')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: ALLOW })).toHaveLength(1)
    expect(screen.queryByTestId('allow-more-other')).toBeNull()
  })

  it('rows and the block together draw every slot once', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({}, { doc_type: 'str', household_member: 'mother' },
      { doc_type: 'str', household_member: 'father' }, { doc_type: 'photo' }, { doc_type: 'str', request_code: 'officer_2' }))
    drawer({ income_route: 'str', income_earner: 'mother', required_doc_rows: [{ card: 'identity', doc_type: 'ic', state: 'missing' },
      { card: 'income', doc_type: 'str', state: 'missing' }] })
    const block = await screen.findByTestId('allow-more-other')
    const ids = screen.getAllByRole('button', { name: ALLOW }).map((l) => l.getAttribute('data-testid'))
    expect(ids).toHaveLength(5)
    expect(new Set(ids).size).toBe(5)
    expect(within(block).getAllByRole('button', { name: ALLOW }).map((l) => l.getAttribute('data-testid')))
      .toEqual(['allow-more-link-str-father', 'allow-more-link-photo', 'allow-more-link-str-officer_2'])
  })
})

describe('the block draws only what the server serves', () => {
  it.each([
    ['served as not open', { doc_type: 'photo', grant_open: false, can_grant: false }],
    ['a funded student\'s in-programme slips, served as not open (the grant route refuses the slot)',
      { doc_type: 'semester_result', request_code: 'in_programme', grant_open: false, can_grant: false }],
    ['below its limit, never granted', { doc_type: 'photo', uploads: 2, allowed_left: 2 }],
  ])('%s: no block', async (_label, over) => {
    api.getAllowMoreSlots.mockResolvedValue(served(over))
    drawer({})
    await settled()
    expect(screen.queryByTestId('allow-more-other')).toBeNull()
    expect(screen.queryByRole('button', { name: ALLOW })).toBeNull()
  })

  it('a slot granted earlier shows its open-again line and trail there, with no link', async () => {
    api.getAllowMoreSlots.mockResolvedValue(served({ doc_type: 'photo', granted: 2, allowed_left: 2,
      grants: [{ when: '2026-12-10T10:00:00+08:00', by_name: 'Officer A', extra: 2 }] }))
    drawer({})
    const block = await screen.findByTestId('allow-more-other')
    expect(within(block).getByText(L('openAgain', { n: '2' }))).toBeTruthy()
    expect(within(block).queryByRole('button', { name: ALLOW })).toBeNull()
  })

  it('no grant right served: no block', async () => {
    const app = { id: 7, documents: [], verdict: [], income_route: 'salary' }
    render(<DocumentsDrawer app={app as unknown as AdminScholarshipDetail} t={t as never} busy="" token="tok"
      canWrite={false} setViewerDoc={() => {}} doReRunVision={() => {}} />)
    expect(api.getAllowMoreSlots).not.toHaveBeenCalled()
    expect(screen.queryByTestId('allow-more-other')).toBeNull()
  })

  describe('clip cuts the officer\'s words on whole letters', () => {
    const tamil = 'தயவுசெய்து உங்கள் தந்தையின் முதலாளியிடமிருந்து பெற்ற மாதச் சம்பளக் கடிதத்தின் தெளிவான நகலைப் பதிவேற்றவும்'
    const lone = /[\u0BBE-\u0BCD\u0BD7]/
    const check = () => {
      const out = clip(tamil)
      expect(out.endsWith('…')).toBe(true)
      // A whole cluster may itself end in a vowel sign (கொ); what must never happen is a cut that starts the
      // last piece with a sign, or one that is not a grapheme boundary of the original.
      const segs = Array.from(new (Intl as unknown as { Segmenter: new (l: string, o: object) => { segment(t: string): Iterable<{ segment: string }> } })
        .Segmenter('und', { granularity: 'grapheme' }).segment(tamil), (x) => x.segment)
      expect(out.slice(0, -1)).toBe(segs.slice(0, 59).join(''))
      expect(lone.test(segs[59][0])).toBe(false)
    }
    it('with Intl.Segmenter', () => { expect(typeof (Intl as { Segmenter?: unknown }).Segmenter).toBe('function'); check() })
    it('without Intl.Segmenter it still cuts with an ellipsis', () => {
      const real = (Intl as { Segmenter?: unknown }).Segmenter
      ;(Intl as { Segmenter?: unknown }).Segmenter = undefined
      try { const out = clip(tamil); expect(out.endsWith('…')).toBe(true); expect(Array.from(out).length).toBe(60) }
      finally { (Intl as { Segmenter?: unknown }).Segmenter = real }
    })
  })
})
