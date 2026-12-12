'use client'

import { useState } from 'react'
import { updatePartnerEmail, type PartnerEmailTemplate } from '@/lib/admin-api'
import { errorKey } from '@/lib/partnerComms'
import TemplateEditor from '@/components/emails/TemplateEditor'

// The partner family's binding of the shared editor (generalised 2026-07-28 when sponsor comms
// became the second family). All that is family-specific is the endpoint, the error mapper and
// the i18n prefix — the editor itself now lives in components/emails/TemplateEditor.
//
// TD-966 (owner, 12 Dec 2026): each organisation has its OWN copy of this wording. The line beside
// Save says plainly whose wording it is (the server's `wording`), in place of the old "used for every
// organisation" note, which is no longer true; an organisation's own copy can go back to the default.

const WORDING_KEY = { own: 'wordingOwn', default: 'wordingDefault', platform: 'wordingPlatform' } as const

export default function PartnerTemplateEditor({
  template, token, onSaved, onCancel, t,
}: {
  template: PartnerEmailTemplate
  token: string | null
  onSaved: (updated: PartnerEmailTemplate) => void
  onCancel: () => void
  t: (key: string, params?: Record<string, string>) => string
}) {
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const prefix = 'admin.sources.emails'

  const useDefault = async () => {
    setBusy(true)
    setFailed(false)
    try {
      onSaved(await updatePartnerEmail(template.kind, { reset: true }, { token: token! }))
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      {template.wording === 'own' && (
        <div className="flex flex-wrap items-center justify-end gap-3 px-4 lg:px-5 pt-3 text-xs">
          <button type="button" onClick={useDefault} disabled={busy}
            className="text-info-600 hover:text-info-700 disabled:opacity-50">
            {t(`${prefix}.useDefault`)}
          </button>
        </div>
      )}
      {failed && (
        <p className="px-4 lg:px-5 pt-2 text-xs text-critical-600">{t(`${prefix}.useDefaultFailed`)}</p>
      )}
      <TemplateEditor<PartnerEmailTemplate>
        template={template}
        prefix={prefix}
        onSave={(kind, patch) => updatePartnerEmail(kind, patch, { token: token! })}
        errorKey={errorKey}
        onSaved={onSaved}
        onCancel={onCancel}
        t={t}
        footNote={template.wording ? t(`${prefix}.${WORDING_KEY[template.wording]}`) : null}
      />
    </>
  )
}
