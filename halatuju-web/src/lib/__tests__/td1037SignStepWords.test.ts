/**
 * TD-1037: the sign step's "try later" line (a parent IC our service left half-read) must also say the
 * IC can be sent again, so a student whose 72 hours of second reads ended is not left waiting. The
 * sentence is the one the Documents blocker already carries; both keys (scholarship.consent.blocker and documentsTab.consentBlocker) must hold it in all languages.
 */
import en from '../../messages/en.json'
import ms from '../../messages/ms.json'
import ta from '../../messages/ta.json'

type Tree = {
  scholarship: { consent: { blocker: { ic_service_down: string } } }
  documentsTab: { consentBlocker: { ic_service_down: string } }
}
const SEND_AGAIN: Record<string, RegExp> = {
  en: /send that IC again in the Documents step/,
  ms: /menghantar IC itu sekali lagi dalam langkah Dokumen/,
  ta: /ஆவணங்கள் படிநிலையில் அந்த அடையாள அட்டையை \(IC\) மீண்டும் அனுப்பவும்/,
}

describe('TD-1037 sign step ic_service_down words', () => {
  it.each([['en', en], ['ms', ms], ['ta', ta]] as [string, unknown][])(
    '%s says the IC can be sent again in both places',
    (lang, tree) => {
      const t = tree as Tree
      for (const line of [t.scholarship.consent.blocker.ic_service_down, t.documentsTab.consentBlocker.ic_service_down]) {
        expect(line).toMatch(SEND_AGAIN[lang])
      }
    })
})
