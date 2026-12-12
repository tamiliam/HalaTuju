/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 4, Phase B: an STR page's Name and IC No (beside the family IC cards), Status word and Year
 * against the rule live ONLY in the opened document's Checks panel, built in a lazy chunk. The drawer row
 * shows no names. Presenting only: every value is a field the API already serves, all invented.
 */
import { render, waitFor } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { withCardChips } from '@/test/adminApplicationDetail'
import en from '@/messages/en.json'
import { STATE_COLOURS } from '@/lib/docChips'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const chip = (key: string, state: string, reason = 'x') => ({ key, status: 'x', state, student_action: 'none', reason, kind: 'fact' })
const str = (current_status: string, chips: unknown[], extra: Record<string, unknown> = {}) => withCardChips({
  id: 3, doc_type: 'str', household_member: 'father', original_filename: 'x.pdf', storage_path: 'x',
  uploaded_at: '2026-10-30T00:00:00Z', superseded_at: null, download_url: 'https://example.test/x.pdf',
  content_type: 'application/pdf', chips, chip_pill: 'check',
  str_check: { name: 'SAMPLE EARNER PAGE', nric: '030303010001', status: 'Lulus', year: '2026', member: 'father',
    name_status: 'match', nric_status: 'match', current_status, ic_present: true, ...extra },
})
const card = (id: number, member: string, name: string, nric: string, extra: Record<string, unknown> = {}) => ({
  id, doc_type: 'parent_ic', household_member: member, vision_name: name, vision_nric: nric,
  uploaded_at: '2026-10-01T00:00:00Z', superseded_at: null, income_ic_check: { member }, ...extra,
})
const ICS = () => [card(10, 'mother', 'SAMPLE MOTHER IC', '030303020002'),
  card(9, 'father', 'SAMPLE FATHER IC', '030303010009'),
  card(11, 'father', 'SAMPLE OLD IC', '030303010011', { superseded_at: '2026-10-20T00:00:00Z' })]
const app = (doc: unknown, ics: unknown[] = ICS()) =>
  ({ name: 'SAMPLE STUDENT', income_route: 'str', income_earner: '', documents: [doc, ...ics], verdict: [] }) as unknown as AdminScholarshipDetail

function open(doc: unknown, ics?: unknown[]) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={app(doc, ics)} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  ;(r.container.querySelector('button[title]') as HTMLButtonElement).click()
  return { drawer: r.container.textContent || '', viewer: viewer as unknown as ViewerDoc }
}
async function panel(doc: unknown, ics?: unknown[]) {
  const r = render(<DocChecksPanel checks={open(doc, ics).viewer.checks!} />)
  await waitFor(() => expect(r.container.querySelector('[data-doc-type="str"]')).not.toBeNull())
  return r.container
}

// The page's number (030303010001) is on no card here, so its IC No chip is red (TD-809: a green one
// would mean the number is on another card, and the panel would list it too).
const CURRENT = [chip('recipient', 'green'), chip('ic_no', 'red'), chip('status', 'green'), chip('current', 'green')]
const SPLIT = [chip('recipient', 'green'), chip('ic_no', 'green'), chip('status', 'green'), chip('current', 'green')]

