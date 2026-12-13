'use client'
// S6e part 1b-file: the scholar file's strong header (plan 3a, section 3). Every pill, fact and button is drawn
// from what the SERVER served (a key present, a served offer), never from a role name: a mentor's payload has no
// `status`, no `money` and an all-off `controls`, so their header has no status pill, no View application and no
// Change status; `mentor_view` (served) gives them "Log a meeting".

import Link from 'next/link'
import { PHONE_CARD_XL } from '@/lib/phoneConsole'
import { useT } from '@/lib/i18n'
import { formatDate } from '@/lib/formatDate'
import { statusLabelKey, statusTone } from '@/lib/applicationStatus'
import { STANDING_TONE, SUBSTATE_TONE } from '@/lib/scholars'
import { SCHOLARS_LIST_NAV, useListNav } from '@/lib/listNav'
import { useListSteps } from '@/lib/useListSteps'
import type { ScholarFile } from '@/lib/admin-api'

const K = 'admin.scholars.file'
const PILL = 'rounded-full px-2.5 py-0.5 text-xs font-medium'
const LINK = 'inline-flex min-h-11 items-center text-sm text-primary-600 hover:text-primary-800'
const STEP = 'inline-flex min-h-11 items-center px-2 text-sm font-medium text-primary-600 '
  + 'hover:text-primary-800 disabled:cursor-not-allowed disabled:text-ground-300'
const BTN = 'inline-flex h-10 items-center justify-center rounded-lg px-4 text-sm max-md:h-11 max-md:w-full'
const SECONDARY = `${BTN} border border-ground-300 bg-ground-0 text-ground-700 hover:bg-ground-50`

/** "‹ Back to scholars · Previous · 4 of 65 · Next" — the list's own record (`listNav`), as the Applications
 *  list carries it into the application page. "4 of 65" is the place in the WHOLE list when the list wrote its
 *  `offset` and `listTotal`, else the place on the page it came from. Previous / Next walk that page's ids.
 *  No record (a direct link): the back link only. */
function FileListNav({ id }: { id: number }) {
  const { t } = useT()
  const nav = useListNav(SCHOLARS_LIST_NAV, id)
  const { prevRef, nextRef, go } = useListSteps(nav, (to) => `/admin/scholars/${to}`)
  if (!nav) return <Link href="/admin/scholars" className={LINK}>‹ {t(`${K}.backToScholars`)}</Link>
  return (
    <nav aria-label={t(`${K}.listNav`)} className="flex flex-wrap items-center justify-between gap-x-4">
      <Link href={nav.backHref} data-list-nav="back" className={LINK}>‹ {t(`${K}.backToScholars`)}</Link>
      <div className="flex items-center gap-1">
        <button ref={prevRef} type="button" data-list-nav="prev" className={STEP}
          disabled={nav.prevId === null} onClick={() => go('prev', nav.prevId)}>‹ {t('admin.previous')}</button>
        <span className="text-sm text-ground-500" data-list-nav="position">
          {t(`${K}.position`, { n: String(nav.overallPosition ?? nav.index + 1), m: String(nav.listTotal ?? nav.total) })}
        </span>
        <button ref={nextRef} type="button" data-list-nav="next" className={STEP}
          disabled={nav.nextId === null} onClick={() => go('next', nav.nextId)}>{t('admin.next')} ›</button>
      </div>
    </nav>
  )
}

/** What the scholar asked help with, in words ('' when nothing was named). */
export function helpWords(file: ScholarFile, t: (k: string) => string) {
  const help = file.asked_for_help
  return help ? [help.university && t('admin.scholars.mentoring.help.university'),
    help.scholarship && t('admin.scholars.mentoring.help.scholarship')].filter(Boolean)
    .join(t('admin.scholars.mentoring.help.and')) : ''
}

