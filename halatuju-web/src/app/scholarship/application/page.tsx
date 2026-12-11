'use client'

import '@/lib/messagesScholarship'   // TD-416: this page's scholarship.* words (their own slice)
import { useState, useEffect } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/lib/auth-context'
import { useT } from '@/lib/i18n'
import { getMyScholarshipApplications, getScholarshipIntake, getStudentAward, getBursaryAgreement, type ScholarshipApplication, type StudentAward, type BursaryAgreement } from '@/lib/api'
import ScholarshipNextSteps from '@/components/LazyScholarshipNextSteps'   // its own chunk: only a shortlisted student draws it
// Student-help bundle trim: the Action Centre is its own chunk (see the wrapper's note).
import ActionCentre from '@/components/LazyActionCentre'
import { showsActionCentre, isFundedStatus } from '@/lib/scholarship'
import { applicationScreen } from '@/lib/applicationScreen'
import InterviewBookingPanel from '@/components/scholarship/LazyInterviewBookingPanel'
import AwardPanels from '@/components/scholarship/LazyApplicationAwardPanels'
import AppHeader from '@/components/AppHeader'
import AppFooter from '@/components/AppFooter'
// Already in this route's bundle through AppHeader — no new weight (the route is at its budget).
import { rememberBursaryFile } from '@/lib/storage'
import { PHONE_GUTTER, PHONE_SECTION } from '@/lib/phoneSection'   // rule 15 (owner, 2026-11-02)

/**
 * The post-submission home for an applicant. A shortlisted student completes
 * their follow-up (quiz, deeper info, documents, consent) here; anyone else
 * sees a neutral "received" status. A signed-out visitor stays and sees a sign-in card
 * (td-new-application-link-signed-out-bounce); signed in with no IC yet is sent to apply.
 *
 * Wrapped in the standard AppHeader/AppFooter so it never looks like a dead-end
 * page — the student keeps full site navigation after submitting.
 */
