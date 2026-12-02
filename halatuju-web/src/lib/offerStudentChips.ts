/**
 * Chip S7 (1 Dec 2026): the line a student reads under an amber / red offer letter chip. Chip S9 B2: the web
 * fallback rules that used to work the chips out here are deleted; the card draws only the chips the server
 * serves (`doc_chips_student._offer_checklist`).
 */
import type { DocChipData } from '@/lib/docChips'

const O = 'scholarship.docs.offerCheck.'

/** The i18n key for the line under an amber / red offer chip. */
export function offerActionKey(c: DocChipData): string {
  const a = c.student_action
  if (a === 'fix_entry') return `${O}action.${c.key === 'icNo' ? 'fixIc' : 'fixName'}`
  return `${O}action.${a === 'add_doc' ? 'addDoc' : a === 'we_check' ? 'weCheck' : 'reupload'}`
}

/**
 * Finish 5: the ONE list of the offer chip keys the student card knows, by kind. The card draws only served
 * chips whose key is here (it never draws what it does not know); `offerChipKeys.test.ts` fails when the
 * server's catalog (`chip_words.json`, family offer_letter) has a student key that is not listed here, or
 * this list has one the server no longer sends.
 */
export const OFFER_CHIP_KEYS = {
  fact: ['type', 'name', 'icNo', 'pathway', 'reportingDate'],
  plain: ['programme', 'institution', 'issuer', 'date', 'address'],
  note: ['genuineness'],
} as const

const KNOWN: ReadonlySet<string> = new Set(Object.values(OFFER_CHIP_KEYS).flat())

/** The served chips the offer card knows how to draw, in the order served. */
export const knownOfferChips = (chips: DocChipData[]): DocChipData[] => chips.filter((c) => KNOWN.has(c.key))
