/**
 * @jest-environment jsdom
 *
 * Chip Sprint 5 Phase C: the four academic documents (results slip, higher results, semester result,
 * school-leaving certificate) on the web. Both screens draw the SERVED chips only: the officer drawer's
 * `ChipLine` (chips only, no reason lines), and the student card's `AcademicChecklist` (through the real `DocChecks`).
 * `t` echoes its key; every key the screens ask for must exist in en, ms and ta.
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument } from '@/lib/api'
import type { DocChipData } from '@/lib/docChips'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { readApi } from '@/test/apiSource'
import { DocChecks } from '../cards'
import { ACADEMIC_REASON_WORDS, reasonWordsFor } from '@/lib/reasonWords'
import { ACADEMIC_TYPES } from '../checklists'
import {
  ChipLine, chipFieldName,
} from '../../../app/admin/scholarship/[id]/view/docChipRow'

const t = (key: string) => key
const LANGS = { en, ms, ta }
const words = (m: unknown, key: string) =>
  key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m)
const inAll = (key: string) => {
  for (const [lang, m] of Object.entries(LANGS)) expect([lang, key, typeof words(m, key)]).toEqual([lang, key, 'string'])
}

const chip = (key: string, state: DocChipData['state'], reason = '', student_action: DocChipData['student_action'] = 'none',
  extra: Partial<DocChipData> = {}): DocChipData => ({ key, status: 'unknown', state, student_action, reason, kind: 'fact', ...extra })

describe('officer drawer', () => {
  test('every academic reason word exists in en, ms and ta', () => {
    expect(Object.keys(ACADEMIC_REASON_WORDS).length).toBeGreaterThan(40)
    for (const k of new Set(Object.values(ACADEMIC_REASON_WORDS))) inAll(k)
  })

  test('every amber or red reason the server serves for these documents has a line', () => {
    const want = ['type.higher_kind', 'type.final_owed', 'type.suspect', 'type.not_results_slip', 'type.not_higher_results',
      'type.not_school_leaving_cert', 'name.mismatch', 'name.partial', 'name.unreadable', 'name.not_higher_results',
      'subjects.pending', 'subjects.uncertain', 'subjects.unreadable', 'results.mismatch', 'results.not_results_slip',
      'kind.different', 'kind.spm', 'kind.kind_unknown', 'kind.kind_undeclared', 'cgpa.unknown_label', 'cgpa.unreadable', 'cgpa.mismatch',
      'ic_no.partial', 'ic_no.mismatch', 'school.partial', 'behaviour.bad', 'behaviour.concern', 'behaviour.unclassified',
      'behaviour.not_school_leaving_cert', 'type.not_semester_result']
    for (const dt of ACADEMIC_TYPES) for (const k of want) expect([dt, k, !!reasonWordsFor(dt)[k]]).toEqual([dt, k, true])
  })

  test('every amber or red fact chip the parity fixture serves has a reason line (web review r1)', () => {
    type Case = { name: string; doc: { doc_type: string }; chips: DocChipData[] }
    const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
    const loud = cases.filter((c) => ACADEMIC_TYPES.includes(c.doc.doc_type))
      .flatMap((c) => c.chips.filter((ch) => ch.kind === 'fact' && (ch.state === 'amber' || ch.state === 'red'))
        .map((ch) => [c.name, c.doc.doc_type, `${ch.key}.${ch.reason}`] as const))
    expect(loud.length).toBeGreaterThan(80)
    expect(loud.some(([, , k]) => k === 'type.not_higher_results')).toBe(true)
    for (const [name, dt, k] of loud) {
      expect([name, k, !!reasonWordsFor(dt)[k]]).toEqual([name, k, true])
      // The server serves a wrong-type word as not_<doc_type> (bands.canonical_status), never another type's.
      if (k.split('.')[1].startsWith('not_')) expect([name, k.split('.')[1]]).toEqual([name, `not_${dt}`])
    }
  })

  test('the Kind chip has its label in en, ms and ta', () => {
    inAll('admin.scholarship.docsDrawer.fact.kind')
    const { container } = render(<ChipLine chips={[chip('kind', 'red', 'different')]} t={t} />)
    expect(container.textContent).toContain('admin.scholarship.docsDrawer.fact.kind')
  })

  test('the semester CGPA plain chip is named for screen readers', () => {
    const cgpa = chip('cgpa', 'grey', 'read', 'none', { kind: 'plain', value: '3.51' })
    expect(chipFieldName(cgpa, t)).toBe('admin.scholarship.docsDrawer.fact.cgpa')
    const { container } = render(<ChipLine chips={[cgpa]} t={t} />)
    expect(container.querySelector('.sr-only')?.textContent).toContain('admin.scholarship.docsDrawer.fact.cgpa')
    expect(container.textContent).toContain('3.51')
  })

  test('no reason line in the drawer, and no name or IC number', () => {
    const chips = [chip('name', 'red', 'mismatch'), chip('ic_no', 'amber', 'partial'), chip('cgpa', 'green', 'match'),
      chip('cgpa', 'grey', 'read', 'none', { kind: 'plain', value: '3.10' })]
    const { container } = render(<ChipLine chips={chips} t={t} />)
    expect(container.querySelector('[data-reason-lines]')).toBeNull()
    expect(container.textContent).not.toContain('docsDrawer.reason.')
    const w = reasonWordsFor('semester_result')   // the reasons live in the Checks panel's words now
    expect([w['name.mismatch'], w['ic_no.partial']]).toEqual([
      'admin.scholarship.docsDrawer.reason.acadMismatch', 'admin.scholarship.docsDrawer.reason.acadPartial'])
    expect(container.textContent).not.toMatch(/\d{6}-?\d{2}-?\d{4}/)
    expect(container.textContent).not.toContain('PELAJAR')
  })

  test.each([['red', 'not_results_slip', 'acadNotSlip'], ['amber', 'suspect', 'acadSuspect']] as const)(
    'a lone %s Type chip draws on its own, its reason in the Checks panel words', (state, reason, line) => {
      const chips = [chip('type', state, reason)]
      const { container } = render(<ChipLine chips={chips} t={t} />)
      expect([...container.querySelectorAll('span[data-chip]')].map((el) => el.getAttribute('data-chip'))).toEqual([state])
      expect(container.querySelector('[data-reason-lines]')).toBeNull()
      expect(reasonWordsFor('results_slip')[`type.${reason}`]).toBe(`admin.scholarship.docsDrawer.reason.${line}`)
    })
})

describe('semester method (officer words)', () => {
  test('the new reasons have officer lines in en, ms and ta, and the Institution chip is named', () => {
    const w = reasonWordsFor('semester_result')
    const R = 'admin.scholarship.docsDrawer.reason.'
    expect([w['name.not_on_page'], w['ic_no.not_on_page'], w['ic_no.not_printed'], w['cgpa.not_printed'],
      w['institution.not_shown'], w['institution.untied'], w['institution.unreadable'], w['ic_no.not_semester_result']])
      .toEqual([R + 'acadNotOnPage', R + 'acadNotOnPage', R + 'acadIcNotPrinted', R + 'acadCgpaNotPrinted',
        R + 'acadInstNotShown', R + 'acadInstUntied', R + 'acadUnreadable', R + 'acadCapped'])
    for (const k of Object.values(w).filter((v) => v.startsWith(R + 'acad'))) inAll(k)
    inAll('admin.scholarship.docsDrawer.fact.institution')
  })

  test('review r4: the check-the-latest-semester CGPA reason has its officer line in en, ms and ta', () => {
    const w = reasonWordsFor('semester_result')
    const R = 'admin.scholarship.docsDrawer.reason.'
    expect(w['cgpa.check_latest']).toBe(R + 'acadCgpaCheckLatest')
    inAll(R + 'acadCgpaCheckLatest')
  })

  test('the Institution plain value is named for screen readers and draws in the drawer', () => {
    const inst = chip('institution', 'grey', '', 'none', { kind: 'plain', value: 'SAMPLE UNIVERSITY' })
    expect(chipFieldName(inst, t)).toBe('admin.scholarship.docsDrawer.fact.institution')
    const { container } = render(<ChipLine chips={[chip('institution', 'amber', 'not_shown'), inst]} t={t} />)
    expect(container.textContent).toContain('SAMPLE UNIVERSITY')
  })
})

describe('semester method (student card)', () => {
  const card = (doc: Record<string, unknown>) => render(<DocChecks doc={doc as unknown as ApplicantDocument} t={t} token={null} lazyHigher={false} />)
  const L = (key: string) => `scholarship.docs.semesterCheck.${key}`
  const sem = (chips: DocChipData[], c: Record<string, unknown> = {}) => card({ id: 1, doc_type: 'semester_result',
    semester_check: { name: '', nric: '', cgpa: '', name_status: 'match', nric_status: 'match', ...c },
    chips: chips.map((x) => ({ ...x, label: L(x.key) })) })
  const actions = (c: HTMLElement) => [...c.querySelectorAll('[data-chip-action]')].map((el) => [el.getAttribute('data-chip-action'), el.textContent])
  const A = 'documentsTab.slip.action.'
  const fresh = { cgpa_status: 'read', institution_status: 'shown', kind_status: 'match' }

  test('not on this page: amber, and the ask is reason-specific (the full slip)', () => {
    const { container } = sem([chip('name', 'amber', 'not_on_page', 'reupload'), chip('icNo', 'amber', 'not_on_page', 'reupload')], fresh)
    expect(actions(container)).toEqual([['reupload', A + 'notOnPage'], ['reupload', A + 'notOnPage']])
  })

  test('not legible: a new read asks for a clearer copy of the whole slip; an old blank read keeps the old words', () => {
    const chips = [chip('icNo', 'amber', 'unreadable', 'reupload')]
    expect(actions(sem(chips, fresh).container)).toEqual([['reupload', A + 'reuploadWhole']])
    expect(actions(sem(chips).container)).toEqual([['reupload', 'scholarship.docs.incomeProofCheck.action.reupload']])
  })

  test('IC not printed is grey and asks nothing; CGPA not printed is grey with its own words', () => {
    const { container } = sem([chip('icNo', 'grey', 'not_printed'), chip('cgpa', 'grey', 'not_printed')], { cgpa_status: 'not_printed' })
    expect(actions(container)).toEqual([])
    expect([...container.querySelectorAll('span[data-chip]')].map((el) => el.getAttribute('data-chip'))).toEqual(['grey', 'grey'])
    expect(container.textContent).toContain('documentsTab.slip.cgpaNotOnSlip')
  })

  test('a wrong document: the api serves one ask on the red Type row and none on the capped Name and IC No', () => {
    const { container } = sem([chip('type', 'red', 'not_semester_result', 'reupload'), chip('name', 'red', 'not_semester_result'),
      chip('icNo', 'red', 'not_semester_result')], { kind_status: 'not_semester_result' })
    expect([...container.querySelectorAll('span[data-chip]')].map((el) => [el.getAttribute('data-chip'), el.textContent?.replace(/^[✓!✕]/, '')]))
      .toEqual([['red', L('type')], ['red', L('name')], ['red', L('icNo')]])
    expect(actions(container)).toEqual([['reupload', A + 'notSemester']])
    inAll(L('type'))
  })

  test('the card never overrides a served action: whatever the api serves on a capped row is drawn', () => {
    const { container } = sem([chip('type', 'red', 'not_semester_result', 'reupload'), chip('name', 'red', 'not_semester_result', 'reupload')],
      { kind_status: 'not_semester_result' })
    expect(actions(container)).toEqual([['reupload', A + 'notSemester'], ['reupload', A + 'notSemester']])
  })

  test('no officer word rides the student card, and every new student line exists in en, ms and ta', () => {
    for (const k of ['cgpaNotOnSlip', 'action.reuploadWhole', 'action.notOnPage', 'action.notSemester']) inAll('documentsTab.slip.' + k)
    const { container } = sem([chip('icNo', 'grey', 'not_printed')], { institution: 'SAMPLE UNIVERSITY', institution_status: 'untied' })
    expect(container.textContent).not.toContain('SAMPLE UNIVERSITY')
    expect(container.textContent).not.toContain('institution')
  })
})

describe('student card', () => {
  const card = (doc: Record<string, unknown>) => render(<DocChecks doc={doc as unknown as ApplicantDocument} t={t} token={null} lazyHigher={false} />)
  const actions = (c: HTMLElement) => [...c.querySelectorAll('[data-chip-action]')].map((el) => [el.getAttribute('data-chip-action'), el.textContent])

  test('every label and action the server serves for these documents exists in en, ms and ta', () => {
    const cases: { doc: { doc_type: string }; chips: DocChipData[] }[] =
      JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).student_cases
    const academic = cases.filter((c) => ACADEMIC_TYPES.includes(c.doc.doc_type))
    expect(academic.length).toBeGreaterThan(50)
    for (const c of academic) {
      const { container, unmount } = card({ ...c.doc, chips: c.chips })
      for (const c2 of c.chips) if (c2.label) inAll(c2.label)
      for (const [, key] of actions(container)) inAll(key ?? '')
      unmount()
    }
  })

  test.each([
    ['results_slip', 'slipCheck', [chip('type', 'amber', 'final_owed', 'add_doc'), chip('subjects', 'red', 'mismatch', 'fix_entry')]],
    ['higher_results', 'slipCheck', [chip('kind', 'red', 'different', 'fix_entry'), chip('cgpa', 'amber', 'unknown_label', 'we_check')]],
    ['semester_result', 'semesterCheck', [chip('name', 'red', 'mismatch', 'fix_entry'), chip('icNo', 'amber', 'unreadable', 'reupload')]],
    ['school_leaving_cert', 'schoolLeavingCheck', [chip('school', 'amber', 'partial', 'reupload'), chip('behaviour', 'amber', 'unclassified', 'we_check')]],
  ] as const)('%s: each chip draws its field name, colour and action line', (doc_type, ns, chips) => {
    const served = chips.map((c) => ({ ...c, label: `scholarship.docs.${ns}.${c.key}` }))
    const { container } = card({ id: 1, doc_type, chips: served })
    expect([...container.querySelectorAll('span[data-chip]')].map((el) => [el.getAttribute('data-chip'), el.textContent?.replace(/^[✓!✕]/, '')]))
      .toEqual(served.map((c) => [c.state, c.label]))
    const KEY: Record<string, string> = { add_doc: 'documentsTab.slip.action.addDoc', fix_entry: 'documentsTab.slip.action.fixEntry',
      we_check: 'scholarship.docs.incomeProofCheck.action.weCheck', reupload: 'scholarship.docs.incomeProofCheck.action.reupload' }
    expect(actions(container)).toEqual(served.map((c) => [c.student_action, KEY[c.student_action]]))
    for (const c of served) inAll(c.label)
  })

  test('an api from before S5 (badge-word labels) still reads Name, Subjects, Results, never a raw key', () => {
    const enT = (key: string) => { const v = words(en, key); return typeof v === 'string' ? v : key }
    const old = (key: string, word: string) => chip(key, 'green', 'match', 'none', { label: `scholarship.docs.slipCheck.status.${word}` })
    const { container } = render(<DocChecks doc={{ id: 4, doc_type: 'results_slip', academic_check: { name: 'match' },
      chips: [old('name', 'match'), old('subjects', 'match'), old('results', 'match')] } as unknown as ApplicantDocument}
      t={enT} token={null} lazyHigher={false} />)
    expect([...container.querySelectorAll('span[data-chip]')].map((el) => el.textContent?.replace(/^[✓!✕]/, '')))
      .toEqual(['Name', 'Subjects', 'Results'])
    expect(container.textContent).not.toContain('scholarship.docs')
  })

  test('the school-leaving card never prints the name or IC number read off a wrong document', () => {
    const { container } = card({ id: 2, doc_type: 'school_leaving_cert', school_leaving_check: { name: 'TEST PELAJAR', nric: '000000000000' },
      chips: [chip('type', 'red', 'not_school_leaving_cert', 'reupload', { label: 'scholarship.docs.schoolLeavingCheck.type' }),
        chip('name', 'red', 'not_school_leaving_cert', 'reupload', { label: 'scholarship.docs.schoolLeavingCheck.name' }),
        chip('icNo', 'red', 'not_school_leaving_cert', 'reupload', { label: 'scholarship.docs.schoolLeavingCheck.icNo' })] })
    expect(container.textContent).not.toContain('TEST PELAJAR')
    expect(container.textContent).not.toContain('000000000000')
  })

  test.each([['red', 'reupload', 'scholarship.docs.incomeProofCheck.action.reupload'],
    ['amber', 'we_check', 'scholarship.docs.incomeProofCheck.action.weCheck']] as const)(
    'a results slip with a lone %s Type chip (deferred read) draws it, with its action', (state, act, key) => {
      const { container } = card({ id: 3, doc_type: 'results_slip', vision_fields: {},
        chips: [chip('type', state, 'suspect', act, { label: 'scholarship.docs.slipCheck.type' })] })
      expect([...container.querySelectorAll('span[data-chip]')].map((el) => el.getAttribute('data-chip'))).toEqual([state])
      expect(actions(container)).toEqual([[act, key]])
    })
})
