/**
 * @jest-environment jsdom
 *
 * Chip S7: the offer letter's Checks panel. Names, IC numbers, schools and addresses live in the opened
 * panel only, never in the drawer row (owner rule, 2026-11-26); an issuer that prints no IC says so; a course
 * switch shows from -> to; nothing is shown for a letter not read yet; and every reason word exists in all
 * three languages.
 */
import { createElement } from 'react'
import { render } from '@testing-library/react'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { offerChecksFor } from '@/lib/offerChecks'
import { AcademicBlock } from '@/components/AcademicChecksBlock'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import type { ApplicantDocument } from '@/lib/api'
import type { DocChipData } from '@/lib/docChips'
import { offerStudentChips } from '@/lib/offerStudentChips'
import { OfferLetterChecklist } from '@/components/ScholarshipDocuments/checklistsPathway'
import { reasonWordsFor } from '@/lib/reasonWords'
import { ChipLine, chipFieldName, drawerChips } from '../../app/admin/scholarship/[id]/view/docChipRow'

const CHECK = {
  name: 'match', ic: 'match', candidate_name: 'NAMA CONTOH', candidate_nric: '000000-00-0000',
  programme: 'Ijazah Sarjana Muda Sains', institution: 'Universiti Contoh', issuer: 'Bahagian Kemasukan',
  offer_date: '1 Jun 2026', intake: '2026', address: '12 Jalan Contoh, 40000 Shah Alam',
  reporting_date: '20 Jul 2026', reporting_official: true, pathway: 'match',
}
const mk = (pc: Record<string, unknown>, authenticity?: { status: string; reason: string }) =>
  ({ id: 1, doc_type: 'offer_letter', pathway_check: { ...CHECK, ...pc }, authenticity: authenticity ?? null }) as unknown as AdminApplicantDocument

jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (k: string) => String(k.split('.').reduce((o: any, x: string) => o?.[x], require('@/messages/en.json')) ?? k) }),
}))

const tFor = (file: unknown) => (key: string): string =>
  String(key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)?.[k], file) ?? key)

const dig = (file: unknown, path: string) => path.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown>)?.[k], file)

