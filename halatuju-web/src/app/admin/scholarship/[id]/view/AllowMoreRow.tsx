'use client'

/**
 * TD-921 [H] — "Allow more uploads" on a cockpit document row: what the ROW needs.
 *
 *  * `useAllowMoreSlots` fetches the case's upload slots ONCE, and only for who the case detail serves
 *    `can_grant_uploads` to (the route is kept off every other cockpit load).
 *  * `AllowMoreRow` is what the row shows: the limit line, the button, the "N of M extra used" line, the
 *    grant trail.
 *
 * The box the button opens is `AllowMoreDialog.tsx`, a chunk of its own (#90 bundle trim, 12 Dec 2026).
 * ⚠ Nothing here derives a rule: the most in all and what a slot still takes are SERVED (`getAllowMoreSlots`).
 */
import { useCallback, useEffect, useState } from 'react'

import { formatDateTime } from '@/lib/formatDate'
import { getAllowMoreSlots } from '@/lib/admin-api'
import type { AdminApplicantDocument, AllowMoreSlots, UploadSlot } from '@/lib/admin-api'

import type { T } from './shared'

/** The case's upload slots, fetched when `enabled` (the served `can_grant_uploads`). `reload` re-reads them. */
export function useAllowMoreSlots(appId: number, token: string | null | undefined, enabled: boolean) {
  const [data, setData] = useState<AllowMoreSlots | null>(null)
  const reload = useCallback(async () => {
    if (!enabled || !token) return
    try {
      const d = await getAllowMoreSlots(appId, { token })
      if (d && Array.isArray(d.slots)) setData(d)
    } catch { /* the row simply shows no button; the next load tries again */ }
  }, [appId, enabled, token])
  useEffect(() => { void reload() }, [reload])
  return { data: enabled ? data : null, reload }
}

/** The slot a document row belongs to: its type and tagged member, with no request code (a slot an
 *  officer's request opened has its own code, which the row cannot name). */
export function slotForDoc(data: AllowMoreSlots | null, d: AdminApplicantDocument): UploadSlot | null {
  if (!data) return null
  const members = [d.household_member || '', d.resolved_member || ''].filter((m, i, a) => a.indexOf(m) === i)
  for (const m of members) {
    const s = data.slots.find((x) => x.doc_type === d.doc_type && x.household_member === m && x.request_code === '')
    if (s) return s
  }
  return null
}

/** What the row adds under a document at (or past) its limit: the limit line + button, or the open-again line,
 *  the "N of M extra used" line and the trail. Draws nothing for a slot that is neither at its limit nor granted. */
export function AllowMoreRow({ slot, data, t, onAllow }: {
  slot: UploadSlot
  data: AllowMoreSlots
  t: T
  onAllow: () => void
}) {
  const atLimit = slot.allowed_left === 0
  if (!atLimit && slot.granted === 0 && slot.grants.length === 0) return null
  const canAsk = atLimit && slot.granted < data.grant_max_total
  return (
    <div className="mt-1.5 space-y-1" data-testid={`allow-more-${slot.doc_type}`}>
      {atLimit ? (
        <p className="rounded-md bg-caution-50 px-2 py-1 text-xs md:text-[11px] font-medium text-caution-800">
          {t('admin.scholarship.allowMore.limitReached')}
        </p>
      ) : (
        <p className="rounded-md bg-positive-50 px-2 py-1 text-xs md:text-[11px] font-medium text-positive-800">
          {slot.allowed_left === 1 ? t('admin.scholarship.allowMore.openAgainOne') : t('admin.scholarship.allowMore.openAgain', { n: String(slot.allowed_left) })}
        </p>
      )}
      {canAsk && (
        <button type="button" onClick={onAllow}
          className="min-h-11 rounded-lg border border-primary-300 px-3 text-sm font-medium text-primary-700 hover:bg-primary-50 md:min-h-8 md:text-xs">
          {t('admin.scholarship.allowMore.button')}
        </button>
      )}
      {atLimit && !canAsk && (
        <p className="text-xs md:text-[11px] text-ground-500">{t('admin.scholarship.allowMore.noneLeft')}</p>
      )}
      <p className="text-xs md:text-[11px] text-ground-500">
        {t('admin.scholarship.allowMore.given', { granted: String(slot.granted), total: String(data.grant_max_total) })}
      </p>
      {slot.grants.length > 0 && (
        <ul className="space-y-0.5" aria-label={t('admin.scholarship.allowMore.trail')}>
          {slot.grants.map((g, i) => (
            <li key={`${g.when}-${i}`} className="text-xs md:text-[11px] text-ground-600">
              {g.extra === 1 ? t('admin.scholarship.allowMore.trailLineOne', { name: g.by_name })
                : t('admin.scholarship.allowMore.trailLine', { name: g.by_name, n: String(g.extra) })}
              <span className="text-ground-400"> · {formatDateTime(g.when)}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
