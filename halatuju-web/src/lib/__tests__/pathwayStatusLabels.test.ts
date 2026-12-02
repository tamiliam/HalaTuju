/**
 * TD-804: every pathway status the offer-letter checklist can draw has a label in en, ms and ta, so a raw
 * key never shows (the status `uncertain` had none in en).
 */
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

// The statuses `OfferLetterChecklist` draws through `scholarship.docs.pathwayCheck.status.<s>`
// (`not_printed` is drawn as the IC field name, not a status label).
const STATUSES = ['match', 'partial', 'mismatch', 'unreadable', 'uncertain', 'pending']
const labels = (m: unknown) => (m as { scholarship: { docs: { pathwayCheck: { status: Record<string, string> } } } })
  .scholarship.docs.pathwayCheck.status

test.each([['en', en], ['ms', ms], ['ta', ta]])('%s labels every pathway status', (_n, m) => {
  for (const s of STATUSES) {
    expect(typeof labels(m)[s]).toBe('string')
    expect(labels(m)[s].trim().length).toBeGreaterThan(0)
  }
})
