/**
 * The Scholars list's filters, sorts and address-bar shape (S6e part 1b-list; plan 3a "Scholars list").
 *
 * Pure: no React, no fetch. The SERVER owns every filter and sort (`views_admin/scholars.py`): this module
 * only names them, reads them from `?…`, and writes them back, so the Overview's tiles and the mentor's
 * to-do cards (which carry the SAME query keys) open exactly the list they counted.
 *
 * ⚠ WHAT A ROLE MAY USE IS DRAWN FROM SERVED FACTS (`ListViewer`: scope + the Mentoring read door), never a
 * role name; and a filter the viewer may not use is dropped HERE too (`allowedFilters`), so a stale link
 * never shows a chip for something the server ignores.
 */
import type { ScholarListQuery } from '@/lib/admin-api'

export type StatusFilter = '' | 'on_track' | 'probation' | 'on_hold' | 'ready_to_close' | 'closed'

export interface ScholarFilters {
  status: StatusFilter
  /** A standing word, `results_overdue`, or `below_minimum` (a tile's; it has no dropdown option). */
  standing: string
  mentoring: string
  /** The current mentor's id, as digits. */
  mentor: string
  /** The round's year, as digits. */
  intake: string
  /** meeting_due | first_meeting | not_met (a card's or tile's; no dropdown option). */
  rhythm: string
}

export const NO_FILTERS: ScholarFilters = { status: '', standing: '', mentoring: '', mentor: '', intake: '', rhythm: '' }

/** What this viewer may use — read from the served scope and door, never a role name. */
export interface ListViewer {
  /** Reads the list AS A MENTOR (the server's served `scope` 'mentor'): no status, no hold, no mentor filter. */
  asMentor: boolean
  /** Holds the Mentoring read door (an admin who sees mentors). A mentor-only reader always may. */
  seesMentors: boolean
  /** S6e 1c: a `scholars`-scope seat WITHOUT the Mentoring read that mentors now (the served `role.mentoring`):
   *  its own `?mentor=` (My pending's card) and `?rhythm=` are honoured by the server (the mentor path). */
  mentorsNow?: boolean
}

export const STATUS_OPTIONS: readonly Exclude<StatusFilter, ''>[] = ['on_track', 'probation', 'on_hold', 'ready_to_close', 'closed']
/** The Results dropdown: the five standing words plus Overdue (`results_overdue`). */
export const RESULTS_OPTIONS = ['performing', 'underperforming', 'failing', 'awaiting_review', 'no_result_yet', 'results_overdue'] as const
export const MENTORING_OPTIONS = ['no_mentor', 'asked_for_help', 'mentor_concerned'] as const
/** The one Mentoring filter a mentor may use (the server ignores the rest for them). */
export const MENTOR_MENTORING = ['asked_for_help'] as const
export const RHYTHMS = ['meeting_due', 'first_meeting', 'not_met'] as const
const STANDING_WORDS = ['performing', 'underperforming', 'failing', 'not_submitted', 'awaiting_review', 'no_result_yet',
  'results_overdue', 'below_minimum']
const SUBSTATES = ['on_track', 'probation', 'ready_to_close']

/** The list's sortable columns, each the SERVER's `?sort=` key (a leading `-` is descending). */
export type SortKey = 'name' | 'year' | 'cgpa' | 'due' | 'met' | 'status'
export const FIRST_DIR: Record<SortKey, 'asc' | 'desc'> = {
  name: 'asc', year: 'asc', cgpa: 'desc', due: 'asc', met: 'desc', status: 'asc' }
export const SORT_KEYS: readonly SortKey[] = ['name', 'year', 'cgpa', 'due', 'met', 'status']

/** The sorts a viewer is offered (the Sort menu on a phone; the headers on a desktop). `met` is the Mentoring tab's;
 *  `status` only where the server serves the status (scope 'all': a mentor's rows carry none, S6e 1c (e)). */
export function sortKeys(v: ListViewer): SortKey[] {
  const keys: SortKey[] = ['name', 'year', 'cgpa', 'due']
  if (v.asMentor || v.seesMentors) keys.push('met')
  if (!v.asMentor) keys.push('status')
  return keys
}

