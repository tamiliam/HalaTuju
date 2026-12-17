/**
 * THE REASON WORDS for the Checks panel, per document type (chip Sprints 2 to 7): chip key + served reason
 * -> i18n key, so a raw engine word is never shown.
 *
 * WHY its own module (chip S7 bundle trim, 2 Dec 2026): only the Checks panel reads these tables, and the panel
 * lives in the viewer's lazy chunk. They sat in `docChipRow.tsx` with the drawer's row code, so every visit to
 * `/admin/scholarship/[id]` paid for words that only an opened document shows. Import this only from the panel.
 */
import { INCOME_DOC_TYPES } from '@/lib/incomeChecks'
import { ACADEMIC_DOC_TYPES } from '@/lib/docCategory'

/** FIXED reason words per chip key + served reason code -> i18n key, so a raw engine word is never
 *  shown. Chip Sprint 2 fills the bill words (owner 2026-11-28); the family sprints add theirs. */
const R = 'admin.scholarship.docsDrawer.reason.'
export const REASON_WORDS: Record<string, string> = {
  'type.not_water_bill': `${R}notWaterBill`,
  'type.not_electricity_bill': `${R}notElectricityBill`,
  'type.suspect': `${R}typeSuspect`,
  'address.mismatch': `${R}billAddressMismatch`,
  'address.unconfirmed': `${R}billAddressUnchecked`,
  'address.unreadable': `${R}billAddressUnchecked`,
  'address.not_found': `${R}billAddressUnchecked`,
  'date.ageing': `${R}billDateAgeing`,
  'date.stale': `${R}billDateStale`,
  'date.unknown': `${R}billDateUnknown`,
}

/** Officer reason words for the income chips, keyed `<chip key>.<served reason>` (owner lines). */
export const INCOME_REASON_WORDS: Record<string, string> = {
  'type.not_salary_slip': `${R}incomeNotSalarySlip`,
  'type.not_epf': `${R}incomeNotEpf`,
  'name.mismatch': `${R}incomeNameMismatch`,
  ...Object.fromEntries(['check', 'check_near', 'check_name', 'check_one', 'check_both', 'close']
    .map((w) => [`name.${w}`, `${R}incomeNameNear`])),
  'ic_no.mismatch': `${R}incomeIcMismatch`,
  ...Object.fromEntries(['check', 'check_near', 'check_one', 'check_both']
    .map((w) => [`ic_no.${w}`, `${R}incomeIcNear`])),
  'ic_no.unreadable': `${R}incomeIcUnreadable`,
  'ic_no.wrong_doc': `${R}incomeIcUnreadable`,
  'amount.figure_refused': `${R}incomeAmountMisread`,
  'contribution.figure_refused': `${R}incomeAmountMisread`,
  'date.older': `${R}incomeDateOlder`,
  'date.unknown': `${R}incomeDateUnknown`,
  'date.future': `${R}incomeDateFuture`,   // TD-806
  'evidence.unread': `${R}incomeEvidenceUnread`,
  // request #90: the v1.2 card chips
  'date.stale': `${R}incomeDateTooOld`,
  'type.unapproved': `${R}incomeUnapproved`,
  'type.unreadable': `${R}acadUnreadable`,
  'type.not_income_support_doc': `${R}incomeNotSupportDoc`,
  'name.unreadable': `${R}acadUnreadable`,
  'withinLimit.over_limit': `${R}incomeOverLimit`,
}

/** Officer reason words for the STR chips (chip Sprint 4, owner lines). The server serves only match /
 *  mismatch / no_ref / not_read for the STR Name and IC No, so there are no "near" words here. */
export const STR_REASON_WORDS: Record<string, string> = {
  'type.not_str': `${R}strNotStr`,
  'recipient.mismatch': `${R}strNameMismatch`,
  'ic_no.mismatch': `${R}strIcMismatch`,
  'status.unreadable': `${R}strStatusUnreadable`,
  'status.not_approved': `${R}strNotApproved`,
  'status.wrong_type': `${R}strWrongType`,
  'status.rejected': `${R}strRejected`,
  'current.unconfirmed': `${R}strYearUnconfirmed`,
  'current.stale': `${R}strYearStale`,
  'current.future': `${R}strYearFuture`,
  'current.unreadable': `${R}strYearUnreadable`,
  // A brother's or sister's STR (the Income card's own red chip; a parent's STR has no Relationship chip).
  'relationship.mismatch': `${R}strOfSibling`,
}

