'use client'
import { PHONE_SECTION } from '@/lib/phoneSection'   // rule 15 (owner, 2026-11-02)

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { confirmRefusalKey } from '@/lib/confirmRefusal'
import { useRouter } from 'next/navigation'
import { useT } from '@/lib/i18n'
import { updateScholarshipDetails, confirmScholarshipApplication, getScholarshipApplication, type ScholarshipApplication, type StudentProfile } from '@/lib/api'
import { setOnboardingReturn, showsActionCentre } from '@/lib/scholarship'
import { applicationToDetailsForm, buildDetailsPayload, changedDetailsPayload, type DetailsFormState } from '@/lib/scholarshipDetails'
import { firstTooLongField } from '@/lib/applyTooLong'
import {
  STORY_FIELD_LABEL_KEYS,
  NEXT_STEP_ORDER,
  defaultNextTab,
  isStepComplete,
  asksForQuestion,
  questionRequirement,
  visibleNextSteps,
  STORY_QUESTION_CODES,
  type NextStepKey,
} from '@/lib/nextSteps'
// Third results route S3: the Documents tab is its own chunk (see the wrapper's note).
import ScholarshipDocuments from '@/components/scholarship/LazyScholarshipDocuments'
import ScholarshipConsent from '@/components/ScholarshipConsent'
import ScholarshipReview from '@/components/ScholarshipReview'
// Student-help bundle trim: the Action Centre is its own chunk (see the wrapper's note).
import ActionCentre from '@/components/LazyActionCentre'
import InfoBox from '@/components/InfoBox'
import FieldLabel from '@/components/FieldLabel'
import FamilyRosterFields from '@/components/scholarship/LazyFamilyRosterFields'
import type { ConfirmTarget } from '@/lib/actionCentreTasks'
import { quizPathFor, resultsEditPath } from '@/lib/qualification'
import { droppedBySave, memberNameMissing, cleanOtherMembers, type OtherMember } from '@/lib/familyRoster'
// TD-932: the family-empty message lives in the documentsTab slice, which travels with this lazy chunk
// (never in the scholarship slice the first load of the two scholarship routes carries).
import '@/lib/messagesDocuments'
import StoryDropNote from '@/components/StoryDropNote'

// drift-test: halatuju-web/src/lib/__tests__/appMirrorDrift.test.ts
// Anti-spam ceiling for the free-text Story fields — mirrors the backend's
// STORY_TEXT_MAX. Generous (~900 words): well above any genuine answer, well
// below a copy-paste flood. Stops over-long input at the keyboard so it never
// reaches the API (the parents_occupation overflow that rolled back saves).
const STORY_TEXT_MAX = 5000

/** Small collapsible "Need ideas?" tips panel rendered below an open-ended
 *  textarea. Native <details> for accessibility + zero JS. Three tip bullets
 *  by convention — keeps the cheat-sheet short and encouraging. */
function Tips({ title, tips }: { title: string; tips: string[] }) {
  return (
    <details className="mt-1 text-xs text-ground-500">
      <summary className="cursor-pointer select-none text-primary-600 hover:underline">{title}</summary>
      <ul className="mt-1.5 ml-4 list-disc space-y-0.5">
        {tips.map((tip) => <li key={tip}>{tip}</li>)}
      </ul>
    </details>
  )
}

// Category keys and their i18n keys for the funding tab (S3 redesign)
const FUNDING_CATEGORIES = [
  'living',
  'transport',
  'accommodation',
  'books',
  'device',
  'tuition',
  'other',
] as const
type FundingCategory = typeof FUNDING_CATEGORIES[number]

// Programme-length options: display key → months value. Five-year covers PISMP
// and 5-year degrees (medicine, dentistry, pharmacy). Labels are year-only by
// design — the same year-count maps to different programme levels (e.g. 1y =
// matric OR foundation; 3y = diploma OR most degrees; 5y = PISMP OR med-degree),
// so labelling a row "1 year (Matriculation / Foundation)" was misleading.
const PROGRAMME_LENGTH_OPTIONS: { key: string; months: number }[] = [
  { key: 'length12', months: 12 },
  { key: 'length24', months: 24 },
  { key: 'length36', months: 36 },
  { key: 'length48', months: 48 },
  { key: 'length60', months: 60 },
]

