'use client'

/**
 * THE CONTACT BOX under the case header: the verified email, and the parent (or guardian) phone with
 * two icon slots beside it. The slots take the live `GuardianCorrect` (edit) and `GuardianCallRecord`
 * (record a call) controls, mounted by the page; this box holds no write logic of its own. Both slots
 * are empty for a viewer who may not write, and the email and phone show to everyone who can open the case.
 */
import type { ReactNode } from 'react'

import { formatPhone } from '@/lib/scholarship'
import type { AdminScholarshipDetail } from '@/lib/admin-api'

import { HeaderIcon } from './HeaderIcons'
import type { T } from './shared'

export function ContactBox({ app, t, personLabel, editControl, callControl }: {
  app: AdminScholarshipDetail
  t: T
  /** "Parent" or "Guardian" (the Family card's own wording), for "{role} phone". */
  personLabel: string
  editControl?: ReactNode
  callControl?: ReactNode
}) {
  const phone = app.guardians?.[0]?.phone
  return (
    <section data-testid="contact-box" className="relative rounded-2xl border border-ground-200 bg-ground-0 p-4 shadow-sm md:p-5">
      <h2 className="text-xs font-semibold uppercase tracking-wide text-ground-500">{t('admin.scholarship.header.contact')}</h2>
      <dl className="mt-3 space-y-2 text-sm">
        <div className="flex items-start gap-2">
          <dt className="mt-0.5 text-ground-400"><HeaderIcon name="mail" /><span className="sr-only">{t('admin.scholarship.email')}</span></dt>
          <dd data-testid="contact-email" className="min-w-0 break-all text-ground-700">{app.verified_email || '—'}</dd>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <dt className="text-ground-500">{t('admin.scholarship.guardianPhone', { role: personLabel })}</dt>
          <dd className="flex min-w-0 flex-wrap items-center gap-2">
            <span data-testid="contact-phone" className="font-mono text-ground-700">{phone ? formatPhone(phone) : '—'}</span>
            {(editControl || callControl) && (
              <span className="inline-flex items-center gap-2">{editControl}{callControl}</span>
            )}
          </dd>
        </div>
      </dl>
    </section>
  )
}
