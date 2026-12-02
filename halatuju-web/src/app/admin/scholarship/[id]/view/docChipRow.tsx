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
import { incomePlainChips, plain } from '@/lib/incomeChecks'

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
    reason: f.reason ?? '', kind: f.kind ?? 'fact', ...(f.kind === 'plain' ? { value: f.value } : {}),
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
      student_action: 'none', reason: d.doc_type === 'offer_letter' && typeof hit[4] === 'string' ? hit[4] : '',
      kind: 'year', value: hit[3] })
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
  return c.kind === 'plain' && (c.key === 'statementDate' || c.key === 'cgpa' || c.key === 'reportingDate') ? t(`admin.scholarship.docsDrawer.fact.${c.key}`) : null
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