// SVG icon for each tab — the same style as /apply's TabIcon.
function StepIcon({ step, active }: { step: NextStepKey; active: boolean }) {
  const cls = `w-6 h-6 ${active ? 'text-primary-600' : 'text-ground-400'}`
  const paths: Record<NextStepKey, string> = {
    quiz: 'M9 12l2 2 4-4m1-7H8a2 2 0 00-2 2v14a2 2 0 002 2h8a2 2 0 002-2V5a2 2 0 00-2-2z',
    story: 'M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z',
    funding: 'M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
    documents: 'M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z',
    consent: 'M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z',
  }
  return (
    <svg className={cls} fill="none" stroke="currentColor" strokeWidth={1.8} viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" d={paths[step]} />
    </svg>
  )
}

/**
 * TD-932: the API refuses (400 on `other_family_members`) a save that would empty a submitted
 * application's family list. The 400 also carries the member-name rule, so the web tells the two apart
 * by what it sent: no parent name or job and no listed member. (The API rule depends on the stored row,
 * so this is read after the refusal, never as a check before the call.)
 */
function familyEmptyRefused(form: DetailsFormState, fieldErrors: unknown): boolean {
  if (!fieldErrors || typeof fieldErrors !== 'object' || !('other_family_members' in fieldErrors)) return false
  const parents = [form.fatherName, form.fatherOccupation, form.motherName, form.motherOccupation]
  return !parents.some((v) => (v || '').trim()) && cleanOtherMembers(form.otherFamilyMembers).length === 0
}

