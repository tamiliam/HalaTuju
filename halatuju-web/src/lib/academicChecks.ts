/**
 * THE OPENED ACADEMIC DOCUMENT'S "CHECKS" PANEL DATA (chip Sprint 5, Phase D) — what the results slip,
 * higher results, semester result or school-leaving certificate says beside what the application says.
 *
 * PRESENTING ONLY: built from fields the API already serves on the application detail the cockpit has
 * loaded (no new request, no new rule, no new payload field). Names, IC numbers and schools live here
 * and in the panel, never in the drawer row (owner rule, 2026-11-26). Officer side only. Imported only
 * by the panel's academic block, which rides in the viewer's lazy chunk, so the cockpit route does not
 * grow (a chunk of its own would: every new chunk adds to the runtime every route loads).
 *
 * A value the payload does not carry draws no row; a pair draws when either side has a value, and
 * its blank side reads "Not shown". A red Type chip (a wrong type) drops the document's reads, as the
 * income and STR panels do; the red Type of a higher result on the SPM slot (`higher_kind`) caps
 * nothing, so its reads stay. A read our AI service put off (deferred) is not read: no block.
 */
import type { AdminApplicantDocument, AdminScholarshipDetail } from '@/lib/admin-api'
import type { DocChipData } from '@/lib/docChips'
import { shownName } from '@/lib/incomePanel'
import { formatNric } from '@/lib/scholarship'
import { ACADEMIC_DOC_TYPES } from '@/app/admin/scholarship/[id]/view/docChipRow'

/** A grade row the engine named: the subject, the grade entered and the grade on the document. */
export interface GradePair { subject: string; typed: string; slip: string }

export interface AcademicRow {
  /** i18n key under admin.scholarship.docsDrawer. */
  labelKey: string
  /** For the `checks.academic.onDoc` / `onApp` labels: the field word's key under `fact.`. */
  field?: string
  /** The value as served ('' = "Not shown"); unused when `items` is set. */
  value: string
  /** An i18n key under admin.scholarship.docsDrawer for the value (a fixed word), drawn instead of `value`. */
  valueKey?: string
  /** The value's colour follows this chip's state. */
  chipKey?: string
  /** A list row: the subjects (or grade rows) the engine named. */
  items?: (string | GradePair)[]
}

/** What the drawer hands the panel for an academic document: the document and the application it sits on. */
export interface AcademicSource { doc: AdminApplicantDocument; app: AdminScholarshipDetail }

export interface AcademicChecks {
  docType: string
  /** Each group is drawn as one block of rows. */
  groups: AcademicRow[][]
}

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '')

/** An IC number as read: formatted when it is a full 12 digits, else as it was read (never hidden). */
const nric = (v: unknown) => {
  const s = str(v)
  return s.replace(/\D/g, '').length === 12 ? formatNric(s) : s
}

/** The engine's named rows: plain subject names, or {subject, typed, slip} grade rows; anything else dropped. */
function items(v: unknown): (string | GradePair)[] {
  if (!Array.isArray(v)) return []
  const out: (string | GradePair)[] = []
  for (const x of v) {
    if (typeof x === 'string' && x.trim()) out.push(x.trim())
    else if (x && typeof x === 'object' && str((x as GradePair).subject)) {
      const g = x as GradePair
      out.push({ subject: str(g.subject), typed: str(g.typed), slip: str(g.slip) })
    }
  }
  return out
}

/** Our AI service put the read off ('review_manually' with no fields): not read (the server's `read_check`). */
function deferred(d: AdminApplicantDocument): boolean {
  const vf = d.vision_fields
  const f = vf?.fields
  return vf?.student_verdict === 'review_manually' && (!f || (typeof f === 'object' && Object.keys(f).length === 0))
}

const KIND_WORDS: Record<string, string> = {
  stpm: 'higherKind.stpm', matric: 'higherKind.matric', asasi: 'higherKind.asasi', diploma: 'higherKind.diploma',
  spm: 'type.results_slip',
}

/** A kind word ('' when none): a known kind as its fixed word, an unknown one as served. */
function kindRow(labelKey: string, field: string, kind: unknown, chipKey?: string): AcademicRow | null {
  const k = str(kind)
  if (!k) return null
  return { labelKey, field, value: k, ...(KIND_WORDS[k] ? { valueKey: KIND_WORDS[k] } : {}), ...(chipKey ? { chipKey } : {}) }
}

