'use client'

/**
 * The pencil icon beside the parent/guardian phone on the Family & finances card (request #26, owner
 * ruling R3).
 *
 * A super or org_admin may correct the contact of the student behind this application AT ANY
 * TIME — including while the student is locked out of it because bursary signing is possible —
 * and the server records every real change with the admin's email. The CALLER decides who sees
 * the button (`ApplicantCards`' `canCorrectGuardian`, which the page sets from its `canAssign`); the server gate
 * (`AdminGuardianContactView`) is what actually refuses everyone else.
 *
 * At MODULE scope deliberately (lessons.md): a component declared inside a page body is a new type
 * on every render, remounts, and steals focus mid-typing.
 */
import { useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { correctGuardianContact } from '@/lib/admin-api'
import { isValidMobile, toLocalPhone } from '@/lib/guardianPhone'
import { HeaderIcon } from './HeaderIcons'
import type { T } from './shared'

/**
 * The two icon buttons beside the parent phone (this and Record call). Named by aria-label only: mobile rule 4
 * allows no `title=` on an icon-only control (a phone has no hover).
 *
 * ⚠ ON A PHONE EACH BUTTON IS A 44 PX TARGET THAT TAKES ONLY ITS ICON'S 16 PX OF ROOM (the TD-962 phone-row
 * fix, owner 8 Dec 2026; the same way as `IconFact`, TD-963). The padding makes a 44 x 44 px box to tap and
 * negative margins of the same size give all of it back. So the number and both icons stay on one line in the
 * phone's one column, also at 360 wide and for an 11-digit number (the column is then 140 px; the row needs
 * about 135). Do not swap it back for a `min-h-11 min-w-11` box: two 44 px boxes left a big empty space on
 * the row and pushed the call icon onto its own line. The grey hover box is for a mouse only (from `md`).
 *
 * The two icons are 4 px apart on a phone (the row's `max-md:gap-x-1`), so the two 44 px boxes cannot both be
 * centred: the later one would cover half of the pencil. Each box is pushed AWAY from the other icon and they
 * meet in the middle of the gap: the pencil's box reaches left, over the number (26 px left, 2 px right); the
 * call icon's box reaches right, into the page margin (2 px left, 26 px right). 26 + 16 + 2 = 44.
 */
const ICON_BUTTON = 'inline-flex items-center justify-center rounded p-1 text-ground-500 hover:text-ground-700 md:hover:bg-ground-100 max-md:-my-[14px] max-md:py-[14px]'
/** The pencil: the first icon of the row. Its tap box reaches left. */
export const ICON_BUTTON_FIRST = `${ICON_BUTTON} max-md:-ml-[26px] max-md:-mr-[2px] max-md:pl-[26px] max-md:pr-[2px]`
/** Record call: the last icon of the row. Its tap box reaches right. */
export const ICON_BUTTON_LAST = `${ICON_BUTTON} max-md:-ml-[2px] max-md:-mr-[26px] max-md:pl-[2px] max-md:pr-[26px]`

/** Review F6: the server's refusal codes, in words (shared with Record call). Reuses the apply
 *  form's phone sentence. */
export const GUARDIAN_REFUSAL: Record<string, string> = {
  guardian_phone_invalid: 'scholarship.apply.error.phone',
  guardian_contact_locked: 'profile.contactLocked',
  called_number_mismatch: 'admin.scholarship.call.stale',
}

export function GuardianCorrect({ appId, name, phone, t, onDone }: {
  appId: number
  name: string
  phone: string
  t: T
  onDone?: () => void | Promise<void>
}) {
  const { token } = useAdminAuth()
  const [open, setOpen] = useState(false)
  const [draftName, setDraftName] = useState('')
  const [draftPhone, setDraftPhone] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const begin = () => {
    setDraftName(name); setDraftPhone(toLocalPhone(phone)); setError(''); setOpen(true)
  }
  const save = async () => {
    if (!token) return
    setBusy(true); setError('')
    try {
      await correctGuardianContact(appId, { name: draftName.trim(), phone: toLocalPhone(draftPhone) }, { token })
      setOpen(false)
      await onDone?.()
    } catch (e) {
      setError(t(GUARDIAN_REFUSAL[(e as Error & { code?: string }).code || ''] || 'errors.somethingWentWrong'))
    } finally { setBusy(false) }
  }

  if (!open) {
    return (
      <button type="button" onClick={begin} aria-label={t('admin.scholarship.header.editParentPhone')} className={ICON_BUTTON_FIRST}>
        <HeaderIcon name="pencil" />
      </button>
    )
  }
  const field = 'w-full rounded-md border border-ground-300 px-2 py-1.5 text-sm'
  return (
    <div role="dialog" aria-label={t('profile.edit')} className="mt-2 basis-full space-y-2 rounded-lg border border-ground-200 bg-ground-50 p-3">
      <input aria-label={t('scholarship.apply.field.parentName')} value={draftName} onChange={e => setDraftName(e.target.value)} maxLength={255} className={field} />
      <input aria-label={t('scholarship.apply.field.parentPhone')} value={draftPhone} onChange={e => setDraftPhone(toLocalPhone(e.target.value))} inputMode="tel" className={field} />
      {draftPhone.trim() !== '' && !isValidMobile(draftPhone) && <p className="text-xs text-critical-600">{t('scholarship.apply.error.phone')}</p>}
      {error && <p role="alert" className="text-xs text-critical-600">{error}</p>}
      <div className="flex gap-2">
        <button type="button" onClick={() => setOpen(false)} className="rounded-md border border-ground-300 px-3 py-1.5 text-xs font-medium text-ground-700 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
          {t('common.cancel')}
        </button>
        <button type="button" onClick={save} disabled={busy || !draftName.trim() || !isValidMobile(draftPhone)} className="rounded-md bg-brand-fill px-3 py-1.5 text-xs font-medium text-brand-fill-ink disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:inline-flex max-md:items-center max-md:justify-center">
          {busy ? '...' : t('common.save')}
        </button>
      </div>
    </div>
  )
}
