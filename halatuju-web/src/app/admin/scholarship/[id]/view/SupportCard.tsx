'use client'

/**
 * SUPPORT REQUIRED — help only. The last card of the right column, under Academic (`ApplicantCards`).
 * Consent-to-contact is omitted: it's a hard requirement to submit, so it's always "Yes" and adds no signal.
 */
import type { AdminScholarshipDetail } from '@/lib/admin-api'

import { scholarshipAppliedHold } from './scholarshipAppliedHold'
import { Card, Field, type T } from './shared'

export function SupportCard({ app, t }: { app: AdminScholarshipDetail; t: T }) {
  // Help answers: render the apply-form's own words (Yes / No / Not sure), not the raw codes.
  const helpLabel = (v?: string | null) => (v ? t(`scholarship.apply.help.${v}`) : null)
  return (
    <Card title={t('admin.scholarship.sec.support')}>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5">
        <Field label={t('admin.scholarship.helpUniversity')} value={helpLabel(app.help_university)} />
        <Field label={t('admin.scholarship.helpScholarship')} value={helpLabel(app.help_scholarship)} />
        <div className="col-span-2">
          <Field
            label={t('admin.scholarship.scholarshipAppliedHold')}
            value={scholarshipAppliedHold(app.other_scholarships, app.other_scholarships_text, t)}
          />
        </div>
      </dl>
    </Card>
  )
}
