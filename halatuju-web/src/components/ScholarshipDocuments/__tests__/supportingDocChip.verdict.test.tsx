/**
 * @jest-environment jsdom
 */
/**
 * TD-065 surface (7): the SupportingDocChip verdict branch. A second read IC (doc_type 'ic') on a card
 * is drawn through DocChecks (cards.tsx:281), which hands it to SupportingDocChip
 * (checklistsPathway.tsx:126-129). The Gemini doc-assist verdict, when present, wins over the
 * deterministic name/address presence chip. Real English words; made-up documents only.
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument } from '@/lib/api'
import { DocChecks } from '../cards'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
jest.mock('@/lib/i18n', () => ({ ...jest.requireActual('@/lib/i18n'), useT: () => ({ t, locale: 'en' }) }))

const ic = (over: Partial<ApplicantDocument> = {}) =>
  ({ id: 21, doc_type: 'ic', filename: 'ic2.jpg', size: 1000, chips: [], ...over }) as unknown as ApplicantDocument

const draw = (d: ApplicantDocument) => render(<DocChecks doc={d} t={t} token={null} lazyHigher={false} />)
const pill = (c: HTMLElement) => c.querySelector('span.rounded-full') as HTMLElement | null

describe('SupportingDocChip: the doc-assist verdict wins', () => {
  it('ok draws the green chip with a tick', () => {
    const { container } = draw(ic({ vision_fields: { student_verdict: 'ok' } }))
    const p = pill(container)!
    expect(p.textContent).toContain(t('scholarship.docs.assist.ok'))
    expect(p.className).toContain('bg-positive-50')
    expect(p.textContent).toContain('✓')
    expect(container.textContent).toContain(t('scholarship.docs.vision.note'))
  })

  it.each(['name_mismatch', 'address_mismatch', 'wrong_doc'])('%s draws the amber chip with a bang', (v) => {
    const { container } = draw(ic({ vision_fields: { student_verdict: v as 'ok' } }))
    const p = pill(container)!
    expect(p.textContent).toContain(t(`scholarship.docs.assist.${v}`))
    expect(p.className).toContain('bg-caution-50')
    expect(p.textContent).toContain('!')
  })

  it.each(['unreadable', 'review_manually'])('%s draws the grey chip with no symbol', (v) => {
    const { container } = draw(ic({ vision_fields: { student_verdict: v as 'ok' } }))
    const p = pill(container)!
    expect(p.textContent).toBe(t(`scholarship.docs.assist.${v}`))
    expect(p.className).toContain('bg-ground-50')
  })

  it('a verdict the chip does not list (incomplete) goes amber, with its own words', () => {
    const { container } = draw(ic({ vision_fields: { student_verdict: 'incomplete' as 'ok' } }))
    const p = pill(container)!
    expect(p.textContent).toContain(t('scholarship.docs.assist.incomplete'))
    expect(p.className).toContain('bg-caution-50')
  })

  it('the verdict beats a conflicting name/address read', () => {
    const { container } = draw(ic({
      vision_fields: { student_verdict: 'ok' }, vision_name_match: 'not_found', vision_address_match: 'not_found',
    }))
    expect(container.textContent).toContain(t('scholarship.docs.assist.ok'))
    expect(container.textContent).not.toContain(t('scholarship.docs.match.name-missing'))
  })
})

describe('SupportingDocChip: with no verdict it falls back to the name/address read', () => {
  it.each([
    ['good', 'found', 'found', 'bg-positive-50'],
    ['good', 'found', null, 'bg-positive-50'],
    ['name-missing', 'not_found', 'found', 'bg-caution-50'],
    ['address-missing', 'found', 'not_found', 'bg-caution-50'],
    ['unreadable', 'unreadable', 'found', 'bg-ground-50'],
    ['unreadable', 'found', 'unreadable', 'bg-ground-50'],
  ])('%s (name %s, address %s)', (variant, nm, am, colour) => {
    const { container } = draw(ic({ vision_name_match: nm, vision_address_match: am } as Partial<ApplicantDocument>))
    const p = pill(container)!
    expect(p.textContent).toContain(t(`scholarship.docs.match.${variant}`))
    expect(p.className).toContain(colour)
  })

  it('an unreadable address is checked before a missing name', () => {
    const { container } = draw(ic({ vision_name_match: 'not_found', vision_address_match: 'unreadable' } as Partial<ApplicantDocument>))
    expect(pill(container)!.textContent).toContain(t('scholarship.docs.match.unreadable'))
  })

  it('no verdict and no name read draws no chip at all', () => {
    const { container } = draw(ic())
    expect(pill(container)).toBeNull()
    expect(container.textContent).not.toContain(t('scholarship.docs.vision.note'))
  })
})
