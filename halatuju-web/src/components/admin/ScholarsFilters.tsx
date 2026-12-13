'use client'

/**
 * The Scholars list's filter dropdowns and the removable chips (S6e part 1b-list).
 *
 * ⚠ WHAT IS OFFERED IS THE VIEWER'S (`ListViewer`, drawn from the served scope and the Mentoring door, never a
 * role name): a mentor sees no Status and no Mentor dropdown, and Mentoring offers "Asked for help" alone —
 * the server ignores the rest for them. A filter that has no dropdown option (a tile's or a card's
 * `standing=below_minimum`, `rhythm=`) shows as a removable chip, like Applications' band chip.
 */
import { useT } from '@/lib/i18n'
import {
  MENTORING_OPTIONS, MENTOR_MENTORING, RESULTS_OPTIONS, STATUS_OPTIONS,
  type ListViewer, type ScholarFilters,
} from '@/lib/scholarsList'

const SELECT = 'h-10 min-w-0 rounded-lg border border-ground-300 bg-ground-0 px-2 text-sm text-ground-700'

export interface MentorOption { id: number; name: string }

export function ScholarsFilterControls({ filters, onChange, viewer, mentors, intakes }: {
  filters: ScholarFilters
  onChange: (next: ScholarFilters) => void
  viewer: ListViewer
  mentors: MentorOption[]
  intakes: string[]
}) {
  const { t } = useT()
  const set = (patch: Partial<ScholarFilters>) => onChange({ ...filters, ...patch })
  const mentoringOptions = viewer.asMentor ? MENTOR_MENTORING : MENTORING_OPTIONS
  const mentorList = mentors.some((m) => String(m.id) === filters.mentor) || !filters.mentor
    ? mentors : [...mentors, { id: Number(filters.mentor), name: `#${filters.mentor}` }]
  const intakeList = intakes.includes(filters.intake) || !filters.intake ? intakes : [...intakes, filters.intake].sort()
  const any = t('admin.scholars.list.any')
  const mentoringLabel = (k: string) => t(`admin.scholars.filter.${k === 'no_mentor' ? 'noMentor'
    : k === 'asked_for_help' ? 'askedForHelp' : 'mentorConcerned'}`)
  return (
    <>
      {!viewer.asMentor && (
        <label className="flex flex-col gap-1 text-xs text-ground-600">
          {t('admin.scholars.list.filterStatus')}
          <select value={filters.status} onChange={(e) => set({ status: e.target.value as ScholarFilters['status'] })}
            className={SELECT} data-testid="filter-status">
            <option value="">{any}</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>{s === 'closed' ? t('admin.scholars.closed') : t(`admin.maintenance.substate.${s}`)}</option>
            ))}
          </select>
        </label>
      )}
      <label className="flex flex-col gap-1 text-xs text-ground-600">
        {t('admin.scholars.list.filterResults')}
        <select value={RESULTS_OPTIONS.some((o) => o === filters.standing) ? filters.standing : ''}
          onChange={(e) => set({ standing: e.target.value })} className={SELECT} data-testid="filter-results">
          <option value="">{any}</option>
          {RESULTS_OPTIONS.map((o) => (
            <option key={o} value={o}>{o === 'results_overdue' ? t('admin.scholars.list.overdue') : t(`admin.scholars.standing.${o}`)}</option>
          ))}
        </select>
      </label>
      {(viewer.asMentor || viewer.seesMentors) && (
        <label className="flex flex-col gap-1 text-xs text-ground-600">
          {t('admin.scholars.list.filterMentoring')}
          <select value={filters.mentoring} onChange={(e) => set({ mentoring: e.target.value })}
            className={SELECT} data-testid="filter-mentoring">
            <option value="">{any}</option>
            {mentoringOptions.map((o) => <option key={o} value={o}>{mentoringLabel(o)}</option>)}
          </select>
        </label>
      )}
      {!viewer.asMentor && viewer.seesMentors && (
        <label className="flex flex-col gap-1 text-xs text-ground-600">
          {t('admin.scholars.list.filterMentor')}
          <select value={filters.mentor} onChange={(e) => set({ mentor: e.target.value })}
            className={SELECT} data-testid="filter-mentor">
            <option value="">{any}</option>
            {mentorList.map((m) => <option key={m.id} value={String(m.id)}>{m.name}</option>)}
          </select>
        </label>
      )}
      <label className="flex flex-col gap-1 text-xs text-ground-600">
        {t('admin.scholars.list.filterIntake')}
        <select value={filters.intake} onChange={(e) => set({ intake: e.target.value })}
          className={SELECT} data-testid="filter-intake">
          <option value="">{any}</option>
          {intakeList.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
      </label>
    </>
  )
}

/** The removable chips for what has no dropdown option: a tile's `below_minimum`, a card's `rhythm`. */
export function ScholarsChips({ filters, onChange }: { filters: ScholarFilters; onChange: (next: ScholarFilters) => void }) {
  const { t } = useT()
  const chips: { key: string; label: string; clear: Partial<ScholarFilters> }[] = []
  if (filters.standing === 'below_minimum') {
    chips.push({ key: 'standing', label: t('admin.scholars.filter.underperforming'), clear: { standing: '' } })
  } else if (filters.standing && !(RESULTS_OPTIONS as readonly string[]).includes(filters.standing)) {
    chips.push({ key: 'standing', label: t(`admin.scholars.standing.${filters.standing}`), clear: { standing: '' } })
  }
  if (filters.rhythm) chips.push({ key: 'rhythm', label: t(`admin.scholars.list.rhythm.${filters.rhythm}`), clear: { rhythm: '' } })
  if (chips.length === 0) return null
  return (
    <div className="mb-3 flex flex-wrap gap-2" data-testid="scholar-chips">
      {chips.map((c) => (
        <span key={c.key} data-testid={`chip-${c.key}`}
          className="inline-flex min-h-8 items-center gap-1 rounded-full bg-info-50 py-0.5 pl-3 pr-1 text-xs font-medium text-info-700">
          {c.label}
          <button type="button" onClick={() => onChange({ ...filters, ...c.clear })}
            aria-label={t('admin.scholars.list.removeFilter', { label: c.label })}
            className="inline-flex size-6 items-center justify-center rounded-full hover:bg-info-100">×</button>
        </span>
      ))}
    </div>
  )
}