/** Officer reason words for the four academic documents (chip Sprint 5 Phase C), keyed `<chip key>.<served
 *  reason>`. The content words are shared (the chip label already names the field); a content chip capped
 *  by a wrong-type Type chip carries the cap word, so it reads "Not checked: wrong document". */
const NOT_TYPE: Record<string, string> = { not_results_slip: 'NotSlip', not_higher_results: 'NotHigher',
  not_semester_result: 'NotSemester', not_school_leaving_cert: 'NotLeaving' }
export const ACADEMIC_REASON_WORDS: Record<string, string> = {
  ...Object.fromEntries(['name', 'subjects', 'results', 'kind', 'cgpa', 'ic_no', 'school', 'behaviour'].flatMap((k) => [
    ...['mismatch', 'partial', 'unreadable', 'uncertain', 'pending'].map((w) => [`${k}.${w}`, `${R}acad${w[0].toUpperCase()}${w.slice(1)}`]),
    ...Object.keys(NOT_TYPE).map((w) => [`${k}.${w}`, `${R}acadCapped`])])),
  ...Object.fromEntries(Object.entries(NOT_TYPE).map(([w, v]) => [`type.${w}`, `${R}acad${v}`])),
  'type.higher_kind': `${R}acadHigherKind`,
  'type.final_owed': `${R}acadFinalOwed`,
  'type.suspect': `${R}acadSuspect`,
  'kind.different': `${R}acadKindDifferent`,
  'kind.spm': `${R}acadKindSpm`,
  'kind.kind_unknown': `${R}acadKindUnknown`,
  'kind.kind_undeclared': `${R}acadKindUndeclared`,
  'cgpa.unknown_label': `${R}acadCgpaLabel`,
  // Semester method (study 3.5), officer only: why a semester result's name / IC / CGPA / institution is blank.
  'name.not_on_page': `${R}acadNotOnPage`,
  'ic_no.not_on_page': `${R}acadNotOnPage`,
  'ic_no.not_printed': `${R}acadIcNotPrinted`,
  'cgpa.not_printed': `${R}acadCgpaNotPrinted`,
  // Review r4 to r6: a CGPA that may not be the latest semester's (read off page 1 of a file of more pages,
  // or off the later pages of a file longer than the pages the reader was shown) is amber, officer only.
  'cgpa.check_latest': `${R}acadCgpaCheckLatest`,
  'institution.not_shown': `${R}acadInstNotShown`,
  'institution.untied': `${R}acadInstUntied`,
  'institution.unreadable': `${R}acadUnreadable`,
  'behaviour.bad': `${R}acadBehaviourBad`,
  'behaviour.concern': `${R}acadBehaviourConcern`,
  'behaviour.unclassified': `${R}acadBehaviourUnclassified`,
}

/** Officer reason words for the birth certificate and the guardianship letter (chip S6), keyed `<chip key>.<served
 *  reason>`. The chip label names the field, so a word never repeats it. A name chip capped by a wrong-type
 *  Type chip carries the cap word; nothing read = amber "could not be read" on every name chip. */
const REL_KEYS = ['child', 'mother', 'father', 'guardian', 'ward', 'relationship']
const REL_WORDS: [string, string][] = [['mismatch', 'relMismatch'], ['check', 'relCheckNumber'], ['check_near', 'relCheckNear'],
  ['check_name', 'relCheckName'], ['check_both', 'relCheckBoth'], ['check_one', 'relCheckOne'],
  ['partial', 'acadPartial'], ['close', 'acadPartial'], ['uncertain', 'acadUncertain'], ['pending', 'acadPending'],
  ['unreadable', 'acadUnreadable'], ['not_birth_certificate', 'acadCapped'], ['not_guardianship_letter', 'acadCapped']]