describe('the Checks panel for an STR page', () => {
  test('the drawer row shows no name and no IC number', () => {
    const text = open(str('current', CURRENT)).drawer
    for (const s of ['SAMPLE EARNER', 'SAMPLE FATHER IC', '030303010001', '030303010009']) expect(text).not.toContain(s)
  })

  test('the page name and IC No beside the checked member live IC card, the status and the year, with no Rule line', async () => {
    const text = (await panel(str('current', CURRENT))).textContent || ''
    for (const s of ['Name on the document', 'SAMPLE EARNER PAGE', 'Name on the IC', 'SAMPLE FATHER IC',
      'IC No on the document', '030303-01-0001', 'IC No on the IC', '030303-01-0009',
      'Status', 'Lulus', 'Year', '2026']) {
      expect(text).toContain(s)
    }
    expect(text).not.toContain('approval is required')
    expect(text).not.toContain('Rule')
    expect(text).not.toContain('SAMPLE OLD IC')
    expect(text).not.toContain('SAMPLE MOTHER IC')   // another member's card is never listed
  })

  test('the block loads in its own step: a placeholder first, the rows after', async () => {
    const { viewer } = open(str('current', CURRENT))
    expect(viewer.checks!.income).toBeUndefined()
    expect(typeof viewer.checks!.loadIncome).toBe('function')
    const r = render(<DocChecksPanel checks={viewer.checks!} />)
    expect(r.container.querySelector('[data-doc-checks-loading]')).not.toBeNull()
    await waitFor(() => expect(r.container.querySelector('[data-doc-type="str"]')).not.toBeNull())
  })

  test('no year read says Not shown, and the year row follows the Year chip colour', async () => {
    const c = await panel(str('unconfirmed', [chip('status', 'green'), chip('current', 'amber', 'unconfirmed')], { year: '' }))
    const year = [...c.querySelectorAll('[data-doc-type="str"] .text-xs')].find((r) => r.textContent?.startsWith('Year'))!
    expect(year.textContent).toContain('Not shown')
    expect(year.querySelector('dd span')!.className).toContain(STATE_COLOURS.amber.text)
  })

  test.each([
    ['current', [chip('status', 'green'), chip('current', 'green')]],
    ['not_approved', [chip('status', 'red', 'not_approved'), chip('current', 'grey')]],
    ['rejected', [chip('status', 'red', 'rejected'), chip('current', 'grey')]],
    ['unreadable', [chip('status', 'amber', 'unreadable'), chip('current', 'amber', 'unreadable')]],
    ['stale', [chip('status', 'grey', 'stale'), chip('current', 'amber', 'stale')]],
  ])('%s: the Status word is drawn', async (cs, chips) => {
    const c = await panel(str(cs, chips))
    expect(c.textContent).toContain('Lulus')
    expect(c.textContent).toContain('2026')
  })

  test('a wrong type (red Type chip) drops the page reads but keeps the year', async () => {
    const text = (await panel(str('wrong_type', [chip('type', 'red', 'not_str'), chip('recipient', 'red'), chip('status', 'red'),
      chip('current', 'amber')]))).textContent || ''
    expect(text).not.toContain('SAMPLE EARNER PAGE')
    expect(text).not.toContain('030303-01-0001')
    expect(text).not.toContain('Lulus')
    expect(text).toContain('2026')
  })

  test('a wrong type: the Status row is drawn red', async () => {
    const c = await panel(str('wrong_type', [chip('type', 'red', 'not_str'), chip('status', 'red'), chip('current', 'amber')]))
    const row = [...c.querySelectorAll('[data-doc-type="str"] .text-xs')].find((r) => r.textContent?.startsWith('Status'))!
    expect(row.querySelector('dd span')!.className).toContain(STATE_COLOURS.red.text)
  })

  test('only the card of the member the page was checked against shows, not the tag card', async () => {
    const text = (await panel(str('current', CURRENT, { member: 'mother' }))).textContent || ''
    expect(text).toContain('SAMPLE MOTHER IC')
    expect(text).toContain('030303-02-0002')
    expect(text).not.toContain('SAMPLE FATHER IC')
    expect(text).not.toContain('030303-01-0009')
  })

  test('a wrong card is never shown', async () => {
    const ics = [card(9, 'father', 'SAMPLE FATHER IC', '030303010009', { income_ic_check: { member: 'father', display_wrong_card: true } })]
    const c = await panel(str('current', CURRENT), ics)
    expect(c.textContent).toContain('Not shown')
    expect(c.textContent).not.toContain('SAMPLE FATHER IC')
  })

  test('no family IC on file says Not shown, never a name', async () => {
    const c = await panel(str('current', CURRENT), [])
    expect(c.textContent).toContain('Not shown')
    expect(c.textContent).not.toContain('SAMPLE FATHER IC')
  })

  test('TD-808: an IC card whose own check names no member is not shown (a legacy blank-earner case)', async () => {
    const ics = [card(9, '', 'SAMPLE UNTAGGED IC', '030303010009')]
    const c = await panel(str('current', CURRENT), ics)
    expect(c.textContent).toContain('Not shown')
    expect(c.textContent).not.toContain('SAMPLE UNTAGGED IC')
    expect(c.textContent).not.toContain('030303-01-0009')
  })
})

