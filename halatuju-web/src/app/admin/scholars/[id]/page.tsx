'use client'
// One scholar's maintenance file (student maintenance Sprint 2). Design of record: the owner-approved
// canvas, 2026-10-29 (file artboard).
//
// ⚠ A SHELL, HONESTLY: only what exists is shown. The header and the Overview's cards read the
// server's payload. S9: the Surveys card and tab (its own chunk, `ScholarSurveys`) are drawn only for
// whoever opens the door `surveys` (the server refuses the rest). S7b: the Mentoring tab (its own chunk,
// `ScholarMentoring`) and the Overview's mentor card are drawn only for whoever opens `mentoring_read`
// (the server leaves the keys out for the rest). TD-623: the served keys only, no role lists. The Money
// and Contract TABS (S5a) read their own endpoints: releases, spending (with the `spending` permission
// only) and the executed PDF.
// ⚠ THE SUB-STATE AND CLOSE LIVE HERE since Sprint 3 (`ScholarControls`, moved from the cockpit's
// PostAwardPanels): drawn from the server's `controls` offer, judged again by the cockpit doors. A
// hold is a money act (payments rights, S1 M1). "View application" opens the full review screen.
// ⚠ A record this admin may not read, another organisation's, or one with no file all come back
// 404 — `RecordState` says so neutrally (never "does not exist", never "no access").

import { PHONE_CARD_XL } from '@/lib/phoneConsole'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useEffect, useRef, useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { useT } from '@/lib/i18n'
import PanelTabs, { type PanelTab } from '@/components/admin/PanelTabs'
import RecordState from '@/components/admin/RecordState'
import ScholarActivity from '@/components/admin/ScholarActivity'
import ScholarControls from '@/components/admin/ScholarControls'
import ScholarResults from '@/components/admin/ScholarResults'
import ScholarMoney from '@/components/admin/ScholarMoney'
import ScholarContract from '@/components/admin/ScholarContract'
import ScholarLetters from '@/components/admin/ScholarLetters'
import ScholarThanks from '@/components/admin/ScholarThanks'
import { canAccess, effectiveRole } from '@/lib/navigation'
import { formatDate } from '@/lib/formatDate'
import { rm } from '@/lib/programmeOverview'
import { statusLabelKey, statusTone } from '@/lib/applicationStatus'
import { STANDING_TONE, SUBSTATE_TONE } from '@/lib/scholars'
import { getScholarFile, type ScholarFile } from '@/lib/admin-api'
import { lazySource } from '@/components/source/LazySource'
import { holdsDoor, mayOpen } from '@/lib/pageGuard'

const SourceScholar = lazySource(() => import('@/components/source/SourceScholar').then((m) => m.default))
// S7b: the Mentoring tab is its own chunk, fetched the first time somebody opens it.
const ScholarMentoring = lazySource(() => import('@/components/admin/ScholarMentoring').then((m) => m.default))
// S9: the Surveys tab, likewise.
const ScholarSurveys = lazySource(() => import('@/components/surveys/screens').then((m) => m.ScholarSurveys))
// S10: the Growth tab — in the Development screens' ONE chunk (`development/screens.ts`); the makers' three roles.
const ScholarGrowth = lazySource(() => import('@/components/development/screens').then((m) => m.ScholarGrowth))

type Tab = 'overview' | 'results' | 'money' | 'contract' | 'letters' | 'mentoring' | 'surveys' | 'growth' | 'activity'
const TABS: readonly PanelTab<Tab>[] = [
  { key: 'overview', labelKey: 'admin.scholars.tab.overview' },
  { key: 'results', labelKey: 'admin.scholars.tab.results' },
  { key: 'money', labelKey: 'admin.scholars.tab.money' },
  { key: 'contract', labelKey: 'admin.scholars.tab.contract' },
  { key: 'letters', labelKey: 'admin.scholars.tab.letters' },
  { key: 'mentoring', labelKey: 'admin.scholars.tab.mentoring' },
  { key: 'surveys', labelKey: 'admin.scholars.tab.surveys' },
  { key: 'growth', labelKey: 'admin.scholars.tab.growth' },
  { key: 'activity', labelKey: 'admin.scholars.tab.activity' },
]

// Mobile M7a (rule 15): a card is a plain SECTION on a phone (a hairline under it), the card it was from md.
const CARD = PHONE_CARD_XL
const money = (v: string | null | undefined) => (v == null ? '—' : `RM${rm(v)}`)