export default function ScholarFileHeader({ file, showApplication, onChangeStatus, onLogMeeting }: {
  file: ScholarFile
  /** The viewer may open the Applications page (the served page keys). */
  showApplication: boolean
  /** Set only when the served `controls` offer something. */
  onChangeStatus?: () => void
  /** Set only for the scholar's mentor (`mentor_view`, served). */
  onLogMeeting?: () => void
}) {
  const { t } = useT()
  const help = file.asked_for_help
  const helpWhat = helpWords(file, t)
  const concerned = file.mentor_concerned === true
  const result = file.latest_result
  const fundedSince = file.vircle_activated_at || file.awarded_at
  const facts = [
    file.gift?.name,
    file.course,
    file.institution,
    file.intake && t(`${K}.intake`, { year: String(file.intake) }),
    fundedSince && t(`${K}.fundedSince`, { date: formatDate(fundedSince) }),
    result?.cgpa && t(`${K}.latestCgpa`, { cgpa: result.cgpa }),
    'mentor' in file && (file.mentor ? t(`${K}.mentorIs`, { name: file.mentor.name }) : t(`${K}.noMentor`)),
    file.next_due && t(`${K}.resultsDue`, { date: formatDate(file.next_due) }),
    file.last_met !== undefined && (file.last_met ? t(`${K}.lastMet`, { date: formatDate(file.last_met) })
      : t(`${K}.notMetYet`)),
    file.next_meeting_due && t(`${K}.nextMeetingDue`, { date: formatDate(file.next_meeting_due) }),
  ].filter(Boolean) as string[]

  return (
    <div className="mb-4">
      <FileListNav id={file.id} />
      <header className={`${PHONE_CARD_XL} mt-2 flex flex-wrap items-start justify-between gap-4`} data-testid="file-header">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold text-ground-900">
            {file.name || '—'} <span className="text-base font-normal text-ground-500">#{file.id}</span>
          </h1>
          <div className="mt-2 flex flex-wrap gap-2">
            {file.status && (
              <span className={`${PILL} ${statusTone(file.status)}`} data-testid="file-status">{t(statusLabelKey(file.status))}</span>
            )}
            {file.status && file.status !== 'closed' && file.maintenance_substate && (
              <span className={`${PILL} ${SUBSTATE_TONE[file.maintenance_substate]}`} data-testid="file-substate">
                {t(`admin.maintenance.substate.${file.maintenance_substate}`)}
              </span>
            )}
            {file.standing && (
              <span className={`${PILL} ${STANDING_TONE[file.standing]}`}>{t(`admin.scholars.standing.${file.standing}`)}</span>
            )}
            {(helpWhat || help?.flagged) && (
              <span className={`${PILL} bg-caution-50 text-caution-800`} data-testid="file-asked-for-help">
                {helpWhat ? t('admin.scholars.mentoring.help.chip', { what: helpWhat }) : t('admin.scholars.mentoring.help.flaggedChip')}
              </span>
            )}
            {concerned && <span className={`${PILL} bg-critical-50 text-critical-700`} data-testid="file-concerned">{t(`${K}.mentorConcerned`)}</span>}
          </div>
          {facts.length > 0 && <p className="mt-2 text-sm text-ground-600" data-testid="file-facts">{facts.join(' · ')}</p>}
          {(file.phone || file.email) && (
            <p className="mt-2 flex flex-wrap gap-x-4 text-sm" data-testid="file-contact">
              {file.phone && <a href={`tel:${file.phone}`} className={LINK}>{t(`${K}.call`, { phone: file.phone })}</a>}
              {file.email && <a href={`mailto:${file.email}`} className={LINK}>{t(`${K}.email`, { email: file.email })}</a>}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2 max-md:w-full">
          {showApplication && (
            <Link href={`/admin/scholarship/${file.id}`} className={SECONDARY}>{t(`${K}.viewApplication`)}</Link>
          )}
          {onChangeStatus && (
            <button type="button" className={SECONDARY} onClick={onChangeStatus}>{t(`${K}.changeStatus`)}</button>
          )}
          {onLogMeeting && (
            <button type="button" onClick={onLogMeeting}
              className={`${BTN} bg-primary-600 font-medium text-ground-0 hover:bg-primary-700`}>{t(`${K}.logMeeting`)}</button>
          )}
        </div>
      </header>
    </div>
  )
}