describe('TD-809: the name and the IC No matched different members', () => {
  const row = (c: HTMLElement, label: string) =>
    [...c.querySelectorAll('[data-doc-type="str"] .text-xs')].find((r) => r.textContent?.startsWith(label))!.querySelector('dd')!.textContent

  test('the number is on the other parent card: both cards, the checked member first', async () => {
    const c = await panel(str('current', SPLIT, { nric: '030303-02-0002' }))
    expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC · SAMPLE MOTHER IC')
    expect(row(c, 'IC No on the IC')).toBe('030303-01-0009 · 030303-02-0002')
    expect(c.textContent).not.toContain('SAMPLE OLD IC')
  })

  test('the number is on no card the panel sees (cannot tell): every other card is listed', async () => {
    const ics = [...ICS(), card(12, 'guardian', 'SAMPLE GUARDIAN IC', '650505050005')]
    const c = await panel(str('current', SPLIT), ics)
    expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC · SAMPLE MOTHER IC · SAMPLE GUARDIAN IC')
    expect(row(c, 'IC No on the IC')).toBe('030303-01-0009 · 030303-02-0002 · 650505-05-0005')
  })

  test('the number is on the checked member card: that card alone', async () => {
    const c = await panel(str('current', SPLIT, { nric: '030303-01-0009' }))
    expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC')
    expect(c.textContent).not.toContain('SAMPLE MOTHER IC')
  })

  test('a red or amber IC No chip never lists another card', async () => {
    for (const st of ['red', 'amber', 'grey']) {
      const chips = [chip('recipient', 'green'), chip('ic_no', st), chip('status', 'green'), chip('current', 'green')]
      const c = await panel(str('current', chips, { nric: '030303020002' }))
      expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC')
      c.remove()
    }
  })

  test('a wrong or half-read other card is never listed', async () => {
    for (const flag of [{ display_wrong_card: true }, { deferred: true }]) {
      const ics = [card(9, 'father', 'SAMPLE FATHER IC', '030303010009'),
        card(10, 'mother', 'SAMPLE MOTHER IC', '030303020002', { income_ic_check: { member: 'mother', ...flag } })]
      const c = await panel(str('current', SPLIT, { nric: '030303020002' }), ics)
      expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC')
      expect(c.textContent).not.toContain('SAMPLE MOTHER IC')
      c.remove()
    }
  })

  test('TD-808 with TD-809: another card whose own check names no member or another member is never listed', async () => {
    for (const check of [{}, { member: 'father' }]) {
      const ics = [card(9, 'father', 'SAMPLE FATHER IC', '030303010009'),
        card(10, 'mother', 'SAMPLE MOTHER IC', '030303020002', { income_ic_check: check })]
      const c = await panel(str('current', SPLIT, { nric: '030303020002' }), ics)
      expect(row(c, 'Name on the IC')).toBe('SAMPLE FATHER IC')
      expect(c.textContent).not.toContain('SAMPLE MOTHER IC')
      c.remove()
    }
  })

  test('no checked member card: Not shown, never the other card alone', async () => {
    const c = await panel(str('current', SPLIT, { nric: '030303020002' }), [card(10, 'mother', 'SAMPLE MOTHER IC', '030303020002')])
    expect(row(c, 'Name on the IC')).toBe('Not shown')
    expect(c.textContent).not.toContain('SAMPLE MOTHER IC')
  })

  test('a wrong type (red Type chip) lists no other card', async () => {
    const c = await panel(str('wrong_type', [chip('type', 'red', 'not_str'), ...SPLIT], { nric: '030303020002' }))
    expect(c.textContent).not.toContain('SAMPLE MOTHER IC')
  })
})
