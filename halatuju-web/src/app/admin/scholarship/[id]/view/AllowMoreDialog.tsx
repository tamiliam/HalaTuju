'use client'

/**
 * TD-921 [H] — "Allow more uploads" on a cockpit document row.
 *
 *  * `useAllowMoreSlots` fetches the case's upload slots ONCE, and only for who the case detail serves
 *    `can_grant_uploads` to (the route is kept off every other cockpit load).
 *  * `AllowMoreRow` is what the row shows: the limit line with its "Allow more uploads" link, the "N of M extra
 *    used" line, the grant trail. Since TD-NEW-grant-button-closed-case (owner, 12 Dec 2026: "no use showing
 *    them only to deny later") it draws NOTHING for a slot the server serves as not open to a grant
 *    (`grant_open`: a closed case, locked documents).
 *  * `AllowMoreDialog` is the small box: a number, a reason (10 characters or more), the cap line.
 *
 * ⚠ Nothing here derives a rule. The most per grant, the most in all and what a slot still takes are SERVED
 * (`getAllowMoreSlots`); a refusal is shown in plain words by its code, never the raw code.
 */
import { useCallback, useEffect, useState } from 'react'

import Sheet from '@/components/Sheet'
import { formatDateTime } from '@/lib/formatDate'
import { allowMoreUploads, getAllowMoreSlots } from '@/lib/admin-api'
import type { AdminApplicantDocument, AllowMoreSlots, UploadSlot } from '@/lib/admin-api'

import type { T } from './shared'

/** The least a reason may be (the api's own floor, `reason_required`). Said to the person; the api decides. */
export const REASON_MIN = 10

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

/** The number choices: 1..min(most per grant, most in all minus what is already granted). Empty = none left. */
export function pickChoices(data: Pick<AllowMoreSlots, 'grant_max_each' | 'grant_max_total'>, slot: Pick<UploadSlot, 'granted'>): number[] {
  const most = Math.min(data.grant_max_each, data.grant_max_total - slot.granted)
  return Array.from({ length: Math.max(0, most) }, (_, i) => i + 1)
}

const REFUSALS: Record<string, string> = {
  bad_extra: 'badExtra', reason_required: 'reasonRequired', bad_slot: 'badSlot',
  case_closed: 'caseClosed', documents_locked: 'documentsLocked', grant_cap_reached: 'capReached',
}

/** The plain words for a refusal's code; an unknown code (or a dropped connection) gets the general line. */
export function refusalText(e: unknown, t: T): string {
  const err = e as { code?: string; body?: { left?: number } } | null
  const key = REFUSALS[err?.code || '']
  if (key === 'capReached' && typeof err?.body?.left === 'number') {
    return t('admin.scholarship.allowMore.refusal.capReachedLeft', { left: String(err.body.left) })
  }
  return t(`admin.scholarship.allowMore.refusal.${key || 'other'}`)
}

/** What the row adds under a document at (or past) its limit: "Upload limit reached." with an inline "Allow more
 *  uploads" link (or, all extras used, the none-left words), or the open-again line; then the "N of M extra used"
 *  line and the trail. Draws nothing where a grant is not possible now (the served `grant_open`), and nothing
 *  for a slot that is neither at its limit nor granted. */