export default function ScholarshipNextSteps({
  initialApp,
  token,
  studentName,
  profile,
  onSubmitted,
}: {
  initialApp: ScholarshipApplication
  token: string | null
  studentName?: string
  profile?: StudentProfile | null
  // Called with the updated application after a successful submit, so the parent
  // page re-renders into the post-submit "received" screen (no full page reload).
  onSubmitted?: (app: ScholarshipApplication) => void
}) {
  const { t, locale } = useT()
  const router = useRouter()
  const [app, setApp] = useState<ScholarshipApplication>(initialApp)
  const [form, setForm] = useState<DetailsFormState>(() => applicationToDetailsForm(initialApp))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  // Shown after a Save when the step's required fields are still incomplete: the
  // draft is saved, but the student stays put (was not carried to the next step).
  const [holdNote, setHoldNote] = useState(false)
  const [tab, setTab] = useState<NextStepKey>(() => defaultNextTab(initialApp.completeness))
  const [dropped, setDropped] = useState<{ role: string; name: string }[]>([])   // family list P4 note
  useEffect(() => { setDropped([]) }, [tab])   // the note clears when the tab is left
  // The Review/Summary is a distinct page reached AFTER consent (not a rail step).
  const [reviewing, setReviewing] = useState(false)

  const update = <K extends keyof DetailsFormState>(key: K, value: DetailsFormState[K]) => {
    setDropped([]); setForm((prev) => ({ ...prev, [key]: value })) }

  // Family-roster member pool (the elective-subjects pattern).
  const addMember = () =>
    update('otherFamilyMembers', [...form.otherFamilyMembers, { role: 'brother', occupation: '', name: '' }])
  const removeMember = (i: number) =>
    update('otherFamilyMembers', form.otherFamilyMembers.filter((_, j) => j !== i))
  const updateMember = (i: number, patch: Partial<OtherMember>) =>
    update('otherFamilyMembers', form.otherFamilyMembers.map((m, j) => (j === i ? { ...m, ...patch } : m)))
  // Phase 2B — merge unemployment detail for a member (reason/since) into form.nonEarning.
  const updateNonEarning = (member: string, patch: { reason?: string; since?: string }) =>
    setForm((prev) => ({
      ...prev,
      nonEarning: { ...prev.nonEarning, [member]: { ...prev.nonEarning[member], ...patch } },
    }))

  // Refresh completeness after a document/consent change. (It never moves a submitted
  // application back: owner ruling, 13 Dec 2026.)
  // Only updates `app` — NOT `form` — so in-progress story/funding edits are kept.
  const refreshApp = async () => {
    if (!token) return
    try { setApp(await getScholarshipApplication(app.id, { token })) } catch { /* ignore */ }
  }

  // Action Centre "Review" → send the student to where they fix the ticket's fact.
  // The results SLIP, identity & income all live in the Documents tab; the pathway
  // narrative in "Your story"; and the entered subjects/grades in the onboarding
  // grades editor (there is no grades surface here), which returns to /application.
  const handleConfirmNav = (target: ConfirmTarget) => {
    if (target === 'grades') {
      setOnboardingReturn('/scholarship/application')
      // By the results HELD (third results route S4, 2026-10-27). This ticket is about the SPM
      // grades the slip is compared with. Until S3b the comparison read `profile.grades`, which only
      // the SPM form writes, so S2b (round 2, finding C) sent every route to the SPM form; since S3b
      // it reads `spm_grades_for`, which for an STPM / third-route holder includes the SPM block of
      // HER results page — so that page is where she corrects them, and the SPM form (which the
      // server would not let demote her, `_never_demote_held_results`) is no longer the way.
      router.push(resultsEditPath(profile?.results_held))
      return
    }
    const tabFor: Record<Exclude<ConfirmTarget, 'grades'>, NextStepKey> = {
      documents: 'documents',
      story: 'story',
    }
    setTab(tabFor[target])
    // Defer the scroll until the tab content has rendered.
    setTimeout(() => {
      document.getElementById('next-steps-active')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 50)
  }

  const [confirming, setConfirming] = useState(false)
  const [confirmError, setConfirmError] = useState<string | null>(null)

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) return
    if (form.otherFamilyMembers.some(memberNameMissing)) { setError(t('scholarship.nextSteps.story.cardA.memberNameRequired')); return }
    setSaving(true)
    setError(null)
    setSaved(false)
    setHoldNote(false)
    try {
      const updated = await updateScholarshipDetails(app.id, changedDetailsPayload(buildDetailsPayload(form), buildDetailsPayload(applicationToDetailsForm(app))), { token })   // Data Safety S2 (D2)
      setApp(updated)
      setForm(applicationToDetailsForm(updated))
      // Family list P4: a save that took someone with papers off the earner list stays here, so the note is seen.
      const gone = droppedBySave(app, updated)
      setDropped(gone)
      // Option B: carry the student to the next step only when this step's
      // required fields are all filled (per the freshly-returned completeness).
      // Otherwise the draft is still saved, but they stay here with a note on
      // what's outstanding — so nobody skips ahead with gaps that would later
      // resurface as reviewer queries.
      if (isStepComplete(tab, updated.completeness) && !gone.length) {
        // Advance within the VISIBLE steps — a step this programme switched off
        // (e.g. funding) must not be the place a save strands the student.
        const visible = visibleNextSteps(updated.requirements)
        const idx = visible.indexOf(tab)
        const next = visible[idx + 1]
        if (next) {
          setTab(next)
          setTimeout(() => {
            document.getElementById('next-steps-active')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
          }, 60)
        } else {
          // No further step to advance to — just confirm the save in place.
          setSaved(true)
        }
      } else {
        setSaved(true)
        setHoldNote(!isStepComplete(tab, updated.completeness))
      }
    } catch (e) {
      // If a field was rejected for being too long, tell the student exactly which
      // answer to shorten — not just "could not save".
      const fieldErrors = (e as { fieldErrors?: unknown }).fieldErrors
      const key = firstTooLongField(fieldErrors)
      const labelKey = key ? STORY_FIELD_LABEL_KEYS[key] : null
      if (labelKey) {
        setError(t('scholarship.nextSteps.tooLong', { field: t(labelKey) }))
      } else if (familyEmptyRefused(form, fieldErrors)) {
        setError(t('documentsTab.familyEmpty'))
      } else {
        setError(t('scholarship.nextSteps.saveError'))
      }
    } finally {
      setSaving(false)
    }
  }

  // Phase C: the explicit submit (shortlisted → profile_complete). On success we hand
  // the updated application up to the parent (onSubmitted), which re-renders into the
  // post-submit "received" screen — no full page reload (TD-090).
  const handleConfirm = async () => {
    if (!token) return
    setConfirming(true)
    setConfirmError(null)
    try {
      const updated = await confirmScholarshipApplication(app.id, { token })
      if (typeof window !== 'undefined') window.scrollTo({ top: 0 })
      onSubmitted?.(updated)
    } catch (e) {
      setConfirmError(t(confirmRefusalKey(e)))
      setConfirming(false)
    }
  }

  const c = app.completeness
  const confirmed = app.status !== 'shortlisted'  // profile_complete or further along

  // Layer 0 Sprint 4: the steps + fields THIS programme's configuration leaves visible —
  // computed every render from the payload, never stored. `NEXT_STEP_ORDER` itself stays
  // the full static list. A question is drawn only if asked; its `*` marker only if required.
  const steps = visibleNextSteps(app.requirements)
  const asks = (code: string) => asksForQuestion(app.requirements, code)
  const req = (code: string) => questionRequirement(app.requirements, code) === 'required'
  // If the current tab is a step this programme switched off (state can hold one after a
  // config change mid-session), fall back to the first visible step.
  const shownTab = steps.includes(tab) ? tab : steps[0]
  const tabIndex = steps.indexOf(shownTab)

  // Completeness mapping — every step now has a backend signal (S5). The
  // per-step rule lives in isStepComplete() so the rail ticks and the
  // Save & continue advance gate can never drift apart.
  const stepDone: Record<NextStepKey, boolean> = Object.fromEntries(
    NEXT_STEP_ORDER.map((k) => [k, isStepComplete(k, c)]),
  ) as Record<NextStepKey, boolean>

  // Jump to a step's tab and scroll into view — used by the review page's per-section
  // Edit links (and Back). An optional anchorId scrolls to a sub-section within the step
  // (e.g. the income wizard inside Documents) instead of the step card top.
  const goToStep = (k: NextStepKey, anchorId?: string) => {
    setTab(k)
    setTimeout(() => {
      const el = (anchorId && document.getElementById(anchorId)) || document.getElementById('next-steps-active')
      el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }, 60)
  }

  // The shared save feedback — rendered inside whichever tab has the Save button.
  const saveFeedback = (
    <>
      {error && <InfoBox kind="block">{error}</InfoBox>}
      {holdNote && <InfoBox kind="warning">{t('scholarship.nextSteps.incompleteToContinue')}</InfoBox>}
      {saved && !holdNote && <p className="text-sm text-positive-800">{t('scholarship.nextSteps.saved')}</p>}
      {saved && <StoryDropNote people={dropped} t={t} />}
    </>
  )

  // ── Tab content ──
  const sections: Record<NextStepKey, React.ReactNode> = {
    quiz: (
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <span className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${c.quiz_done ? 'bg-positive-fill text-positive-fill-ink' : 'bg-ground-100 text-ground-400'}`} aria-hidden>
            {c.quiz_done ? '✓' : '○'}
          </span>
          <p className="font-medium text-ground-900">{t('scholarship.nextSteps.step1Title')}</p>
        </div>
        <p className="text-sm text-ground-600">{t('scholarship.nextSteps.step1Body')}</p>
        {!c.quiz_done && (
          // TD-706: an STPM student takes the STPM quiz — decided by the results held, the
          // same source the results-edit link above trusts.
          <Link href={`${quizPathFor(profile?.results_held)}?return=application`} className="btn-primary inline-block text-sm">
            {t('scholarship.nextSteps.step1Cta')}
          </Link>
        )}
        {c.quiz_done && (
          <p className="text-sm text-positive-700">{t('scholarship.nextSteps.allDone').split('—')[0].trim()}</p>
        )}
      </div>
    ),

    story: (
      <form onSubmit={handleSave} className="space-y-5">
        {/* Language note (the card title "2. Your story" already heads the section) */}
        <InfoBox kind="info">{t('scholarship.nextSteps.story.langNote')}</InfoBox>

        {/* Card A — About your family (structured roster, 2026-06 redesign) */}
        <div className="md:rounded-xl md:border md:border-ground-200 md:bg-ground-50 md:p-4 space-y-5">
          <h3 className="font-medium text-ground-900">{t('scholarship.nextSteps.story.cardA.title')}</h3>

          <FamilyRosterFields
            form={form}
            onUpdate={update}
            onUpdateMember={updateMember}
            onAddMember={addMember}
            onRemoveMember={removeMember}
            nonEarning={form.nonEarning}
            onUpdateNonEarning={updateNonEarning}
            t={t}
          />

          {/* family_context (kept — the free-text catch-all) */}
          <div className="border-t border-ground-200 pt-4">
            <FieldLabel>{t('scholarship.nextSteps.story.cardA.familyContext')}</FieldLabel>
            <textarea
              className="input" rows={3}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardA.familyContextPlaceholder')}
              value={form.familyContext}
              onChange={(e) => update('familyContext', e.target.value)}
            />
            <Tips
              title={t('scholarship.nextSteps.story.cardA.familyContextTipsTitle')}
              tips={[
                t('scholarship.nextSteps.story.cardA.familyContextTip1'),
                t('scholarship.nextSteps.story.cardA.familyContextTip2'),
                t('scholarship.nextSteps.story.cardA.familyContextTip3'),
              ]}
            />
          </div>
        </div>

        {/* Card A.5 — Where you live (S14). State is read-only from /apply.
            Layer 0 Sprint 4: drawn only if this programme asks the address question;
            required markers follow the catalogue (the server gate reads the same answer). */}
        {asks('address') && (
        <div className="md:rounded-xl md:border md:border-ground-200 md:bg-ground-50 md:p-4 space-y-4">
          <h3 className="font-medium text-ground-900">{t('scholarship.nextSteps.story.cardAddress.title')}</h3>
          <p className="text-xs text-ground-500">{t('scholarship.nextSteps.story.cardAddress.intro')}</p>

          {/* address (street) */}
          <div>
            <FieldLabel required={req('address')}>{t('scholarship.nextSteps.story.cardAddress.street')}</FieldLabel>
            <textarea
              className="input" rows={2}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardAddress.streetPlaceholder')}
              value={form.address}
              onChange={(e) => update('address', e.target.value)}
            />
          </div>

          {/* postal + city — two-column on wider screens */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <FieldLabel required={req('address')}>{t('scholarship.nextSteps.story.cardAddress.postal')}</FieldLabel>
              <input
                type="text"
                inputMode="numeric"
                maxLength={5}
                placeholder="62100"
                className="input"
                value={form.postalCode}
                onChange={(e) => update('postalCode', e.target.value.replace(/\D/g, '').slice(0, 5))}
              />
            </div>
            <div>
              <FieldLabel required={req('address')}>{t('scholarship.nextSteps.story.cardAddress.city')}</FieldLabel>
              <input
                type="text"
                className="input"
                maxLength={100}
                placeholder={t('scholarship.nextSteps.story.cardAddress.cityPlaceholder')}
                value={form.city}
                onChange={(e) => update('city', e.target.value)}
              />
            </div>
          </div>

          {/* state — read-only, sourced from /apply */}
          <div>
            <FieldLabel>{t('scholarship.nextSteps.story.cardAddress.state')}</FieldLabel>
            <div className="input flex items-center justify-between bg-ground-100 text-ground-600">
              <span>{app.preferred_state || '—'}</span>
              <span className="text-xs text-ground-400">{t('scholarship.nextSteps.story.cardAddress.fromApply')}</span>
            </div>
          </div>
        </div>
        )}

        {/* Card B — About you. Each narrative question is its own catalogue row; a question
            switched off is not drawn, and the whole card collapses when none of the four is
            asked (computed here, never stored). */}
        {STORY_QUESTION_CODES.some(asks) && (
        <div className="md:rounded-xl md:border md:border-ground-200 md:bg-ground-50 md:p-4 space-y-4">
          <h3 className="font-medium text-ground-900">{t('scholarship.nextSteps.story.cardB.title')}</h3>

          {/* aspirations */}
          {asks('aspirations') && (
          <div>
            <FieldLabel required={req('aspirations')}>{t('scholarship.nextSteps.story.cardB.aspirations')}</FieldLabel>
            <textarea
              className="input" rows={3}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardB.aspirationsPlaceholder')}
              value={form.aspirations}
              onChange={(e) => update('aspirations', e.target.value)}
            />
            <Tips
              title={t('scholarship.nextSteps.story.cardB.aspirationsTipsTitle')}
              tips={[
                t('scholarship.nextSteps.story.cardB.aspirationsTip1'),
                t('scholarship.nextSteps.story.cardB.aspirationsTip2'),
                t('scholarship.nextSteps.story.cardB.aspirationsTip3'),
              ]}
            />
          </div>
          )}

          {/* plans */}
          {asks('plans') && (
          <div>
            <FieldLabel required={req('plans')}>{t('scholarship.nextSteps.story.cardB.plans')}</FieldLabel>
            <textarea
              className="input" rows={3}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardB.plansPlaceholder')}
              value={form.plans}
              onChange={(e) => update('plans', e.target.value)}
            />
            <Tips
              title={t('scholarship.nextSteps.story.cardB.plansTipsTitle')}
              tips={[
                t('scholarship.nextSteps.story.cardB.plansTip1'),
                t('scholarship.nextSteps.story.cardB.plansTip2'),
                t('scholarship.nextSteps.story.cardB.plansTip3'),
              ]}
            />
          </div>
          )}

          {/* daily_life */}
          {asks('daily_life') && (
          <div>
            <FieldLabel required={req('daily_life')}>{t('scholarship.nextSteps.story.cardB.dailyLife')}</FieldLabel>
            <textarea
              className="input" rows={3}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardB.dailyLifePlaceholder')}
              value={form.dailyLife}
              onChange={(e) => update('dailyLife', e.target.value)}
            />
            <Tips
              title={t('scholarship.nextSteps.story.cardB.dailyLifeTipsTitle')}
              tips={[
                t('scholarship.nextSteps.story.cardB.dailyLifeTip1'),
                t('scholarship.nextSteps.story.cardB.dailyLifeTip2'),
                t('scholarship.nextSteps.story.cardB.dailyLifeTip3'),
              ]}
            />
          </div>
          )}

          {/* fears (worries / support needed) */}
          {asks('fears') && (
          <div>
            <FieldLabel required={req('fears')}>{t('scholarship.nextSteps.story.cardB.fears')}</FieldLabel>
            <textarea
              className="input" rows={3}
              maxLength={STORY_TEXT_MAX}
              placeholder={t('scholarship.nextSteps.story.cardB.fearsPlaceholder')}
              value={form.fears}
              onChange={(e) => update('fears', e.target.value)}
            />
            <Tips
              title={t('scholarship.nextSteps.story.cardB.fearsTipsTitle')}
              tips={[
                t('scholarship.nextSteps.story.cardB.fearsTip1'),
                t('scholarship.nextSteps.story.cardB.fearsTip2'),
                t('scholarship.nextSteps.story.cardB.fearsTip3'),
              ]}
            />
          </div>
          )}
        </div>
        )}

        {/* Statement-of-intent note */}
        <p className="text-xs text-ground-500">{t('scholarship.nextSteps.story.soiNote')}</p>

        {saveFeedback}
        <button type="submit" disabled={saving} className="btn-primary w-full disabled:opacity-50">
          {saving ? t('scholarship.nextSteps.saving') : t('scholarship.nextSteps.save')}
        </button>
      </form>
    ),

    funding: (
      <form onSubmit={handleSave} className="space-y-5">
        {/* Instruction-led info box (merged S20 — old `infoBox` framing now
            folded into the single `intro` string so the student sees one
            clear instruction + context rather than two stacked paragraphs). */}
        <InfoBox kind="info">{t('scholarship.nextSteps.funding.intro')}</InfoBox>

        {/* Decided study (from /apply) — read-only, so the student sees what they
            are funding. Only when they committed to a choice; uncertain students
            (still exploring) see nothing here. */}
        {app.pathway_certainty === 'sure' && (() => {
          const pathway = app.chosen_pathway
            ? t(`scholarship.apply.plan.pathway.${app.chosen_pathway}`) : ''
          const label = app.chosen_programme?.course_name
            || [pathway, app.pre_u_track, app.pre_u_institution].filter(Boolean).join(' · ')
            || pathway
          return label ? (
            <div className="md:rounded-lg md:border md:border-ground-200 md:bg-ground-50 md:p-3">
              <p className="text-xs uppercase tracking-wide text-ground-400">
                {t('scholarship.nextSteps.funding.chosenStudyLabel')}
              </p>
              <p className="mt-0.5 text-sm font-medium text-ground-800">{label}</p>
            </div>
          ) : null
        })()}

        {/* Programme length — horizontal pill row, just the number; "in years"
            moved into the question label (avoids repeating "year(s)" five times).
            Pills are radios under the hood (sr-only input wrapped in the label)
            so keyboard / screen-reader behaviour matches a native radio group.
            Compulsory: funding_done requires programme_months to be set. */}
        <div>
          <FieldLabel required>{t('scholarship.nextSteps.funding.lengthLabel')}</FieldLabel>
          <div className="mt-2 flex flex-wrap gap-2">
            {PROGRAMME_LENGTH_OPTIONS.map(({ key, months }) => {
              const selected = form.programmeMonths === String(months)
              return (
                <label
                  key={key}
                  className={`cursor-pointer rounded-lg border px-4 py-2 text-sm font-medium min-w-[3.5rem] text-center transition-colors ${
                    selected
                      ? 'border-primary-600 bg-brand-fill text-brand-fill-ink'
                      : 'border-ground-300 bg-ground-0 text-ground-700 hover:bg-ground-50'
                  }`}
                >
                  <input
                    type="radio"
                    name="programmeMonths"
                    className="sr-only"
                    value={String(months)}
                    checked={selected}
                    onChange={(e) => update('programmeMonths', e.target.value)}
                  />
                  {t(`scholarship.nextSteps.funding.${key}`)}
                </label>
              )
            })}
          </div>
        </div>

        {/* Category checklist — at least one tick required (funding_done rule). */}
        <div>
          <FieldLabel required>{t('scholarship.nextSteps.funding.categoriesLabel')}</FieldLabel>
          <div className="space-y-2">
            {FUNDING_CATEGORIES.map((cat) => {
              const checked = form.fundingCategories.includes(cat)
              const toggle = () => {
                const next = checked
                  ? form.fundingCategories.filter((c) => c !== cat)
                  : [...form.fundingCategories, cat]
                update('fundingCategories', next)
              }
              return (
                <div key={cat}>
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      className="mt-0.5 h-4 w-4 shrink-0 rounded border-ground-300 text-primary-600 focus:ring-brand-shape"
                      checked={checked}
                      onChange={toggle}
                    />
                    <span className="text-sm text-ground-700">
                      {t(`scholarship.nextSteps.funding.cat_${cat}`)}
                    </span>
                  </label>
                  {/* Tuition helper text */}
                  {cat === 'tuition' && (
                    <p className="ml-7 mt-0.5 text-xs text-ground-500">
                      {t('scholarship.nextSteps.funding.cat_tuition_helper')}
                    </p>
                  )}
                  {/* "Something else" — the open free-text box below the categories
                      (form.fundingNote) is where the student elaborates. */}
                </div>
              )
            })}
          </div>
        </div>

        {/* Open note — optional, but no "(optional)" suffix per convention. */}
        <div>
          <FieldLabel>{t('scholarship.nextSteps.funding.noteLabel')}</FieldLabel>
          <textarea
            className="input"
            rows={3}
            maxLength={STORY_TEXT_MAX}
            placeholder={t('scholarship.nextSteps.funding.notePlaceholder')}
            value={form.fundingNote}
            onChange={(e) => update('fundingNote', e.target.value)}
          />
          <Tips
            title={t('scholarship.nextSteps.funding.noteTipsTitle')}
            tips={[
              t('scholarship.nextSteps.funding.noteTip1'),
              t('scholarship.nextSteps.funding.noteTip2'),
              t('scholarship.nextSteps.funding.noteTip3'),
            ]}
          />
        </div>

        {saveFeedback}
        <button type="submit" disabled={saving} className="btn-primary w-full disabled:opacity-50">
          {saving ? t('scholarship.nextSteps.saving') : t('scholarship.nextSteps.save')}
        </button>
      </form>
    ),

    documents: (
      <div className="space-y-3">
        <InfoBox kind="info">{t('scholarship.nextSteps.step4Body')}</InfoBox>
        <ScholarshipDocuments token={token} onChange={refreshApp} app={app} onEditStory={() => goToStep('story')} />
      </div>
    ),

    consent: (
      <div className="space-y-3">
        {/* step6Body intro removed — the Consent component carries its own
            student-directed info notice (for minors) + the consent body
            itself, so a stacked "Allow us to share…" line was redundant. */}
        <ScholarshipConsent token={token} locale={locale} onChange={refreshApp} />
      </div>
    ),
  }

  // The Review/Summary is its own page, reached only AFTER consent (the "Review &
  // submit" action below, shown once complete). Back returns to the steps; an Edit
  // link leaves Review for the relevant step. Submit here is the ONLY commit.
  if (reviewing) {
    return (
      <ScholarshipReview
        app={app}
        profile={profile ?? null}
        token={token}
        onEdit={(step, anchor) => { setReviewing(false); goToStep(step, anchor) }}
        onBack={() => setReviewing(false)}
        onSubmit={handleConfirm}
        submitting={confirming}
        submitError={confirmError}
        canSubmit={c.complete}
        confirmed={confirmed}
        t={t}
        lang={locale}
      />
    )
  }

  return (
    <div>
      {/* Student Action Centre — the self-service "things to finish" queue. It is a
          POST-SUBMIT surface: this pre-submit editing wizard only renders for `shortlisted`,
          which is NOT an Action-Centre status, so the same `showsActionCentre` gate the page
          uses keeps it hidden here. Without this guard, a case that carries resolution tickets
          while at `shortlisted` (e.g. a row from a past send-back, or a manual status move) would
          leak the Action Centre into the editing view. Tickets always re-surface once the
          student re-submits (→ profile_complete → the page's Action Centre). */}
      {showsActionCentre(app.status) && (
        <ActionCentre token={token} studentName={studentName} onConfirm={handleConfirmNav} />
      )}

      {/* Admin "please send more documentation" request — shown until resolved by the admin */}
      {app.info_request_note && (
        <div className="bg-caution-50 border border-caution-200 rounded-xl p-4 mb-6">
          <p className="text-sm font-medium text-caution-900">{t('scholarship.nextSteps.infoRequestTitle')}</p>
          <p className="text-sm text-caution-800 mt-1 whitespace-pre-line">{app.info_request_note}</p>
        </div>
      )}

      {/* Intro banner. Once everything is done but NOT yet submitted we deliberately use an
          ACTION (amber) state, not a success one — a green "all set" tick reads as "finished" and
          students stop before pressing Submit (the silent-limbo case the nudge chases). Only the
          confirmed (actually-submitted) state is a green success. */}
      <div className={`rounded-xl p-5 mb-6 border ${
        c.complete && !confirmed ? 'bg-caution-50 border-caution-200' : 'bg-positive-50 border-positive-200'}`}>
        {c.complete ? (
          <>
            <div className="flex items-center gap-2">
              <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-white text-sm font-bold ${
                confirmed ? 'bg-positive-600' : 'bg-caution-500'}`}>{confirmed ? '✓' : '!'}</span>
              <h2 className="font-semibold text-ground-900">
                {confirmed ? t('scholarship.nextSteps.confirmedTitle') : t('scholarship.nextSteps.allSetTitle')}
              </h2>
            </div>
            <p className="text-sm text-ground-700 mt-1">
              {confirmed ? t('scholarship.nextSteps.confirmedIntro') : t('scholarship.nextSteps.allSetIntro')}
            </p>
            {/* The commit lives on the Review page ("lock at Continue"): this opens
                the final read-back (only reachable here, after consent), where they submit. */}
            {!confirmed && (
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() => { setReviewing(true); window.scrollTo({ top: 0, behavior: 'smooth' }) }}
                  className="btn-primary"
                >
                  {t('scholarship.nextSteps.reviewCta')}
                </button>
              </div>
            )}
          </>
        ) : (
          <>
            <h2 className="font-semibold text-ground-900">{t('scholarship.nextSteps.title')}</h2>
            <p className="text-sm text-ground-700 mt-1">{t('scholarship.nextSteps.intro')}</p>
          </>
        )}
      </div>

      {/* "What happens next" moved to the post-submit "received" screen
          (application/page.tsx) — it describes what follows submission, so it no
          longer belongs above the still-to-submit steps. */}

      {/* On desktop: left step-rail beside the active section. On mobile: bottom tab bar. */}
      <div className="lg:grid lg:grid-cols-[200px_minmax(0,1fr)] lg:gap-8 lg:items-start">
        {/* Desktop left rail */}
        <aside className="hidden lg:block">
          <nav className="sticky top-6 space-y-1">
            {steps.map((k, i) => {
              const active = k === shownTab
              const done = stepDone[k]
              return (
                <button key={k} type="button" onClick={() => setTab(k)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm transition-colors ${active ? 'bg-primary-50 font-medium text-primary-700' : 'text-ground-600 hover:bg-ground-50'}`}>
                  <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${active ? 'bg-brand-fill text-brand-fill-ink' : done ? 'bg-primary-100 text-primary-700' : 'bg-ground-100 text-ground-400'}`}>
                    {done ? '✓' : i + 1}
                  </span>
                  {t(`scholarship.nextSteps.tab.${k}`)}
                </button>
              )
            })}
          </nav>
        </aside>

        {/* Main content area */}
        <div>
          {/* Progress bar + step indicator */}
          <div className="mb-1 flex gap-1.5">
            {steps.map((k, i) => (
              <span key={k} className={`h-1.5 flex-1 rounded-full ${i <= tabIndex ? 'bg-brand-shape' : 'bg-ground-200'}`} />
            ))}
          </div>
          <p className="text-xs text-ground-500 mb-4">
            {t('scholarship.nextSteps.stepOf', { n: String(tabIndex + 1), total: String(steps.length) })} · {t(`scholarship.nextSteps.tab.${shownTab}`)}
          </p>

          {/* Active section card */}
          <div id="next-steps-active" className={`${PHONE_SECTION} scroll-mt-6`}>
            <h2 className="font-semibold text-ground-900 mb-4">
              {tabIndex + 1}. {t(`scholarship.nextSteps.tab.${shownTab}`)}
            </h2>
            {sections[shownTab]}
          </div>
        </div>
      </div>

      {/* Bottom tab bar (mobile only) */}
      <nav data-page-bar className="sticky bottom-0 bg-ground-0 border-t flex justify-around pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] -mx-4 md:-mx-6 px-2 lg:hidden mt-4">
        {steps.map((k) => (
          <button key={k} type="button" onClick={() => setTab(k)}
            className="flex flex-col items-center gap-0.5 px-2 py-1 min-w-[56px]">
            <StepIcon step={k} active={k === shownTab} />
            <span className={`text-[10px] ${k === shownTab ? 'text-primary-600 font-medium' : 'text-ground-400'}`}>
              {t(`scholarship.nextSteps.tab.${k}`)}
            </span>
          </button>
        ))}
      </nav>
    </div>
  )
}
