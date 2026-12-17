/**
 * @jest-environment jsdom
 */
/**
 * Chip Sprint 2 review round 1: the student's bill card shows no holder name and no bill month (the
 * approved mock has neither), a screen reader hears each chip's state, and the monthly charge is trimmed.
 * All values are invented.
 */
import { render } from '@testing-library/react'
import type { ApplicantDocument } from '@/lib/api'
import { UtilityChecklist } from '../checklists'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

// The chips the server serves for this bill (`doc_chips_student`, shared parity fixture student_cases).
const fact = (key: string, state: string, student_action = 'none', reason = '') => ({
  key, status: ({ green: 'verified', amber: 'partial', red: 'not', grey: 'unknown' } as Record<string, string>)[state], state,
  student_action, reason, kind: 'fact', label: `scholarship.docs.utilityCheck.${key}`,
})
// name_note 'unrelated' -> Name grey, nothing to do (TD-1458); current_status 'ageing' -> Date amber (add_doc).
const CHIPS = [fact('name', 'grey', 'none', 'unrelated'), fact('address', 'green'), fact('date', 'amber', 'add_doc')]

const doc = (o: Record<string, unknown> = {}) => ({
  id: 7, doc_type: 'water_bill', chips: CHIPS, chip_pill: 'check',
  utility_check: { name: 'SAMPLE HOLDER', address: '1 JALAN CONTOH', bill_month: 'Aug 2026', monthly_bill: '  84.20 ',
    address_status: 'found', current_status: 'ageing', name_note: 'unrelated', ...o },
}) as unknown as ApplicantDocument

describe('the student bill card', () => {
  it('shows no holder name and no bill month', () => {
    const { container } = render(<UtilityChecklist doc={doc()} t={t} />)
    const text = container.textContent || ''
    expect(text).not.toContain('SAMPLE HOLDER')
    expect(text).not.toContain('Aug 2026')
  })

  it('keeps the address the student saw before, and trims the monthly charge', () => {
    const { container } = render(<UtilityChecklist doc={doc()} t={t} />)
    expect(container.textContent).toContain('1 JALAN CONTOH')
    expect(container.textContent).toContain('84.20')
    expect(container.textContent).not.toContain(' 84.20 ')
  })

  it('TD-1458: a bill in another person\'s name is a grey Name chip that says so and asks nothing', () => {
    const { container } = render(<UtilityChecklist doc={doc()} t={t} />)
    const note = container.querySelector('[data-chip-note]')
    expect(note?.textContent).toBe("In another person's name")
    expect(note?.className).toContain('text-ground-500')
    expect(container.textContent).not.toContain('Tell us who this person is')
    expect(Array.from(container.querySelectorAll('[data-chip-action]')).map((e) => e.getAttribute('data-chip-action'))).toEqual(['add_doc'])
  })

  it('a grey Name chip with no name on the bill says nothing', () => {
    const { container } = render(<UtilityChecklist doc={{ ...doc(), chips: [fact('name', 'grey', 'none', 'no_name')] } as unknown as ApplicantDocument} t={t} />)
    expect(container.querySelector('[data-chip-note]')).toBeNull()
  })

  it('speaks each chip state to a screen reader', () => {
    const { container } = render(<UtilityChecklist doc={doc()} t={t} />)
    const chips = Array.from(container.querySelectorAll('[data-chip]'))
    expect(chips.length).toBeGreaterThan(0)
    for (const c of chips) {
      const word = c.querySelector('[data-chip-state]')
      expect(word?.textContent).toBeTruthy()
    }
  })
})
