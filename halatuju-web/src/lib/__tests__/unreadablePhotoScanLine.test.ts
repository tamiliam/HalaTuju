import * as fs from 'fs'
import * as path from 'path'

// Owner decision 8 Dec 2026: a document we could not read (often a PDF the edited-file check refused) gets one
// neutral extra sentence that offers another way in. Texts that already ask for a photo offer a scan only.
const FULL: Record<string, string> = {
  en: 'You can also upload a clear photo or scan of the printed document.',
  ms: 'Anda juga boleh memuat naik foto atau imbasan yang jelas bagi dokumen bercetak itu.',
  ta: 'அல்லது, அச்சிட்ட ஆவணத்தின் தெளிவான புகைப்படத்தையோ ஸ்கேனையோ பதிவேற்றலாம்.',
}
const SCAN: Record<string, string> = {
  en: 'You can also upload a scan of the printed document.',
  ms: 'Anda juga boleh memuat naik imbasan dokumen bercetak itu.',
  ta: 'அல்லது, அச்சிட்ட ஆவணத்தின் ஸ்கேனைப் பதிவேற்றலாம்.',
}
const KEYS: Record<string, Record<string, string>> = {
  'documentsTab.consentBlocker.income_document_unreadable': SCAN,
  // Request #90 P2d2: the student's offer / results *_unreadable blocker lines went with their
  // codes; a red card's row now says it (the cockpit's 'clearer copy' words, P2d1 review S1).
  'scholarship.actionCentre.item.offer_unreadable.desc': FULL,
  'scholarship.actionCentre.item.results_slip_unreadable.desc': FULL,
  'scholarship.actionCentre.item.higher_results_unreadable.desc': FULL,
  'documentsTab.slip.action.reuploadWhole': FULL,
}

const load = (loc: string) =>
  JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'messages', `${loc}.json`), 'utf-8'))
const get = (msgs: any, key: string): string => key.split('.').reduce((o, k) => o[k], msgs)

describe('unreadable texts offer a photo or scan of the printed document', () => {
  it('pins the English text for one key of each version', () => {
    const en = load('en')
    expect(get(en, 'scholarship.actionCentre.item.offer_unreadable.desc')).toBe(
      'The scan was unclear. Please upload a clearer copy. ' +
        'You can also upload a clear photo or scan of the printed document.',
    )
    expect(get(en, 'documentsTab.consentBlocker.income_document_unreadable')).toBe(
      "We couldn't read one of your income documents — please re-upload a clearer photo in the Documents step. " +
        'You can also upload a scan of the printed document.',
    )
  })

  for (const loc of ['en', 'ms', 'ta']) {
    it(`${loc}: each of the 5 texts ends with its sentence, once`, () => {
      const msgs = load(loc)
      for (const [key, version] of Object.entries(KEYS)) {
        const text = get(msgs, key)
        expect(text.endsWith(' ' + version[loc])).toBe(true)
        expect(text.split(version[loc])).toHaveLength(2)
      }
    })
  }

  it('the scan-only version goes only where the English already asks for a photo', () => {
    const en = load('en')
    for (const [key, version] of Object.entries(KEYS)) {
      const head = get(en, key).slice(0, -(version.en.length + 1))
      expect(/photo/i.test(head)).toBe(version === SCAN)
    }
  })
})
