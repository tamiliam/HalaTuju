'use client'

/**
 * The Scholars list's rows (S6e part 1b-list): the desktop table and the phone's hairline rows.
 *
 * Admin: 1 Scholar, 2 Year, 3 Course and institution, 4 Status, 5 Results, 6 Next due, 7 Mentor.
 * Mentor: 1, 2, 3, 5, 6 and "Last met" in place of Mentor. ⚠ WHICH COLUMNS COME FROM THE SERVED DATA: Status
 * is drawn only when the row carries a `status` (the server leaves it off a mentor's rows) and Mentor only
 * for a reader who sees mentors; nothing here names a role. THE WHOLE ROW OPENS THE FILE — no buttons in rows.
 * ⚠ NO STANDING IS JUDGED HERE: `standing` is drawn as served; "Overdue" is the server's `not_submitted`.
 */
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import type { KeyboardEvent } from 'react'

import SortHeader from '@/components/admin/SortHeader'
import TableFrame, { TH } from '@/components/admin/TableFrame'
import { useT } from '@/lib/i18n'
import { STANDING_TONE, SUBSTATE_TONE } from '@/lib/scholars'
import { daysLate, dmy, monthYear, type SortKey } from '@/lib/scholarsList'
import type { ScholarListRow } from '@/lib/admin-api'
import type { SortDir } from '@/lib/tableView'

interface Props {
  rows: ScholarListRow[]
  /** The Mentor column (the viewer sees mentors and is not reading as a mentor). */
  showMentor: boolean
  /** "Last met" instead of Mentor (reading as a mentor). */
  showLastMet: boolean
  sort: { key: SortKey; dir: SortDir }
  onSort: (key: SortKey) => void
  loading: boolean
  emptyText: string
}

const href = (id: number) => `/admin/scholars/${id}`

