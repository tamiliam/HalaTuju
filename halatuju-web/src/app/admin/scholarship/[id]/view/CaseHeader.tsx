'use client'

/**
 * THE CASE HEADER (mockup v4): the nav row (Back, Previous / Next) and, under it, the header card with
 * the name line (name, identity tick, status, rejection chip, Record button) and the facts line
 * (`HeaderFacts`). The nav row is outside the card (TD-960). The banners are `HeaderBanners`; the page
 * mounts the banners first, then this header.
 *
 * ⚠ ON A PHONE THE HEADER IS COMPACT (TD-963, owner 8 Dec 2026: "Not to take half the screen"): the
 * name row, ONE row of tags (status, rejection, partner), three short fact rows, then the Record
 * button. Keep it no taller than the board's header card (about 230 px at 390 wide) when you add to it.
 *
 * Previous / Next walk the page of the Applications list this case was opened from — the ONE list-nav
 * record every list uses (TD-477); ← / → step too, never while typing or in a dialog.
 */
import Link from 'next/link'
import VerifiedTick from '@/components/VerifiedTick'
import { statusLabelKey, statusTone, displayStatus, rejectionChip } from '@/lib/applicationStatus'
import type { AdminScholarshipDetail } from '@/lib/admin-api'
import { PHONE_PILL_SM } from '@/lib/phonePill'   // pills on a phone (Mobile M8)
import { SCHOLARSHIP_LIST_NAV, useListNav } from '@/lib/listNav'
import { useListSteps } from '@/lib/useListSteps'

import { HeaderFacts, PartnerChip } from './HeaderFacts'
import { HeaderIcon } from './HeaderIcons'
import type { T, Vtip } from './shared'

const STEP = 'rounded px-2 py-1 font-medium max-md:inline-flex max-md:min-h-11 max-md:min-w-11 max-md:items-center max-md:justify-center'

export function CaseHeader({ app, t, vtip, canWrite }: {
  app: AdminScholarshipDetail
  t: T
  vtip: Vtip
  canWrite: boolean
}) {
  const nav = useListNav(SCHOLARSHIP_LIST_NAV, app.id)
  useListSteps(nav, (to) => `/admin/scholarship/${to}`)
  const prevId = nav?.prevId ?? null
  const nextId = nav?.nextId ?? null
  const status = displayStatus(app)
  const chip = rejectionChip(app)
  const prev = t('admin.scholarship.prev')
  const next = t('admin.scholarship.next')
  return (
    <div>
      {/* TD-960 (mockup v4): the nav row sits ABOVE the header card, not inside it. On a phone the
          header is not a card, so the row keeps the same place and spacing as before. */}
      <div data-testid="case-nav-row" className="flex items-center justify-between max-md:pt-4 md:mb-3">
        {/* ⚠ NO `?programme=` HERE, on purpose (TD-296). Applications is the all-gifts list — a
            reviewer's only door — and naming this applicant's gift would narrow it on the way
            back: the F2 defect by another road. A bare link returns the person's OWN choice. */}
        <Link href="/admin/scholarship"
          className="text-xs text-ground-400 hover:text-ground-600 max-md:inline-flex max-md:min-h-11 max-md:min-w-11 max-md:items-center max-md:text-sm max-md:text-ground-600">
          ‹ <span className="max-md:hidden">{t('admin.scholarship.back')}</span><span className="md:hidden">{t('admin.scholarship.header.backShort')}</span>
        </Link>
        {nav && (prevId != null || nextId != null) && (
          <div className="flex items-center gap-1 text-xs max-md:text-sm" data-testid="cockpit-prev-next">
            {prevId != null ? (
              <Link href={`/admin/scholarship/${prevId}`} aria-label={prev} className={`${STEP} text-ground-600 hover:bg-ground-100`}>
                <HeaderIcon name="chevronLeft" className="h-4 w-4 md:hidden" /><span className="max-md:hidden">‹ {prev}</span>
              </Link>
            ) : (
              <span role="link" aria-disabled="true" aria-label={prev} className={`${STEP} text-ground-300`}>
                <HeaderIcon name="chevronLeft" className="h-4 w-4 md:hidden" /><span className="max-md:hidden">‹ {prev}</span>
              </span>
            )}
            <span className="px-1 text-ground-500" data-testid="cockpit-position">
              {t('admin.requests.detail.position', { n: String(nav.index + 1), m: String(nav.total) })}
            </span>
            {nextId != null ? (
              <Link href={`/admin/scholarship/${nextId}`} aria-label={next} className={`${STEP} text-ground-600 hover:bg-ground-100`}>
                <span className="max-md:hidden">{next} ›</span><HeaderIcon name="chevronRight" className="h-4 w-4 md:hidden" />
              </Link>
            ) : (
              <span role="link" aria-disabled="true" aria-label={next} className={`${STEP} text-ground-300`}>
                <span className="max-md:hidden">{next} ›</span><HeaderIcon name="chevronRight" className="h-4 w-4 md:hidden" />
              </span>
            )}
          </div>
        )}
      </div>
      <header className="border-b border-ground-100 pb-4 pt-1.5 md:rounded-2xl md:border md:border-ground-200 md:bg-ground-0 md:p-5 md:shadow-sm">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div className="min-w-0">
          {/* TD-963 (owner 8 Dec, board "Phone (390)"): on a phone the name takes its own row, and the
              tags (status, rejection, partner) sit in ONE row under it. Desktop: one line, as before. */}
          <div data-testid="case-name-row" className="flex flex-wrap items-center gap-x-3 gap-y-2 max-md:gap-x-2 max-md:gap-y-3">
            <h1 className="break-words text-xl font-bold tracking-tight text-ground-900 max-md:basis-full sm:text-2xl">
              {app.name || '—'}{vtip('name') && <VerifiedTick label={vtip('name')!} />}
            </h1>
            {/* Status chip — a super-reopened decision shows "Reopened" (overrides accepted/rejected). */}
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${statusTone(status)} ${PHONE_PILL_SM}`}>
              {t(statusLabelKey(status))}
            </span>
            {/* Owner 2026-11-23: ONE second chip — where a rejected case was turned down, or "state"
                on a case failing its intake's "Born in" rule. Served (`rejection_chip`). */}
            {chip && (
              <span data-testid="rejection-chip" className={`rounded-full bg-critical-100 px-2.5 py-0.5 text-xs font-semibold text-critical-700 ${PHONE_PILL_SM}`}>
                {t(chip)}
              </span>
            )}
            {/* The partner tag on a phone only; the desktop one stays in the facts line (HeaderFacts). */}
            <PartnerChip app={app} t={t} phone />
          </div>
          <HeaderFacts app={app} t={t} vtip={vtip} />
        </div>
        {/* Primary action — scrolls to the Record Verdict panel. Not shown once 'interviewed' (awaiting QC):
            the verdict is submitted, the panel is read-only. Full width on a phone, last in the card. */}
        {canWrite && ['shortlisted', 'profile_complete', 'interviewing'].includes(app.status) && (
          <button type="button"
            onClick={() => document.getElementById('record-verdict-panel')?.scrollIntoView({ behavior: 'smooth' })}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-fill px-3 py-1.5 text-xs font-semibold text-brand-fill-ink shadow-sm hover:bg-brand-fill-hover max-md:min-h-11 max-md:w-full max-md:text-sm md:shrink-0"
          >
            <HeaderIcon name="pencil" />
            {t('admin.scholarship.recordVerdict.title')}
          </button>
        )}
      </div>
      </header>
    </div>
  )
}
