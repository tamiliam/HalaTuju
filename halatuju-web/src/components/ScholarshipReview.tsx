'use client'

import { isThirdRoute } from '@/lib/qualification'
import { useEffect, useState, type ReactNode } from 'react'
import {
  listDocuments, getConsentStatus,
  type ScholarshipApplication, type StudentProfile,
  type ApplicantDocument, type ConsentStatus,
} from '@/lib/api'
import { formatNricDisplay } from '@/lib/scholarship'
import { asksForQuestion } from '@/lib/nextSteps'
import { storyRoleKey } from '@/lib/familyRoster'
import { docTypeToStudentGroup, STUDENT_DOC_GROUP_ORDER } from '@/lib/docCategory'
import { SUBJECT_NAMES } from '@/lib/subjects'
import type { NextStepKey } from '@/lib/nextSteps'

// Documents grouped + ordered like the rest of the pipeline: Identity → Results →
// Pathway → Income (many) → Other (optional, many). Both the ORDER and the grouping come from
// `@/lib/docCategory`, the one home for "which fact does this document belong to". A private
// `DOC_CATEGORY` literal lived here until TD-262 chunk 1 and had never gained
// `income_support_doc` or `semester_result`, so this read-back filed the one document proving an
// informal earner's wage under "Additional documents" (TD-235 incident 2, fixed in the officer
// cockpit on 2026-09-07 and nowhere else).

