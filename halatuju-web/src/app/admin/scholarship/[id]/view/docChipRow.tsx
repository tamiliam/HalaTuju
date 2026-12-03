'use client'

/**
 * THE DRAWER'S CHIP LINE, PILL AND READ TIME (reasons live in the Checks panel only) — drawn from what the API serves.
 *
 * A payload with no `chips` (an old cache, a server that has not shipped) keeps today's drawing as a
 * FALLBACK: `documentFacts` / `documentPill` and the year rule below. The fallback is deleted in
 * Sprint 9. Colours come from `@/lib/docChips` only.
 */
import { useT } from '@/lib/i18n'
import { documentFacts, documentPill } from '@/lib/officerCockpit'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { formatReadTime, type ChipPillWord, type ChipState, type DocChipData } from '@/lib/docChips'
import { DocChip } from '@/components/DocChip'
import { INCOME_DOC_TYPES, incomePlainChips, plain } from '@/lib/incomeChecks'

import type { T } from './shared'

const FACT_STATE: Record<string, ChipState> = { verified: 'green', partial: 'amber', not: 'red', unknown: 'grey' }
const YEAR_STATE: Record<string, ChipState> = { current: 'green', off: 'amber' }

export const ACADEMIC_DOC_TYPES = ['results_slip', 'higher_results', 'semester_result', 'school_leaving_cert']

/** True when the served chips are the drawing. An academic document's served list counts even when empty
 *  (chip Sprint 5: a deferred read serves no chips and the 'unread' pill; the old rules would not agree). */
function servedChips(d: AdminApplicantDocument): d is AdminApplicantDocument & { chips: DocChipData[] } {
  return !!d.chips?.length || (!!d.chips && ACADEMIC_DOC_TYPES.includes(d.doc_type))
}

/** The chips to draw: the served ones, or today's functions when the payload has none. */
export function drawerChips(d: AdminApplicantDocument): DocChipData[] {
  if (servedChips(d)) return d.chips
  const out: DocChipData[] = documentFacts(d).map((f) => ({
    key: f.key, status: f.status, state: FACT_STATE[f.status] ?? 'grey', student_action: 'none',
    reason: '', kind: 'fact',
  }))
  const y: [string, string, string, string | undefined, string | undefined][] = [
    ['results_slip', 'examYear', 'academic', d.academic_check?.exam_year, d.academic_check?.exam_year_status],
    ['higher_results', 'stpmExamYear', 'higher', d.higher_check?.exam_year, d.higher_check?.exam_year_status],
    ['offer_letter', 'intakeYear', 'pathway', d.pathway_check?.intake_year, d.pathway_check?.intake_year_status],
  ]
  // Chip Sprint 2: a bill's amount is a plain value after its chips (none when the type is wrong).
  const amount = typeof d.utility_check?.monthly_bill === 'string' ? d.utility_check.monthly_bill.trim() : ''
  const wrongType = out.some((c) => c.key === 'type' && c.state === 'red')
  if ((d.doc_type === 'water_bill' || d.doc_type === 'electricity_bill') && amount && !wrongType) out.push(plain('amount', amount))
  // Chip Sprint 3: an income document's amount / contribution / EPF statement date are plain values.
  out.push(...incomePlainChips(d, wrongType))
  const hit = y.find((r) => r[0] === d.doc_type && r[3])
  if (hit) {
    out.push({ key: hit[1], status: 'unknown', state: (typeof hit[4] === 'string' && YEAR_STATE[hit[4]]) || 'grey',
      student_action: 'none', reason: '', kind: 'year', value: hit[3] })
  }
  return out
}

/** The pill to draw: the served one, or today's function (which has no Problem) as a fallback.
 *  An empty served chip list means the server's chip code failed (it serves `[]` and 'unread'), so
 *  the pill falls back with the chips. */
export function drawerPill(d: AdminApplicantDocument): ChipPillWord {
  if (servedChips(d) && d.chip_pill) return d.chip_pill
  // Fallback: the pill follows the chips the row draws, so a red fact chip reads Problem.
  if (drawerChips(d).some((c) => c.kind === 'fact' && c.state === 'red')) return 'problem'
  return documentPill(d)
}

export function chipText(c: DocChipData, t: T): string {
  if (c.kind === 'plain') {
    const v = String(c.value ?? '')
    return (c.key === 'amount' || c.key === 'contribution') && !/^rm/i.test(v) ? `RM ${v}` : v
  }
  return c.kind === 'year'
    ? t(`admin.scholarship.docsDrawer.${c.key}`, { year: String(c.value ?? '') })
    : t(`admin.scholarship.docsDrawer.fact.${c.key}`)
}

/** The field name a plain chip needs because its value alone says nothing (the EPF statement date, the
 *  semester CGPA), else null. The drawer hides it (screen readers only); the Checks panel shows it. */
export function chipFieldName(c: DocChipData, t: T): string | null {
  return c.kind === 'plain' && (c.key === 'statementDate' || c.key === 'cgpa' || c.key === 'institution') ? t(`admin.scholarship.docsDrawer.fact.${c.key}`) : null
}

