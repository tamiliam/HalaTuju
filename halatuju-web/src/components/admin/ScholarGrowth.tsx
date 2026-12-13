'use client'

import { useEffect, useState } from 'react'
import { useT } from '@/lib/i18n'
import { getScholarGrowth, reviewScholarGrowth, scholarTaskFileLink, type WorkRow } from '@/lib/admin-api/development'
import GrowthWork from '@/components/development/GrowthWork'
import { openSigned } from '@/components/development/shared'

const K = 'admin.scholars.growth'

/**
 * The scholar file's **Growth** tab (student maintenance S10): each development module this scholar can see or
 * started, with their work (lessons read, the task, the review, "Late"). Read-only; the review is on the module's
 * Progress page.
 *
 * ⚠ THE SERVER'S FENCE: the file's own (`_file_for`) AND the module makers' roles (super, org_admin, admin); the
 * page draws the tab only for them. An uploaded task opens through a short signed link fetched on the tap. Its
 * own chunk, fetched the first time the tab is opened. Sprint S1: a mentor reads it too (their current student);
 * the task opens through the FILE's door (`scholarTaskFileLink`), and the module's Progress link is drawn only
 * for a viewer who may open that page (`progressLinks`) — never a dead end.
 */
/** S6e: one task's "Mark reviewed" + comment, for the scholar's mentor (the review door's answer replaces the rows). */
function MarkReviewed({ id, row, token, onDone }: {
  id: number; row: WorkRow; token: string; onDone: (rows: WorkRow[]) => void
}) {
  const { t } = useT()
  const [comment, setComment] = useState(row.review_comment || '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const send = () => {
    setBusy(true); setError(false)
    reviewScholarGrowth(id, row.id, comment.trim(), { token })
      .then((d) => onDone(d.modules)).catch(() => setError(true)).finally(() => setBusy(false))
  }
  return (
    <div className="flex flex-col gap-2 py-3" data-testid={`growth-review-${row.id}`}>
      <label className="flex flex-col gap-1 text-sm font-medium text-ground-700">
        {t(`${K}.review.label`, { title: row.title })}
        <textarea className="rounded-lg border border-ground-300 px-3 py-2 text-sm" rows={2} maxLength={1000}
          value={comment} onChange={(e) => setComment(e.target.value)} />
      </label>
      {row.reviewed_at && <p className="text-xs text-positive-700" role="status">{t(`${K}.review.done`)}</p>}
      {error && <p className="text-xs text-critical-600" role="alert">{t(`${K}.review.failed`)}</p>}
      <button type="button" disabled={busy} onClick={send}
        className="self-start rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-ground-0 disabled:opacity-50 max-md:min-h-11">
        {t(`${K}.review.mark`)}
      </button>
    </div>
  )
}

export default function ScholarGrowth({ id, token, progressLinks = false, canMarkReviewed = false }: {
  id: number; token: string | null; progressLinks?: boolean
  /** S6e: the reader is this scholar's mentor (the file's served `mentor_view`): their own review door. */
  canMarkReviewed?: boolean
}) {
  const { t } = useT()
  const [rows, setRows] = useState<WorkRow[] | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    if (!token) return
    let live = true
    getScholarGrowth(id, { token })
      .then((d) => { if (live) { setRows(d.modules); setFailed(false) } })
      .catch(() => { if (live) setFailed(true) })
    return () => { live = false }
  }, [id, token])

  const openFile = (row: WorkRow) => openSigned(() => scholarTaskFileLink(id, row.id, { token: token ?? undefined }), () => setFailed(true))

  if (failed) return <p className="text-sm text-critical-600" role="alert">{t(`${K}.loadError`)}</p>
  if (!rows) return <p className="text-sm text-ground-500">{t('common.loading')}</p>
  return (
    <section className="md:rounded-xl md:border md:border-ground-200 md:bg-ground-0 md:px-5 py-2" data-testid="scholar-growth">
      <GrowthWork rows={rows} t={t} openFile={openFile} progressLinks={progressLinks} />
      {canMarkReviewed && token && rows.filter((r) => r.task_kind !== 'none' && r.task_sent_at).map((r) => (
        <MarkReviewed key={r.id} id={id} row={r} token={token} onDone={setRows} />
      ))}
    </section>
  )
}
