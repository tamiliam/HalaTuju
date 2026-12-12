/**
 * Student maintenance Sprint 2: the officer's Scholars list, maintenance file and activity log.
 *
 * ⚠ Who may read is the SERVER's (`views_admin/scholars.py`, `base.scholars_scope` — since sprint S1 the
 * `scholars` key, no longer the Applications rule). Nothing here decides it.
 * ⚠ Money arrives as a STRING and stays one (the Payments rule) — format at the edge.
 * ⚠ `standing` is the SERVER's (S4a `standing.py`: the latest ACCEPTED result against the
 * organisation's thresholds); the screen must never judge a CGPA itself.
 */
import { adminFetch, adminMutate } from './client'
import type { ApiOptions } from './client'
import type { ClosureReason, MaintenanceSubstate } from './lifecycle'
/** S4a: `standing.py`, from the latest ACCEPTED result and the organisation's thresholds. */
export type ScholarStanding = 'performing' | 'underperforming' | 'failing' | 'not_submitted' | 'awaiting_review'
  | 'no_result_yet'

export interface ScholarResult { cgpa: string | null; semester: string; at: string }
export interface ScholarGift { code: string; name: string }

export interface ScholarRow {
  id: number
  name: string
  gift: ScholarGift | null
  course: string
  institution: string
  status: string
  maintenance_substate: MaintenanceSubstate
  is_on_hold: boolean
  latest_result: ScholarResult | null
  /** A result is waiting for an officer's review. */
  pending_review?: boolean
  standing: ScholarStanding
  /** S4b: her earliest open result term's due date (a past date = late), or null. */
  next_due?: string | null
  /** S7b: the current mentor's name (null: none). ABSENT for a role without the Mentoring tab. */
  mentor?: string | null
  /** S7b: asked for help with university or scholarship applications, or flagged by staff. */
  asked_for_help?: boolean
  /** S7c: the mentor raised a concern staff have not marked handled (absent without the Mentoring tab). */
  mentor_concerned?: boolean
  last_activity_at: string | null
}

export interface ScholarSummary {
  in_programme: number
  on_hold: number
  probation: number
  ready_to_close: number
  closed: number
  /** S4a: in maintenance with a latest accepted CGPA under the organisation's minimum. */
  below_minimum: number
  /** S4b: an open result term past its due date and the organisation's grace. */
  results_overdue: number
  /** S7b: in maintenance with no current mentor (absent for a role without the Mentoring tab). */
  no_mentor?: number
  /** S7b: in maintenance and asked for help (absent for a role without the Mentoring tab). */
  asked_for_help?: number
  /** S7c: in maintenance with a concern not yet handled (absent for a role without the Mentoring tab). */
  mentor_concerned?: number
}

/**
 * S6e 1a-A: a row of the Scholars LIST — a ScholarRow plus the facts the redesigned list draws. A mentor's row
 * carries no status, sub-state, hold or last activity (the server drops them), so those are optional here.
 */
export interface ScholarListRow extends Omit<ScholarRow, 'status' | 'maintenance_substate' | 'is_on_hold' | 'last_activity_at'> {
  status?: string
  maintenance_substate?: MaintenanceSubstate
  is_on_hold?: boolean
  last_activity_at?: string | null
  /** The round's year (the Intake filter). */
  intake?: number | null
  /** Year of funding and the month it began (`YYYY-MM`); null when never funded. */
  year?: { number: number; since: string } | null
  /** The latest meeting day. An admin: under the current mentoring; a mentor: THEIR OWN meetings. */
  last_met?: string | null
  /** The day the next meeting is due (the mentor's rhythm). */
  next_meeting_due?: string | null
  /** A mentor's row also carries the scholar's phone. */
  phone?: string
}

export interface ScholarList {
  summary: ScholarSummary
  count: number
  page: number
  page_size: number
  results: ScholarListRow[]
  /** S6e 1c (d): the scope the list was served in ('mentor': the caller's own current scholars). */
  scope?: 'all' | 'mentor'
  /** S6e 1c (e): the round years this caller may filter by, newest first. */
  intakes?: number[]
  /** S6e 1c (d): this caller mentors at least one row of the page now. */
  acts_as_mentor?: boolean
  /** S6e 1c (d): the page's rows this caller mentors now (every row in the mentor scope). */
  mentee_ids?: number[]
}