export const REL_REASON_WORDS: Record<string, string> = {
  ...Object.fromEntries(REL_KEYS.flatMap((k) => REL_WORDS.map(([w, v]) => [`${k}.${w}`, `${R}${v}`]))),
  'type.not_birth_certificate': `${R}relNotBc`,
  'type.not_guardianship_letter': `${R}relNotGuardianship`,
  'type.unreadable': `${R}acadUnreadable`,
  // request #90: the earner's Relationship chip
  'relationship.cannot_verify': `${R}incomeCannotVerify`,
  'relationship.no_father': `${R}relNoFather`,
  'type.suspect': `${R}acadSuspect`,
  // legacy Type words an older payload may still carry
  'type.wrong_type': `${R}relNotBc`,
  'type.not_an_ic': `${R}relNotBc`,
  'type.low_confidence': `${R}acadSuspect`,
}

/** Officer reason words for the offer letter (chip S7), keyed `<chip key>.<served reason>`. Only an amber or red
 *  chip shows one; the IC No of an issuer that prints none (grey) has no reason. */
export const OFFER_REASON_WORDS: Record<string, string> = {
  'type.not_offer_letter': `${R}offerNotOffer`,
  'type.suspect': `${R}offerSuspect`,
  'name.mismatch': `${R}offerNameMismatch`,
  'name.partial': `${R}offerNameNear`,
  'name.uncertain': `${R}offerNameNear`,
  'name.unreadable': `${R}offerNameUnreadable`,
  'ic_no.mismatch': `${R}offerIcMismatch`,
  'ic_no.unreadable': `${R}offerIcUnreadable`,
  'ic_no.pending': `${R}offerIcNoProfile`,      // owner s7a (2 Dec): a read letter, no IC on the profile = amber
  'pathway.mismatch': `${R}offerPathwayMismatch`,
  'pathway.switched': `${R}offerPathwaySwitched`,
  'reportingDate.not_shown': `${R}offerDateNotShown`,
}

/** Officer reason words for the identity cards (chip Doc 7), keyed `<chip key>.<served reason>`. Your own IC's
 *  Name and IC No are compared with the application; the earner's IC (parent_ic) with their income document, so
 *  a clash says so. A chip capped by a red Type (not an IC) carries the cap word. No name or number is ever in a
 *  word: those are in the Checks panel's identity rows only. */
const ID_NEAR = ['partial', 'close', 'uncertain', 'check', 'check_near', 'check_name', 'check_one', 'check_both']
const ID_COMMON: Record<string, string> = {
  'type.not_ic': `${R}icNotIc`,
  'type.not_parent_ic': `${R}icNotIc`,
  'type.suspect': `${R}typeSuspect`,
  ...Object.fromEntries(['name', 'ic_no'].flatMap((k) => [
    ...ID_NEAR.map((w) => [`${k}.${w}`, `${R}acadPartial`]),
    [`${k}.unreadable`, `${R}acadUnreadable`], [`${k}.not_readable`, `${R}acadUnreadable`],
    [`${k}.pending`, `${R}acadPending`], [`${k}.not_ic`, `${R}acadCapped`], [`${k}.not_parent_ic`, `${R}acadCapped`]])),
}
export const IC_REASON_WORDS: Record<string, string> = {
  ...ID_COMMON,
  'name.mismatch': `${R}acadMismatch`,
  'ic_no.mismatch': `${R}acadMismatch`,
}
export const PARENT_IC_REASON_WORDS: Record<string, string> = {
  ...ID_COMMON,
  'name.mismatch': `${R}icProofMismatch`,
  'ic_no.mismatch': `${R}icProofMismatch`,
  'name.wrong_card': `${R}icWrongCard`,
  'ic_no.wrong_card': `${R}icWrongCard`,
  // the Relationship chip (unchanged by Doc 7) reads the family name against the student's
  'relationship.mismatch': `${R}relMismatch`,
  ...Object.fromEntries(ID_NEAR.map((w) => [`relationship.${w}`, `${R}acadPartial`])),
  'relationship.pending': `${R}acadPending`,   // review r1: an amber Relationship chip always has a reason line
}

