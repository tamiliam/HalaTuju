/**
 * @jest-environment jsdom
 */
/**
 * TD-812: an amber (suspect) Type chip carries an officer reason line in the opened document's Checks panel,
 * for the shared words (bills) and for the STR and income documents alike. Words exist in en, ms and ta.
 */
import { render } from '@testing-library/react'
import DocChecksPanel, { type DocChecks } from '@/components/DocChecksPanel'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'
import { REASON_WORDS, reasonWordsFor } from '../../app/admin/scholarship/[id]/view/docChipRow'

const t = (key: string) => key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en) as string
jest.mock('@/lib/i18n', () => ({
  useT: () => ({ t: (key: string) => key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en) ?? key, locale: 'en' }),
}))

const suspectChip = { key: 'type', status: 'partial', state: 'amber', student_action: 'none', reason: 'suspect', kind: 'fact' }

describe('TD-812: the amber Type chip reason line', () => {
  test('the shared words have a type.suspect entry in en, ms and ta', () => {
    const key = REASON_WORDS['type.suspect']
    expect(key).toBe('admin.scholarship.docsDrawer.reason.typeSuspect')
    for (const m of [en, ms, ta]) {
      const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], m)
      expect(typeof v).toBe('string')
      expect((v as string).length).toBeGreaterThan(0)
    }
    expect(t(key)).toBe('The document looks unusual. Check it by eye.')
  })

  test.each(['water_bill', 'electricity_bill', 'salary_slip', 'epf_statement', 'income_support_doc', 'str'])(
    '%s: the amber Type chip shows its reason line', (docType) => {
      const checks = { chips: [suspectChip], pill: 'check', readAt: undefined, uploadedAt: undefined,
        words: reasonWordsFor(docType) } as unknown as DocChecks
      const { container } = render(<DocChecksPanel checks={checks} />)
      expect(container.querySelector('[data-check-reason]')?.textContent).toBe('The document looks unusual. Check it by eye.')
    })
})