export function ChipLine({ chips, t }: { chips: DocChipData[]; t: T }) {
  if (chips.length === 0) return null
  return (
    <p className="mt-1 flex flex-wrap items-center gap-1.5" data-chip-line>
      {chips.map((c, i) => {
        const field = chipFieldName(c, t)
        return (
          <DocChip key={`${c.key}-${i}`} state={c.state} plain={c.kind === 'plain'}>
            {field ? <span className="sr-only">{field}: </span> : null}
            {chipText(c, t)}
          </DocChip>
        )
      })}
    </p>
  )
}

/** FIXED reason words per chip key + served reason code -> i18n key, so a raw engine word is never
 *  shown. Chip Sprint 2 fills the bill words (owner 2026-11-28); the family sprints add theirs. */
const R = 'admin.scholarship.docsDrawer.reason.'
export const REASON_WORDS: Record<string, string> = {
  'type.not_water_bill': `${R}notWaterBill`,
  'type.not_electricity_bill': `${R}notElectricityBill`,
  'name.unrelated': `${R}billOtherName`,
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
  'evidence.unread': `${R}incomeEvidenceUnread`,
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
const REL_KEYS = ['child', 'mother', 'father', 'guardian', 'ward']
const REL_WORDS: [string, string][] = [['mismatch', 'relMismatch'], ['check', 'relCheckNumber'], ['check_near', 'relCheckNear'],
  ['check_name', 'relCheckName'], ['check_both', 'relCheckBoth'], ['check_one', 'relCheckOne'],
  ['partial', 'acadPartial'], ['close', 'acadPartial'], ['uncertain', 'acadUncertain'], ['pending', 'acadPending'],
  ['unreadable', 'acadUnreadable'], ['not_birth_certificate', 'acadCapped']]
export const REL_REASON_WORDS: Record<string, string> = {
  ...Object.fromEntries(REL_KEYS.flatMap((k) => REL_WORDS.map(([w, v]) => [`${k}.${w}`, `${R}${v}`]))),
  'type.not_birth_certificate': `${R}relNotBc`,
  'type.suspect': `${R}acadSuspect`,
  // legacy Type words an older payload may still carry
  'type.wrong_type': `${R}relNotBc`,
  'type.not_an_ic': `${R}relNotBc`,
  'type.low_confidence': `${R}acadSuspect`,
}

/** The reason words for one document: an income document's (or the STR's) words win over the shared
 *  ones (its Name, IC No and Date say something different from a bill's). Chip Sprints 3 and 4. */
export function reasonWordsFor(docType: string | undefined): Record<string, string> {
  if (docType === 'str') return { ...REASON_WORDS, ...STR_REASON_WORDS }
  if (docType === 'birth_certificate' || docType === 'guardianship_letter') return { ...REASON_WORDS, ...REL_REASON_WORDS }
  if (docType && ACADEMIC_DOC_TYPES.includes(docType)) return { ...REASON_WORDS, ...ACADEMIC_REASON_WORDS }
  return docType && INCOME_DOC_TYPES.includes(docType) ? { ...REASON_WORDS, ...INCOME_REASON_WORDS } : REASON_WORDS
}

/** The active language for dates. `useT` throws outside the provider (a bare render in a unit test);
 *  the app always has it. */
function useDateLocale(): string | undefined {
  try {
    return useT().locale
  } catch {
    return undefined
  }
}

/** True when `ReadTime` will draw something: "not read yet" (null) or a time that parses. */
export function readTimeShows(readAt: string | null | undefined): boolean {
  return readAt === null || (readAt !== undefined && formatReadTime(readAt) !== '')
}

/** "read 25 Nov, 09:12"; "not read yet" ONLY when `read_at` is null. Nothing when it is undefined
 *  (an old payload) or does not parse. */
export function ReadTime({ readAt, t, now, locale }: {
  readAt: string | null | undefined; t: T; now?: Date; locale?: string
}) {
  const active = useDateLocale()
  if (readAt === undefined) return null
  const when = formatReadTime(readAt, { now, locale: locale ?? active })
  if (readAt !== null && !when) return null
  return (
    <span className="whitespace-nowrap text-ground-400" data-read-at>
      {when ? t('admin.scholarship.docsDrawer.readAt', { date: when }) : t('admin.scholarship.docsDrawer.readAtNone')}
    </span>
  )
}

/** The grey speech-bubble with a count. Hidden unless the document has AI warnings (TD-817: the row's count; the text is read in the Checks panel). */
export function NotesIcon({ count, t }: { count: number | undefined; t: T }) {
  if (!count || count < 1) return null
  return (
    <span role="img" className="inline-flex cursor-help items-center gap-0.5 text-[10px] text-ground-400" data-notes-icon
      title={t('admin.scholarship.docsDrawer.notesHint', { count: String(count) })}
      aria-label={t('admin.scholarship.docsDrawer.notesHint', { count: String(count) })}>
      <svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
        <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
      </svg>
      {count}
    </span>
  )
}