export interface ScholarListQuery {
  programme?: string
  closed?: boolean
  substate?: MaintenanceSubstate | ''
  search?: string
  sort?: string
  /** S4a: 'below_minimum' narrows to the Underperforming filter; S6e 1a-A: or one standing word. */
  standing?: string
  /** S7b: the Mentoring filter (a mentor's is 'asked_for_help' only; the server ignores the rest). */
  mentoring?: 'no_mentor' | 'asked_for_help' | 'mentor_concerned' | ''
  /** S6e 1a-A: a hold (the Overview's "On hold" tile: `?on_hold=1`). */
  on_hold?: boolean
  /** S6e 1a-A: the round's year. */
  intake?: string
  /** S6e 1a-A: the current mentor's id (an admin who reads Mentoring; ignored for a mentor). */
  mentor?: string
  /** S6e 1a-A: meeting_due | first_meeting | not_met (the to-do cards and the "Not met" tile). */
  rhythm?: string
  page?: number
  page_size?: number
}

export interface ScholarFile extends Omit<ScholarRow, 'mentor' | 'asked_for_help' | 'mentor_concerned' | 'last_activity_at'> {
  in_maintenance: boolean
  has_file: boolean
  closure_reason: string
  awarded_at: string | null
  vircle_activated_at: string | null
  closed_at: string | null
  /** ABSENT for a mentor (`MENTOR_FILE_KEYS`): no Sponsorship tab. */
  money?: {
    award_amount: string | null
    paid_to_date: string
    remaining: string | null
    last_payment: { amount: string; at: string } | null
  }
  contract?: { exists: boolean; status: string | null }
  /** S6e 1a-B: "About this scholar", the sponsors' anonymised text, ONLY while published (else ''); absent for most. */
  anon_profile?: string
  /** S6e 1a-A: the mentor's own last meeting. */
  last_met?: string | null
  /** A mentor's contact strip (`mentor_desk.contact_of`). S6e 1c: served only to the CURRENT mentor or the
   *  case's Applications reader; absent otherwise, and then no Call or Email is drawn. */
  phone?: string
  email?: string
  /** S6e 1c: the intake year (the award's year). */
  intake?: number | null
  /** S6e 1c: when the next meeting is due (ISO; the header shows it DD/MM/YYYY via `formatDate`). Served only to a
   *  Mentoring reader or the current mentor; ABSENT otherwise. */
  next_meeting_due?: string | null
  /** S6e 1c: the current mentor flagged a worry. Same readers as `next_meeting_due`. */
  mentor_concerned?: boolean
  /** S6e 1c round 2: this seat is the scholar's CURRENT mentor (the list's `mentee_ids` meaning), in either scope.
   *  The ONE answer the file's mentor controls (Log a meeting, Mark reviewed, the note box) are drawn from. */
  is_your_mentee?: boolean
  /** S4a: the organisation's thresholds the standing was judged by. */
  thresholds?: { minimum: string; failing: string }
  /** S4b: when her next result is due (null: no open term). */
  next_due?: string | null
  /** S7b: the Overview's mentor card (null: none). ABSENT for a role without the Mentoring tab. */
  mentor?: { name: string; since: string; meetings: number } | null
  /** S7b: what the scholar asked for (absent for a role without the Mentoring tab). */
  asked_for_help?: { university: boolean; scholarship: boolean; flagged: boolean }
  /** S6b: the Overview's letters card — counts and the newest three. */
  letters?: {
    count: number
    awaiting: number
    overdue: number
    latest: { kind: string; subject: string; issued_at: string; state: string }[]
  }
  last_activity_at?: string | null
  /** Maintenance S3: what the header may OFFER this officer (the server judges every request again). */
  controls?: ScholarControls
  /** Sprint S1 (S1-h): this reader reads the file as its MENTOR — every tab, read-only (the server's
   *  `scholars_scope` 'mentor'). Absent on an older payload: not a mentor view. */
  mentor_view?: boolean
}