function Card({ title, children, testId }: { title: string; children: React.ReactNode; testId?: string }) {
  return (
    <article className={`${CARD} flex flex-col gap-2`} data-testid={testId}>
      <h2 className="text-base font-semibold text-ground-900">{title}</h2>
      {children}
    </article>
  )
}

/** S6b review 1: the API before 6b sends `letters: []`. If this page goes live first, an array (or
 *  nothing) reads as "no letters" rather than throwing on `.count` / `.latest`. */
const NO_LETTERS: ScholarFile['letters'] = { count: 0, awaiting: 0, overdue: 0, latest: [] }
function lettersSummary(value: unknown): ScholarFile['letters'] {
  if (!value || Array.isArray(value) || typeof value !== 'object') return NO_LETTERS
  const v = value as Partial<ScholarFile['letters']>
  return { count: Number(v.count) || 0, awaiting: Number(v.awaiting) || 0, overdue: Number(v.overdue) || 0,
    latest: Array.isArray(v.latest) ? v.latest : [] }
}

function Later({ text }: { text: string }) {
  return <p className="text-sm text-ground-500">{text}</p>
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
  const [tab, setTab] = useState<Tab>('overview')
  // A control's change re-reads the file (sub-state, close and the activity log all move together).
  const [reloads, setReloads] = useState(0)
  // S6b: a termination letter's "Close the file" brings the officer to the header's OWN Close control.
  const controlsRef = useRef<HTMLDivElement>(null)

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
  // Sprint S1 (S1-h): a MENTOR reads every tab of its current student's file and writes nothing — the
  // server says which reader this is (`mentor_view`); its controls are all off already, and the header's
  // controls, the activity form and the Applications link are not drawn for it (a letter's Resend follows the
  // served `can_resend`, S4).
  const asMentor = file.mentor_view === true
  // T5c P4: each tab on its server door. TD-623: the served keys only, no role lists. TD-631: each tab on its
  // READ door (the tab's GET asks `.view`); the tabs hold no write.
  const seesMentors = asMentor || holdsDoor(role, 'mentoring_read')
  const seesSurveys = asMentor || holdsDoor(role, 'surveys_read')
  const seesGrowth = asMentor || holdsDoor(role, 'development_read')
  const tabs = TABS.filter((x) => (x.key !== 'mentoring' || seesMentors)
    && (x.key !== 'surveys' || seesSurveys) && (x.key !== 'growth' || seesGrowth))
  const help = file.asked_for_help
  const helpWhat = help ? [help.university && t('admin.scholars.mentoring.help.university'),
    help.scholarship && t('admin.scholars.mentoring.help.scholarship')].filter(Boolean)
    .join(t('admin.scholars.mentoring.help.and')) : ''

  const result = file.latest_result
  // The money links: shown only to a viewer who may open each page, and carrying the file's gift so
  // the page opens on THIS student's gift rather than asking (or showing another's).
  const viewer = effectiveRole(role)
  const giftQuery = file.gift ? `?programme=${encodeURIComponent(file.gift.code)}` : ''
  const moneyLinks = (['payments', 'spending'] as const)
    .filter((page) => canAccess(`/admin/${page}`, viewer, role?.permissions, undefined, role?.page_keys))   // S2: served door
  const fundedSince = file.vircle_activated_at || file.awarded_at
  const sub = [file.gift?.name, [file.course, file.institution].filter(Boolean).join(', '),
    t('admin.scholars.file.applicationNo', { id: String(file.id) })].filter(Boolean).join(' · ')

  const resultsCard = (
    <Card title={t('admin.scholars.card.results')} testId="card-results">
      {result ? (
        <>
          <p className="flex items-baseline gap-2">
            <span className="text-2xl font-semibold tabular-nums text-ground-900">{result.cgpa ?? '—'}</span>
            <span className="text-sm text-ground-600">
              {t('admin.scholars.file.cgpaFor', { semester: result.semester || '—' })}
            </span>
          </p>
          <p className="text-sm text-ground-600">
            {t('admin.scholars.file.recordedOn', { date: formatDate(result.at) })}
          </p>
        </>
      ) : <Later text={t('admin.scholars.file.noResult')} />}
      {file.next_due && (
        <p className="text-xs text-ground-600" data-testid="file-next-due">
          {t('admin.scholars.file.nextDue', { date: formatDate(file.next_due) })}
        </p>
      )}
      {file.thresholds && (
        <p className="text-xs text-ground-500">
          {t('admin.scholars.file.thresholds', { min: file.thresholds.minimum, failing: file.thresholds.failing })}
        </p>
      )}
      <button type="button" onClick={() => setTab('results')} className="self-start text-sm text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
        {t('admin.scholars.file.openResults')}
      </button>
    </Card>
  )
  const moneyCard = (
    <Card title={t('admin.scholars.card.money')} testId="card-money">
      <div className="grid grid-cols-3 gap-2 text-sm max-md:grid-cols-1 max-md:gap-0 max-md:divide-y max-md:divide-ground-100">
        {(['award_amount', 'paid_to_date', 'remaining'] as const).map((k) => (
          <div key={k} className="max-md:flex max-md:items-baseline max-md:justify-between max-md:py-2">
            <div className="text-ground-600">{t(`admin.scholars.money.${k}`)}</div>
            <div className="text-base font-semibold tabular-nums text-ground-900">{money(file.money[k])}</div>
          </div>
        ))}
      </div>
      <p className="text-sm text-ground-700">
        {file.money.last_payment
          ? t('admin.scholars.money.lastPayment', {
            amount: money(file.money.last_payment.amount), date: formatDate(file.money.last_payment.at) })
          : t('admin.scholars.money.noPayment')}
      </p>
      {moneyLinks.length > 0 && (
        <p className="flex gap-4 text-sm">
          {moneyLinks.map((page) => (
            <Link key={page} href={`/admin/${page}${giftQuery}`} className="text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
              {t(page === 'payments' ? 'admin.scholars.money.openPayments' : 'admin.scholars.money.openSpending')}
            </Link>
          ))}
        </p>
      )}
    </Card>
  )
  const contractCard = (
    <Card title={t('admin.scholars.card.contract')} testId="card-contract">
      <p className="text-sm text-ground-700">
        {file.contract.exists && file.contract.status
          ? t(`admin.scholars.contract.${file.contract.status}`)
          : t('admin.scholars.contract.none')}
      </p>
    </Card>
  )
  const letters = lettersSummary(file.letters)
  const lettersCard = (
    <Card title={t('admin.scholars.card.letters')} testId="card-letters">
      {letters.count === 0 ? <Later text={t('admin.scholars.letters.empty')} /> : (
        <>
          <p className="text-sm text-ground-700">
            {t('admin.scholars.letters.cardCounts', { count: String(letters.count),
              awaiting: String(letters.awaiting) })}
          </p>
          {letters.overdue > 0 && (
            <p className="text-sm text-critical-700" data-testid="card-letters-overdue">
              {t('admin.scholars.letters.cardOverdue', { count: String(letters.overdue) })}
            </p>
          )}
          <ul className="space-y-1 text-sm text-ground-700">
            {letters.latest.map((l, i) => (
              <li key={i}>{t(`admin.scholars.letters.kind.${l.kind}`)} · {l.subject} · {formatDate(l.issued_at)}</li>
            ))}
          </ul>
        </>
      )}
      <button type="button" onClick={() => setTab('letters')} className="self-start text-sm text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
        {t('admin.scholars.letters.open')}
      </button>
    </Card>
  )
  const mentorCard = (
    <Card title={t('admin.scholars.card.mentor')} testId="card-mentor">
      <p className="text-sm text-ground-700">
        {file.mentor
          ? t('admin.scholars.mentoring.card', { name: file.mentor.name, date: formatDate(file.mentor.since),
            count: String(file.mentor.meetings) })
          : t('admin.scholars.mentoring.none.title')}
      </p>
      <button type="button" onClick={() => setTab('mentoring')} className="self-start text-sm text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
        {t('admin.scholars.mentoring.open')}
      </button>
    </Card>
  )
  const surveysCard = (
    <Card title={t('admin.scholars.card.surveys')} testId="card-surveys">
      <p className="text-sm text-ground-600">{t('admin.scholars.surveys.card')}</p>
      <button type="button" onClick={() => setTab('surveys')} className="self-start text-sm text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
        {t('admin.scholars.surveys.open')}
      </button>
    </Card>
  )

  return (
    <div>
      <Link href="/admin/scholars" className="text-sm text-primary-600 hover:underline max-md:inline-flex max-md:min-h-11 max-md:items-center">
        ← {t('admin.scholars.title')}
      </Link>

      <header className={`${CARD} my-4 flex flex-wrap items-start justify-between gap-4`}>
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold text-ground-900">{file.name || '—'}</h1>
          <p className="mt-1 text-sm text-ground-600">{sub}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${statusTone(file.status)}`}>
              {t(statusLabelKey(file.status))}
            </span>
            {file.status !== 'closed' && (
              <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${SUBSTATE_TONE[file.maintenance_substate]}`}
                data-testid="file-substate">
                {t(`admin.maintenance.substate.${file.maintenance_substate}`)}
              </span>
            )}
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${STANDING_TONE[file.standing]}`}>
              {t(`admin.scholars.standing.${file.standing}`)}
            </span>
            {fundedSince && (
              <span className="rounded-full bg-ground-100 px-2.5 py-0.5 text-xs font-medium text-ground-700">
                {t('admin.scholars.file.fundedSince', { date: formatDate(fundedSince) })}
              </span>
            )}
            {(helpWhat || help?.flagged) && (
              <span className="rounded-full bg-caution-50 px-2.5 py-0.5 text-xs font-medium text-caution-800" data-testid="file-asked-for-help">
                {helpWhat ? t('admin.scholars.mentoring.help.chip', { what: helpWhat }) : t('admin.scholars.mentoring.help.flaggedChip')}
              </span>
            )}
          </div>
        </div>
        {!asMentor && canAccess('/admin/scholarship', viewer, role?.permissions) && (
          <Link href={`/admin/scholarship/${file.id}`}
            className="inline-flex h-10 items-center rounded-lg border border-ground-300 bg-ground-0 px-4 text-sm text-ground-700 hover:bg-ground-50 max-md:h-11 max-md:w-full max-md:justify-center">
            {t('admin.scholars.file.viewApplication')}
          </Link>
        )}
        {!asMentor && (
          <div className="basis-full" ref={controlsRef}>
            <ScholarControls key={`${file.status}-${file.maintenance_substate}`} file={file} token={token}
              onChanged={() => setReloads((n) => n + 1)} />
          </div>
        )}
      </header>

      <PanelTabs tabs={tabs} active={tab} onSelect={setTab} ariaLabelKey="admin.scholars.file.tabsLabel" />

      {tab === 'overview' && (
        <div className="flex flex-wrap items-start gap-5">
          <section aria-label={t('admin.scholars.file.summary')}
            className="grid min-w-0 flex-[999_1_560px] grid-cols-1 gap-0 md:grid-cols-2 md:gap-4">
            {resultsCard}{moneyCard}{contractCard}{lettersCard}{seesMentors && mentorCard}{seesSurveys && surveysCard}
          </section>
          <div className="min-w-0 flex-[1_1_320px] space-y-5 lg:max-w-md">
            {/* THANKS-SCHOLARS: scholar maintenance; the buttons follow the served `may_decide`. */}
            <ScholarThanks id={file.id} token={token} />
            <ScholarActivity key={reloads} id={file.id} token={token} compact readOnly={!file.controls?.can_write_activity}
              canMarkStaffOnly={!!file.controls?.can_mark_staff_only} />
          </div>
        </div>
      )}
      {tab === 'results' && (
        <div className="max-w-3xl">
          <ScholarResults id={file.id} token={token} canReview={!!file.controls?.can_review_results}
            onChanged={() => setReloads((n) => n + 1)} />
        </div>
      )}
      {tab === 'money' && (
        <div className="max-w-3xl">
          <ScholarMoney id={file.id} token={token} links={moneyLinks.map((page) => ({
            page, href: `/admin/${page}${giftQuery}` }))} />
        </div>
      )}
      {tab === 'contract' && <div className="max-w-3xl"><ScholarContract id={file.id} token={token} /></div>}
      {tab === 'letters' && (
        <div className="max-w-4xl">
          <ScholarLetters id={file.id} token={token}
            canClose={(file.controls?.close_reasons.length ?? 0) > 0}
            onGoToClose={() => controlsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })}
            onChanged={() => setReloads((n) => n + 1)} />
        </div>
      )}
      {tab === 'mentoring' && seesMentors && <div className="max-w-4xl"><ScholarMentoring id={file.id} token={token} /></div>}
      {tab === 'surveys' && seesSurveys && <div className="max-w-3xl"><ScholarSurveys id={file.id} token={token}
        resultsLinks={mayOpen('/admin/programme/surveys', role)} /></div>}
      {tab === 'growth' && seesGrowth && <div className="max-w-3xl"><ScholarGrowth id={file.id} token={token}
        progressLinks={mayOpen('/admin/programme/development', role)} /></div>}
      {tab === 'activity' && <div className="max-w-3xl"><ScholarActivity key={reloads} id={file.id} token={token} readOnly={!file.controls?.can_write_activity}
        canMarkStaffOnly={!!file.controls?.can_mark_staff_only} /></div>}
    </div>
  )
}