export default function ScholarshipApplicationPage() {
  const { t } = useT()
  const { status, token, profile, showAuthGate } = useAuth()
  const router = useRouter()
  const [app, setApp] = useState<ScholarshipApplication | null>(null)
  // >1 application with no single one to show: the screen refuses to pick (M4 adds the chooser).
  const [severalCount, setSeveralCount] = useState(0)
  // No live or submitted application, only finished ones (rejected / withdrawn / closed …).
  const [finished, setFinished] = useState(false)
  // TD-354: is any programme open? Asked only for the closed card; a failed ask keeps the link (as before).
  const [anyOpen, setAnyOpen] = useState(false)
  const [award, setAward] = useState<StudentAward | null>(null)
  // Gates the award/onboarding panel. Default false: the accept→onboarding flow
  // isn't exposed yet (students are invited by a later email), so the panel stays
  // hidden until the backend flag AWARD_ACCEPTANCE_ENABLED is turned on.
  const [acceptanceEnabled, setAcceptanceEnabled] = useState(false)
  const [bursary, setBursary] = useState<BursaryAgreement | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    if (status === 'loading') return
    // A signed-out visitor STAYS: the reminder emails link here, and the apply page would show them
    // a different programme (td-new-application-link-signed-out-bounce). The card below signs them in.
    // Signed out WHILE here (another tab, a failed refresh): drop every piece of the last student's
    // state first (TD-458 shared phone), and show "loading" again so a next account never sees it.
    if (status === 'anonymous') {
      setApp(null); setSeveralCount(0); setFinished(false); setAnyOpen(false)
      setAward(null); setAcceptanceEnabled(false); setBursary(null); setLoading(true)
      return
    }
    // Signed in but no IC yet: unchanged. The apply page is where the IC step lives.
    if (status === 'needs-nric' || !token) {
      router.replace('/scholarship/apply')
      return
    }
    getMyScholarshipApplications({ token })
      .then((res) => {
        if (!active) return
        // Not `applications[0]`: position is not an answer to "which application is this".
        // `applicationScreen` shows nothing rather than one of several, and — the same rule the
        // apply form sends students here by — never answers "you haven't applied" to a student
        // the form turned away (a lone `submitted`, or only finished ones).
        rememberBursaryFile(res.applications.some((a) => a.has_file))   // the header's "My Bursary"
        const screen = applicationScreen(res.applications)
        setApp(screen.kind === 'one' || screen.kind === 'finished' ? screen.app : null)
        setFinished(screen.kind === 'finished')
        if (screen.kind === 'finished') getScholarshipIntake().then((r) => { if (active) setAnyOpen(!!r.open) }, () => { if (active) setAnyOpen(true) })
        setSeveralCount(screen.kind === 'several' ? screen.count : 0)
      })
      .catch(() => { if (active) setApp(null) })
      .finally(() => { if (active) setLoading(false) })
    // The award offer is fetched alongside the application so the "accept your
    // award / complete onboarding" panel can show. No offer → endpoint returns
    // { offer: null }; on any error we simply hide the panel.
    getStudentAward({ token })
      .then((res) => {
        if (!active) return
        setAward(res.offer)
        setAcceptanceEnabled(!!res.acceptance_enabled)
        // Bursary agreement (flag-gated): a signed student gets a small "your agreement"
        // panel with a PDF download. Asked ONLY while the feature is on (TD-291) — the route
        // 404s while it is off, and this page used to ask it on every load. Unsigned → 404 → hide.
        if (!res.agreement_enabled) return
        getBursaryAgreement({ token })
          .then((agreement) => { if (active) setBursary(agreement) })
          .catch(() => { if (active) setBursary(null) })
      })
      .catch(() => { if (active) setAward(null) })
    return () => { active = false }
  }, [status, token, router])

  // Where our communications will go — the verified account email (the profile's
  // contact email if set, otherwise the Google sign-in address).
  const commsEmail = profile?.contact_email || profile?.email || ''

  // The shortlisted view needs the extra width for the desktop step-rail.
  // Other status cards (received/accepted/none) keep the narrower max-w-2xl.
  // Signed out: the shell shows NOTHING of the last student (the effect clears her state one render
  // later; this covers that render). TD-458 shared phone, td-new-application-link-signed-out-bounce.
  const out = status === 'anonymous'
  const shown = out ? null : app
  const isShortlisted = shown?.status === 'shortlisted'

  function wrap(children: React.ReactNode) {
    return (
      <div className="flex min-h-screen flex-col">
        <AppHeader />
        <main className={`container mx-auto w-full flex-1 ${PHONE_GUTTER} py-10 ${isShortlisted ? 'max-w-2xl lg:max-w-4xl' : 'max-w-2xl'}`}>
          <h1 className={`${shown?.cohort_name ? 'mb-1' : 'mb-6'} text-2xl font-bold text-ground-900`}>{t('scholarship.application.title')}</h1>
          {/* Which gift (round) this application is for — served on the application itself. */}
          {shown?.cohort_name && (
            <p className="mb-6 text-sm text-ground-500" data-testid="application-gift-line">
              {t('scholarship.application.giftLabel')}{' '}
              <span className="font-medium text-ground-700">{shown.cohort_name}</span>
            </p>
          )}
          {/* TD-352 (owner): an application in process stops a new one until it is closed. */}
          {shown && !finished && (
            <p className="-mt-4 mb-6 text-sm text-ground-500" data-testid="application-one-at-a-time">
              {t('scholarship.application.oneAtATime')}
            </p>
          )}
          {!out && <AwardPanels award={award} acceptanceEnabled={acceptanceEnabled} bursary={bursary}
            status={app?.status || ''} onboardedAt={app?.onboarded_at} />}
          {children}
        </main>
        <AppFooter />
      </div>
    )
  }

  // Email note + onward navigation, shown under the status card so the page is
  // never a dead end. `email` defaults on; pass false where an email note is
  // already shown nearby (the received screen's "What happens next" box) to
  // avoid repeating it. `waiting` false (a closed application) drops "while you wait" from the
  // browse button — it reuses the header's "Explore Courses" (`search.title`), no new string.
  function nav({ email = true, waiting = true }: { email?: boolean; waiting?: boolean } = {}) {
    return (
      <>
        {email && commsEmail && (
          <p className="mt-4 text-sm text-ground-500">
            {t('scholarship.application.emailNote', { email: commsEmail })}
          </p>
        )}
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/search" className="btn-primary inline-block">
            {waiting ? t('scholarship.application.browseCta') : t('search.title')}
          </Link>
          <Link href="/" className="inline-block rounded-xl border border-ground-300 px-4 py-2 text-sm font-medium text-ground-700 hover:bg-ground-50">
            {t('scholarship.application.homeCta')}
          </Link>
        </div>
      </>
    )
  }

  // Signed out: say so, with the apply page's own Google button. `showAuthGate('application')` returns
  // her HERE after sign-in (a fixed path in AuthGateModal and /auth/callback, nothing taken from the URL).
  if (out) {
    return wrap(
      <div className={PHONE_SECTION} data-testid="application-signin">
        <h2 className="mb-2 font-semibold text-ground-900">{t('scholarship.application.signInTitle')}</h2>
        <p className="text-ground-600 text-sm mb-4">{t('scholarship.application.signInBody')}</p>
        <button onClick={() => showAuthGate('application')} className="btn-primary w-full flex items-center justify-center gap-2">
          <svg className="w-5 h-5" viewBox="0 0 24 24"><path fill="currentColor" d="M21.35 11.1h-9.18v2.92h5.27c-.23 1.46-1.64 4.28-5.27 4.28-3.17 0-5.76-2.62-5.76-5.85s2.59-5.85 5.76-5.85c1.81 0 3.02.77 3.71 1.43l2.53-2.44C16.46 3.6 14.43 2.7 12.17 2.7 6.91 2.7 2.7 6.91 2.7 12.45s4.21 9.75 9.47 9.75c5.47 0 9.09-3.84 9.09-9.26 0-.62-.07-1.1-.16-1.84z"/></svg>
          {t('scholarship.apply.signInButton')}
        </button>
      </div>
    )
  }

  if (status === 'loading' || loading) {
    return wrap(<p className="text-ground-500">{t('scholarship.apply.loading')}</p>)
  }

  // More than one application and no way yet to say which this screen is about. Showing
  // one of them would be the same guess the backend just stopped making, so it says so plainly
  // instead. The chooser is M4 of the multi-programme roadmap; until then this is honest rather
  // than convenient, and it is unreachable while one programme runs.
  if (!app && severalCount > 1) {
    return wrap(
      <div className={`${PHONE_SECTION} text-center`}>
        <p className="mb-2 font-semibold text-ground-900">
          {t('scholarship.application.multiple.title')}
        </p>
        <p className="text-ground-700">
          {t('scholarship.application.multiple.body', { count: String(severalCount) })}
        </p>
      </div>
    )
  }

  // Only finished applications (rejected / withdrawn / closed …), none live or submitted. Neutral on
  // purpose: no raw status word, nothing celebratory or harsh — the decision went by email. The
  // "received" card below would be untrue here ("you'll receive our decision"). A finished
  // application no longer holds her place (owner, TD-337), so she may apply again: the apply page
  // asks the server which programmes she may still apply to. ⚠ The link shows even when nothing is
  // open (the apply page then sends her to the landing, which says closed): asking the intake here
  // cost 28 gz bytes this route had no room for (TD-354).
  if (finished) {
    return wrap(
      <>
        <div className={PHONE_SECTION}>
          <h2 className="mb-2 font-semibold text-ground-900">{t('scholarship.application.finishedTitle')}</h2>
          <p className="text-ground-700">{t('scholarship.application.finishedBody')}</p>
          {anyOpen && (
            <Link href="/scholarship/apply" className="mt-4 inline-block font-medium text-primary-600 hover:underline">
              {t('scholarship.apply.seeOpen')} →
            </Link>
          )}
        </div>
        {nav({ email: false, waiting: false })}
      </>,
    )
  }

  if (!app) {
    return wrap(
      <div className={`${PHONE_SECTION} text-center`}>
        <p className="mb-4 text-ground-700">{t('scholarship.application.none')}</p>
        <Link href="/scholarship/apply" className="btn-primary inline-block">
          {t('scholarship.application.applyCta')}
        </Link>
      </div>
    )
  }

  if (app.status === 'shortlisted') {
    return wrap(<ScholarshipNextSteps initialApp={app} token={token} studentName={profile?.name} profile={profile} onSubmitted={setApp} />)
  }

  // Post-submit (profile_complete and beyond): the application is LOCKED — having
  // consented, reviewed the final values and submitted, the student can no longer
  // see or edit the 5-step form. Their only surface is the Action Centre, where
  // they respond to queries and upload requested documents (in place). When nothing
  // is pending it shows a calm "all set — we'll be in touch" message.
  //
  // This MUST include the funded post-award states (awarded/active/maintenance) — a
  // funded student still uses the Action Centre, e.g. to upload their bank details
  // (the bank-details task is created + served for them by the backend). Gating this on
  // a hand-listed subset previously left awarded students with the task in the API but
  // no surface to act on it. `showsActionCentre` is the single tested source of truth.
  if (showsActionCentre(app.status)) {
    const funded = isFundedStatus(app.status)
    return wrap(
      <>
        {/* The interview booking panel is for the pre-award review states only. */}
        {!funded && <InterviewBookingPanel applicationId={app.id} token={token} />}
        {/* Maintenance S3: a LINK-ONLY card to "My Bursary" (this route is at its bundle budget, so
            nothing of the hub is imported here) — shown when the server says she has a file. */}
        {app.has_file && (
          <Link href="/scholarship/bursary" data-testid="bursary-card"
            className="mb-4 block rounded-2xl border border-primary-200 bg-primary-50 px-4 py-3 hover:bg-primary-100">
            <span className="block text-sm font-semibold text-ground-900">{t('scholarship.bursary.card.title')}</span>
            <span className="block text-xs text-ground-600">{t('scholarship.bursary.card.body')}</span>
          </Link>
        )}
        <ActionCentre
          token={token}
          studentName={profile?.name}
          email={commsEmail || app.notify_email || ''}
          applicationId={app.id}
          incomeRoute={app.income_route || ''}
          incomeEarner={app.income_earner || ''}
          contactPhone={app.contact_phone || profile?.contact_phone || ''}
          salaryMembers={app.income_working_members}
          householdEarners={app.household_earners}
          formLocked
          funded={funded}
        />
      </>,
    )
  }

  // NB: 'accepted' is masked to 'interviewed' by ApplicationReadSerializer.get_status
  // (an internal decision the super-admin can still reverse — the student must not
  // perceive it), so it renders the Action Centre above, never a celebratory card.
  // Real good news reaches the student only via a concrete award offer (awardPanel).

  // `submitted` — the only status that reaches here (live ones are handled above; rejected /
  // withdrawn / closed get the "closed" card). Keep it neutral: the decision email is sent
  // separately, and a masked rejection still reads as the stage it was declined from.
  // "What happens next" lives HERE (post-submit), where it actually applies.
  return wrap(
    <>
      <div className="rounded-2xl border border-positive-200 bg-positive-50 p-6">
        <h2 className="mb-2 font-semibold text-ground-900">{t('scholarship.application.receivedTitle')}</h2>
        <p className="text-ground-700">{t('scholarship.application.receivedBody')}</p>
      </div>
      <div className={`mt-6 ${PHONE_SECTION}`}>
        <h3 className="mb-3 font-semibold text-ground-900">{t('scholarship.nextSteps.whatNext.title')}</h3>
        <ol className="space-y-3">
          {['step1', 'step2', 'step3', 'step4'].map((s, i) => (
            <li key={s} className="flex gap-3">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary-100 text-primary-700 text-xs font-semibold">
                {i + 1}
              </span>
              <span className="text-sm text-ground-700">{t(`scholarship.nextSteps.whatNext.${s}`)}</span>
            </li>
          ))}
        </ol>
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-primary-50 p-3">
          <span className="shrink-0 text-primary-600" aria-hidden>✉️</span>
          <p className="text-sm text-ground-700">
            {t('scholarship.nextSteps.whatNext.emailNote', {
              email: app.notify_email || t('scholarship.nextSteps.whatNext.yourEmail'),
            })}
          </p>
        </div>
      </div>
      {/* email note suppressed here — the box above already states the address + spam */}
      {nav({ email: false })}
    </>
  )
}
