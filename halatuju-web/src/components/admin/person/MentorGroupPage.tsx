'use client'

import { useEffect, useState } from 'react'
import { useT } from '@/lib/i18n'
import MentorAddToTable from './MentorAddToTable'
import MentorPermissions from './MentorPermissions'
import PersonShell, { personStop } from './PersonShell'
import { usePersonPage } from './useTeamPerson'

/**
 * Sprint M2a (owner U2): a person's MENTOR page, `/admin/organisation/team/mentors/<id>` — the id is the
 * MENTOR record's, not the sign-in's. It reads the mentor detail alone: the header with the mentor's
 * figures and gifts, About with the area and "mentoring since" rows, and their scholars (`MentorWork`).
 *   * S6d part 4: EVERY mentor, a mentor-only login or a staff mentor, has the Permissions tab: the two Mentor
 *     switches, laid out like a reviewer's (`MentorPermissions`), from the Mentors GET's `switches` + `history`.
 *     A mentor-only login also keeps the Add-to-a-group path for a viewer who may add them (`MentorAddToTable`,
 *     D8). A staff mentor's admin or reviewer permissions stay on those pages; their mentor page offers Remove
 *     from Mentors (the Mentors table's `stop`), except on a fellow organisation admin's page, which is
 *     read-only (O10).
 *   * S6d round 3 (the same as the reviewer page): a reader without the editor's door (`invitations`, a view-only
 *     admin label) is served no box (`switches` null) and sees the reviewer page's "not allowed" line instead.
 *     An editor shown no box (a revoked login, a stopped mentor) keeps the "none" line on a mentor-only login.
 *   * The background profile fields follow the server (`profile_full`, T3 review fix 1).
 *
 * The mentor parts are the Mentors table's own chunk, loaded by its literal specifier — no new chunk.
 * ⚠ WHO SEES IT: exactly who reads the Mentors table (`mayReadMentors`); `GET admin/mentors/<id>/` is the
 * fence (403, and 404 for another organisation's mentor).
 */
type MentorsModule = typeof import('@/components/mentors/MentorsAdmin')

export default function MentorGroupPage({ id }: { id: number }) {
  const { t } = useT()
  const page = usePersonPage('mentors', id)
  const [mentors, setMentors] = useState<MentorsModule | null>(null)
  const needsMentors = !!page.data?.mentor
  useEffect(() => {
    if (!needsMentors || mentors) return
    let live = true
    import('@/components/mentors/MentorsAdmin').then((m) => { if (live) setMentors(m) }).catch(() => {})
    return () => { live = false }
  }, [needsMentors, mentors])

  const stop = personStop(page, t)
  if (stop) return stop
  const data = page.data!
  const p = data.person
  const mentor = data.mentor
  const box = mentor?.switches ?? null
  // O10: a fellow organisation admin is read-only for another organisation admin. The mentor row's
  // `manageable` is the Mentors table's rule (an org_admin manages their own organisation's mentors), so
  // the page knows the lead by the person block and the mentor row's staff role.
  const readOnly = page.viewerRole !== 'super' && (p.lead || mentor?.mentor.staff_role === 'org_admin')
  const actions = !readOnly && !p.mentor_only && mentors && mentor && mentor.mentor.manageable
    && mentor.mentor.status === 'active'
    ? <mentors.StaffMentorRemove mentor={mentor.mentor} onRemoved={page.reload} /> : null
  return (
    <PersonShell group="mentors" page={page} data={data} mayManage={page.mayManage && !readOnly} actions={actions}
      mentorFigures={mentors && mentor ? <mentors.MentorFigures data={mentor} /> : null}
      mentorGifts={mentors && mentor ? (
        <mentors.MentorGifts data={mentor} onSaved={(gifts) => page.patch((d) => ({ ...d,
          mentor: d.mentor && { ...d.mentor, mentor: { ...d.mentor.mentor, gifts, every_gift: gifts.length === 0 } } }))} />
      ) : null}
      mentorWork={mentors && mentor ? <mentors.MentorWork data={mentor} /> : null}
      permissions={!page.mayManage ? (
        <p className="text-sm text-ground-500" data-testid="person-perm-not-allowed">{t('admin.person.notAllowed')}</p>
      ) : box || p.mentor_only ? (
        <>
          {box ? (
            <MentorPermissions mentorId={id} name={p.name || p.email} box={box}
              history={mentor?.history} token={page.token}
              onSaved={(held, history) => page.patch((d) => ({ ...d, mentor: d.mentor && { ...d.mentor,
                switches: d.mentor.switches && { ...d.mentor.switches, held },
                history: history ?? d.mentor.history } }))} />
          ) : (
            <p className="text-sm text-ground-500" data-testid="mentor-no-switches">{t('admin.mentors.switches.none')}</p>
          )}
          {p.mentor_only && (
            <MentorAddToTable adminId={p.admin_id} name={p.name || p.email} mayAdd={mentor?.may_add ?? []}
              token={page.token} onAdded={page.reload} />
          )}
        </>
      ) : null} />
  )
}
