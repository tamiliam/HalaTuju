'use client'
// Scholars — every funded student from award acceptance to closure (student maintenance Sprint 2).
// Design of record: the owner-approved canvas, 2026-10-29 (list artboard).
//
// ⚠ WHO IS LISTED, AND WHO MAY SEE IT, ARE THE SERVER'S (`views_admin/scholars.py`): the maintenance
// predicate decides the population, and the reader is the `scholars` key's (sprint S1, `base.scholars_scope`;
// no longer the Applications rule): a holder reads the organisation, everyone else is refused. This page draws what it is
// handed and filters on the server, so a page of 25 is the right 25 of the whole list.
//
// S6e part 1b-list: dropdown filters + chips from the URL (the Overview's tiles and the mentor's cards open it
// filtered), seven columns (a mentor's five plus Last met), the whole row opens the file; role differences are drawn
// from served data (scope + the Mentoring door), never a role name.
// S6e part 1c (d): "as a mentor" is the list's SERVED `scope` ('mentor'); before the first answer it is the seat's
// keys (no Scholars key = the server can only answer in the mentor scope). The Intake dropdown offers the served
// `intakes`; the Status sort is offered only where the server serves a status (scope 'all').
//
// ⚠ NO STANDING IS JUDGED HERE. The server's `standing` (S4a, `standing.py`: the latest ACCEPTED
// result against the organisation's thresholds) is drawn as it comes; "Underperforming" asks the
// server (`standing=below_minimum`); "Results overdue" (S4b) asks `standing=results_overdue`.
// ⚠ S7b: the Mentor column, the "No mentor" / "Asked for help" pills and the row's "Asked for help"
// chip are for whoever opens the door `mentoring_read` (the served keys, TD-623); the server leaves those
// keys out for the rest, and ignores the filter. S7c adds the "Mentor concerned" chip and pill on the same terms.

import { useEffect, useMemo, useRef, useState } from 'react'
import { useAdminAuth } from '@/lib/admin-auth-context'
import { useT } from '@/lib/i18n'
import { ScholarsChips, ScholarsFilterControls, type MentorOption } from '@/components/admin/ScholarsFilters'
import ScholarsPhoneTools from '@/components/admin/ScholarsPhoneTools'
import ScholarsTable from '@/components/admin/ScholarsTable'
import { Pagination } from '@/components/Pagination'
import { ChooseFromScope } from '@/components/admin/ChooseProgramme'
import { canAccess, effectiveRole } from '@/lib/navigation'
import { holdsDoor, readsAllScholars } from '@/lib/pageGuard'
import { useProgrammeParam, useProgrammeScope } from '@/lib/programmeScope'
import { useGiftGate } from '@/lib/useGiftGate'
import { SCHOLARS_LIST_NAV, writeListNav } from '@/lib/listNav'
import {
  FIRST_DIR, NO_FILTERS, SORT_KEYS, activeCount, allowedFilters, queryFor, readFilters, sortKeys, writeFilters,
  type ListViewer, type ScholarFilters, type SortKey,
} from '@/lib/scholarsList'
import { DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS, nextSort, type SortDir } from '@/lib/tableView'
import { getMentors, getScholars, type ScholarList } from '@/lib/admin-api'
import { lazySource } from '@/components/source/LazySource'

const SourceScholars = lazySource(() => import('@/components/source/SourceScholars').then((m) => m.default))

// ⚠ A SOURCE USER GETS ITS OWN SCREEN (source sign-in, 2026-10-30), chosen BEFORE any staff hook
// runs: the staff body calls staff endpoints, which refuse the role. The source component calls
// `admin/source/` only (`components/source/noStaffCalls.test.tsx`).
export default function ScholarsPage() {
  const { role } = useAdminAuth()
  return role?.role === 'source_partner' ? <SourceScholars /> : <StaffScholarsPage />
}