// The post-consent read-back. Builds a one-glance recap of everything the student
// entered, from data already in the client (the application + profile) plus the
// uploaded documents and the consent record. Read-only; per-section Edit links jump
// back to the relevant step. The single "Submit application" button is the ONLY
// commit (lock-at-Continue).
export default function ScholarshipReview({
  app, profile, token, onEdit, onBack, onSubmit, submitting, submitError, canSubmit, confirmed, t, lang,
}: {
  app: ScholarshipApplication
  profile: StudentProfile | null
  token: string | null
  onEdit: (step: NextStepKey, anchor?: string) => void
  onBack: () => void
  onSubmit: () => void
  submitting: boolean
  submitError: string | null
  canSubmit: boolean
  confirmed: boolean
  t: (key: string, vars?: Record<string, string>) => string
  lang: string
}) {
  const [docs, setDocs] = useState<ApplicantDocument[]>([])
  const [consent, setConsent] = useState<ConsentStatus | null>(null)

  useEffect(() => {
    if (!token) return
    let live = true
    listDocuments({ token }).then((r) => { if (live) setDocs(r.documents) }).catch(() => {})
    getConsentStatus({ token }).then((c) => { if (live) setConsent(c) }).catch(() => {})
    return () => { live = false }
  }, [token])

  const s = (k: string, vars?: Record<string, string>) => t(`scholarship.summary.${k}`, vars)
  const dash = '—'
  const yn = (v: boolean | null | undefined) => (v ? s('yes') : s('no'))

  // ── primitives (matched to the approved Stitch design: white soft-shadow cards,
  //    uppercase muted section labels, stacked label-above-value with large dark
  //    values, a blue left-accent on editable cards) ──
  const Card = ({ title, editStep, editAnchor, locked, children }: {
    title: string; editStep?: NextStepKey; editAnchor?: string; locked?: boolean; children: ReactNode
  }) => (
    <section className={`rounded-2xl bg-ground-0 p-5 shadow-sm mb-4 ${
      editStep ? 'border-l-4 border-brand-shape' : 'border border-ground-100'}`}>
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-ground-400">{title}</h3>
        {locked ? (
          <span className="text-[10px] font-semibold rounded-full bg-ground-100 text-ground-500 px-2 py-0.5">{s('locked')}</span>
        ) : editStep ? (
          <button type="button" onClick={() => onEdit(editStep, editAnchor)} className="text-xs font-semibold text-primary-600 hover:underline">
            {s('edit')}
          </button>
        ) : null}
      </div>
      <div className="space-y-3">{children}</div>
    </section>
  )
  // Stacked field: small label, then a large, dark, readable value.
  const Field = ({ label, value, strong }: { label: string; value: ReactNode; strong?: boolean }) => (
    <div>
      <p className={`text-xs ${strong ? 'font-semibold text-ground-600' : 'font-medium text-ground-400'}`}>{label}</p>
      <p className="text-[15px] leading-relaxed text-ground-900 mt-0.5 break-words">{value || dash}</p>
    </div>
  )

  // ── derived values ──
  const addr = [profile?.address, [profile?.postal_code, profile?.city].filter(Boolean).join(' '), profile?.preferred_state]
    .filter(Boolean).join(', ')
  const subjectLabel = (code: string) => SUBJECT_NAMES[code]?.[lang === 'en' ? 'en' : 'bm'] || SUBJECT_NAMES[code]?.en || code
  const spmGrades = Object.entries(profile?.grades || {})
  const stpmGrades = Object.entries(profile?.stpm_grades || {})
  // Third results route S2b: the SPM grades are the results page's SPM block (`spm_prereq_grades`)
  // ONLY — three exclusive routes (owner 2026-11-06), the server's `spm_grades_for` reading; her
  // `grades` (an earlier SPM-page entry) is never shown or merged here.
  const third = isThirdRoute(app.exam_type) ? app.exam_type : null
  const grades = app.exam_type === 'stpm' ? stpmGrades
    : third ? Object.entries(profile?.spm_prereq_grades || {}) : spmGrades
  const fn = app.funding_need
  const plansLabel = app.chosen_programme?.course_name
    || [app.chosen_pathway, app.pre_u_track, app.pre_u_institution].filter(Boolean).join(' · ')
  const activeConsent = consent?.consents?.find((c) => c.is_active)

  // Documents grouped + ordered.
  const grouped = STUDENT_DOC_GROUP_ORDER
    .map((cat) => ({ cat, items: docs.filter((d) => docTypeToStudentGroup(d.doc_type) === cat) }))
    .filter((g) => g.items.length > 0)

  return (
    <div>
      {/* No <h1> here — the page wrapper (application/page.tsx) already renders the
          "Your application" title. This page only adds its own subtitle. */}
      <p className="text-sm text-ground-500 -mt-4 mb-5">{s('subtitle')}</p>

      {/* 1. About you (locked) — identity + the non-editable household facts */}
      <Card title={s('section.about')} locked>
        <Field label={s('field.fullName')} value={profile?.name} />
        <Field label={s('field.ic')} value={formatNricDisplay(profile?.nric)} />
        <Field label={s('field.email')} value={profile?.contact_email || profile?.email} />
        <Field label={s('field.phone')} value={profile?.contact_phone} />
        <Field label={s('field.householdIncome')} value={app.household_income != null ? `RM ${app.household_income.toLocaleString()}` : ''} />
        <Field label={s('field.householdSize')} value={app.household_size != null ? String(app.household_size) : ''} />
        <Field label={s('field.receivesStr')} value={yn(app.receives_str)} />
      </Card>

      {/* 2. Your results (locked) */}
      <Card title={s('section.results')} locked>
        <p className="text-xs font-medium text-ground-400">
          {/* `app.exam_type` is the results we HOLD (TD-218) — the same answer that picks the grades below. */}
          {third ? `${t(`onboarding.higherKind.${third}`)}${profile?.overall_cgpa != null ? ` · CGPA ${profile.overall_cgpa.toFixed(2)}` : ''}`
            : (app.exam_type || 'spm').toUpperCase()}
          {app.exam_type === 'stpm' && app.stpm_pngk != null ? ` · PNGK ${app.stpm_pngk}` : ''}
        </p>
        <div className="flex flex-wrap gap-1.5">
          {grades.map(([code, g]) => (
            <span key={code} className="text-[13px] rounded-full bg-ground-50 ring-1 ring-ground-200 text-ground-800 px-2.5 py-1">
              {subjectLabel(code)} {g}
            </span>
          ))}
          {grades.length === 0 && <span className="text-sm text-ground-400">{dash}</span>}
        </div>
      </Card>

      {/* 3. Your story (family narrative + address + the story narrative) */}
      <Card title={s('section.story')} editStep="story">
        <Field label={s('field.parentsWork')} value={app.parents_occupation} />
        <Field label={s('field.firstInFamily')} value={yn(app.first_in_family)} />
        {app.siblings_finished_tertiary != null ? (
          // Family list P5: the split the student now enters (same labels as the form and the officer view).
          <>
            <Field label={t('scholarship.nextSteps.story.cardA.siblingsSchool')} value={String(app.siblings_in_school ?? 0)} />
            <Field label={t('scholarship.nextSteps.story.cardA.siblingsTertiaryNow')} value={String(app.siblings_in_tertiary ?? 0)} />
            <Field label={t('scholarship.nextSteps.story.cardA.siblingsTertiaryFinished')} value={String(app.siblings_finished_tertiary)} />
            {app.siblings_finished_away != null && (
              <Field label={t('scholarship.nextSteps.story.cardA.siblingsFinishedAway')} value={String(app.siblings_finished_away)} />
            )}
          </>
        ) : (
          <Field label={s('field.siblings')} value={(() => {
            // Old applications (split not answered): the school + college-now total, else the legacy single count.
            const inSchool = app.siblings_in_school
            const inTertiary = app.siblings_in_tertiary
            if (inSchool != null || inTertiary != null) return String((inSchool ?? 0) + (inTertiary ?? 0))
            return app.siblings_studying_count != null ? String(app.siblings_studying_count) : ''
          })()} />
        )}
        {app.family_context ? <Field label={s('field.familyContext')} value={app.family_context} /> : null}
        {/* Layer 0 Sprint 4: a question this programme does not ask is not read back either —
            a row reading "—" would imply the student skipped something they were never shown. */}
        {asksForQuestion(app.requirements, 'address') && <Field label={s('field.address')} value={addr} />}
        {asksForQuestion(app.requirements, 'aspirations') && <Field label={s('field.aspirations')} value={app.aspirations} />}
        {asksForQuestion(app.requirements, 'plans') && <Field label={s('field.studyPlans')} value={app.plans} />}
        {asksForQuestion(app.requirements, 'daily_life') && <Field label={s('field.dailyLife')} value={app.daily_life} />}
        {asksForQuestion(app.requirements, 'fears') && <Field label={s('field.concerns')} value={app.fears} />}
      </Card>

      {/* 4. Funding — chosen study (read-only) → programme length (bold) → support → note.
          The whole card goes when the programme switched the funding questions off (its Edit
          link would target a step the wizard no longer renders). */}
      {asksForQuestion(app.requirements, 'funding') && (
      <Card title={s('section.funding')} editStep="funding">
        <Field label={s('field.chosenStudy')}
               value={app.pathway_certainty === 'sure' ? plansLabel : (app.uncertainty_note || s('field.stillDeciding'))} />
        <Field strong label={s('field.programmeLengthLabel')}
               value={fn?.programme_months ? s('value.months', { n: String(fn.programme_months) }) : ''} />
        <div>
          <p className="text-xs font-medium text-ground-400 mb-1.5">{s('field.support')}</p>
          <div className="flex flex-wrap gap-1.5">
            {(fn?.categories || []).map((cat) => (
              <span key={cat} className="text-[13px] rounded-full bg-primary-50 text-primary-700 px-3 py-1">
                {t(`scholarship.nextSteps.funding.cat_${cat}`)}
              </span>
            ))}
            {(!fn || fn.categories.length === 0) && <span className="text-sm text-ground-400">{dash}</span>}
          </div>
        </div>
        {fn?.funding_note ? <Field label={s('field.fundingNote')} value={fn.funding_note} /> : null}
      </Card>
      )}

      {/* 5. Household income (the income wizard answers). Edit jumps to the income wizard. */}
      <Card title={s('section.income')} editStep="documents" editAnchor="income-wizard">
        <Field label={s('field.incomeRoute')} value={app.income_route ? s(`value.route_${app.income_route}`) : ''} />
        {app.income_route === 'str'
          ? <Field label={s('field.incomeEarner')} value={app.income_earner ? t(`scholarship.docs.income.wizard.earner.${app.income_earner}`) : ''} />
          : app.income_route === 'salary'
            ? <Field label={s('field.workingMembers')} value={Array.isArray(app.household_earners)
                // Family list P5: the worked-out list from "Your story", as the Documents tab shows it (a retired member too, owner ruling 8 Dec).
                ? app.household_earners.map((p) => `${t(storyRoleKey(p.role))}${p.name ? ` · ${p.name}` : ''}${p.kind === 'pension' ? ` (${t(p.kept_label ? 'scholarship.nextSteps.story.cardA.earnerPensionKept' : 'scholarship.nextSteps.story.cardA.prof.retired_pension')})` : ''}`).join(', ')
                : (app.income_working_members || []).map((m) => t(`scholarship.docs.income.wizard.member.${m}`)).join(', ')} />
            : null}
      </Card>

      {/* 6. Documents — grouped Identity / Results / Pathway / Income / Other */}
      <Card title={s('section.documents')} editStep="documents">
        {docs.length === 0 && <p className="text-sm text-ground-400">{dash}</p>}
        <div className="space-y-4">
          {grouped.map(({ cat, items }) => (
            <div key={cat}>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ground-400 mb-1.5">
                {t(`scholarship.docs.section.${cat}.title`)}
              </p>
              <div className="space-y-1.5">
                {items.map((d) => (
                  <div key={d.id} className="flex items-center justify-between gap-2">
                    <span className="text-sm text-ground-800 min-w-0 break-words">
                      {t(`scholarship.docs.type.${d.doc_type}`)}
                      {d.original_filename ? <span className="text-ground-400"> · {d.original_filename}</span> : null}
                    </span>
                    <span className="shrink-0 text-[10px] font-semibold rounded-full bg-positive-50 text-positive-700 ring-1 ring-positive-200 px-2 py-0.5">
                      {s('uploaded')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </Card>

      {/* 7. Consent — read-only: once given it can't be re-edited (no dead-end Edit link). */}
      <Card title={s('section.consent')} locked>
        {activeConsent ? (
          <>
            <Field label={s('field.consentGiven')}
                   value={activeConsent.granted_by === 'guardian' ? s('value.byGuardian') : s('value.bySelf')} />
            {activeConsent.granted_by === 'guardian' ? (
              <Field label={s('field.guardian')} value={`${activeConsent.guardian_name || dash}${activeConsent.guardian_nric ? ` · ${formatNricDisplay(activeConsent.guardian_nric)}` : ''}`} />
            ) : null}
          </>
        ) : (
          <p className="text-sm text-ground-400">{dash}</p>
        )}
      </Card>

      {/* info note + actions */}
      <div className="rounded-xl bg-info-50 ring-1 ring-info-100 p-3.5 mb-4 flex gap-2">
        <span className="text-primary-600 text-sm shrink-0" aria-hidden>ⓘ</span>
        <p className="text-sm text-info-900/90 leading-relaxed">{s('lockNote')}</p>
      </div>

      {!canSubmit && !confirmed && (
        <p className="text-sm text-caution-700 mb-2">{s('incompleteNote')}</p>
      )}
      {submitError && <p className="text-sm text-critical-600 mb-2">{submitError}</p>}

      <div className="flex gap-3">
        <button type="button" onClick={onBack}
          className="rounded-xl border border-ground-300 px-4 py-3 text-sm font-medium text-ground-700 bg-ground-0 hover:bg-ground-50">
          {s('back')}
        </button>
        {!confirmed && (
          <button type="button" onClick={onSubmit} disabled={submitting || !canSubmit}
            className="flex-1 rounded-xl bg-brand-fill px-4 py-3 text-sm font-semibold text-brand-fill-ink shadow-sm hover:bg-brand-fill-hover disabled:opacity-50">
            {submitting ? s('submitting') : s('submit')}
          </button>
        )}
      </div>
    </div>
  )
}
