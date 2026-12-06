'use client'

/**
 * THE FACTS LINE OF THE CASE HEADER: NRIC, place of birth, partner, then Submitted · Applied ·
 * Assigned reviewer, each an icon that names itself on tap or hover (`IconFact`). Post-recommendation
 * the dates are the lifecycle's text steps (via `headerTimeline`), as the old header showed them.
 * Bucket and qualification are not carried over.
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

export function HeaderFacts({ app, t, vtip }: { app: AdminScholarshipDetail; t: T; vtip: Vtip }) {
  // The partner chip: THIS application's source and its SERVED name (sources Sprint C).
  const refOrg = app.source
  const refNames = refOrg ? { [refOrg.code]: refOrg.name } : undefined
  const refTag = referralAcronym(app.referral_source, refNames?.[app.referral_source ?? ''])
  const refName = referralLabel(app.referral_source, t, refNames)
  // Owner 2026-11-23: the state's served name alone, pass or fail. No state on the IC (abroad / unknown /
  // unreadable): the served line.
  const born = app.birth_state?.name || app.birth_state?.label || ''
  // A case closed before it was funded keeps the default line (TD-352).
  const timeline = headerTimeline({ ...app, status: stageStatus(app, 'active_at') })
  return (
    <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-ground-500 md:flex md:flex-wrap md:items-center md:gap-x-5">
      <span className="max-md:col-span-2">
        <IconFact icon="card" label={t('admin.scholarship.header.nric')}>
          <span className="font-mono text-ground-700">{formatNric(app.nric || '') || '—'}</span>
          {vtip('nric') && <VerifiedTick label={vtip('nric')!} />}
        </IconFact>
      </span>
      {born && (
        <IconFact icon="pin" label={t('admin.scholarship.header.born')} testId="birth-state">{born}</IconFact>
      )}
      {refTag && (
        // The hover title is the partner's FULL name, as the old header showed it (pinned by view.referral).
        <span title={refName} data-testid="partner-chip"
          className={`rounded-full border border-ground-200 px-2 py-0.5 font-medium text-ground-600 ${PHONE_PILL_SM}`}>
          {refTag}
          {/* The full name is TEXT on a phone (TD-480): a `title` is hover-only, and a phone has no hover. */}
          {refName && refName !== refTag && <span className="md:hidden"> · {refName}</span>}
        </span>
      )}
      {timeline ? timeline.map((step) => (
        <span key={step.labelKey}>
          {t(`admin.scholarship.statuses.${step.labelKey}`)}{' '}
          <span className="text-ground-700">{step.at ? formatDate(step.at) : '—'}</span>
        </span>
      )) : (<>
        {app.submitted_at && (
          <IconFact icon="send" label={t('admin.scholarship.submitted')}>{formatDate(app.submitted_at)}</IconFact>
        )}
        {app.profile_completed_at && (
          <IconFact icon="calendar" label={t('admin.scholarship.applied')}>{formatDate(app.profile_completed_at)}</IconFact>
        )}
      </>)}
      <IconFact icon="person" label={t('admin.scholarship.header.assignedTo')}>
        <span className="text-ground-700">{app.assigned_to_name || '—'}</span>
      </IconFact>
    </div>
  )
}