describe('the offer letter Checks panel', () => {
  it('shows the name, IC No, course, issuer, date and address read off the letter', () => {
    const rows = offerChecksFor(mk({}))!.groups.flat().map((r) => r.value)
    for (const v of ['NAMA CONTOH', '000000-00-0000', 'Ijazah Sarjana Muda Sains',
      'Universiti Contoh', 'Bahagian Kemasukan', '1 Jun 2026', '12 Jalan Contoh, 40000 Shah Alam', '20 Jul 2026']) {
      expect(rows).toContain(v)
    }
  })

  it('the drawer row carries no name, IC No, school or address', () => {
    const served = [{ key: 'name', status: 'verified', state: 'green', student_action: 'none', reason: '', kind: 'fact' },
      { key: 'ic_no', status: 'verified', state: 'green', student_action: 'none', reason: '', kind: 'fact' }] as DocChipData[]
    const d = { ...mk({}), chips: served } as AdminApplicantDocument
    const { container } = render(createElement(ChipLine, { chips: drawerChips(d), t: (k: string) => k }))
    const text = container.textContent ?? ''
    for (const v of ['NAMA', '000000', 'Contoh', 'Kemasukan', 'Jalan']) expect(text).not.toContain(v)
  })

  it('an issuer that prints no IC says so, in place of a number', () => {
    const rows = offerChecksFor(mk({ ic: 'not_printed', candidate_nric: '' }))!.groups.flat()
    const ic = rows.find((r) => r.field === 'ic_no' && r.labelKey.endsWith('onDoc'))
    expect(ic?.valueKey).toBe('checks.offer.noIcPrinted')
  })

  it('a course switch shows the earlier course and the one now live', () => {
    const rows = offerChecksFor(mk({ switched_from: { programme: 'Diploma A', institution: 'Politeknik B' } }))!.groups.flat()
    const sw = rows.find((r) => r.labelKey === 'checks.offer.switchedFrom')
    expect(sw?.value).toContain('Diploma A')
    expect(sw?.value).toContain('Ijazah Sarjana Muda Sains')
  })

  it('shows nothing for a letter not read yet or with no check', () => {
    expect(offerChecksFor(mk({ name: 'pending', ic: 'pending' }))).toBeUndefined()
    expect(offerChecksFor({ id: 1, doc_type: 'offer_letter', pathway_check: null } as unknown as AdminApplicantDocument)).toBeUndefined()
    expect(offerChecksFor({ id: 1, doc_type: 'results_slip', pathway_check: CHECK } as unknown as AdminApplicantDocument)).toBeUndefined()
  })

  it('a red Type drops the course reads but keeps the name and IC No', () => {
    const d = mk({}, { status: 'not_offer_letter', reason: '' })
    const redType = [{ key: 'type', status: 'not', state: 'red', student_action: 'none', reason: '', kind: 'fact' }] as DocChipData[]
    const keys = offerChecksFor(d, redType)!.groups.flat().map((r) => r.labelKey)
    expect(keys).not.toContain('checks.offer.programme')
    expect(keys).toContain('checks.academic.onDoc')
  })

  it('draws in the panel block with the real English words', () => {
    const t = tFor(en)
    const chips = drawerChips(mk({}))
    const { container } = render(createElement(AcademicBlock, { academic: offerChecksFor(mk({}))!, chips }))
    expect(container.textContent).toContain('NAMA CONTOH')
    expect(t('admin.scholarship.docsDrawer.checks.offer.noIcPrinted')).toBe('This issuer prints no IC')
  })

  it('a green official Reporting date shows its date on the student row', () => {
    const d = { id: 1, doc_type: 'offer_letter', pathway_check: { ...CHECK, reporting_date: '20 Jul 2026', reporting_official: true } } as unknown as ApplicantDocument
    const { container } = render(createElement(OfferLetterChecklist, { doc: d, t: tFor(en) }))
    expect(container.textContent).toContain('20 Jul 2026')
  })

  it('a plain Reporting date chip is named by its field in the drawer', () => {
    const c = { key: 'reportingDate', status: 'unknown', state: 'grey', student_action: 'none', reason: '', kind: 'plain', value: '20 Jul 2026' } as DocChipData
    expect(chipFieldName(c, (k: string) => k)).toBe('admin.scholarship.docsDrawer.fact.reportingDate')
  })

  it('a plain student offer chip has no reason when the payload carries no served chips', () => {
    const d = { id: 1, doc_type: 'offer_letter', pathway_check: { ...CHECK, reporting_official: false }, authenticity: null } as unknown as ApplicantDocument
    const rd = offerStudentChips(d).find((c) => c.key === 'reportingDate')
    expect([rd?.kind, rd?.reason]).toEqual(['plain', ''])
  })

  it.each([['en', en], ['ms', ms], ['ta', ta]])('every reason word and panel label exists (%s)', (_l, file) => {
    const words = reasonWordsFor('offer_letter')
    expect(Object.keys(words).length).toBeGreaterThan(0)
    for (const key of Object.values(words)) expect(typeof dig(file, key)).toBe('string')
    for (const k of ['programme', 'institution', 'declared', 'switchedFrom', 'issuer', 'date', 'address', 'noIcPrinted', 'theAppIc']) {
      expect(typeof dig(file, `admin.scholarship.docsDrawer.checks.offer.${k}`)).toBe('string')
    }
    for (const k of ['type', 'name', 'icNo', 'course', 'reportingDate', 'programme', 'institution', 'issuer', 'date', 'address']) {
      expect(typeof dig(file, `scholarship.docs.offerCheck.${k}`)).toBe('string')
    }
    for (const k of ['reupload', 'addDoc', 'fixName', 'fixIc', 'weCheck']) {
      expect(typeof dig(file, `scholarship.docs.offerCheck.action.${k}`)).toBe('string')
    }
  })

  it('an amber pending IC No has its own reason word (owner s7a)', () => {
    expect(reasonWordsFor('offer_letter')['ic_no.pending']).toBe('admin.scholarship.docsDrawer.reason.offerIcNoProfile')
  })
})