/** The filters in the address bar (`?substate=&on_hold=1&closed=1&standing=&mentoring=&mentor=&intake=&rhythm=`). */
export function readFilters(search: string): ScholarFilters {
  const p = new URLSearchParams(search)
  const f = { ...NO_FILTERS }
  const sub = p.get('substate') ?? ''
  if (p.get('closed') === '1') f.status = 'closed'
  else if (p.get('on_hold') === '1' || sub === 'on_hold') f.status = 'on_hold'
  else if (SUBSTATES.includes(sub)) f.status = sub as StatusFilter
  const standing = p.get('standing') ?? ''
  if (STANDING_WORDS.includes(standing)) f.standing = standing
  const mentoring = p.get('mentoring') ?? ''
  if ((MENTORING_OPTIONS as readonly string[]).includes(mentoring)) f.mentoring = mentoring
  const digits = (v: string | null) => (v && /^\d{1,9}$/.test(v) ? String(Number(v)) : '')
  f.mentor = digits(p.get('mentor'))
  f.intake = digits(p.get('intake'))
  const rhythm = p.get('rhythm') ?? ''
  if ((RHYTHMS as readonly string[]).includes(rhythm)) f.rhythm = rhythm
  return f
}

/** Drop what the server would ignore for this viewer (their link may name more than they may use). */
export function allowedFilters(f: ScholarFilters, v: ListViewer): ScholarFilters {
  const mentoringOk = v.asMentor ? (MENTOR_MENTORING as readonly string[]).includes(f.mentoring)
    : v.seesMentors
  return {
    ...f,
    status: v.asMentor ? '' : f.status,
    mentoring: f.mentoring && mentoringOk ? f.mentoring : '',
    mentor: v.asMentor || !(v.seesMentors || v.mentorsNow) ? '' : f.mentor,
    // The mentor path (`mentorsNow`): the rhythm rides only with their own `?mentor=` (the server's rule).
    rhythm: v.asMentor || v.seesMentors || (v.mentorsNow && f.mentor) ? f.rhythm : '',
  }
}

/** The address bar's query for these filters; other params (`programme`, …) are the caller's to keep. */
export function writeFilters(search: string, f: ScholarFilters): string {
  const p = new URLSearchParams(search)
  for (const k of ['substate', 'on_hold', 'closed', 'standing', 'mentoring', 'mentor', 'intake', 'rhythm']) p.delete(k)
  if (f.status === 'closed') p.set('closed', '1')
  else if (f.status === 'on_hold') p.set('on_hold', '1')
  else if (f.status) p.set('substate', f.status)
  if (f.standing) p.set('standing', f.standing)
  if (f.mentoring) p.set('mentoring', f.mentoring)
  if (f.mentor) p.set('mentor', f.mentor)
  if (f.intake) p.set('intake', f.intake)
  if (f.rhythm) p.set('rhythm', f.rhythm)
  return p.toString()
}

/** The server query for these filters (after `allowedFilters`). */
export function queryFor(f: ScholarFilters): ScholarListQuery {
  return {
    closed: f.status === 'closed',
    on_hold: f.status === 'on_hold',
    substate: f.status && f.status !== 'closed' && f.status !== 'on_hold' ? f.status : '',
    standing: f.standing,
    mentoring: f.mentoring as ScholarListQuery['mentoring'],
    mentor: f.mentor,
    intake: f.intake,
    rhythm: f.rhythm,
  }
}

/** How many filters are set (the phone's "Filters (n)" badge). */
export function activeCount(f: ScholarFilters): number {
  return [f.status, f.standing, f.mentoring, f.mentor, f.intake, f.rhythm].filter(Boolean).length
}

/** The Scholars list URL a link carries: `/admin/scholars?<the served filter>` (a tile's or a card's `filter`). */
export function listHref(filter: Record<string, string | number | null | undefined> | undefined): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(filter ?? {})) {
    if (v !== null && v !== undefined && v !== '') p.set(k, String(v))
  }
  const qs = p.toString()
  return `/admin/scholars${qs ? `?${qs}` : ''}`
}

/** `YYYY-MM-DD…` as DD-MM-YYYY (the house format for these screens), read by hand so no timezone moves the day. */
export function dmy(value: string | null | undefined): string {
  const m = typeof value === 'string' ? value.match(/^(\d{4})-(\d{2})-(\d{2})/) : null
  return m ? `${m[3]}-${m[2]}-${m[1]}` : ''
}

/** `YYYY-MM` as MM-YYYY ("since 03-2025"). */
export function monthYear(value: string | null | undefined): string {
  const m = typeof value === 'string' ? value.match(/^(\d{4})-(\d{2})/) : null
  return m ? `${m[2]}-${m[1]}` : ''
}

/** Whole days from `due` (a date) to `today`, when `due` has passed; else 0. Display only: the server says who is overdue. */
export function daysLate(due: string | null | undefined, today: Date = new Date()): number {
  const m = typeof due === 'string' ? due.match(/^(\d{4})-(\d{2})-(\d{2})/) : null
  if (!m) return 0
  const a = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
  const b = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.max(0, Math.round((b - a) / 86400000))
}
