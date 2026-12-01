'use client'

/**
 * The case list's "Assigned" cell, shared by the phone rows and the desktop table. F1 / I-13 (owner
 * option A, 2026-11-21): the list holds NO picker. One line of plain text from one function
 * (`AssignedCell`); every assign and reassign happens on the case page.
 */
import { useT } from '@/lib/i18n'
import { SPECIFIC_CALL_LANGS } from '@/lib/assignOptions'

/** The short language word: "English", "B. Malaysia", "Tamil" (all three short, owner 2026-12-02;
 *  "Prefers ..." is gone). Nothing when the student named no single language ('mixed' / unset). */
const LANG_NOTE_KEY: Record<string, string> = { en: 'langEn', ms: 'langMs', ta: 'langTa' }

export function AssignLangNote({ lang, className }: { lang: string; className: string }) {
  const { t } = useT()
  if (!SPECIFIC_CALL_LANGS.has(lang) || !LANG_NOTE_KEY[lang]) return null
  return <p className={className}>{t(`admin.scholarship.assignedCell.${LANG_NOTE_KEY[lang]}`)}</p>
}

/** The short "Mon d" date ("Dec 4"): the month word from the programme overview's month names, the
 *  day by hand, so the order never depends on the browser's locale. '' for anything unreadable. */
function shortDate(value: string, t: (k: string, v?: Record<string, string>) => string): string {
  const m = value.match(/^(\d{4})-(\d{2})-(\d{2})/)
  const d = m ? null : new Date(value)
  const month = m ? Number(m[2]) : d && !Number.isNaN(d.getTime()) ? d.getMonth() + 1 : 0
  const day = m ? Number(m[3]) : d && !Number.isNaN(d.getTime()) ? d.getDate() : 0
  if (!month || !day) return ''
  return t('admin.scholarship.assignedCell.readyOn', {
    month: t(`admin.programmeOverview.months.${month}`), day: String(day),
  })
}

export type AssignedCellRow = {
  status: string
  assigned_to_name: string | null
  assigned_to_id: number | null
  call_language: string
  ready_for_assignment?: boolean
  ready_on?: string | null
}

/** The "Assigned" cell, from one function: the holder's name at any stage; at Awaiting review with
 *  nobody, "Ready" (+ the language's short word, e.g. "Tamil") when ready, or "Not ready yet" (+ the short date, "Dec 4")
 *  inside the 5-day window; "—" for any other stage with nobody. */
export function AssignedCell({ row, className, noteClassName }: { row: AssignedCellRow; className: string; noteClassName: string }) {
  const { t } = useT()
  const held = row.assigned_to_name || (row.assigned_to_id != null ? String(row.assigned_to_id) : '')
  if (held) return <p className={className} data-assigned-plain>{held}</p>
  if (row.status !== 'profile_complete') return <p className={className} data-assigned-plain>—</p>
  if (row.ready_for_assignment === false) {
    return (
      <div data-assigned-plain>
        <p className={className}>{t('admin.scholarship.assignedCell.notReady')}</p>
        {row.ready_on && <p className={noteClassName} data-assign-ready-on>{shortDate(row.ready_on, t)}</p>}
      </div>
    )
  }
  return (
    <div data-assigned-plain>
      <p className={className}>{t('admin.scholarship.assignedCell.ready')}</p>
      <AssignLangNote lang={row.call_language} className={noteClassName} />
    </div>
  )
}
