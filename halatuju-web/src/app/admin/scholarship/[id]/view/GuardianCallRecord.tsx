'use client'

/**
 * The "Record call" phone icon beside the parent/guardian phone on the Family & finances card (request #26, the
 * owner's consent framing of 2026-10-05): reasonable, RECORDED steps that the parent is on board — not fraud prevention.
 *
 * Super + org_admin only (the caller decides who sees it; `AdminGuardianCallView` refuses everyone
 * else, with the correction's organisation fence). Two rules keep the record TRUE (second review):
 *  * The number sent is the number this dialog DISPLAYED — the one the admin dialled. If the parent
 *    phone changed meanwhile, the server refuses (`called_number_mismatch`) and the admin is told,
 *    so a call is never recorded against a number nobody dialled. With no number on file, only
 *    "corrected" (type the number now obtained) is offered — there was nothing to dial.
 *  * Consent is an explicit Yes / No with NOTHING pre-selected — an untouched box must never read
 *    as "the parent refused". "Could not reach" asks no consent: nobody was spoken to.
 * For "Parent's number corrected" the typed number IS stored as the parent phone in the same action.
 *
 * At MODULE scope deliberately (lessons.md): declared inside a page body it would remount on every
 * render and steal focus mid-typing.
 */
import { useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { recordGuardianCall, type GuardianCallOutcome } from '@/lib/admin-api'
import { isValidMobile, toLocalPhone } from '@/lib/guardianPhone'
import { GUARDIAN_REFUSAL, ICON_BUTTON_LAST } from './GuardianCorrect'
import { HeaderIcon } from './HeaderIcons'
import type { T } from './shared'

/** Every outcome, and its (short — the catalogue rides on every route) label key. */
const LABEL: Record<GuardianCallOutcome, string> = {
  shared_confirmed: 'shared', parent_number_confirmed: 'own', parent_number_corrected: 'fixed', could_not_reach: 'unreached',
}
const ALL = Object.keys(LABEL) as GuardianCallOutcome[]

export function GuardianCallRecord({ appId, phone, t, onDone }: {
  appId: number
  phone: string
  t: T
  onDone?: () => void | Promise<void>
}) {
  const { token } = useAdminAuth()
  const [open, setOpen] = useState(false)
  const [shown, setShown] = useState('')          // the number on file WHEN THE DIALOG OPENED
  const [outcome, setOutcome] = useState<GuardianCallOutcome | ''>('')
  const [consent, setConsent] = useState<boolean | null>(null)
  const [number, setNumber] = useState('')
  const [parentName, setParentName] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const corrected = outcome === 'parent_number_corrected'
  const reached = outcome !== '' && outcome !== 'could_not_reach'
  const ready = outcome !== '' && (!reached || consent !== null) && (!corrected || isValidMobile(number))

  const begin = () => {
    setShown(phone); setOutcome(''); setConsent(null); setNumber(''); setParentName(''); setNote('')
    setError(''); setOpen(true)
  }
  const save = async () => {
    if (!token || !outcome) return
    setBusy(true); setError('')
    try {
      await recordGuardianCall(appId, {
        outcome, consent: reached ? consent : null, number: corrected ? toLocalPhone(number) : shown,
        parent_name: parentName.trim(), note: note.trim(),
      }, { token })
      setOpen(false)
      await onDone?.()
    } catch (e) {
      const code = (e as Error & { code?: string }).code || ''
      setError(t(GUARDIAN_REFUSAL[code] || 'errors.somethingWentWrong'))
      // The number changed since this opened: re-read the case, so reopening shows the current one.
      if (code === 'called_number_mismatch') await onDone?.()
    } finally { setBusy(false) }
  }

  if (!open) {
    return (
      <button type="button" onClick={begin} aria-label={t('admin.scholarship.call.record')} className={ICON_BUTTON_LAST}>
        <HeaderIcon name="phone" />
      </button>
    )
  }
  const field = 'w-full rounded-md border border-ground-300 px-2 py-1.5 text-sm'
  // No number on file: nothing was dialled, so the only honest record is the number now obtained.
  const outcomes = shown ? ALL : ['parent_number_corrected' as const]
  return (
    <div role="dialog" aria-label={t('admin.scholarship.call.record')} className="mt-2 basis-full space-y-2 rounded-lg border border-ground-200 bg-ground-50 p-3">
      <select aria-label={t('admin.scholarship.call.record')} value={outcome} onChange={e => setOutcome(e.target.value as GuardianCallOutcome | '')} className={field}>
        <option value="">—</option>
        {outcomes.map(o => <option key={o} value={o}>{t(`admin.scholarship.call.${LABEL[o]}`)}</option>)}
      </select>
      {corrected
        ? <input aria-label={t('scholarship.apply.field.parentPhone')} value={number} onChange={e => setNumber(toLocalPhone(e.target.value))} inputMode="tel" placeholder="012-345 6789" className={field} />
        : <p className="text-xs text-ground-500">{t('scholarship.apply.field.parentPhone')}: {shown ? toLocalPhone(shown) : '—'}</p>}
      {corrected && number.trim() !== '' && !isValidMobile(number) && <p className="text-xs text-critical-600">{t('scholarship.apply.error.phone')}</p>}
      {reached && (
        <fieldset className="text-sm">
          <legend className="mb-1">{t('admin.scholarship.call.consent')}</legend>
          {([true, false] as const).map(v => (
            <label key={String(v)} className="mr-4 inline-flex items-center gap-1">
              <input type="radio" name={`consent-${appId}`} checked={consent === v} onChange={() => setConsent(v)} />
              {t(v ? 'profile.yes' : 'profile.no')}
            </label>
          ))}
        </fieldset>
      )}
      <input aria-label={t('scholarship.apply.field.parentName')} placeholder={t('scholarship.apply.field.parentName')} value={parentName} onChange={e => setParentName(e.target.value)} maxLength={255} className={field} />
      <textarea aria-label={t('common.note')} placeholder={t('common.note')} value={note} onChange={e => setNote(e.target.value)} maxLength={2000} rows={2} className={field} />
      {error && <p role="alert" className="text-xs text-critical-600">{error}</p>}
      <div className="flex gap-2">
        <button type="button" onClick={() => setOpen(false)} className="rounded-md border border-ground-300 px-3 py-1.5 text-xs font-medium text-ground-700 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
          {t('common.cancel')}
        </button>
        <button type="button" onClick={save} disabled={busy || !ready} className="rounded-md bg-brand-fill px-3 py-1.5 text-xs font-medium text-brand-fill-ink disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
          {busy ? '...' : t('common.save')}
        </button>
      </div>
    </div>
  )
}
