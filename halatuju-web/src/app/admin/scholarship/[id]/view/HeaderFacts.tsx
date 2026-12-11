'use client'

/**
 * THE FACTS LINE OF THE CASE HEADER: NRIC, place of birth, partner, then Submitted · Applied ·
 * Assigned reviewer, each an icon that names itself on tap or hover (`IconFact`). Post-recommendation
 * the dates are the lifecycle's text steps (via `headerTimeline`), as the old header showed them.
 * Bucket and qualification are not carried over.
 *
 * ⚠ ON A PHONE THE FACTS ARE A COMPACT 2-COLUMN GRID (TD-963, owner 8 Dec 2026, board "Phone (390)"):
 * NRIC on a full row, then Born beside the reviewer, then the dates. The order comes from CSS
 * (`max-md:order-1` on the dates), so the desktop line and the DOM keep their order. Rows are 10 px
 * apart and one line of text high. The partner chip is not in the phone grid: `CaseHeader` shows it
 * beside the status chip. A fact with no value gets no cell, so it adds no empty row.
 */
import VerifiedTick from '@/components/VerifiedTick'
import { formatNric, referralAcronym } from '@/lib/scholarship'
import { referralLabel } from '@/lib/referralSources'
import { headerTimeline } from '@/lib/officerCockpit'
import { stageStatus } from '@/lib/closeOffer'
import { formatDate } from '@/lib/formatDate'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { PHONE_PILL_SM } from '@/lib/phonePill'   // pills on a phone (Mobile M8)

import { IconFact } from './IconFact'
import type { T, Vtip } from './shared'

/** The dates go after the reviewer on a phone (TD-963): Born | Reviewer, then Submitted | Applied. */
const AFTER_ON_PHONE = 'max-md:order-1'

/**
 * The partner chip: THIS application's source and its SERVED name (sources Sprint C). Two places, one
 * shown at a time. Desktop: in the facts line, the short tag, with the full name as the hover title
 * (pinned by view.referral). Phone (`phone`): beside the status chip under the name, and the full name
 * is TEXT (TD-480: a `title` is hover-only, and a phone has no hover).
 */
export function PartnerChip({ app, t, phone = false }: { app: AdminScholarshipDetail; t: T; phone?: boolean }) {
  const refOrg = app.source
  const refNames = refOrg ? { [refOrg.code]: refOrg.name } : undefined
  const refTag = referralAcronym(app.referral_source, refNames?.[app.referral_source ?? ''])
  const refName = referralLabel(app.referral_source, t, refNames)
  if (!refTag) return null
  const box = `rounded-full border border-ground-200 px-2 py-0.5 font-medium text-ground-600 ${PHONE_PILL_SM}`
  if (phone) {
    return <span data-testid="partner-chip-phone" className={`${box} text-xs md:hidden`}>{refName || refTag}</span>
  }
  return <span title={refName} data-testid="partner-chip" className={`${box} max-md:hidden`}>{refTag}</span>
}

export function HeaderFacts({ app, t, vtip }: { app: AdminScholarshipDetail; t: T; vtip: Vtip }) {
  // Owner 2026-11-23: the state's served name alone, pass or fail. No state on the IC (abroad / unknown /
  // unreadable): the served line.
  const born = app.birth_state?.name || app.birth_state?.label || ''
  // A case closed before it was funded keeps the default line (TD-352).
  const timeline = headerTimeline({ ...app, status: stageStatus(app, 'active_at') })
  return (
    <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2.5 text-xs text-ground-500 max-md:text-[13px] max-md:leading-[18px] md:flex md:flex-wrap md:items-center md:gap-x-5 md:gap-y-1">
      {/* `max-md:flex`: as an inline box the mono NRIC made this row 21.5 px high on a phone; as a flex
          item it is one line high (measured at 390 wide, TD-963). */}
      <span className="max-md:col-span-2 max-md:flex">
        <IconFact icon="card" label={t('admin.scholarship.header.nric')}>
          <span className="font-mono text-ground-700">{formatNric(app.nric || '') || '—'}</span>
          {vtip('nric') && <VerifiedTick label={vtip('nric')!} />}
        </IconFact>
      </span>
      {born && (
        <IconFact icon="pin" label={t('admin.scholarship.header.born')} testId="birth-state">{born}</IconFact>
      )}
      <PartnerChip app={app} t={t} />
      {timeline ? timeline.map((step) => (
        <span key={step.labelKey} className={AFTER_ON_PHONE}>
          {t(`admin.scholarship.statuses.${step.labelKey}`)}{' '}
          <span className="text-ground-700">{step.at ? formatDate(step.at) : '—'}</span>
        </span>
      )) : (<>
        {app.submitted_at && (
          <IconFact icon="send" label={t('admin.scholarship.submitted')} className={AFTER_ON_PHONE}>{formatDate(app.submitted_at)}</IconFact>
        )}
        {app.profile_completed_at && (
          <IconFact icon="calendar" label={t('admin.scholarship.applied')} className={AFTER_ON_PHONE}>{formatDate(app.profile_completed_at)}</IconFact>
        )}
      </>)}
      <IconFact icon="person" label={t('admin.scholarship.header.assignedTo')}>
        <span className="text-ground-700">{app.assigned_to_name || '—'}</span>
      </IconFact>
    </div>
  )
}
