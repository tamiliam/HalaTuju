'use client'

import { useState, useEffect, useRef } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { signInWithPhone, verifyOTP, signInWithGoogle } from '@/lib/supabase'
import { claimNric, getProfile, type SyncProfileData } from '@/lib/api'
import { useAuth } from '@/lib/auth-context'
import { useT } from '@/lib/i18n'
import { KEY_PENDING_AUTH_ACTION, KEY_RESUME_ACTION, KEY_GRADES, KEY_ALIRAN, KEY_PROFILE, KEY_QUIZ_SIGNALS, KEY_REFERRAL_SOURCE, KEY_STPM_GRADES, KEY_STPM_CGPA, KEY_KOKO_SCORE, KEY_MUET_BAND, KEY_ELEKTIF, KEY_SPM_PREREQ, KEY_SPM_ELEKTIF, KEY_SPM_STREAM } from '@/lib/storage'
import { signInResultsFields, syncProfileSafely } from '@/lib/resultsSync'
import IcInput from './IcInput'
import IcClaimPanel from './IcClaimPanel'
import type { ClaimChannel } from '@/lib/profileClaim'
import { validateIc, formatIc, IC_ERROR_KEYS } from '@/lib/ic-utils'
import { isAnonymousAuthSuppressed } from '@/lib/sessionPolicy'
import { applyPagePath } from '@/lib/applyPagePath'   // a leaf: this modal is on every page
import Sheet from '@/components/Sheet'

type ModalStep = 'login' | 'otp' | 'ic'