/** The few GREY chips that say something, keyed `<chip key>.<served reason>`, in the grey line colour. TD-1458 (owner,
 *  request #1219, 17 Dec 2026): a bill in another person's name is fine, so its Name chip is grey and neutral and
 *  says "In another person's name" (the student sees the same words under the same grey chip). */
export const GREY_WORDS: Record<string, string> = {
  'name.unrelated': `${R}billOtherName`,
}

/** Request #90: why a GREEN chip is not a clean match, by served reason (the panel says it inside `noteGreen`). */
export const NOTE_WORDS: Record<string, string> = {
  close: `${R}acadPartial`,
  likely_genuine: `${R}typeLikelyGenuine`,
}

/** The reason words for one document: an income document's (or the STR's) words win over the shared
 *  ones (its Name, IC No and Date say something different from a bill's). Chip Sprints 3 and 4. */
export function reasonWordsFor(docType: string | undefined): Record<string, string> {
  if (docType === 'offer_letter') return { ...REASON_WORDS, ...OFFER_REASON_WORDS }
  if (docType === 'ic') return { ...REASON_WORDS, ...IC_REASON_WORDS }
  if (docType === 'parent_ic') return { ...REASON_WORDS, ...PARENT_IC_REASON_WORDS }
  if (docType === 'str') return { ...REASON_WORDS, ...STR_REASON_WORDS }
  if (docType === 'birth_certificate' || docType === 'guardianship_letter') return { ...REASON_WORDS, ...REL_REASON_WORDS }
  if (docType && ACADEMIC_DOC_TYPES.includes(docType)) return { ...REASON_WORDS, ...ACADEMIC_REASON_WORDS }
  return docType && INCOME_DOC_TYPES.includes(docType) ? { ...REASON_WORDS, ...INCOME_REASON_WORDS } : REASON_WORDS
}

/** Request #90 (14 Dec 2026): what a RED chip says, when it is not the plain table word. Words only; the drawer's list
 *  rows never show a reason (owner rule), and amber, grey and green chips keep their words above. Keyed like the
 *  tables: `<chip key>.<served reason>`, per document type, applied to a red chip only. */
const ACAD_RED: Record<string, string> = {
  'name.mismatch': `${R}acadNameMismatch`,
  [`${'subjects'}.mismatch`]: `${R}subjectsMismatchPlain`, // built, not written whole: `subjects` is also a message namespace, and the i18n scan reads a whole literal as a key
  'results.mismatch': `${R}gradesMismatchPlain`,
  'cgpa.mismatch': `${R}cgpaMismatchPlain`,
  'school.mismatch': `${R}acadSchoolMismatch`,
  'ic_no.mismatch': `${R}acadIcNoMismatch`,
}
const REL_RED: Record<string, string> = {
  'child.mismatch': `${R}relMismatchChild`,
  'mother.mismatch': `${R}relMismatchMother`,
  'father.mismatch': `${R}relMismatchFather`,
  'guardian.mismatch': `${R}relMismatchGuardian`,
  'ward.mismatch': `${R}relMismatchWard`,
  'relationship.mismatch': `${R}relMismatchPaper`,
  'relationship.not_found': `${R}relNotFound`,
}
/** TD-1053 (owner t1, 15 Dec 2026): a birth certificate the system refused says so plainly, not "Not a birth
 *  certificate" (it may be a cropped photo or another person's certificate). The guardianship letter keeps REL_RED. */
const BC_RED: Record<string, string> = {
  ...REL_RED,
  ...Object.fromEntries(['not_birth_certificate', 'wrong_type', 'not_an_ic'].map((w) => [`type.${w}`, `${R}relBcRefused`])),
}
const INCOME_RED: Record<string, string> = {
  'name.not_found': `${R}notFound`,
  'ic_no.not_found': `${R}notFound`,
  'withinLimit.unreadable': `${R}incomeLimitUnreadable`,
  'withinLimit.uncertain': `${R}incomeLimitUncertain`,
}
const RED_WORDS_BY_DOC: Record<string, Record<string, string>> = {
  results_slip: ACAD_RED, higher_results: ACAD_RED, semester_result: ACAD_RED, school_leaving_cert: ACAD_RED,
  ic: { 'name.mismatch': `${R}icNameMismatch`, 'ic_no.mismatch': `${R}icNoMismatch` },
  parent_ic: { 'relationship.mismatch': `${R}icFamilyMismatch`, 'relationship.unreadable': `${R}acadUnreadable`,
    'relationship.cannot_verify': `${R}incomeCannotVerify`,
    'name.unreadable': `${R}icNameUnreadable`, 'ic_no.unreadable': `${R}icNoUnreadable` },
  salary_slip: INCOME_RED, epf: INCOME_RED, income_support_doc: INCOME_RED,
  birth_certificate: BC_RED, guardianship_letter: REL_RED,
}

