'use client'

import { useT } from '@/lib/i18n'
import { useToast } from '@/components/ToastContext'
import { ActivityComposer } from '@/components/admin/ScholarActivityParts'
import { addScholarActivity } from '@/lib/admin-api'
import { PHONE_CARD_XL } from '@/lib/phoneConsole'

/**
 * S6e part 1c (i): a mentor's activity note from the Scholars file. The server offers a mentor the note
 * (`controls.can_write_activity`, `base.note_rights`, S5) but never the Activity tab (no `last_activity_at`), so
 * this box is POST-ONLY: it adds a plain note and NEVER reads the activity list (that door is `mentor_hidden`).
 * No Staff only toggle (never a mentor's, owner 3 Dec Q3). Replaces My students' note.
 */
export default function MentorNoteBox({ id, token }: { id: number; token: string | null }) {
  const { t } = useT()
  const { showToast } = useToast()

  async function save(entry: { body: string; internal: boolean }) {
    if (!token) return false
    try {
      await addScholarActivity(id, { kind: 'note', body: entry.body, internal: false }, { token })
    } catch {
      showToast(t('admin.scholars.activity.saveFailed'), 'error')
      return false
    }
    showToast(t('admin.scholars.activity.saved'), 'success')
    return true
  }

  return (
    <section aria-label={t('admin.scholars.mentorNote.title')} className={PHONE_CARD_XL} data-testid="mentor-note-box">
      <h2 className="text-base font-semibold text-ground-900">{t('admin.scholars.mentorNote.title')}</h2>
      <p className="mt-1 text-sm text-ground-600">{t('admin.scholars.mentorNote.help')}</p>
      <ActivityComposer onSave={save} canMarkStaffOnly={false} />
    </section>
  )
}
