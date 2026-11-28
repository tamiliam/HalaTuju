/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 3, Phase B (owner 2026-11-28): a salary slip's, EPF statement's or support document's names,
 * IC numbers, date rule and values live ONLY in the opened document's Checks panel; the drawer row shows
 * none of the names. Presenting only: every value below is a field the API already serves, all invented.
 * Review round 1: the IC beside a slip is ONLY the card the engine compared (`_cluster_docs`); when unsure,
 * the panel says "Not shown".
 */
import { render, waitFor } from '@testing-library/react'
import { DocumentsDrawer } from './DocumentsDrawer'
import DocChecksPanel from '@/components/DocChecksPanel'
import type { ViewerDoc } from '@/components/DocViewer'
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import { INCOME_DOC_CURRENT_MONTHS } from '@/lib/incomeChecks'
import { incomeChecksFor } from '@/lib/incomePanel'
import { basicsFourChecks } from '@/content/manual/basics-four-checks'
import { REVIEWER_FAQ } from '@/content/manual/faq-reviewer'
import en from '@/messages/en.json'

const t = (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const base = { household_member: 'father', original_filename: 'x.pdf', storage_path: 'x', uploaded_at: '2026-10-30T00:00:00Z',
  superseded_at: null, download_url: 'https://example.test/x.pdf', content_type: 'application/pdf' }

const proof = { name: 'SAMPLE EARNER SLIP', nric: '700101010001', member: 'father', ic_present: true,
  name_status: 'close', nric_status: 'match',
  points: [{ key: 'amount', value: '1500' }, { key: 'period', value: 'Jan 2001' }] }

const slip = (extra: Record<string, unknown> = {}) => ({
  ...base, id: 5, doc_type: 'salary_slip', figure_refused: false,
  chips: [
    { key: 'name', status: 'partial', state: 'amber', student_action: 'none', reason: 'close', kind: 'fact' },
    { key: 'date', status: 'partial', state: 'amber', student_action: 'none', reason: 'older', kind: 'fact' },
    { key: 'amount', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '1500' },
  ], chip_pill: 'check',
  income_proof_check: proof,
  ...extra,
})

const epf = () => ({
  ...base, id: 6, doc_type: 'epf', household_member: 'father',
  chips: [
    { key: 'name', status: 'verified', state: 'green', student_action: 'none', reason: 'match', kind: 'fact' },
    { key: 'contribution', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '180' },
    { key: 'statementDate', status: 'unknown', state: 'grey', student_action: 'none', reason: 'read', kind: 'plain', value: '31/12/2001' },
  ], chip_pill: 'verified',
  income_proof_check: { name: 'SAMPLE EARNER EPF', nric: '', member: 'father', ic_present: true, name_status: 'match', nric_status: 'no_ref',
    points: [{ key: 'avgContribution', value: '180' }, { key: 'monthsAveraged', value: '6' },
      { key: 'totalAccumulated', value: '25000.50' }, { key: 'statementDate', value: '31/12/2001' },
      { key: 'address', value: '9 JALAN CONTOH' }] },
})

const support = () => ({
  ...base, id: 7, doc_type: 'income_support_doc',
  chips: [{ key: 'evidence', status: 'verified', state: 'green', student_action: 'none', reason: 'read', kind: 'fact' }],
  chip_pill: 'verified', support_doc_check: { name: 'SAMPLE EARNER SUPPORT', amount: '900', issuer: 'x', kind: 'letter', read_status: 'read' },
})

/** An invented parent IC card; the id also sets its upload day and IC number. */
const ic = (id: number, member: string, extra: Record<string, unknown> = {}) => ({
  id, doc_type: 'parent_ic', household_member: member, vision_name: `SAMPLE ${member.toUpperCase() || 'UNTAGGED'} IC ${id}`,
  vision_nric: `7001010100${String(id).padStart(2, '0')}`, uploaded_at: `2026-10-${String(id).padStart(2, '0')}T08:00:00.123456Z`,
  superseded_at: null, income_ic_check: { member, name: 'x', nric: 'x' }, ...extra,
})

const defaultIcs = () => [ic(9, 'father', { vision_name: 'SAMPLE FATHER IC', vision_nric: '700101010009' }),
  ic(10, 'father', { vision_name: 'SAMPLE OLD IC', vision_nric: '700101010010', superseded_at: '2026-10-20T00:00:00Z' })]

const app = (doc: unknown, ics: unknown[] = defaultIcs(), extra: Record<string, unknown> = {}) => ({
  name: 'SAMPLE STUDENT', father_name: 'SAMPLE FATHER', mother_name: '', other_family_members: [],
  income_route: 'salary', income_earner: '', documents: [doc, ...ics], verdict: [], ...extra,
}) as unknown as AdminScholarshipDetail

function open(doc: unknown, a: AdminScholarshipDetail = app(doc)) {
  let viewer: ViewerDoc | null = null
  const r = render(<DocumentsDrawer app={a} t={t as never} busy="" canWrite={false}
    setViewerDoc={(v) => { viewer = v }} doReRunVision={() => {}} />)
  const click = () => { (r.container.querySelector('button[title]') as HTMLButtonElement).click(); return viewer as ViewerDoc | null }
  return { r, click }
}

/** The income block loads on demand: wait for its loading placeholder to go before reading the panel. */
async function renderPanel(v: ViewerDoc) {
  const r = render(<DocChecksPanel checks={v.checks!} />)
  await waitFor(() => expect(r.container.querySelector('[data-income-checks-loading]')).toBeNull())
  return r
}
async function panel(doc: unknown, a?: AdminScholarshipDetail) {
  const v = open(doc, a).click()
  return (await renderPanel(v!)).container.textContent || ''
}

/** The IC set beside a `member` slip, given these parent ICs and app fields. */
function pairedIc(member: string, ics: unknown[], extra: Record<string, unknown> = {}) {
  const doc = slip({ income_proof_check: { ...proof, member } }) as unknown as AdminApplicantDocument
  const c = incomeChecksFor(doc, app(doc, ics, extra))!
  return { name: c.icName, nric: c.icNric }
}
const NOT_SHOWN = { name: '', nric: '' }

describe('the drawer row for an income document', () => {
  test.each([['slip', slip], ['epf', epf], ['support', support]])('%s shows no name and no IC number', (_n, make) => {
    const text = open(make()).r.container.textContent || ''
    for (const s of ['SAMPLE EARNER', 'SAMPLE FATHER IC', '700101010001', '700101010009']) expect(text).not.toContain(s)
  })
})

describe('the Checks panel for a salary slip', () => {
  test('names and IC numbers side by side, the date rule with the engine limit, the values with field names', async () => {
    const text = await panel(slip())
    for (const s of ['Name on the document', 'SAMPLE EARNER SLIP', 'Name on the IC', 'SAMPLE FATHER IC',
      'IC No on the document', '700101-01-0001', 'IC No on the IC', '700101-01-0009',
      'Pay period', 'Jan 2001', `Must be within the last ${INCOME_DOC_CURRENT_MONTHS} months.`,
      'Amount', 'RM 1500']) {
      expect(text).toContain(s)
    }
    expect(text).not.toContain('SAMPLE OLD IC')
  })
  test('the pay period is not repeated as a plain value', () => {
    const doc = slip() as unknown as AdminApplicantDocument
    expect(incomeChecksFor(doc, app(doc))!.values.map((v) => v.labelKey)).toEqual(['fact.amount'])
  })
  test('the limit comes from the engine constant, not the words', () => {
    expect(en.admin.scholarship.docsDrawer.checks.income.dateRuleText).toContain('{n}')
  })
  test('a misread amount draws the officer line beside the amount; an ordinary slip does not', async () => {
    const v = open(slip({ figure_refused: true })).click()
    const { container } = await renderPanel(v!)
    const block = container.querySelector('[data-figure-refused]')
    expect(block?.textContent).toContain('RM 1500')
    expect(block?.textContent).toContain('The amount looks misread.')
    expect(await panel(slip())).not.toContain('looks misread')
  })
  test('a wrong type (red Type chip) shows no values', async () => {
    const doc = slip({ chips: [{ key: 'type', status: 'mismatch', state: 'red', student_action: 'reupload', reason: 'wrong_type', kind: 'fact' }] })
    expect(incomeChecksFor(doc as unknown as AdminApplicantDocument, app(doc))!.values).toEqual([])
    expect(await panel(doc)).not.toContain('RM 1500')
  })
  test('a slip with nothing read says so, not a blank', async () => {
    const text = await panel(slip({ income_proof_check: { name: '', nric: '', member: '', ic_present: false, name_status: 'no_ref', nric_status: 'no_ref', points: [] } }))
    expect(text).toContain('Not shown')
  })
})

describe('the IC beside a slip is only the card the engine compared (_cluster_docs)', () => {
  test('an untagged card the name resolved to the member is not used on the salary route', () => {
    expect(pairedIc('father', [ic(3, '', { resolved_member: 'father' })])).toEqual(NOT_SHOWN)
  })
  test('off the salary route an untagged card is shown when its own check was made for the slip member', () => {
    // The card's check reads the tag, else the declared earner: here the earner is the slip's member.
    const card = ic(3, '', { income_ic_check: { member: 'father', name: 'x', nric: 'x' } })
    expect(pairedIc('father', [card], { income_route: 'str', income_earner: 'father' }))
      .toEqual({ name: 'SAMPLE UNTAGGED IC 3', nric: '700101-01-0003' })
    expect(pairedIc('father', [card], { income_route: '', income_earner: 'father' }))
      .toEqual({ name: 'SAMPLE UNTAGGED IC 3', nric: '700101-01-0003' })
  })
  test('an untagged card with no earner named is "Not shown": its wrong-card check was not made for the slip member', async () => {
    // Blank route, no earner: the engine compares this card with the father slip, but the card's own
    // check has member '' so its display_wrong_card says nothing about the father (it may be another person).
    const card = ic(3, '', { vision_nric: '991231149999', income_ic_check: { member: '', display_wrong_card: false } })
    const c = pairedIc('father', [card], { income_route: '', income_earner: '' })
    expect(c.nric).toBe('')
    expect(c.name).toBe('')
    const doc = slip()
    const text = await panel(doc, app(doc, [card], { income_route: '', income_earner: '' }))
    expect(text).toContain('Not shown')
    for (const s of ['SAMPLE UNTAGGED IC 3', '991231-14-9999']) expect(text).not.toContain(s)
  })
  test('a tagged card whose check names another member is "Not shown"', () => {
    expect(pairedIc('father', [ic(3, 'father', { income_ic_check: { member: 'mother' } })])).toEqual(NOT_SHOWN)
  })
  test('father and mother on one application: each slip gets its own card', () => {
    const ics = [ic(4, 'mother'), ic(8, 'father')]
    expect(pairedIc('mother', ics).name).toBe('SAMPLE MOTHER IC 4')
    expect(pairedIc('father', ics).name).toBe('SAMPLE FATHER IC 8')
  })
  test('the right card unreadable says "Not shown", never the next card', async () => {
    const ics = [ic(8, 'father', { vision_name: ':', vision_nric: '' }), ic(2, 'father')]
    expect(pairedIc('father', ics)).toEqual(NOT_SHOWN)
    const doc = slip()
    expect(await panel(doc, app(doc, ics))).not.toContain('SAMPLE FATHER IC 2')
  })
  test('a superseded card listed before the live one is skipped', () => {
    const ics = [ic(9, 'father', { superseded_at: '2026-10-20T00:00:00Z' }), ic(3, 'father')]
    expect(pairedIc('father', ics).name).toBe('SAMPLE FATHER IC 3')
  })
  test('a stale income_earner does not change the salary route rule', () => {
    const extra = { income_earner: 'mother' }
    expect(pairedIc('father', [ic(5, ''), ic(3, 'father')], extra).name).toBe('SAMPLE FATHER IC 3')
    expect(pairedIc('father', [ic(5, '')], extra)).toEqual(NOT_SHOWN)
  })
  test('the newest upload wins, to the microsecond, then the higher id', () => {
    const at = '2026-10-05T08:00:00.000002Z'
    expect(pairedIc('father', [ic(3, 'father', { uploaded_at: at }),
      ic(4, 'father', { uploaded_at: '2026-10-05T08:00:00.000001Z' })]).name).toBe('SAMPLE FATHER IC 3')
    expect(pairedIc('father', [ic(3, 'father', { uploaded_at: at }), ic(4, 'father', { uploaded_at: at })]).name)
      .toBe('SAMPLE FATHER IC 4')
  })
  test('an unknown route, an unreadable upload time, a wrong card or a half read: "Not shown"', () => {
    expect(pairedIc('father', [ic(3, 'father')], { income_route: undefined })).toEqual(NOT_SHOWN)
    expect(pairedIc('father', [ic(3, 'father', { uploaded_at: null }), ic(4, 'father')])).toEqual(NOT_SHOWN)
    expect(pairedIc('father', [ic(3, 'father', { income_ic_check: { member: 'father', display_wrong_card: true } })])).toEqual(NOT_SHOWN)
    expect(pairedIc('father', [ic(3, 'father', { income_ic_check: { member: 'father', deferred: true } })])).toEqual(NOT_SHOWN)
  })
  test('a junk name (an IC number, a label, stray marks) is "Not shown"', () => {
    for (const vision_name of ['700101010003', '- :', 'Nm', 'NAMA :', 'PENERIMA', 'NAMA PENERIMA :', 'BIN', ': KAD PENGENALAN -']) {
      expect(pairedIc('father', [ic(3, 'father', { vision_name })]).name).toBe('')
    }
  })
  test('a real name keeps only its name: the "NAMA :" label, a glued IC number and stray marks go', () => {
    expect(pairedIc('father', [ic(3, 'father', { vision_name: 'NAMA : SAMPLE PERSON  BIN TEST 700101-01-0003 :' })]).name)
      .toBe('SAMPLE PERSON BIN TEST')
    expect(pairedIc('father', [ic(3, 'father', { vision_name: '- : Sample Nama' })]).name).toBe('Sample Nama')
  })
  test('a wrong card or a junk name reads "Not shown" in the panel', async () => {
    for (const extra of [{ income_ic_check: { member: 'father', display_wrong_card: true } }, { vision_name: '- :' }]) {
      const doc = slip()
      const text = await panel(doc, app(doc, [ic(3, 'father', extra)]))
      expect(text).toContain('Not shown')
      expect(text).not.toContain('SAMPLE FATHER IC 3')
    }
  })
})

describe('the Checks panel for an EPF statement', () => {
  test('values with field names, and no date rule', async () => {
    const text = await panel(epf())
    for (const s of ['SAMPLE EARNER EPF', 'Contribution', 'RM 180', 'Months averaged', 'Balance', 'RM 25000.50',
      'Statement date', '31/12/2001', 'Address', '9 JALAN CONTOH']) expect(text).toContain(s)
    expect(text).not.toContain('Must be within')
  })
  test('the statement date chip names its field on screen (the panel shows it; the drawer hides it)', async () => {
    const v = open(epf()).click()
    const { container } = await renderPanel(v!)
    const chip = container.querySelector('[data-check="grey"]:last-of-type, li:last-child')
    expect(chip?.textContent).toContain('Statement date: 31/12/2001')
  })
})

describe('the Checks panel for a support document', () => {
  test('the name and the amount only; no IC rows (the engine compares no IC)', async () => {
    const text = await panel(support())
    expect(text).toContain('SAMPLE EARNER SUPPORT')
    expect(text).toContain('RM 900')
    for (const s of ['IC No on the document', 'Name on the IC', 'SAMPLE FATHER IC']) expect(text).not.toContain(s)
  })
})

describe('the Guide and FAQ income words', () => {
  const textOf = (node: React.ReactNode) => render(<>{node}</>).container.textContent || ''
  const guide = () => basicsFourChecks.sections.map((s) => textOf(s.body)).join(' ')
  const faq = () => REVIEWER_FAQ.map((qa) => textOf(qa.a)).join(' ')
  test.each([['Guide', guide], ['FAQ', faq]])('%s builds the slip date limit from the engine constant', (_n, get) => {
    const text = get()
    expect(text).toContain(`within the last ${INCOME_DOC_CURRENT_MONTHS} months`)
    expect(text).not.toMatch(/side that could not be read|one side could not be read/)
  })
  test.each([['Guide', guide], ['FAQ', faq]])('%s says an unreadable slip is IC No amber, Name grey; no own IC No, no chip', (_n, get) => {
    const text = get().replace(/\s+/g, ' ')
    expect(text).toContain('an unreadable slip shows IC No amber but Name grey')
    expect(text).toContain('there is no IC No chip at all')
  })
  // Review r3: 'close' is off (declaration_name.SHOW_CLOSE), so Name / IC No are never a near-match amber.
  test.each([['Guide', guide], ['FAQ', faq]])('%s does not describe a near-match amber on income Name / IC No', (_n, get) => {
    const text = get().replace(/\s+/g, ' ')
    expect(text).toContain('IC No is amber only when the whole document could not be read')
    expect(text).not.toMatch(/Amber (means|is) a near match/)
    expect(text).not.toContain('check still pending')
  })
})

describe('other documents', () => {
  test('draw no income block', () => {
    const { container } = render(<DocChecksPanel checks={{ chips: [], pill: 'unread', readAt: null }} />)
    expect(container.querySelector('[data-income-checks]')).toBeNull()
  })
})