/** `chips` = what the drawer row draws for `d`. */
export function academicChecksFor(d: AdminApplicantDocument, app: AdminScholarshipDetail,
  chips: DocChipData[] = d.chips ?? []): AcademicChecks | undefined {
  if (!ACADEMIC_DOC_TYPES.includes(d.doc_type) || deferred(d)) return undefined
  const typeChip = chips.find((c) => c.key === 'type')
  const capped = typeChip?.state === 'red' && typeChip.reason !== 'higher_kind'
  const doc = (v: string) => (capped ? '' : v)
  const groups: AcademicRow[][] = []
  const add = (g: (AcademicRow | null)[]) => {
    const rows = g.filter((r): r is AcademicRow => !!r)
    if (rows.length) groups.push(rows)
  }
  /** What the document says beside what the application says; nothing when both are blank. */
  const pair = (field: string, docValue: string, appValue: string, chipKey?: string) => {
    if (docValue || appValue) {
      add([{ labelKey: 'checks.academic.onDoc', field, value: docValue, ...(chipKey ? { chipKey } : {}) },
        { labelKey: 'checks.academic.onApp', field, value: appValue }])
    }
  }
  const list = (labelKey: string, v: unknown): AcademicRow | null => {
    const xs = capped ? [] : items(v)
    return xs.length ? { labelKey, value: '', items: xs } : null
  }
  const appName = str(app.name)

  if (d.doc_type === 'results_slip') {
    const c = d.academic_check
    if (!c) return undefined
    pair('name', doc(shownName(c.candidate_name)), appName, 'name')
    add([kindRow('checks.academic.onDoc', 'kind', capped ? '' : c.higher_kind, 'type')])
    const count = typeof c.slip_count === 'number' && c.slip_count > 0 && !capped ? String(c.slip_count) : ''
    add([count ? { labelKey: 'checks.academic.subjectsRead', value: count } : null,
      list('checks.academic.notEntered', c.missing), list('checks.academic.notOnDoc', c.extra),
      list('checks.academic.gradesDiffer', c.mismatched), list('checks.academic.checkByEye', c.uncertain)])
    const year = doc(str(c.exam_year))   // web review r1: no year read off a wrong document
    if (year) add([{ labelKey: 'fact.current', value: year, chipKey: 'examYear' }])
  } else if (d.doc_type === 'higher_results') {
    const c = d.higher_check
    if (!c) return undefined
    pair('name', doc(shownName(c.candidate_name)), appName, 'name')
    add([kindRow('checks.academic.onDoc', 'kind', capped ? '' : c.kind_detected, 'kind'),
      kindRow('checks.academic.onApp', 'kind', c.kind_held)])
    const cgpa = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(2) : '')
    pair('cgpa', doc(cgpa(c.cgpa_slip)), cgpa(c.cgpa_entered), 'cgpa')
    // The engine serves more named rows than the web type lists (`uncertain`, `extra`, `unchecked`).
    const more = c as unknown as Record<string, unknown>
    add([list('checks.academic.notEntered', c.missing), list('checks.academic.notOnDoc', more.extra),
      list('checks.academic.gradesDiffer', c.mismatched), list('checks.academic.checkByEye', more.uncertain),
      list('checks.academic.notChecked', more.unchecked), list('checks.academic.notRecognised', c.unrecognised)])
    const year = doc(str(c.exam_year))   // web review r1: no year read off a wrong document
    if (year) add([{ labelKey: 'fact.current', value: year, chipKey: 'stpmExamYear' }])
  } else if (d.doc_type === 'semester_result') {
    const c = d.semester_check
    if (!c) return undefined
    // Semester method Rule 2 (study 3.4): a wrong document (served kind_status, or the red Type chip) drops
    // the name and IC reads, as every other wrong type does. An old read has no kind_status: as before.
    const wrong = (v: string) => (capped || c.kind_status === 'not_semester_result' ? '' : v)
    pair('name', wrong(shownName(c.name)), appName, 'name')
    pair('ic_no', wrong(nric(c.nric)), nric(app.nric), 'ic_no')
    // A plain value: the semester CGPA is shown, never compared (no colour). Read off a wrong document it is
    // blanked ("Not shown"), as the name, IC and institution are (review r3): never shown as a result.
    // Review r4 (A2): the term the CGPA was printed for sits beside it, "3.45 (Semester 1 2024/2025)". Its
    // colour follows the served cgpa_status (review r5, r6): 'check_latest' (a CGPA that may not be the latest
    // semester's: read off page 1 of a file of more pages, or off the later pages of a file longer than the
    // pages the reader was shown) takes the CGPA chip's amber (check the latest semester).
    const cgpa = str(c.cgpa)
    const term = str(c.cgpa_term)
    const latest = c.cgpa_status === 'check_latest' ? { chipKey: 'cgpa' } : {}
    if (cgpa) add([{ labelKey: 'fact.cgpa', value: wrong(term ? `${cgpa} (${term})` : cgpa), ...latest }])
    // Officer only: the institution the reader found (a plain value; its colour follows the Institution chip).
    // Read off a wrong document it is blanked ("Not shown"), as the name and IC are.
    const inst = str(c.institution)
    if (inst) add([{ labelKey: 'fact.institution', value: wrong(inst), chipKey: 'institution' }])
  } else {
    const c = d.school_leaving_check
    if (!c) return undefined
    pair('school', doc(str(c.school)), str(app.school), 'school')
    pair('name', doc(shownName(c.name)), appName, 'name')
    pair('ic_no', doc(nric(c.nric)), nric(app.nric), 'ic_no')
    const rating = doc(str(c.kelakuan))
    if (rating) add([{ labelKey: 'fact.behaviour', value: rating, chipKey: 'behaviour' }])
    // TD-817: the co-curricular / leadership notes read only here, never in the drawer row (free text can hold a name or school).
    const notes = doc(str(c.activities))
    if (notes) add([{ labelKey: 'certValue.notes', value: notes }])
  }
  return { docType: d.doc_type, groups }
}