export default function AuthGateModal() {
  const router = useRouter()
  const pathname = usePathname()
  const { t, locale } = useT()
  const {
    authGateReason,
    authGateCourseId,
    hideAuthGate,
    isAuthenticated,
    isAnonymous,
    token,
    session,
    status,
    profile,
    refreshProfile,
  } = useAuth()

  const [step, setStepState] = useState<ModalStep>('login')
  // TD-1155: the step as last SET, not as last rendered. When the gate's reason changes (an
  // nric-required event turns 'apply' into 'profile', or a dismiss and a second press of Apply), the
  // reset effect sets 'login' and the advance effect runs in the same commit: read from state it still
  // saw the old 'ic', bailed out, and a student signed in with Google but without an IC got the
  // Google step. Every step change goes through `setStep`, so this ref is never stale.
  const stepRef = useRef<ModalStep>('login')
  const setStep = (s: ModalStep) => { stepRef.current = s; setStepState(s) }
  const [phone, setPhone] = useState('')
  const [otp, setOtp] = useState('')
  const [name, setName] = useState('')
  const [ic, setIc] = useState('')
  const [icValid, setIcValid] = useState(false)
  const [loading, setLoading] = useState(false)
  const [pendingProfileRedirect, setPendingProfileRedirect] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // TD-254: the IC belongs to an existing account, and these are the challenge channels the
  // SERVER says exist on it. ⚠ There is deliberately no holder name here any more — returning
  // one was a disclosure to anybody who could type an IC.
  const [claimChannels, setClaimChannels] = useState<ClaimChannel[] | null>(null)
  // Focus opens on Google, NOT the phone box (Sheet's default, the first field): phone sign-in is
  // off (`signInWithPhone` only says "coming soon"), and a focused field raises a phone's keyboard,
  // which pushes the Google button — the one way in that works — out of view (M1b review).
  const googleRef = useRef<HTMLButtonElement>(null)

  // Reset when modal opens; if already authenticated (has NRIC), sync and resume
  useEffect(() => {
    if (authGateReason) {
      setPhone('')
      setOtp('')
      setName('')
      setIc('')
      setIcValid(false)
      setError(null)
      setLoading(false)
      setClaimChannels(null)

      if (isAuthenticated) {
        // Already has identity — sync localStorage to backend and resume action
        handleReturningUser()
        return
      }
      setStep('login')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- resets only when the gate opens or closes; handleReturningUser is rebuilt every render and listing it would reset the form on each keystroke
  }, [authGateReason])

  // Advance when user authenticates mid-modal — and, on every open, pick the step from sign-in
  // status: the reset above always sets 'login' first, so a needs-nric student lands on IC here.
  useEffect(() => {
    if (!authGateReason || status === 'loading' || status === 'anonymous') return
    if (stepRef.current === 'ic') return   // TD-1155: the ref, never the rendered `step` (stale here)

    if (status === 'ready') {
      // RETURNING USER — has NRIC, sync and close
      handleReturningUser()
    } else if (status === 'needs-nric') {
      // NEW USER — needs NRIC verification. The name box shows only on the IC step, so nothing
      // typed is lost; `name` is not read here (a reopen's reset cleared it in this same commit).
      const googleName = session?.user?.user_metadata?.full_name
        || session?.user?.user_metadata?.name
      if (googleName) setName(googleName)
      setStep('ic')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- advances only when sign-in status or the gate reason changes; the typed name and handleReturningUser are read as they stand then
  }, [status, authGateReason])

  // Redirect after profile-reason auth completes — reads fresh status, not stale closure
  useEffect(() => {
    if (!pendingProfileRedirect || status === 'loading') return
    setPendingProfileRedirect(false)
    if (status === 'ready') {
      const hasGrades = profile?.grades && Object.keys(profile.grades).length > 0
      router.push(hasGrades ? '/dashboard' : '/onboarding/exam-type')
    } else {
      router.push('/onboarding/exam-type')
    }
  }, [pendingProfileRedirect, status, profile, router])

  // Never show the STUDENT auth gate over the admin / sponsor consoles — they have
  // their own isolated auth. (The student AuthProvider is mounted globally; this
  // keeps its modal from overlaying those pages — see TD-073.)
  if (!authGateReason || isAnonymousAuthSuppressed(pathname)) return null

  const reasonKey =
    authGateReason === 'quiz'
      ? 'quizReason'
      : authGateReason === 'save'
        ? 'saveReason'
        : authGateReason === 'eligible'
          ? 'eligibleReason'
          : authGateReason === 'profile'
            ? 'profileReason'
            : authGateReason === 'loadmore'
              ? 'loadmoreReason'
              : authGateReason === 'apply'
                ? 'applyReason'
                : authGateReason === 'application'
                  ? 'applicationReason'
                  : 'reportReason'

  const formatPhone = (raw: string) => {
    let formatted = raw.trim()
    if (!formatted.startsWith('+')) {
      formatted = formatted.startsWith('0')
        ? '+6' + formatted
        : '+60' + formatted
    }
    return formatted
  }

  const syncLocalStorageToBackend = async (tkn: string) => {
    // Data Safety S1 v2: the sign-in resend marks itself, so the server only fills what it lacks.
    const syncData: SyncProfileData = { sync_source: 'signin' }
    try {
      const grades = localStorage.getItem(KEY_GRADES)
      if (grades) syncData.grades = JSON.parse(grades)
      // TD-063: persist the student's stream/aliran picks on login.
      const aliran = localStorage.getItem(KEY_ALIRAN)
      if (aliran) syncData.stream_subjects = JSON.parse(aliran)
      // ⚠ TD-069 review F2: everything the login hydrate overwrites must be SENT here first. This
      // runs (and reads localStorage) before the provider's hydrate writes the server's copies,
      // so a selection made on this device before signing in reaches the server instead of being
      // replaced by an older one from another device. v2.21.0 left `elective_subjects` out; in now.
      const elektif = localStorage.getItem(KEY_ELEKTIF)
      if (elektif) syncData.elective_subjects = JSON.parse(elektif)
      const spmPrereq = localStorage.getItem(KEY_SPM_PREREQ)
      if (spmPrereq) syncData.spm_prereq_grades = JSON.parse(spmPrereq)
      const spmElektif = localStorage.getItem(KEY_SPM_ELEKTIF)
      if (spmElektif) syncData.spm_elective_subjects = JSON.parse(spmElektif)
      const spmStream = localStorage.getItem(KEY_SPM_STREAM)
      if (spmStream) syncData.spm_stream = spmStream
      const prof = localStorage.getItem(KEY_PROFILE)
      if (prof) {
        const p = JSON.parse(prof)
        if (p.gender) syncData.gender = p.gender
        if (p.nationality) syncData.nationality = p.nationality
        // Bumi coverage Sprint B: a Yes / No given before signing in. A null is NEVER sent — it may
        // be an old copy of "unanswered" and would wipe an answer given on another device; a
        // Foreign student needs none (the nationality above makes the server store null).
        if (typeof p.bumiputera === 'boolean') syncData.bumiputera = p.bumiputera
        if (p.state) syncData.preferred_state = p.state
        if (p.colorblind) syncData.colorblind = p.colorblind
        if (p.disability) syncData.disability = p.disability
        if (typeof p.coqScore === 'number') syncData.coq_score = p.coqScore
      }
      const signals = localStorage.getItem(KEY_QUIZ_SIGNALS)
      const parsedSignals = signals ? JSON.parse(signals) : null
      // #81: an empty cache is never sent (the server also refuses it over a saved quiz).
      if (parsedSignals && Object.keys(parsedSignals).length > 0) syncData.student_signals = parsedSignals
      // exam_type + the recorded completion + the WHOLE completed list (+ the third route's fields),
      // as one set — and ONLY when the server records no completion yet: a stale browser must
      // never overwrite one (`signInResultsFields`, S2b review).
      const server = await getProfile({ token: tkn }).catch(() => null)
      Object.assign(syncData, signInResultsFields(localStorage, server))
      const stpmGrades = localStorage.getItem(KEY_STPM_GRADES)
      if (stpmGrades) syncData.stpm_grades = JSON.parse(stpmGrades)
      const stpmCgpa = localStorage.getItem(KEY_STPM_CGPA)
      if (stpmCgpa) syncData.stpm_cgpa = parseFloat(stpmCgpa)
      // STPM CGPA sprint C2: the STPM co-curriculum score, stored for the MERIT (never the CGPA).
      const stpmKoko = stpmGrades ? parseFloat(localStorage.getItem(KEY_KOKO_SCORE) ?? '') : NaN
      if (Number.isFinite(stpmKoko)) syncData.stpm_koko = stpmKoko
      const muetBand = localStorage.getItem(KEY_MUET_BAND)
      if (muetBand) syncData.muet_band = parseInt(muetBand)
    } catch { /* ignore */ }
    if (name.trim()) syncData.name = name.trim()
    const ref = localStorage.getItem(KEY_REFERRAL_SOURCE)
    if (ref) syncData.referral_source = ref
    try {
      await syncProfileSafely(syncData, { token: tkn })
    } catch { /* non-critical */ }
  }

  const finishAndClose = () => {
    const reason = authGateReason
    const courseId = authGateCourseId
    if (reason === 'save' && courseId) {
      localStorage.setItem(KEY_RESUME_ACTION, JSON.stringify({ action: 'save', courseId }))
    } else if (reason === 'report') {
      localStorage.setItem(KEY_RESUME_ACTION, JSON.stringify({ action: 'report' }))
    } else if (reason === 'eligible') {
      localStorage.setItem(KEY_RESUME_ACTION, JSON.stringify({ action: 'eligible' }))
    } else if (reason === 'loadmore') {
      localStorage.setItem(KEY_RESUME_ACTION, JSON.stringify({ action: 'loadmore' }))
    }
    localStorage.removeItem(KEY_PENDING_AUTH_ACTION)
    hideAuthGate()
    setLoading(false)
    if (reason === 'quiz') {
      router.push('/quiz')
    } else if (reason === 'apply') {
      // Back to the form for the SAME gift — a bare /scholarship/apply asks afresh.
      router.push(applyPagePath())
    } else if (reason === 'application') {
      // Fixed path, never read from storage or the URL: a reminder-email link lands here signed out.
      router.push('/scholarship/application')
    } else if (reason === 'profile') {
      setPendingProfileRedirect(true)
    }
  }

  const handleReturningUser = async () => {
    if (!token) return
    await syncLocalStorageToBackend(token)
    finishAndClose()
  }

  const handlePhoneSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    const { error } = await signInWithPhone(formatPhone(phone))
    if (error) {
      setError(error.message)
      setLoading(false)
      return
    }
    setStep('otp')
    setLoading(false)
  }

  const handleOtpSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    const { error } = await verifyOTP(formatPhone(phone), otp)
    if (error) {
      setError(error.message)
      setLoading(false)
      return
    }
    // Session set by onAuthStateChange → useEffect advances
    setLoading(false)
  }

  const handleGoogleLogin = async () => {
    localStorage.setItem(
      KEY_PENDING_AUTH_ACTION,
      JSON.stringify({ reason: authGateReason, courseId: authGateCourseId, at: Date.now() })
    )
    setLoading(true)
    setError(null)

    // Always use signInWithGoogle — not linkIdentity.
    // linkIdentity redirects to Google before errors can be caught locally.
    // For returning users whose Google identity is already claimed,
    // linkIdentity silently fails at the Supabase callback, leaving the
    // anonymous session active. signInWithGoogle works for both new and
    // returning users. Anonymous users have no data to preserve (NRIC gate
    // blocks all writes), so orphaning the anonymous session is harmless.
    const { error } = await signInWithGoogle()
    if (error) {
      setError(error.message)
      setLoading(false)
    }
  }

  const handleIcSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const err = validateIc(ic)
    if (err) { setError(t(IC_ERROR_KEYS[err])); return }
    if (!token) return

    setLoading(true)
    setError(null)

    const formattedIc = formatIc(ic)
    try {
      const result = await claimNric(formattedIc, false, { token })

      if (result.status === 'created' || result.status === 'linked') {
        await syncLocalStorageToBackend(token)
        await refreshProfile()
        finishAndClose()
      } else if (result.status === 'exists') {
        // ⚠ Whatever else the response carries (an older API still sends `name`), only the
        // channels are read. There is nowhere in the new step to put a person's name.
        setClaimChannels(result.channels ?? [])
        setLoading(false)
      }
    } catch {
      setError(t('authGate.icError'))
      setLoading(false)
    }
  }

  /** The claim finished: resume EXACTLY as a plain `created` / `linked` sign-in does, so
   *  nothing downstream has to know a claim happened. */
  const handleClaimed = async () => {
    if (!token) return
    await syncLocalStorageToBackend(token)
    await refreshProfile()
    finishAndClose()
  }

  const handleDismiss = () => {
    localStorage.removeItem(KEY_PENDING_AUTH_ACTION)
    hideAuthGate()
  }

  // ⚠ SIGN-IN IS NOT DISMISSIBLE BY ACCIDENT (Mobile M1b): no ×, and a stray tap on the backdrop or
  // Escape does nothing — a phone number or a code half typed must not vanish. "Continue browsing"
  // in the footer is the way out, and does exactly what the backdrop tap used to (handleDismiss).
  return (
    <Sheet open dismissible={false} onClose={handleDismiss} initialFocus={googleRef}
      title={t('authGate.title')} description={t(`authGate.${reasonKey}`)}
      footer={
        <button
          onClick={handleDismiss}
          className="w-full text-ground-500 hover:text-ground-700 text-sm text-center"
        >
          {t('authGate.continueBrowsing')}
        </button>
      }>
        <div>

          {/* Benefits (login step only) */}
          {step === 'login' && (
            <div className="bg-primary-50 rounded-xl p-4 mb-6">
              <ul className="space-y-2">
                {[1, 2, 3].map((i) => (
                  <li key={i} className="flex items-start gap-2 text-sm text-ground-700">
                    <svg className="w-5 h-5 text-primary-600 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                    </svg>
                    {t(`authGate.benefit${i}`)}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="bg-critical-50 border border-critical-200 rounded-lg p-3 mb-4">
              <p className="text-critical-600 text-sm">{error}</p>
            </div>
          )}

          {/* Login Step */}
          {step === 'login' && (
            <>
              <form onSubmit={handlePhoneSubmit} className="space-y-4 mb-4">
                <div>
                  <label className="block text-sm font-medium text-ground-700 mb-1">
                    {t('authGate.phoneNumber')}
                  </label>
                  <div className="flex">
                    <span className="inline-flex items-center px-3 rounded-l-lg border border-r-0 border-ground-300 bg-ground-50 text-ground-500 text-sm">
                      +60
                    </span>
                    <input
                      type="tel" autoComplete="tel-national"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="12-345 6789"
                      className="input rounded-l-none"
                      required
                    />
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={loading || !phone}
                  className="btn-primary w-full disabled:opacity-50"
                >
                  {loading ? t('authGate.sending') : t('authGate.sendCode')}
                </button>
              </form>

              <div className="relative mb-4">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-ground-200" />
                </div>
                <div className="relative flex justify-center text-sm">
                  <span className="px-4 bg-ground-0 text-ground-500">{t('authGate.or')}</span>
                </div>
              </div>

              <button
                ref={googleRef}
                onClick={handleGoogleLogin}
                disabled={loading}
                className="w-full flex items-center justify-center gap-3 px-6 py-3 border-2 border-ground-200 rounded-lg font-medium text-ground-700 hover:bg-ground-50 transition-colors disabled:opacity-50"
              >
                <svg className="w-5 h-5" viewBox="0 0 24 24">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
                </svg>
                {t('authGate.googleLogin')}
              </button>
            </>
          )}

          {/* OTP Step */}
          {step === 'otp' && (
            <form onSubmit={handleOtpSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-ground-700 mb-1">
                  {t('authGate.enterOTP')}
                </label>
                <input
                  type="text" inputMode="numeric" autoComplete="one-time-code"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
                  placeholder="000000"
                  maxLength={6}
                  className="input text-center text-2xl tracking-widest"
                  required
                />
              </div>
              <button
                type="submit"
                disabled={loading || otp.length !== 6}
                className="btn-primary w-full disabled:opacity-50"
              >
                {loading ? t('authGate.verifying') : t('authGate.verifyCode')}
              </button>
              <button
                type="button"
                onClick={() => { setStep('login'); setOtp(''); setError(null) }}
                className="w-full text-ground-600 hover:text-ground-900 text-sm"
              >
                {t('authGate.differentPhone')}
              </button>
            </form>
          )}

          {/* IC Step */}
          {step === 'ic' && (
            <>
              {claimChannels ? (
                <IcClaimPanel
                  ic={formatIc(ic)}
                  token={token || ''}
                  lang={locale}
                  channels={claimChannels}
                  onClaimed={handleClaimed}
                  onNotMe={() => { setClaimChannels(null); setIc(''); setError(null) }}
                />
              ) : (
                <form onSubmit={handleIcSubmit} className="space-y-4">
                  <p className="text-ground-600 text-center mb-2">
                    {t('authGate.icSubtitle')}
                  </p>
                  <div>
                    <label className="block text-sm font-medium text-ground-700 mb-1">
                      {t('authGate.nameLabel')}
                    </label>
                    <input
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder={t('authGate.namePlaceholder')}
                      className="input"
                    />
                  </div>
                  <IcInput
                    value={ic}
                    onChange={setIc}
                    onValidChange={setIcValid}
                    label={t('authGate.icLabel')}
                  />
                  <button
                    type="submit"
                    disabled={!icValid || loading}
                    className="btn-primary w-full disabled:opacity-50"
                  >
                    {loading ? '...' : t('authGate.icContinue')}
                  </button>
                  <p className="text-xs text-ground-400 text-center">
                    {t('authGate.icPrivacy')}
                  </p>
                </form>
              )}
            </>
          )}

        </div>
    </Sheet>
  )
}
