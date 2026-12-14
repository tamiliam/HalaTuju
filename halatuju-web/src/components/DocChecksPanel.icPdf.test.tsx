/**
 * @jest-environment jsdom
 */
/** Audit fix 1.2: the opened IC on the staff page says the true reason a PDF could not be read. */
import { render } from '@testing-library/react'
import DocChecksPanel, { type DocChecks } from '@/components/DocChecksPanel'
import en from '@/messages/en.json'

const t = (key: string) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v : key
}
jest.mock('@/lib/i18n', () => ({ useT: () => ({ t, locale: 'en' }) }))

const panel = (docType: string, visionError: string) => ({
  chips: [{ key: 'ic_no', label: 'IC No', state: 'red', reason: 'unreadable', kind: 'plain', text: 'x', points: 3 }],
  pill: 'check', readAt: null, uploadedAt: null, docType, visionError,
}) as unknown as DocChecks

const one = (docType: string, visionError: string, key: string, reason: string, state = 'amber') => ({
  chips: [{ key, label: key, state, reason, kind: 'plain', text: 'x', points: 0 }],
  pill: 'check', readAt: null, uploadedAt: null, docType, visionError,
}) as unknown as DocChecks

const line = (c: DocChecks) => render(<DocChecksPanel checks={c} />).container.querySelector('[data-check-reason]')?.textContent

describe('staff IC reason', () => {
  test.each([['pdf_password', 'locked with a password'], ['pdf_gate_refused', 'Our system could not open'], ['pdf_render_busy', 'Not read yet']])(
    '%s', (err, words) => {
      expect(line(panel('ic', err))).toContain(words)
      expect(line(panel('parent_ic', err))).toContain(words)
    })
  test('another error keeps the old words', () => {
    expect(line(panel('ic', 'Bad image data.'))).not.toContain('locked with a password')
    expect(line(panel('ic', ''))).toContain('ould not be read')
  })
  // What the server really sends: '' for a busy own IC, 'not_readable' on a parent IC.
  test.each([['ic', 'name', ''], ['ic', 'ic_no', ''], ['ic', 'name', 'unreadable'], ['parent_ic', 'ic_no', 'not_readable'], ['parent_ic', 'name', '']])(
    'busy words for %s %s reason "%s"', (docType, key, reason) => {
      expect(line(one(docType, 'pdf_render_busy', key, reason))).toContain('Not read yet')
      expect(line(one(docType, 'pdf_password', key, reason))).toContain('locked with a password')
    })
  test('other chips and other errors are untouched', () => {
    expect(line(one('ic', 'pdf_render_busy', 'type', ''))).toBeFalsy()
    expect((line(one('ic', 'pdf_password', 'type', 'unreadable')) ?? '')).not.toContain('locked with a password')
    expect(line(one('ic', '', 'name', ''))).toBeFalsy()
  })
})