// ── request #90 (14 Dec 2026): the note under a RED Subjects / Results / CGPA chip, from the served lists ─────────
const RN = 'admin.scholarship.docsDrawer.reason.'
/** A note: an i18n key and its values. */
export interface ReasonNote { key: string; params?: Record<string, string> }
type Tr = (key: string, params?: Record<string, string>) => string
const SHOWN_MAX = 3

/** Subject names for a short sentence: up to three, then "and N more". */
function nameList(xs: (string | GradePair)[], t: Tr): string {
  const names = xs.map((x) => (typeof x === 'string' ? x : x.subject))
  if (names.length <= SHOWN_MAX) return names.join(', ')
  return t(`${RN}listMore`, { names: names.slice(0, SHOWN_MAX).join(', '), n: String(names.length - SHOWN_MAX) })
}

/** The note under a red chip whose reason is a mismatch: names what differs, from the lists the check serves
 *  (`extra` = entered but not on the slip, `missing` = on the slip but not entered, `mismatched` = grades that differ).
 *  Never a name or an IC number. null = no dynamic note (the chip's plain word is used). */
export function mismatchNote(d: AdminApplicantDocument, chipKey: string, t: Tr): ReasonNote | null {
  const c = (d.doc_type === 'results_slip' ? d.academic_check : d.doc_type === 'higher_results' ? d.higher_check : undefined) as
    unknown as Record<string, unknown> | undefined
  if (!c) return null
  if (chipKey === 'cgpa') {
    const fig = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(2) : '')
    const entered = fig(c.cgpa_entered)
    const slip = fig(c.cgpa_slip)
    return entered && slip ? { key: `${RN}cgpaDiffers`, params: { entered, slip } } : null
  }
  const extra = items(c.extra)
  const missing = items(c.missing)
  const grades = items(c.mismatched)
  const parts: ReasonNote[] = []
  if (chipKey === 'subjects' || (chipKey === 'results' && !grades.length)) {
    if (extra.length) parts.push({ key: `${RN}subjEnteredNotOn${extra.length === 1 ? 'One' : 'Many'}`, params: { subjects: nameList(extra, t) } })
    if (missing.length) parts.push({ key: `${RN}subjOnNotEntered${missing.length === 1 ? 'One' : 'Many'}`, params: { subjects: nameList(missing, t) } })
  } else if (chipKey === 'results' && grades.length) {
    const g = grades[0]
    if (grades.length === 1 && typeof g !== 'string' && g.typed && g.slip) {
      parts.push({ key: `${RN}gradeDiffersOne`, params: { subject: g.subject, typed: g.typed, slip: g.slip } })
    } else {
      parts.push({ key: `${RN}gradeDiffersMany`, params: { subjects: nameList(grades, t) } })
    }
  }
  if (!parts.length) return null
  // Several sentences at most two (entered-not-on-slip, then on-slip-not-entered): the text is each sentence joined.
  return parts.length === 1 ? parts[0] : { key: `${RN}noteJoin`, params: { first: t(parts[0].key, parts[0].params), second: t(parts[1].key, parts[1].params) } }
}
