/**
 * @jest-environment jsdom
 *
 * Chip Doc 7 (IC), web side: the student IC checklists draw the SERVED chips (Type, IC No, Name; Address plain)
 * with the action line per student_action; the officer reason words exist in en / ms / ta for every amber or red
 * IC chip the parity fixture serves; the Checks panel's identity rows show the Name and IC No read, and no name
 * or IC number ever reaches the drawer row or a reason line. Fake values only.
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument } from '@/lib/api'
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { ICChecklist, IncomeIcChecklist } from '../checklists'
import { DocChecks } from '../cards'
import { identityChecksFor } from '@/lib/identityChecks'
import { IC_REASON_WORDS, PARENT_IC_REASON_WORDS, reasonWordsFor } from '@/lib/reasonWords'
import { ChipLine } from '../../../app/admin/scholarship/[id]/view/docChipRow'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { readApi } from '@/test/apiSource'

const t = (key: string) => key
const words = (m: unknown, key: string) =>
  key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m)

const STATUS: Record<string, string> = { green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' }
const L = 'scholarship.docs.icCheck.'
const chip = (key: string, state: string, student_action = 'none', reason = '', kind = 'fact'): DocChipData =>
  ({ key, status: STATUS[state], state, student_action, reason, kind, label: L + key }) as DocChipData

const NAME = 'TEST STUDENT ONE'
const NRIC = '030303140001'
const own = (chips: DocChipData[]) => ({ id: 1, doc_type: 'ic', vision_run_at: '2026-12-01T00:00:00Z', vision_name: NAME,
  vision_nric: NRIC, vision_address: '1 TEST ROAD', chips }) as unknown as ApplicantDocument
const earner = (chips: DocChipData[]) => ({ id: 2, doc_type: 'parent_ic', vision_run_at: '2026-12-01T00:00:00Z',
  income_ic_check: { member: 'father', name: 'TEST PARENT ONE', nric: '030303140002', address: '', name_status: 'match',
    readable: true }, chips }) as unknown as ApplicantDocument

const actions = (c: HTMLElement) => [...c.querySelectorAll('[data-chip-action]')].map((e) => e.textContent)
const labels = (c: HTMLElement) => [...c.querySelectorAll('span.font-medium')].map((e) => (e.textContent ?? '').replace(/:\s*$/, ''))

describe('student IC checklists draw the served chips', () => {
  test('own IC: IC No and Name in served order, the Address plain, no Type when genuine', () => {
    const { container } = render(<ICChecklist doc={own([chip('icNo', 'green'), chip('name', 'green'),
      chip('address', 'grey', 'none', '', 'plain')])} t={t} />)
    expect(labels(container)).toEqual([L + 'icNo', L + 'name', L + 'address'])
    expect(container.querySelectorAll('[data-chip]')).toHaveLength(2)
    expect(container.textContent).toContain('1 TEST ROAD')
    expect(actions(container)).toEqual([])
  })

  test('own IC action lines: unreadable reupload, mismatch fix the entry, partial we check', () => {
    const { container } = render(<ICChecklist doc={own([chip('icNo', 'red', 'fix_entry', 'mismatch'),
      chip('name', 'amber', 'we_check', 'partial')])} t={t} />)
    expect(actions(container)).toEqual([L + 'action.fixIc', L + 'action.weCheck'])
    const r = render(<ICChecklist doc={own([chip('icNo', 'amber', 'reupload', 'unreadable'),
      chip('name', 'red', 'fix_entry', 'mismatch')])} t={t} />)
    expect(actions(r.container)).toEqual([L + 'action.reupload', L + 'action.fixName'])
  })

  test('a red Type (not an IC) caps the rows: no value read is drawn', () => {
    const { container } = render(<ICChecklist doc={own([chip('type', 'red', 'reupload', 'not_ic'),
      chip('icNo', 'red', 'reupload', 'not_ic'), chip('name', 'red', 'reupload', 'not_ic'),
      chip('address', 'grey', 'none', '', 'plain')])} t={t} />)
    expect(labels(container)).toEqual([L + 'type', L + 'icNo', L + 'name'])
    expect(container.textContent).not.toContain(NAME)
    expect(container.textContent).not.toContain('1 TEST ROAD')
    expect(actions(container)).toEqual([L + 'action.reupload', L + 'action.reupload', L + 'action.reupload'])
  })

  test('the earner IC says "their": reupload theirs, a clash with the income document, a wrong card we check', () => {
    const { container } = render(<IncomeIcChecklist doc={earner([chip('icNo', 'amber', 'reupload', 'not_readable'),
      chip('name', 'red', 'fix_entry', 'mismatch')])} t={t} />)
    expect(actions(container)).toEqual([L + 'action.reuploadTheirs', L + 'action.fixProof'])
    expect(container.textContent).toContain('TEST PARENT ONE')
    const r = render(<IncomeIcChecklist doc={earner([chip('icNo', 'amber', 'we_check', 'wrong_card'),
      chip('name', 'amber', 'we_check', 'wrong_card')])} t={t} />)
    expect(actions(r.container)).toEqual([L + 'action.weCheck', L + 'action.weCheck'])
  })

  // Review r1 blocker: a READ earner's IC drew its served note AND the GenuinenessNote (twice). One note per card.
  test('a read earner IC shows a note at most once (likely genuine, sample copy, not read yet)', () => {
    const notesOn = (d: ApplicantDocument) =>
      render(<DocChecks doc={d} t={t} token={null} lazyHigher={false} />).container.querySelectorAll('p.text-caution-800').length
    const note = (label: string) => ({ ...chip('genuineness', 'amber', 'none', 'likely_genuine', 'note'), label }) as DocChipData
    const facts = [chip('icNo', 'green'), chip('name', 'green')]
    const auth = (status: string, doc_seen = '') => ({ authenticity: { status, reason: '', doc_seen } })
    const likely = { ...earner(facts), ...auth('likely_genuine') } as ApplicantDocument
    expect(notesOn(likely)).toBe(0)
    const oldServer = { ...earner([...facts, note('scholarship.docs.genuineness.note')]), ...auth('likely_genuine') } as ApplicantDocument
    expect(notesOn(oldServer)).toBe(1)
    const sample = { ...earner([chip('type', 'amber', 'we_check', 'suspect'), ...facts, note('scholarship.docs.genuineness.sampleDoc')]),
      ...auth('suspect', 'sample_document') } as ApplicantDocument
    expect(notesOn(sample)).toBe(1)
    const unread = { ...earner([note('scholarship.docs.genuineness.note')]), vision_run_at: null, ...auth('suspect') } as unknown as ApplicantDocument
    expect(notesOn(unread)).toBe(1)
  })

  test('no served chips, nothing drawn', () => {
    expect(render(<ICChecklist doc={own([])} t={t} />).container.textContent).toBe('')
    expect(render(<IncomeIcChecklist doc={earner([])} t={t} />).container.textContent).toBe('')
  })

  test('every IC action line and label is in en, ms and ta', () => {
    const keys = ['type', 'icNo', 'name', 'address', ...['reupload', 'reuploadTheirs', 'fixName', 'fixIc',
      'fixProof', 'weCheck'].map((a) => 'action.' + a)].map((k) => L + k)
    for (const k of [...keys, 'scholarship.docs.assist.incomplete', 'scholarship.docs.assist.read']) {
      for (const m of [en, ms, ta]) expect([k, typeof words(m, k)]).toEqual([k, 'string'])
    }
  })
})

describe('officer reason words (chip Doc 7)', () => {
  test('every IC reason word exists in en, ms and ta, and carries no name or number', () => {
    for (const k of new Set([...Object.values(IC_REASON_WORDS), ...Object.values(PARENT_IC_REASON_WORDS)])) {
      for (const m of [en, ms, ta]) {
        const v = words(m, k)
        expect([k, typeof v]).toEqual([k, 'string'])
        expect(String(v)).not.toMatch(/\{|\d{6}/)
      }
    }
  })

  test('every amber or red IC chip the parity fixture serves has a reason line', () => {
    type Case = { name: string; doc: { doc_type: string }; chips: DocChipData[] }
    const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
    const loud = cases.filter((c) => ['ic', 'parent_ic'].includes(c.doc.doc_type))
      .flatMap((c) => c.chips.filter((ch) => ch.state === 'amber' || ch.state === 'red')
        .map((ch) => [c.name, c.doc.doc_type, `${ch.key}.${ch.reason}`] as const))
    expect(loud.length).toBeGreaterThan(10)
    for (const [name, dt, k] of loud) expect([name, k, !!reasonWordsFor(dt)[k]]).toEqual([name, k, true])
  })

  test('the wrong card has its own words; a parent IC clash names the income document, own IC the application', () => {
    expect(reasonWordsFor('parent_ic')['name.wrong_card']).toBe('admin.scholarship.docsDrawer.reason.icWrongCard')
    expect(reasonWordsFor('parent_ic')['ic_no.mismatch']).toBe('admin.scholarship.docsDrawer.reason.icProofMismatch')
    expect(reasonWordsFor('ic')['ic_no.mismatch']).toBe('admin.scholarship.docsDrawer.reason.acadMismatch')
  })

  test('an amber Relationship chip (pending) has a reason line', () => {
    expect(reasonWordsFor('parent_ic')['relationship.pending']).toBe('admin.scholarship.docsDrawer.reason.acadPending')
  })
})

const admin = (d: object) => d as unknown as AdminApplicantDocument
const app = { name: 'TEST STUDENT ONE', nric: '030303-14-0001' } as unknown as AdminScholarshipDetail

describe('the Checks panel identity rows and the drawer row', () => {
  test('own IC: Name and IC No read beside the application', () => {
    const doc = admin({ ...own([]), vision_name: 'TEST STUDENT ONF', vision_nric: '030303140009' })
    const flat = identityChecksFor({ doc, app }, [])!.groups.flat().map((r) => `${r.field}:${r.labelKey.split('.').pop()}:${r.value}`)
    expect(flat).toEqual(['name:onDoc:TEST STUDENT ONF', 'name:onApp:TEST STUDENT ONE',
      'ic_no:onDoc:030303-14-0009', 'ic_no:onApp:030303-14-0001'])
  })

  test('earner IC: read beside the words "their income document", never a typed value', () => {
    const rows = identityChecksFor({ doc: admin(earner([])), app }, [])!.groups.flat()
    expect(rows.map((r) => `${r.field}:${r.labelKey.split('.').pop()}:${r.valueKey ?? r.value}`)).toEqual([
      'name:onDoc:TEST PARENT ONE', 'name:comparedWith:checks.identity.theProof',
      'ic_no:onDoc:030303-14-0002', 'ic_no:comparedWith:checks.identity.theProof'])
  })

  test('a red Type drops the reads; a card not read draws nothing; another type draws nothing', () => {
    const capped = identityChecksFor({ doc: admin(own([])), app }, [chip('type', 'red', 'reupload', 'not_ic')])!
    expect(capped.groups.flat().filter((r) => r.labelKey.endsWith('onDoc')).map((r) => r.value)).toEqual(['', ''])
    expect(identityChecksFor({ doc: admin({ ...own([]), vision_run_at: null }), app })).toBeUndefined()
    expect(identityChecksFor({ doc: admin({ id: 3, doc_type: 'str', vision_run_at: 'x' }), app })).toBeUndefined()
  })

  test('request #87 (b): the name-pattern hint is one extra row, a fixed sentence, only when served', () => {
    const served = earner([]) as unknown as { income_ic_check: Record<string, unknown> }
    served.income_ic_check.display_name_pattern = true
    const last = identityChecksFor({ doc: admin(served as unknown as ApplicantDocument), app }, [])!.groups.at(-1)!
    expect(last.map((r) => `${r.labelKey}:${r.valueKey}`)).toEqual(['checks.identity.namePattern:checks.identity.namePatternFits'])
    const capped = identityChecksFor({ doc: admin(served as unknown as ApplicantDocument), app }, [chip('type', 'red', 'reupload', 'not_ic')])!
    expect(capped.groups).toHaveLength(2)
    expect(identityChecksFor({ doc: admin(earner([])), app }, [])!.groups).toHaveLength(2)
    for (const m of [en, ms, ta]) {
      for (const k of ['namePattern', 'namePatternFits']) {
        expect(words(m, `admin.scholarship.docsDrawer.checks.identity.${k}`)).toEqual(expect.any(String))
      }
    }
  })

  test('no name or IC number in the drawer row', () => {
    const chips = [chip('type', 'amber', 'we_check', 'suspect'), chip('name', 'red', 'fix_entry', 'mismatch'),
      chip('ic_no', 'amber', 'reupload', 'unreadable'), chip('relationship', 'green', 'none', 'match')]
    const { container } = render(<ChipLine chips={chips} t={t} />)
    expect(container.textContent).not.toMatch(/TEST|\d{6}/)
    expect(container.textContent).toContain('admin.scholarship.docsDrawer.fact.name')
  })
})
