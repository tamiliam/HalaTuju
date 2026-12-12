'use client'
// One scholar's maintenance file (student maintenance Sprint 2). Design of record: the owner-approved
// canvas, 2026-10-29 (file artboard).
//
// S6e part 1b-FILE (plan 3a, section 3): a strong header (`scholarFile/ScholarFileHeader`) and four tabs —
// Profile, Sponsorship, Mentoring, Activity. Each tab and box shows from what the SERVER served (a key present,
// a served door or offer), never from a role name: a mentor's payload (`MENTOR_FILE_KEYS`) has no `money` (no
// Sponsorship), no `last_activity_at` (no Activity), no `contract` / `letters` / `status`, so those doors are
// never requested for them and no error can show. Results fold into Profile; Growth and Surveys into Mentoring.
// ⚠ A SHELL, HONESTLY: only what exists is shown. S9: Surveys (its own chunk, `ScholarSurveys`) is drawn
// only for whoever opens `surveys_read`. S7b: the Mentoring tab (its own chunk, `ScholarMentoring`) only for
// whoever opens `mentoring_read` (the server leaves the keys out for the rest). TD-623: the served keys only,
// no role lists. The Sponsorship tab (S5a) reads its own endpoints: disbursements, spending (with the
// `spending` permission only) and the sponsors list (hidden when that door refuses).
// ⚠ THE SUB-STATE AND CLOSE LIVE HERE since Sprint 3 (`ScholarControls`, moved from the cockpit's
// PostAwardPanels): drawn from the server's `controls` offer, judged again by the cockpit doors. A
// hold is a money act (payments rights, S1 M1). "View application" opens the full review screen.
// ⚠ A record this admin may not read, another organisation's, or one with no file all come back
// 404 — `RecordState` says so neutrally (never "does not exist", never "no access").

