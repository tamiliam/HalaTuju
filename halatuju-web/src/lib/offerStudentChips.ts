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