export interface ScholarControls {
  /** S4a: may accept or query a result (a write on the case, while she is in maintenance). */
  can_review_results?: boolean
  /** May write this case and the case takes a sub-state. */
  can_set_substate: boolean
  /** May move it to or from `on_hold` (payments rights — S1 M1). */
  can_hold: boolean
  /** The closure reasons for this status; empty when a close would be refused or is not theirs. */
  close_reasons: ClosureReason[]
  /** 'sponsorship_open' for an awarded case still holding the sponsor's offer (TD-366); '' otherwise. */
  close_refusal: '' | 'sponsorship_open'
  /** Sprint S1 (access): the activity door's answer — a `scholars` holder on an open file. Absent = no box. */
  can_write_activity?: boolean
  /** S5: a Staff only note is open to this caller (never a mentor, owner 3 Dec Q3). */
  can_mark_staff_only?: boolean
}

export type ActivityKind = 'note' | 'call' | 'meeting' | 'email' | 'system'
export interface ScholarActivity {
  id: number
  kind: ActivityKind
  /** A system event code ('' for a manual entry). */
  event: string
  body: string
  meta: Record<string, unknown>
  actor_email: string
  /** Sprint P1: who wrote it — a name and a signed photo link (about an hour), or `null` for a fully
   *  automatic row (the System icon). `name` is '' for a mentor this viewer may not be told about.
   *  Optional so an older payload, and the fixtures that build one, still type. */
  actor?: ActivityActor | null
  /** Staff-only. Nothing in this log is ever shown to a student today. */
  internal: boolean
  created_at: string
}
export interface ActivityActor {
  name: string
  photo_url: string | null
  kind: 'staff' | 'mentor' | 'scholar' | 'unknown'
}
/** Sprint P1, P1-f: the log's filter — every row, every manual kind, or the system's rows. */
export type ActivityShow = 'all' | 'notes' | 'system'
export interface ScholarActivityPage {
  count: number
  page: number
  page_size: number
  /** The per-filter totals for the Activity tab's pills (the viewer's own rows only). */
  counts?: Record<ActivityShow, number>
  results: ScholarActivity[]
}

const BASE = '/api/v1/admin/scholarship/scholars/'

