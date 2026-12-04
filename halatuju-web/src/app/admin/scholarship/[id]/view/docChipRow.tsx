'use client'

/**
 * THE DRAWER'S CHIP LINE, PILL AND READ TIME (reasons live in the Checks panel only) — drawn from what the API serves.
 *
 * The server always serves `chips` and `chip_pill` (on an error: [] and 'unread'), so there is no
 * client-side fallback any more (chip Sprint 9). Colours come from `@/lib/docChips` only.
 */
import { useT } from '@/lib/i18n'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import { formatReadTime, type ChipPillWord, type DocChipData } from '@/lib/docChips'
import { DocChip } from '@/components/DocChip'

import type { T } from './shared'

export const ACADEMIC_DOC_TYPES = ['results_slip', 'higher_results', 'semester_result', 'school_leaving_cert']

/** What a document with no served chip pill shows: a grey "Unread" pill and no chips.
 *  owner pick s9b = a; flip here. */
export const NO_CHIPS_PILL: ChipPillWord = 'unread'

/** The chips to draw: the served ones, none when the payload has none. */
export function drawerChips(d: AdminApplicantDocument): DocChipData[] {
  return d.chips ?? []
}

/** The pill to draw: the served one, else NO_CHIPS_PILL. */
export function drawerPill(d: AdminApplicantDocument): ChipPillWord {
  return d.chip_pill ?? NO_CHIPS_PILL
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
  return c.kind === 'plain' && (c.key === 'statementDate' || c.key === 'cgpa' || c.key === 'institution' || c.key === 'reportingDate') ? t(`admin.scholarship.docsDrawer.fact.${c.key}`) : null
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