/** A results or CGPA chip is red under the Academic card's colours when the document breaks the gift's results rule,
 *  and then keeps the engine's own reason (match, partial, not_compared ...); only a mismatch or an unreadable one has
 *  its own words. One sentence for both chips: the card cannot say which of the two broke the rule. */
const RULE_KEYS = ['results', 'cgpa']
const RULE_WORD = `${R}ruleResult`
const RESULTS_DOCS = ['results_slip', 'higher_results']
/** `not_*` words that are not "this is the wrong document" (a comparison not made, a value not read or not found). */
const NOT_WRONG_DOC = ['not_compared', 'not_spm', 'not_readable', 'not_found']
const TYPE_NOT: Record<string, string> = { not_stpm_result: 'typeNotStpm', not_matric_result: 'typeNotMatric',
  not_document: 'typeNotDocument', not_official_copy: 'typeNotOfficial' }

/** The word of a RED chip from the tables and the structure of the served reason; undefined when neither has one.
 *  A red Type `not_<doc>` says what is wrong with the document; any other chip capped by it says "Not checked:
 *  wrong document" (the cap carries the Type's reason). `typeRed` = the document's Type chip is red (when known):
 *  a red Results or CGPA chip with the Type not red is the results rule, never "wrong document". */
export function structuredRedWord(docType: string | undefined, key: string, reason: string, typeRed?: boolean): string | undefined {
  const own = (docType && RED_WORDS_BY_DOC[docType]) || {}
  if (docType && RESULTS_DOCS.includes(docType) && RULE_KEYS.includes(key) && reason !== 'mismatch' && reason !== 'unreadable'
    && reason !== 'higher_kind') {
    const capped = reason.startsWith('not_') && !NOT_WRONG_DOC.includes(reason) && typeRed !== false
    return capped ? `${R}acadCapped` : RULE_WORD
  }
  const w = own[`${key}.${reason}`] ?? reasonWordsFor(docType)[`${key}.${reason}`]
  if (w) return w
  if (reason.startsWith('not_') && !NOT_WRONG_DOC.includes(reason)) {
    if (key !== 'type' && key !== 'wrongType') return `${R}acadCapped`
    return `${R}${TYPE_NOT[reason] ?? 'typeNotRight'}`
  }
  if (reason === 'rule_not_met') return key === 'pathway' ? `${R}rulePathway` : undefined
  return undefined
}

/** The last resort, so a red chip is never bare: what the red chip's reason says, else a plain pointer. */
export function lastResortWord(reason: string): string {
  if (reason === 'unreadable' || reason === 'not_readable') return `${R}acadUnreadable`
  if (reason === 'not_found') return `${R}notFound`
  return `${R}redGeneric`
}

/** The i18n key of the reason line under a chip, or undefined for none. A red chip always has one. Amber chips use
 *  the tables as before; a grey chip has a line only from `GREY_WORDS`; green chips have none (a green one's note is
 *  `NOTE_WORDS`). */
export function reasonKeyFor(docType: string | undefined, key: string, state: string, reason: string | undefined, typeRed?: boolean): string | undefined {
  const why = reason ?? ''
  if (state === 'red') return structuredRedWord(docType, key, why, typeRed) ?? lastResortWord(why)
  if (state === 'grey') return GREY_WORDS[`${key}.${why}`]
  return state === 'amber' ? reasonWordsFor(docType)[`${key}.${why}`] : undefined
}
