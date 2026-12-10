'use client'

import { useState } from 'react'
import { useT } from '@/lib/i18n'
import type { TeamTableName } from '@/lib/admin-api/admins'
import { TeamAddSheet } from '@/components/admin/TeamTables'

/**
 * Sprint T3 (D8, owner 2026-11-09), S6d part 4: under a PURE mentor's Mentor permissions, the Team page's own
 * Add-to-table path (`TeamAddSheet`, narrowed to this one person), only for the tables the server says this
 * viewer may add them to (`may_add` — the Add endpoint's own rule: a super or their organisation admin, once
 * they have signed in). Nothing is drawn for anybody else. The old "a mentor holds no permissions" box that
 * sat above it is gone: every mentor now has the two Mentor switches (`MentorPermissions`).
 */
export default function MentorAddToTable({ adminId, name, mayAdd, token, onAdded }: {
  adminId: number
  name: string
  mayAdd: TeamTableName[]
  token: string | null
  onAdded: () => void
}) {
  const { t } = useT()
  const [adding, setAdding] = useState<TeamTableName | null>(null)
  const [done, setDone] = useState('')
  return (
    <>
      {mayAdd.length > 0 && (
        <section className="mt-3.5 space-y-2 rounded-xl border bg-ground-0 px-4 py-4 shadow-sm sm:px-5"
          data-testid="mentor-add-to-table">
          <p className="text-sm text-ground-700">{t('admin.person.mentorOnly.more', { name })}</p>
          <div className="flex flex-wrap gap-2">
            {mayAdd.map((table) => (
              <button key={table} type="button" onClick={() => { setDone(''); setAdding(table) }}
                data-testid={`mentor-add-${table}`}
                className="min-h-11 rounded-lg border border-primary-600 px-3 text-sm font-medium text-primary-700 hover:bg-primary-50">
                {t(`admin.team.add.${table}`)}
              </button>
            ))}
          </div>
        </section>
      )}
      {done && <p className="mt-2 text-sm text-positive-700" role="status">{done}</p>}
      <TeamAddSheet open={adding !== null} table={adding ?? 'admins'} token={token} only={adminId}
        onClose={() => setAdding(null)}
        onDone={(text) => { setAdding(null); setDone(text); onAdded() }} />
    </>
  )
}