export function AllowMoreRow({ slot, data, t, label, onAllow }: {
  slot: UploadSlot
  data: AllowMoreSlots
  t: T
  /** The document's own label (the row's title): names the link for a screen reader, one link per document. */
  label: string
  onAllow: () => void
}) {
  if (!slot.grant_open) return null
  const atLimit = slot.allowed_left === 0
  if (!atLimit && slot.granted === 0 && slot.grants.length === 0) return null
  return (
    <div className="mt-1.5 space-y-1" data-testid={`allow-more-${slot.doc_type}`}>
      {atLimit ? (
        <p className="flex flex-wrap items-center gap-x-1 rounded-md bg-caution-50 px-2 text-xs md:text-[11px] font-medium text-caution-800">
          <span className="py-1">{t('admin.scholarship.allowMore.limitReachedShort')}</span>
          {slot.can_grant ? (
            <button type="button" onClick={onAllow} data-testid={`allow-more-link-${slot.doc_type}`}
              aria-label={t('admin.scholarship.allowMore.linkFor', { doc: label })}
              className="inline-flex min-h-11 items-center font-semibold text-primary-700 underline underline-offset-2 hover:text-primary-800 md:min-h-8">
              {t('admin.scholarship.allowMore.button')}
            </button>
          ) : (
            <span className="py-1">{t('admin.scholarship.allowMore.noneLeft')}</span>
          )}
        </p>
      ) : (
        <p className="rounded-md bg-positive-50 px-2 py-1 text-xs md:text-[11px] font-medium text-positive-800">
          {slot.allowed_left === 1 ? t('admin.scholarship.allowMore.openAgainOne') : t('admin.scholarship.allowMore.openAgain', { n: String(slot.allowed_left) })}
        </p>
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

/** The box. `label` names the document ("Father's salary slip"); `onDone` runs after a grant (the row refreshes). */
export function AllowMoreDialog({ appId, token, slot, data, label, t, onClose, onDone }: {
  appId: number
  token: string | null | undefined
  slot: UploadSlot
  data: AllowMoreSlots
  label: string
  t: T
  onClose: () => void
  onDone: () => void
}) {
  const choices = pickChoices(data, slot)
  const [extra, setExtra] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const ready = extra !== null && reason.trim().length >= REASON_MIN
  const submit = async () => {
    if (!ready || busy) return
    setBusy(true); setError('')
    try {
      await allowMoreUploads(appId, {
        doc_type: slot.doc_type, household_member: slot.household_member, request_code: slot.request_code,
        extra: extra as number, reason: reason.trim(),
      }, { token: token || undefined })
      onDone()
    } catch (e) {
      setError(refusalText(e, t))
      setBusy(false)
    }
  }
  const field = 'w-full rounded-lg border border-ground-300 bg-ground-0 px-3 py-2 text-sm text-ground-900'
  return (
    <Sheet open onClose={onClose} busy={busy} size="sm" testId="allow-more-dialog"
      title={t('admin.scholarship.allowMore.title')}
      onSubmit={(e) => { e.preventDefault(); void submit() }}
      footer={<>
        <button type="submit" disabled={!ready || busy}
          className="min-h-12 w-full rounded-xl bg-primary-600 px-4 font-semibold text-white hover:bg-primary-700 disabled:bg-ground-200 disabled:text-ground-500">
          {extra === null ? t('admin.scholarship.allowMore.button')
            : extra === 1 ? t('admin.scholarship.allowMore.confirmOne') : t('admin.scholarship.allowMore.confirm', { n: String(extra) })}
        </button>
        <button type="button" onClick={onClose} disabled={busy}
          className="min-h-12 w-full rounded-xl border border-ground-300 px-4 font-medium text-ground-700 hover:bg-ground-50">
          {t('common.cancel')}
        </button>
      </>}>
      <p className="mb-3 text-sm font-medium text-ground-800">{label}</p>
      {choices.length === 0 ? (
        <p className="text-sm text-ground-700" data-testid="allow-more-none">{t('admin.scholarship.allowMore.noneLeft')}</p>
      ) : (
        <fieldset className="mb-3">
          <legend className="mb-1.5 text-sm font-medium text-ground-700">{t('admin.scholarship.allowMore.howMany')}</legend>
          <div className="flex gap-2" role="radiogroup" aria-label={t('admin.scholarship.allowMore.howMany')}>
            {choices.map((n) => (
              <button key={n} type="button" role="radio" aria-checked={extra === n} onClick={() => setExtra(n)}
                className={`min-h-11 min-w-11 flex-1 rounded-lg border text-base font-semibold ${
                  extra === n ? 'border-primary-600 bg-primary-600 text-white' : 'border-ground-300 text-ground-800 hover:bg-ground-50'}`}>
                {n}
              </button>
            ))}
          </div>
        </fieldset>
      )}
      <p className="mb-3 text-xs text-ground-500">
        {t('admin.scholarship.allowMore.used', { granted: String(slot.granted), total: String(data.grant_max_total) })}
      </p>
      <label className="mb-1 block text-sm font-medium text-ground-700" htmlFor="allow-more-reason">
        {t('admin.scholarship.allowMore.reason')}
      </label>
      <textarea id="allow-more-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)}
        aria-describedby="allow-more-hint" className={field} />
      <p id="allow-more-hint" className="mt-1 text-xs text-ground-500">{t('admin.scholarship.allowMore.reasonHint', { min: String(REASON_MIN) })}</p>
      <p className="mt-3 text-xs text-ground-500">{t('admin.scholarship.allowMore.noMessage')}</p>
      {error && <p role="alert" className="mt-3 rounded-lg bg-critical-50 px-3 py-2 text-sm text-critical-700">{error}</p>}
    </Sheet>
  )
}