export function scholarsQuery(q: ScholarListQuery): string {
  const p = new URLSearchParams()
  if (q.programme) p.set('programme', q.programme)
  if (q.closed) p.set('closed', '1')
  if (q.substate) p.set('substate', q.substate)
  // `search` is NOT put in the URL: getScholars sends it in the X-Search-Term header (TD-421).
  if (q.sort) p.set('sort', q.sort)
  if (q.standing) p.set('standing', q.standing)
  if (q.mentoring) p.set('mentoring', q.mentoring)
  if (q.on_hold) p.set('on_hold', '1')
  if (q.intake) p.set('intake', q.intake)
  if (q.mentor) p.set('mentor', q.mentor)
  if (q.rhythm) p.set('rhythm', q.rhythm)
  if (q.page) p.set('page', String(q.page))
  if (q.page_size) p.set('page_size', String(q.page_size))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export async function getScholars(q: ScholarListQuery, options?: ApiOptions) {
  return adminFetch<ScholarList>(`${BASE}${scholarsQuery(q)}`, options, q.search)
}

export async function getScholarFile(id: number, options?: ApiOptions) {
  return adminFetch<ScholarFile>(`${BASE}${id}/`, options)
}

/** Newest first; `page` / `page_size` / `show` are filtered and paged ON THE SERVER (P1-f). */
export async function getScholarActivity(
  id: number,
  options?: ApiOptions & { page?: number; page_size?: number; show?: ActivityShow; counts?: boolean },
) {
  const { page, page_size, show, counts, ...rest } = options ?? {}
  const p = new URLSearchParams()
  if (page && page > 1) p.set('page', String(page))
  if (page_size) p.set('page_size', String(page_size))
  if (show && show !== 'all') p.set('show', show)
  if (counts === false) p.set('counts', '0')   // no filter pills to fill: skip the grouped count
  const qs = p.toString()
  return adminFetch<ScholarActivityPage>(`${BASE}${id}/activity/${qs ? `?${qs}` : ''}`, rest)
}

/** S4a — one result on the officer's Results tab: the student's figures, the review, the slip. */
export interface ScholarResultRow {
  id: number
  semester: string
  cgpa: string | null
  graduated: boolean
  note: string
  created_at: string
  review_status: 'pending' | 'accepted' | 'queried'
  review_note: string
  reviewed_by: string
  reviewed_at: string | null
  slip: { url: string | null; filename: string; content_type: string } | null
}

export async function getScholarResults(id: number, options?: ApiOptions) {
  return adminFetch<{ results: ScholarResultRow[] }>(`${BASE}${id}/results/`, options)
}

/** S5a: the Money tab. Every amount a STRING (format at the edge). `spending` is ABSENT unless the
 *  viewer holds the `spending` permission — never null. */
export interface ScholarMoney {
  award_amount: string | null
  paid_to_date: string
  remaining: string
  /** S6e part 1a-E: `reference` only for a reader holding the payment runs read (owner ruling 1, 12 Dec 2026). */
  releases: { amount: string; released_on: string | null; label: string; reference?: string }[]
  /** S6e part 1a-E: EVERY tranche. `payment_run` and `reference` are ABSENT without the payment runs read. */
  disbursements?: ScholarTranche[]
  spending?: {
    /** Her current result term's start (`term`), else the day she was funded (`funded`). */
    since: string | null
    basis: 'term' | 'funded' | 'all'
    spent: string
    as_at: string | null
    /** EVERY category (unfolded, as the Spending page lists them), by CODE — translate it. */
    categories: { code: string; total: string }[]
  }
}

export interface ScholarTranche {
  date: string | null
  amount: string
  status: string
  payment_run?: { id: number; name: string } | null
  reference?: string
}

/** S6e part 1a-E: one sponsor row of `GET admin/sponsorships/?application=<id>` (the Sponsorship tab). */
export interface ScholarSponsorRow {
  id: number
  status: string
  amount: string
  offered_at: string | null
  decided_at: string | null
  sponsor: { id: number; name: string; email: string }
}

export async function getScholarSponsors(id: number, options?: ApiOptions) {
  return adminFetch<{ sponsorships: ScholarSponsorRow[] }>(`/api/v1/admin/sponsorships/?application=${id}`, options)
}

export interface ScholarContractParty {
  role: 'student' | 'guarantor' | 'foundation' | 'witness'
  name: string
  relationship?: string
  title?: string
  organisation?: string
  signed_on: string | null
}

/** S5a: the Contract tab — a platform-signed (countersigned) agreement, or `{exists: false}`.
 *  `witnessed` says whether the (non-blocking) witness has signed too. `pdf_url` is null unless the
 *  read asked for a link (`link: true`); it lives `pdf_expires_in` seconds. */
export type ScholarContract =
  | { exists: false }
  | { exists: true; executed_on: string | null; witnessed: boolean; version: string;
      parties: ScholarContractParty[]; pdf_url: string | null; pdf_expires_in: number }

export async function getScholarMoney(id: number, options?: ApiOptions) {
  return adminFetch<ScholarMoney>(`${BASE}${id}/money/`, options)
}

/** `link: true` mints a five-minute PDF link — only when someone opens the PDF (review L6). */
export async function getScholarContract(id: number, options?: ApiOptions & { link?: boolean }) {
  const { link, ...rest } = options ?? {}
  return adminFetch<ScholarContract>(`${BASE}${id}/contract/${link ? '?link=1' : ''}`, rest)
}

export async function reviewScholarResult(
  id: number, resultId: number, review: { decision: 'accepted' | 'queried'; note: string },
  options?: ApiOptions,
) {
  return adminMutate<ScholarResultRow>(`${BASE}${id}/results/${resultId}/review/`, 'POST', review, options)
}

export async function addScholarActivity(
  id: number, entry: { kind: 'note'; body: string; internal: boolean },
  options?: ApiOptions,
) {
  return adminMutate<ScholarActivity>(`${BASE}${id}/activity/`, 'POST', entry, options)
}
