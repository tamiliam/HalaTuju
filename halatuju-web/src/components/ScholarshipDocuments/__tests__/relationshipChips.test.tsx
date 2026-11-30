/**
 * @jest-environment jsdom
 *
 * Chip S6 Relationship, officer side: reason words in en/ms/ta, the Checks panel rows, and the rule that a
 * name appears in the panel only, never in the drawer row.
 */
import { render } from '@testing-library/react'
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { relationshipChecksFor } from '@/lib/relationshipChecks'
import { relationshipChips } from '@/lib/relationshipChips'
import { factStatus } from '@/lib/cockpitDocFacts'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { readApi } from '@/test/apiSource'
import { ChipLine, REL_REASON_WORDS, reasonWordsFor } from '../../../app/admin/scholarship/[id]/view/docChipRow'

const t = (key: string) => key
const words = (m: unknown, key: string) =>
  key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m)

const app = { name: 'APP STUDENT', mother_name: 'APP MOTHER', father_name: 'APP FATHER',
  other_family_members: [{ role: 'guardian', name: 'APP GUARDIAN' }] } as unknown as AdminScholarshipDetail
const bc = (extra: object = {}) => ({ id: 1, doc_type: 'birth_certificate',
  bc_check: { child_name: 'DOC CHILD', child_status: 'match', mother_name: 'DOC MOTHER', mother_status: 'match',
    father_name: 'DOC FATHER', father_status: 'match' }, ...extra }) as unknown as AdminApplicantDocument

describe('officer reason words (chip S6)', () => {
  test('every relationship reason word exists in en, ms and ta, with no B40', () => {
    for (const k of new Set(Object.values(REL_REASON_WORDS))) {
      for (const m of [en, ms, ta]) {
        const v = words(m, k)
        expect([k, typeof v]).toEqual([k, 'string'])
        expect(String(v)).not.toMatch(/B40/)
      }
    }
  })

  test('every amber or red relationship chip the parity fixture serves has a reason line', () => {
    type Case = { name: string; doc: { doc_type: string }; chips: DocChipData[] }
    const cases: Case[] = JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
    const loud = cases.filter((c) => ['birth_certificate', 'guardianship_letter'].includes(c.doc.doc_type))
      .flatMap((c) => c.chips.filter((ch) => ch.state === 'amber' || ch.state === 'red')
        .map((ch) => [c.name, c.doc.doc_type, `${ch.key}.${ch.reason}`] as const))
    expect(loud.length).toBeGreaterThan(10)
    for (const [name, dt, k] of loud) expect([name, k, !!reasonWordsFor(dt)[k]]).toEqual([name, k, true])
  })
})

describe('Checks panel rows and the drawer row', () => {
  test('a birth certificate reads each name beside the application', () => {
    const rel = relationshipChecksFor(bc(), app, [])
    const flat = rel!.groups.flat().map((r) => `${r.field}:${r.labelKey.split('.').pop()}:${r.value}`)
    expect(flat).toEqual(expect.arrayContaining(['child:onDoc:DOC CHILD', 'child:onApp:APP STUDENT',
      'mother:onApp:APP MOTHER', 'father:onDoc:DOC FATHER']))
  })

  test('the guardian is the family member with that role; the ward is the student', () => {
    const doc = { id: 2, doc_type: 'guardianship_letter',
      guardianship_check: { guardian_name: 'DOC G', ward_name: 'DOC W' } } as unknown as AdminApplicantDocument
    const flat = relationshipChecksFor(doc, app, [])!.groups.flat().map((r) => `${r.field}:${r.value}`)
    expect(flat).toEqual(expect.arrayContaining(['guardian:DOC G', 'guardian:APP GUARDIAN', 'ward:DOC W', 'ward:APP STUDENT']))
  })

  test('a red Type drops the document reads; the application side stays', () => {
    const chips = [{ key: 'type', status: 'not', state: 'red', student_action: 'none', reason: 'not_birth_certificate', kind: 'fact' }] as DocChipData[]
    const vals = relationshipChecksFor(bc(), app, chips)!.groups.flat().map((r) => r.value)
    expect(vals).not.toContain('DOC CHILD')
    expect(vals).toContain('APP STUDENT')
  })

  test('no name in the drawer row', () => {
    const chips = relationshipChips(bc(), factStatus)
    const { container } = render(<ChipLine chips={chips} t={t} />)
    for (const n of ['DOC CHILD', 'DOC MOTHER', 'DOC FATHER', 'APP STUDENT', 'APP MOTHER']) expect(container.textContent).not.toContain(n)
    expect(container.querySelectorAll('[data-chip]').length).toBe(3)
  })

  test('other documents have no relationship block', () => {
    expect(relationshipChecksFor({ id: 3, doc_type: 'str' } as unknown as AdminApplicantDocument, app, [])).toBeUndefined()
  })
})
