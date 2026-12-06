'use client'

/**
 * THE BANNERS OF THE CASE HEADER: the decision-mail strip (TD-358) and the two cool-off strips (#13/#14),
 * moved whole from `CockpitHeader` (that file is untouched until the new header is mounted).
 *
 * TD-358: the student has not been emailed her decision (no address, or the send keeps failing). An
 * officer must tell her another way; nothing else on the case says so. Admin-only.
 * Cool-off: a decision recorded but held silently, so it can be cancelled/held in the window. Each button
 * only for its served flag (POST-AWARD-CUT): a held pre-award decline stays the assignee's and QC's; an
 * awarded case is the Scholars key holder's, not the reviewer's.
 */
import { formatDate } from '@/lib/formatDate'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

import type { T } from './shared'

export function HeaderBanners({
  app, t, busy, canWrite, canCancelDecline, doCancelDecline, doHoldAward,
}: {
  app: AdminScholarshipDetail
  t: T
  busy: string
  canWrite: boolean
  /** Served `can_cancel_decline`: the cancel-decline door's own rule (owner 17 Nov). */
  canCancelDecline: boolean
  doCancelDecline: () => void
  doHoldAward: () => void
}) {
  return (<>
    {app.decision_mail && (
      <div role="status" data-testid="decision-mail-banner"
        className="mb-4 rounded-lg border border-critical-200 bg-critical-50 px-4 py-3 text-sm text-critical-700">
        {t(app.decision_mail === 'no_address' ? 'admin.scholarship.untold.noAddress' : 'admin.scholarship.untold.unsent')}
      </div>
    )}
    {app.decline_due_at && (
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-caution-200 bg-caution-50 px-4 py-3">
        <p className="text-sm text-caution-800">
          ⏳ {t('admin.scholarship.cooloff.declineScheduled')}{' '}
          <strong>{formatDate(app.decline_due_at)}</strong>.{' '}
          {t('admin.scholarship.cooloff.silentNote')}
        </p>
        {canCancelDecline && (
          <button onClick={doCancelDecline} disabled={busy === 'cooloff'}
            className="whitespace-nowrap rounded-lg border border-caution-300 bg-ground-0 px-3 py-1.5 text-sm font-medium text-caution-800 hover:bg-caution-100 disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
            {busy === 'cooloff' ? '…' : t('admin.scholarship.cooloff.cancelDecline')}
          </button>
        )}
      </div>
    )}
    {app.award_due_at && (
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-caution-200 bg-caution-50 px-4 py-3">
        <p className="text-sm text-caution-800">
          ⏳ {t('admin.scholarship.cooloff.awardScheduled')}{' '}
          <strong>{formatDate(app.award_due_at)}</strong>.{' '}
          {t('admin.scholarship.cooloff.silentNote')}
        </p>
        {canWrite && (
          <button onClick={doHoldAward} disabled={busy === 'cooloff'}
            className="whitespace-nowrap rounded-lg border border-caution-300 bg-ground-0 px-3 py-1.5 text-sm font-medium text-caution-800 hover:bg-caution-100 disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
            {busy === 'cooloff' ? '…' : t('admin.scholarship.cooloff.holdAward')}
          </button>
        )}
      </div>
    )}
  </>)
}
