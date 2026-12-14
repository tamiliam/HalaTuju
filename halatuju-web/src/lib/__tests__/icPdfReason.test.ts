/** Audit fix 1.2: the student and the coach hear the TRUE reason an IC PDF could not be opened (en, ms, ta). */
import { icPdfCodeFor, icPdfCodeOf, titleSourceFor, itemCopy } from '../actionCentre'
import { fallbackKeyFor, HELP_VERDICTS } from '../documentHelp'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const MSGS: Record<string, unknown> = { en, ms, ta }
const tIn = (lang: string) => (key: string, params?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], MSGS[lang])
  let s = typeof v === 'string' ? v : key
  for (const [k, val] of Object.entries(params || {})) s = s.replace(`{${k}}`, val)
  return s
}
const ic = (vision_error: string) => [{ doc_type: 'ic', vision_error }]
const item = (code: string) => ({ source: 'system' as const, code, prompt: '' })

describe('which reason an IC ticket gets', () => {
  it.each([['pdf_password', 'locked'], ['pdf_gate_refused', 'refused'], ['pdf_render_busy', 'busy']])('%s', (err, word) => {
    const code = icPdfCodeFor('ic_unreadable', ic(err))
    expect(code).toBe(err)
    expect(titleSourceFor(item('ic_unreadable'), code)).toEqual({
      kind: 'i18n', titleKey: `scholarship.actionCentre.item.ic_pdf_${word}.title`, descKey: `scholarship.actionCentre.item.ic_pdf_${word}.desc` })
    const earner = icPdfCodeFor('earner_ic_unreadable', [{ doc_type: 'parent_ic', vision_error: err }])
    expect(titleSourceFor(item('earner_ic_unreadable'), earner)).toMatchObject({ titleKey: `scholarship.actionCentre.item.earner_ic_pdf_${word}.title` })
  })
  it('every other error keeps today\'s words', () => {
    for (const err of ['', 'Bad image data.', '503 Service Unavailable']) {
      expect(icPdfCodeOf(err)).toBeUndefined()
      expect(icPdfCodeFor('ic_unreadable', ic(err))).toBeUndefined()
    }
    expect(titleSourceFor(item('ic_unreadable'), undefined)).toMatchObject({ titleKey: 'scholarship.actionCentre.item.ic_unreadable.title' })
    expect(icPdfCodeFor('name_mismatch', ic('pdf_password'))).toBeUndefined()
  })
  it('a file fault is named before a busy wait', () => {
    const docs = [{ doc_type: 'parent_ic', vision_error: 'pdf_render_busy' }, { doc_type: 'parent_ic', vision_error: 'pdf_password' }]
    expect(icPdfCodeFor('earner_ic_unreadable', docs)).toBe('pdf_password')
  })
})

describe.each(['en', 'ms', 'ta'])('the words in %s', (lang) => {
  const t = tIn(lang)
  it.each(['locked', 'refused', 'busy'])('%s: student card, earner card and coach fallback are written', (w) => {
    for (const base of ['ic_pdf', 'earner_ic_pdf']) {
      const c = itemCopy(t, { titleKey: `scholarship.actionCentre.item.${base}_${w}.title`, descKey: `scholarship.actionCentre.item.${base}_${w}.desc` }, { members: 'Ali' })
      expect(c.title).not.toMatch(/^scholarship\./)
      expect(c.desc).not.toMatch(/^scholarship\./)
      expect(c.title + c.desc).not.toMatch(/blur|kabur|மங்க/i)
    }
    expect(HELP_VERDICTS as readonly string[]).toContain(`ic_pdf_${w}`)
    const fb = t(fallbackKeyFor(`ic_pdf_${w}`))
    expect(fb).not.toMatch(/^scholarship\./)
    expect(fb).not.toMatch(/blur|kabur|மங்க/i)
    expect(t(`admin.scholarship.docsDrawer.reason.pdf${w[0].toUpperCase()}${w.slice(1)}`)).not.toMatch(/^admin\./)
  })
  it('the old case still says a clearer photo', () => {
    expect(t('scholarship.actionCentre.item.ic_unreadable.desc')).not.toMatch(/^scholarship\./)
  })
})