function StaffScholarsPage() {
  const { token, role } = useAdminAuth()
  const { t } = useT()
  // Sprint S1 (S1-h): staff who mentor open it by their mentor record, as My students.
  const allowed = canAccess('/admin/scholars', effectiveRole(role), role?.permissions, role?.mentoring)
  const seesMentors = holdsDoor(role, 'mentoring_read')   // T5c P4: the server's door; TD-623: keys only
  const programme = useProgrammeParam()
  const { programme: scoped } = useProgrammeScope()
  // Anyone viewing AS A MENTOR has no gift to choose (S1-h: the server lists their own current students,
  // across gifts). Before the list answers, that is a seat without the Scholars key (the server can only answer it
  // in the mentor scope); after, it is the SERVED `scope` (S6e 1c (d)), never a role name.
  const giftGate = useGiftGate(role)
  const keyless = !readsAllScholars(role)
  const [servedScope, setServedScope] = useState<'all' | 'mentor' | null>(null)
  const asMentor = servedScope ? servedScope !== 'all' : keyless   // the served scope: 'all' or 'mentor'
  const gate = keyless ? 'open' : giftGate
  // The mentor path (S6e 1c): a Scholars-key seat without the Mentoring read that mentors now (served `mentoring`).
  const mentorsNow = !asMentor && !seesMentors && role?.mentoring === true
  const viewer: ListViewer = useMemo(() => ({ asMentor, seesMentors: seesMentors || asMentor, mentorsNow }),
    [asMentor, seesMentors, mentorsNow])

  // The filters are read ONCE from the address bar, then the controls own them and the bar follows.
  const [filters, setFiltersState] = useState<ScholarFilters>(NO_FILTERS)
  const [urlRead, setUrlRead] = useState(false)
  const [typed, setTyped] = useState('')
  const [search, setSearch] = useState('')
  const searchRef = useRef('')
  searchRef.current = search
  const [sort, setSort] = useState<{ key: SortKey; dir: SortDir }>({ key: 'name', dir: 'asc' })
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE)
  const [data, setData] = useState<ScholarList | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [mentors, setMentors] = useState<MentorOption[]>([])
  const [intakes, setIntakes] = useState<string[]>([])

  useEffect(() => {
    const q = new URLSearchParams(window.location.search)
    setFiltersState(readFilters(window.location.search))
    // Back from a file lands on the same page, sort and search (they travel in the address bar with the filters).
    const pg = parseInt(q.get('page') ?? '', 10)
    if (pg > 0) setPage(pg)
    const sk = q.get('sort') ?? ''
    const key = sk.replace(/^-/, '') as SortKey
    if ((SORT_KEYS as readonly string[]).includes(key)) setSort({ key, dir: sk.startsWith('-') ? 'desc' : 'asc' })
    const typedQ = q.get('q') ?? ''
    if (typedQ) { setTyped(typedQ); setSearch(typedQ) }
    setUrlRead(true)
  }, [])
  useEffect(() => {
    if (!urlRead) return
    const p = new URLSearchParams(writeFilters(window.location.search, filters))
    for (const k of ['page', 'sort', 'q']) p.delete(k)
    if (page > 1) p.set('page', String(page))
    if (sort.key !== 'name' || sort.dir !== 'asc') p.set('sort', `${sort.dir === 'desc' ? '-' : ''}${sort.key}`)
    if (search) p.set('q', search)
    const qs = p.toString()
    if (qs === window.location.search.replace(/^\?/, '')) return
    window.history.replaceState(window.history.state, '', window.location.pathname + (qs ? `?${qs}` : ''))
  }, [urlRead, filters, page, sort, search])
  const setFilters = (next: ScholarFilters) => { setFiltersState(next); setPage(1) }
  // What the server would ignore for this viewer is not asked (and shows no chip).
  const effective = useMemo(() => allowedFilters(filters, viewer), [filters, viewer])

  // The search box settles before it asks (a request per keystroke would race itself).
  useEffect(() => {
    // Only a CHANGED search returns to page 1 (a restored one must keep its page).
    const id = setTimeout(() => { if (typed !== searchRef.current) { setSearch(typed); setPage(1) } }, 300)
    return () => clearTimeout(id)
  }, [typed])

  // The Mentor dropdown's names: the same door as the column (`mentoring.view`).
  useEffect(() => {
    if (!token || !allowed || asMentor || !seesMentors) return
    getMentors({ token }).then((d) => setMentors(d.mentors.map((m) => ({ id: m.id, name: m.name })))).catch(() => {})
  }, [token, allowed, asMentor, seesMentors])

  // ⚠ ONLY THE NEWEST READ MAY LAND (the TD-298 ticket).
  const latest = useRef(0)
  const failedText = useRef('')
  failedText.current = t('admin.scholars.loadFailed')
  useEffect(() => {
    const ticket = ++latest.current
    if (!urlRead || !token || !allowed || gate !== 'open') { setLoading(false); return }
    setLoading(true); setError('')
    getScholars({
      programme, ...queryFor(effective), search,
      sort: `${sort.dir === 'desc' ? '-' : ''}${sort.key}`, page, page_size: pageSize,
    }, { token })
      .then((d) => {
        if (ticket !== latest.current) return
        setData(d)
        if (d.scope) setServedScope(d.scope)
        // S6e 1c (e): the years the server says this caller may filter by (newest first).
        setIntakes((d.intakes ?? []).map(String))
        // Prev/next in the file: this page's ids, where they sit in the whole list, and the way back (with the filters).
        writeListNav(SCHOLARS_LIST_NAV, {
          ids: d.results.map((r) => r.id),
          backHref: `/admin/scholars${window.location.search}`,
          labelKey: 'admin.scholars.list.back',
          offset: (d.page - 1) * pageSize, listTotal: d.count,
        })
      })
      .catch(() => { if (ticket === latest.current) setError(failedText.current) })
      .finally(() => { if (ticket === latest.current) setLoading(false) })
  }, [urlRead, token, allowed, gate, programme, effective, search, sort, page, pageSize])

  if (role && !allowed) return <p className="text-critical-600">{t('apiErrors.superAdminRequired')}</p>
  if (gate === 'wait') return <p className="text-ground-400" data-testid="gift-wait">{t('common.loading')}</p>
  if (gate === 'ask') {
    return (
      <div data-testid="scholars-choose">
        <h1 className="text-2xl font-semibold text-ground-900">{t('admin.scholars.title')}</h1>
        <ChooseFromScope />
      </div>
    )
  }

  const rows = data?.results ?? []
  const total = data?.count ?? 0
  const keys = sortKeys(viewer)
  // The own-scholars path: a seat that mentors now, filtered to its own `?mentor=`, and the server served the
  // mentoring row keys, so Last met is drawn as for a mentor. The columns follow the filter and the served keys,
  // never the served `acts_as_mentor` (in scope 'all' that follows the page and filters, so it would flip).
  const ownPath = mentorsNow && !!effective.mentor && rows.some((r) => r.last_met !== undefined)
  const onSort = (col: SortKey) => { setSort(nextSort(sort, col, FIRST_DIR[col])); setPage(1) }
  const controls = (
    <ScholarsFilterControls filters={effective} onChange={setFilters} viewer={viewer} mentors={mentors}
      intakes={effective.intake && !intakes.includes(effective.intake) ? [effective.intake, ...intakes] : intakes} />
  )
  const title = !asMentor && scoped
    ? t('admin.scholars.list.title', { programmeName: scoped.name }) : t('admin.scholars.title')

  return (
    <div>
      <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-ground-900">{title}</h1>
          <p className="mt-1 text-sm text-ground-600" data-testid="scholars-count">
            {data ? t('admin.scholars.list.countSubtitle', { count: String(total) }) : t('admin.scholars.subtitle')}
          </p>
        </div>
        <label className="flex flex-col gap-1 text-xs text-ground-600">
          {t('admin.scholars.search')}
          <input type="search" value={typed} onChange={(e) => setTyped(e.target.value)}
            placeholder={t(asMentor ? 'admin.scholars.list.searchMentor' : 'admin.scholars.list.searchAdmin')}
            className="h-10 w-72 max-w-full rounded-lg border border-ground-300 px-3 text-sm focus:border-info-500 focus:ring-2 focus:ring-info-500" />
        </label>
      </header>

      <div className="mb-3 hidden flex-wrap items-end gap-3 md:flex" data-testid="scholar-filters">{controls}</div>
      <div className="mb-3">
        <ScholarsPhoneTools filters={controls} activeFilters={activeCount(effective)} sortKeys={keys}
          sort={sort.key} sortDir={sort.dir} count={data ? total : null}
          onSort={(key, dir) => { setSort({ key, dir }); setPage(1) }} />
      </div>
      <ScholarsChips filters={effective} onChange={setFilters} />

      {error && <p className="mb-3 text-sm text-critical-600">{error}</p>}

      <ScholarsTable rows={rows} showMentor={seesMentors && !asMentor} showLastMet={asMentor || ownPath} sort={sort}
        onSort={onSort} loading={loading}
        emptyText={search ? t('admin.scholars.emptySearch') : t('admin.scholars.empty')} />

      <Pagination page={data?.page ?? page} totalPages={Math.max(1, Math.ceil(total / pageSize))}
        total={total} pageSize={pageSize} onPageChange={setPage}
        pageSizeOptions={PAGE_SIZE_OPTIONS}
        onPageSizeChange={(n) => { setPageSize(n); setPage(1) }} />
    </div>
  )
}