import { useParams } from 'next/navigation'
import { useEffect, useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { useT } from '@/lib/i18n'
import PanelTabs, { type PanelTab } from '@/components/admin/PanelTabs'
import RecordState from '@/components/admin/RecordState'
import Sheet from '@/components/Sheet'
import ScholarActivity from '@/components/admin/ScholarActivity'
import ScholarControls from '@/components/admin/ScholarControls'
import ScholarFileHeader from '@/components/admin/scholarFile/ScholarFileHeader'
import ScholarProfileTab from '@/components/admin/scholarFile/ScholarProfileTab'
import ScholarSponsorshipTab from '@/components/admin/scholarFile/ScholarSponsorshipTab'
import LogMeetingSheet from '@/components/admin/scholarFile/LogMeetingSheet'
import MentorNoteBox from '@/components/admin/scholarFile/MentorNoteBox'
import { canAccess, effectiveRole } from '@/lib/navigation'
import { getScholarFile, type ScholarFile } from '@/lib/admin-api'
import { lazySource } from '@/components/source/LazySource'
import { holdsDoor, mayOpen } from '@/lib/pageGuard'

const SourceScholar = lazySource(() => import('@/components/source/SourceScholar').then((m) => m.default))
// S7b: the Mentoring tab is its own chunk, fetched the first time somebody opens it.
const ScholarMentoring = lazySource(() => import('@/components/admin/ScholarMentoring').then((m) => m.default))
// S9: the Surveys box, likewise.
const ScholarSurveys = lazySource(() => import('@/components/surveys/screens').then((m) => m.ScholarSurveys))
// S10: Growth — in the Development screens' ONE chunk (`development/screens.ts`).
const ScholarGrowth = lazySource(() => import('@/components/development/screens').then((m) => m.ScholarGrowth))

type Tab = 'profile' | 'sponsorship' | 'mentoring' | 'activity'
const TABS: readonly PanelTab<Tab>[] = [
  { key: 'profile', labelKey: 'admin.scholars.tab.profile' },
  { key: 'sponsorship', labelKey: 'admin.scholars.tab.sponsorship' },
  { key: 'mentoring', labelKey: 'admin.scholars.tab.mentoring' },
  { key: 'activity', labelKey: 'admin.scholars.tab.activity' },
]

function Sub({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-2">
      <h2 className="text-base font-semibold text-ground-900">{title}</h2>
      {children}
    </section>
  )
}

// ⚠ A SOURCE USER GETS ITS OWN SCREEN (source sign-in, 2026-10-30), chosen BEFORE any staff hook
// runs: the staff body calls staff endpoints, which refuse the role. The source component calls
// `admin/source/` only (`components/source/noStaffCalls.test.tsx`).
export default function ScholarFilePage() {
  const { role } = useAdminAuth()
  const params = useParams()
  if (role?.role === 'source_partner') return <SourceScholar id={String(params?.id ?? '')} />
  return <StaffScholarFile />
}

function StaffScholarFile() {
  const params = useParams()
  const id = Number(params?.id)
  const { token, role } = useAdminAuth()
  const { t } = useT()
  // Sprint S1 (S1-h): staff who mentor open it by their mentor record, as My students.
  const allowed = canAccess('/admin/scholars', effectiveRole(role), role?.permissions, role?.mentoring)
  const [file, setFile] = useState<ScholarFile | null>(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState<Tab>('profile')
  const [sheet, setSheet] = useState<'status' | 'meeting' | null>(null)
  // A control's change re-reads the file (sub-state, close and the activity log all move together).
  const [reloads, setReloads] = useState(0)
  const reload = () => setReloads((n) => n + 1)

  useEffect(() => {
    if (!token || !allowed || !Number.isFinite(id)) { setLoading(false); return }
    let live = true
    setLoading(true)
    getScholarFile(id, { token })
      .then((f) => { if (live) setFile(f) })
      .catch(() => { if (live) setFile(null) })
      .finally(() => { if (live) setLoading(false) })
    return () => { live = false }
  }, [id, token, allowed, reloads])

  if (role && !allowed) return <p className="text-critical-600">{t('apiErrors.superAdminRequired')}</p>
  if (!file) return <RecordState loading={loading} />
  // The server says which reader this is (`mentor_view`); its controls are all off already.
  const asMentor = file.mentor_view === true
  // Each tab on what was SERVED (TD-623: the served keys only, no role lists).
  const has = (k: string) => Object.prototype.hasOwnProperty.call(file, k)
  // The mentoring door, as the server asks it (`may_read_mentoring`).
  // drift-test: halatuju-web/src/lib/__tests__/m2bDoorMirrors.test.ts
  const mentorDoor = holdsDoor(role, 'mentoring_read')
  // S6e 1c: the mentor path in the 'all' scope. The server serves the rhythm (`next_meeting_due`) only to a
  // Mentoring reader or the scholar's CURRENT mentor, so the served key without the door means "your mentee".
  const mentorPath = !asMentor && has('next_meeting_due') && !mentorDoor
  const mentors = asMentor || mentorPath
  const seesMentors = mentors || mentorDoor
  const seesSurveys = asMentor || holdsDoor(role, 'surveys_read')
  const seesGrowth = mentors || holdsDoor(role, 'development_read')
  // The mentor's note: written (POST only) when the server grants it but serves no Activity list to read.
  const notesOnly = !!file.controls?.can_write_activity && !has('last_activity_at')
  const tabs = TABS.filter((x) => (x.key !== 'sponsorship' || !!file.money)
    && (x.key !== 'mentoring' || seesMentors) && (x.key !== 'activity' || has('last_activity_at')))
  const shown = tabs.some((x) => x.key === tab) ? tab : 'profile'

  // The money links: shown only to a viewer who may open each page, carrying the file's gift.
  const viewer = effectiveRole(role)
  const giftQuery = file.gift ? `?programme=${encodeURIComponent(file.gift.code)}` : ''
  const moneyLinks = (['payments', 'spending'] as const)
    .filter((page) => canAccess(`/admin/${page}`, viewer, role?.permissions, undefined, role?.page_keys))
  const c = file.controls
  const offersStatus = !asMentor && !!c && (c.can_set_substate || c.can_hold || c.close_reasons.length > 0)

  return (
    <div>
      <ScholarFileHeader file={file}
        showApplication={!!file.status && !asMentor && canAccess('/admin/scholarship', viewer, role?.permissions)}
        onChangeStatus={offersStatus ? () => setSheet('status') : undefined}
        onLogMeeting={mentors ? () => setSheet('meeting') : undefined} />

      <PanelTabs tabs={tabs} active={shown} onSelect={setTab} ariaLabelKey="admin.scholars.file.tabsLabel" />

      {shown === 'profile' && (
        <ScholarProfileTab file={file} token={token} onChanged={reload} onGoToClose={() => setSheet('status')} />
      )}
      {shown === 'sponsorship' && (
        <ScholarSponsorshipTab id={file.id} token={token}
          links={moneyLinks.map((page) => ({ page, href: `/admin/${page}${giftQuery}` }))} />
      )}
      {shown === 'mentoring' && (
        <div className="flex max-w-4xl flex-col gap-6">
          <ScholarMentoring key={reloads} id={file.id} token={token}
            rhythm={{ last_met: file.last_met, next_meeting_due: file.next_meeting_due }}
            onLogMeeting={mentors ? () => setSheet('meeting') : undefined} />
          {notesOnly && <MentorNoteBox id={file.id} token={token} />}
          {seesGrowth && (
            <Sub title={t('admin.scholars.tab.growth')}>
              <ScholarGrowth id={file.id} token={token} canMarkReviewed={mentors}
                progressLinks={mayOpen('/admin/programme/development', role)} />
            </Sub>
          )}
          {seesSurveys && (
            <Sub title={t('admin.scholars.tab.surveys')}>
              <ScholarSurveys id={file.id} token={token} resultsLinks={mayOpen('/admin/programme/surveys', role)} />
            </Sub>
          )}
        </div>
      )}
      {shown === 'activity' && (
        <div className="max-w-3xl">
          <ScholarActivity key={reloads} id={file.id} token={token} readOnly={!file.controls?.can_write_activity}
            canMarkStaffOnly={!!file.controls?.can_mark_staff_only} />
        </div>
      )}

      <Sheet open={sheet === 'status'} onClose={() => setSheet(null)} title={t('admin.scholars.file.changeStatus')}>
        <ScholarControls key={`${file.status}-${file.maintenance_substate}`} file={file} token={token}
          onChanged={() => { setSheet(null); reload() }} />
      </Sheet>
      {mentors && (
        <LogMeetingSheet open={sheet === 'meeting'} studentId={file.id} studentName={file.name}
          organisation={file.gift?.name ?? ''} token={token} onClose={() => setSheet(null)}
          onSaved={() => { setSheet(null); reload() }} />
      )}
    </div>
  )
}
