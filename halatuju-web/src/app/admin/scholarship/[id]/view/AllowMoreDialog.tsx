'use client'

/**
 * TD-921 [H] — the "Allow more uploads" box: a number, a reason (10 characters or more), the cap line.
 * What the document row itself shows is `AllowMoreRow.tsx`. The cockpit mounts this box through
 * `LazyAllowMoreDialog.tsx`, as its own chunk the first time somebody presses the button.
 *
 * ⚠ Nothing here derives a rule. The most per grant, the most in all and what a slot still takes are SERVED
 * (`getAllowMoreSlots`); a refusal is shown in plain words by its code, never the raw code.
 */
import { useState } from 'react'

import Sheet from '@/components/Sheet'
import { allowMoreUploads } from '@/lib/admin-api'
import type { AllowMoreSlots, UploadSlot } from '@/lib/admin-api'

import type { T } from './shared'

/** The least a reason may be (the api's own floor, `reason_required`). Said to the person; the api decides. */
export const REASON_MIN = 10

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

/** The box. `label` names the document ("Father's salary slip"); `onDone` runs after a grant (the row refreshes). */
export interface AllowMoreDialogProps {
  appId: number
  token: string | null | undefined
  slot: UploadSlot
  data: AllowMoreSlots
  label: string
  t: T
  onClose: () => void
  onDone: () => void
}

export function AllowMoreDialog({ appId, token, slot, data, label, t, onClose, onDone }: AllowMoreDialogProps) {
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