export default function ScholarsTable({ rows, showMentor, showLastMet, sort, onSort, loading, emptyText }: Props) {
  const { t } = useT()
  const router = useRouter()
  const showStatus = rows.some((r) => r.status !== undefined)
  const open = (id: number) => router.push(href(id))
  const onKey = (e: KeyboardEvent, id: number) => { if (e.key === 'Enter') open(id) }

  const resultCell = (r: ScholarListRow) => (
    <>
      <span className="tabular-nums text-ground-900">{r.latest_result?.cgpa ?? '—'}</span>{' '}
      {r.standing === 'not_submitted' ? (
        <span className="rounded-full bg-critical-100 px-2 py-0.5 text-xs font-medium text-critical-700" data-testid="overdue-pill">
          {t('admin.scholars.list.overdueDays', { count: String(daysLate(r.next_due)) })}
        </span>
      ) : (
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STANDING_TONE[r.standing]}`}>
          {t(`admin.scholars.standing.${r.standing}`)}
        </span>
      )}
    </>
  )
  const yearText = (r: ScholarListRow) => r.year
    ? `${t('admin.scholars.list.yearN', { n: String(r.year.number) })} · ${t('admin.scholars.list.since', { month: monthYear(r.year.since) })}`
    : '—'
  const statusPill = (r: ScholarListRow) => r.status === undefined ? null : (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
      r.status === 'closed' ? 'bg-ground-100 text-ground-600' : SUBSTATE_TONE[r.maintenance_substate!]}`}>
      {r.status === 'closed' ? t('admin.scholars.closed') : t(`admin.maintenance.substate.${r.maintenance_substate}`)}
    </span>
  )
  const chips = (r: ScholarListRow) => (
    <>
      {r.asked_for_help && (
        <span className="ml-1.5 whitespace-nowrap rounded-full bg-caution-50 px-2 py-0.5 text-[11px] font-medium text-caution-800" data-testid="asked-for-help">
          {t('admin.scholars.askedForHelp')}
        </span>
      )}
      {r.mentor_concerned && (
        <span className="ml-1.5 whitespace-nowrap rounded-full bg-critical-50 px-2 py-0.5 text-[11px] font-medium text-critical-700" data-testid="mentor-concerned">
          {t('admin.scholars.mentorConcerned')}
        </span>
      )}
    </>
  )

  return (
    <>
      {/* PHONE: hairline rows, the whole row the link. */}
      <ul className="divide-y divide-ground-200 border-y border-ground-200 md:hidden" data-testid="scholar-cards">
        {rows.map((r) => (
          <li key={r.id}>
            <Link href={href(r.id)} className="block py-3">
              <div className="flex items-start justify-between gap-3">
                <span className="text-sm font-semibold text-primary-600">{r.name || '—'}{chips(r)}</span>
                {statusPill(r)}
              </div>
              <p className="mt-0.5 text-xs text-ground-600">{[r.course, r.institution].filter(Boolean).join(' · ') || '—'}</p>
              <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ground-600">
                <span>{yearText(r)}</span>
                <span>{resultCell(r)}</span>
                {r.next_due && <span>{t('admin.scholars.col.nextDue')} {dmy(r.next_due)}</span>}
                {showMentor && <span>{t('admin.scholars.col.mentor')} {r.mentor || '—'}</span>}
                {showLastMet && <span>{t('admin.scholars.list.col.lastMet')} {dmy(r.last_met) || '—'}</span>}
              </p>
            </Link>
          </li>
        ))}
      </ul>

      <TableFrame className="hidden md:block" minWidth={1000} label={t('admin.scholars.title')}>
        <table className="w-full text-sm">
          <thead className="border-b bg-ground-50">
            <tr>
              <SortHeader col="name" label={t('admin.scholars.list.col.scholar')} sort={sort} onSort={onSort} />
              <SortHeader col="year" label={t('admin.scholars.list.col.year')} sort={sort} onSort={onSort} />
              <th className={TH}>{t('admin.scholars.col.course')}</th>
              {/* S6e 1c (e): the Status sort is the server's (`sort=status`); a mentor's rows carry no status. */}
              {showStatus && <SortHeader col="status" label={t('admin.scholars.col.status')} sort={sort} onSort={onSort} />}
              <SortHeader col="cgpa" label={t('admin.scholars.list.col.results')} sort={sort} onSort={onSort} />
              <SortHeader col="due" label={t('admin.scholars.col.nextDue')} sort={sort} onSort={onSort} />
              {showMentor && <th className={TH}>{t('admin.scholars.col.mentor')}</th>}
              {showLastMet && <SortHeader col="met" label={t('admin.scholars.list.col.lastMet')} sort={sort} onSort={onSort} />}
            </tr>
          </thead>
          <tbody className="divide-y divide-ground-100">
            {rows.map((r) => (
              <tr key={r.id} tabIndex={0} onClick={() => open(r.id)} onKeyDown={(e) => onKey(e, r.id)}
                className="cursor-pointer hover:bg-primary-50/40" data-testid="scholar-row">
                <td className="px-4 py-3">
                  <Link href={href(r.id)} onClick={(e) => e.stopPropagation()}
                    className="font-medium text-primary-600 hover:underline">{r.name || '—'}</Link>
                  {chips(r)}
                  <div className="text-xs text-ground-500">#{r.id}</div>
                </td>
                <td className="px-4 py-3 text-ground-700" data-testid="year-cell">{yearText(r)}</td>
                <td className="px-4 py-3 text-ground-700">
                  {r.course || '—'}
                  {r.institution && <div className="text-xs text-ground-500">{r.institution}</div>}
                </td>
                {showStatus && <td className="px-4 py-3">{statusPill(r)}</td>}
                <td className="px-4 py-3">{resultCell(r)}</td>
                <td className="px-4 py-3 text-ground-600" data-testid="next-due">{dmy(r.next_due) || '—'}</td>
                {showMentor && (
                  <td className={`px-4 py-3 ${r.mentor ? 'text-ground-700' : 'text-ground-500'}`} data-testid="mentor-cell">{r.mentor || '—'}</td>
                )}
                {showLastMet && <td className="px-4 py-3 text-ground-600" data-testid="last-met">{dmy(r.last_met) || '—'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && rows.length === 0 && (
          <p className="px-4 py-10 text-center text-sm text-ground-500" data-testid="scholars-empty">{emptyText}</p>
        )}
        {loading && rows.length === 0 && <p className="px-4 py-10 text-center text-sm text-ground-400">{t('common.loading')}</p>}
      </TableFrame>
    </>
  )
}
