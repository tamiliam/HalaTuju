'use client'

import {
  Fragment,
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
} from 'react'
import { usePathname } from 'next/navigation'
import { isAnonymousAuthSuppressed } from '@/lib/sessionPolicy'
import { getSession, getSupabase } from '@/lib/supabase'
import { getProfile } from '@/lib/api'
import { browserMovesUp } from '@/lib/qualification'
import { dropLocalHeldResults, serverHoldsSpmOnly } from '@/lib/heldResultsLocal'
import type { StudentProfile } from '@/lib/api'
import type { Session } from '@supabase/supabase-js'
import { KEY_GRADES, KEY_PROFILE, KEY_QUIZ_SIGNALS, KEY_STPM_QUIZ_SIGNALS, KEY_STPM_GRADES, KEY_STPM_CGPA, KEY_KOKO_SCORE, KEY_MUET_BAND, KEY_EXAM_TYPE, KEY_RESULTS_EXAM_TYPE, KEY_RESULTS_COMPLETED_AT, KEY_PENDING_AUTH_ACTION, isStalePendingAction, KEY_ALIRAN, KEY_ELEKTIF, KEY_SPM_PREREQ, KEY_SPM_ELEKTIF, KEY_SPM_STREAM, KEY_SPM_ALIRAN, KEY_HIGHER_CGPA, KEY_HIGHER_KOKO, KEY_HIGHER_INSTITUTION, KEY_OWNER, rememberBursaryFile, clearStudentTab, claimStudentData } from '@/lib/storage'

/** TD-458: the real (non-anonymous) user id of a session, else null. */
const realUserId = (s: Session | null) => (s && !s.user?.is_anonymous && s.user?.id) || null

export type AuthGateReason = 'quiz' | 'save' | 'report' | 'eligible' | 'profile' | 'loadmore' | 'apply' | 'application' | null
export type AuthStatus = 'loading' | 'anonymous' | 'needs-nric' | 'ready'

interface AuthGateOptions {
  courseId?: string
}

interface AuthContextValue {
  session: Session | null
  token: string | null
  isLoading: boolean
  isAuthenticated: boolean  // true = has NRIC, full access
  isAnonymous: boolean      // true = anonymous session
  hasSession: boolean       // true = has any session (including anonymous)
  status: AuthStatus
  profile: StudentProfile | null
  /**
   * Data Safety S1 v2: true once this browser's cache holds the server's copy of `profile` (or there
   * is no profile to copy). A results page reads the cache only after this — see
   * `useSavedResultsReady`. Optional: a hand-built context (the design sandbox) counts as ready.
   */
  profileCached?: boolean
  refreshProfile: () => Promise<void>
  authGateReason: AuthGateReason
  authGateCourseId: string | null
  showAuthGate: (reason: NonNullable<AuthGateReason>, options?: AuthGateOptions) => void
  hideAuthGate: () => void
}

/**
 * Exported for ONE reason: the design sandbox mounts real signed-in screens without an identity.
 *
 * `AuthProvider` reads the real Supabase session and listens to it (and, before the 2026-11-19
 * captcha repair, minted an anonymous Supabase user on mount), which a sandbox must never do — it
 * must not touch real auth for a design review — so the sandbox supplies this context directly
 * with a synthetic value instead. That is the sandbox's own rule applied rather than dodged: *if a
 * surface cannot be mounted without re-implementing part of it, make it mountable*. The same
 * accommodation `sponsor-portal-context` already makes.
 *
 * ⚠ NOT a second way to be logged in. Nothing in the app may provide this context — `AuthProvider`
 * is the only writer, and `useAuth` is the only reader. Use `useAuth()`.
 */
export const AuthContext = createContext<AuthContextValue | null>(null)

/**
 * Copy the server's profile into this browser's cache (localStorage), which every student screen
 * reads. Lifted out of AuthProvider's caching effect unchanged (Data Safety S1 v2) so the provider
 * can mark the moment it has run — see `profileCached` and `useSavedResultsReady`.
 */
function cacheProfile(profile: StudentProfile) {
  if (profile.grades && Object.keys(profile.grades).length > 0) {
    localStorage.setItem(KEY_GRADES, JSON.stringify(profile.grades))
  }
  // Re-hydrate the stream/aliran + elective selections from the profile so the
  // onboarding grades form can reconstruct which grade keys are stream vs elective
  // after a logout/login. Without this, the form (which keys off these localStorage
  // selections) drops the electives entirely — electives have no default fallback,
  // unlike aliran which falls back to the stream pool.
  if (Array.isArray(profile.stream_subjects) && profile.stream_subjects.length > 0) {
    localStorage.setItem(KEY_ALIRAN, JSON.stringify(profile.stream_subjects))
  }
  if (Array.isArray(profile.elective_subjects) && profile.elective_subjects.length > 0) {
    localStorage.setItem(KEY_ELEKTIF, JSON.stringify(profile.elective_subjects))
  }
  // ⚠ S2b round 2 (finding B): this browser holds a tertiary results form the server has not
  // got yet (an SPM-held account that entered STPM / Matriculation results while signed out).
  // The sign-in sync is about to send it — so the hydrate must NOT overwrite its results first.
  // Pre-U sprint, review round 2: a switch to SPM (maybe on another device) left this browser's
  // older STPM / third-route copies behind - they go BEFORE the move-up check, or they would read
  // as a move up and the next sync would send them back. Only when the server holds SPM only with
  // the switch's stamp and this browser's tertiary form was not completed AFTER it (no time, or an
  // older one - NaN compares false). The exam keys are written straight back below. Never-switched
  // profiles have no stamp. Inline, not a helper: /scholarship/apply's first-load budget.
  const cleared = Date.parse(profile.held_results_cleared_at as string)
  if (cleared > 0 && !(Date.parse(localStorage.getItem(KEY_RESULTS_COMPLETED_AT) as string) > cleared) && serverHoldsSpmOnly(profile)) {
    dropLocalHeldResults(localStorage)
    for (const k of [KEY_RESULTS_COMPLETED_AT, KEY_EXAM_TYPE, KEY_RESULTS_EXAM_TYPE]) localStorage.removeItem(k)
  }
  const pendingUp = browserMovesUp(localStorage, profile.results_held)
  // TD-069: the STPM path's SPM prerequisites, for the same reason. Its aliran picks are not
  // stored — the STPM form derives them from these grades minus the core and the electives.
  const pre = pendingUp ? null : profile.spm_prereq_grades
  const el = pendingUp ? null : profile.spm_elective_subjects
  // Writing the server's grades drops this browser's aliran picks, so the form re-derives them
  // from THESE grades rather than mixing two devices' entries (review F2).
  if (pre && Object.keys(pre).length > 0) {
    localStorage.setItem(KEY_SPM_PREREQ, JSON.stringify(pre)); localStorage.removeItem(KEY_SPM_ALIRAN)
  }
  if (Array.isArray(el) && el.length > 0) localStorage.setItem(KEY_SPM_ELEKTIF, JSON.stringify(el))
  if (profile.spm_stream && !pendingUp) localStorage.setItem(KEY_SPM_STREAM, profile.spm_stream)
  // Merge into the existing cached profile rather than overwriting it, so values
  // set elsewhere (notably the grades step's coqScore) survive a profile refresh.
  let demo: Record<string, unknown> = {}
  try {
    const existing = localStorage.getItem(KEY_PROFILE)
    if (existing) demo = JSON.parse(existing)
  } catch { /* malformed — start fresh */ }
  if (profile.gender) demo.gender = profile.gender
  if (profile.nationality) demo.nationality = profile.nationality
  // Bumi coverage Sprint B: the server's answer wins, null included (Foreign, or a switch to
  // Foreign on another device). The sign-in sync has already sent this browser's answer up.
  if (profile.bumiputera !== undefined) demo.bumiputera = profile.bumiputera
  if (profile.colorblind != null) demo.colorblind = profile.colorblind
  if (profile.disability != null) demo.disability = profile.disability
  // CoQ is persisted on the profile as snake_case `coq_score`, but the app reads
  // camelCase `coqScore` from this cache — map it so the stored co-curricular
  // score round-trips back into the grades/edit form instead of resetting to 0.
  if (profile.coq_score != null) demo.coqScore = profile.coq_score
  if (Object.keys(demo).length > 0) {
    localStorage.setItem(KEY_PROFILE, JSON.stringify(demo))
  }
  // #81: `{}` (no quiz yet) is truthy; cached, the next sign-in sync sent it back over a saved quiz.
  if (profile.student_signals && Object.keys(profile.student_signals).length > 0) {
    // TD-706: an STPM-quiz result (it always carries riasec_seed) goes to the STPM key, and the
    // main key is cleared so the sign-in sync cannot send a stale SPM-leaver result back over it.
    if ('riasec_seed' in profile.student_signals) {
      localStorage.setItem(KEY_STPM_QUIZ_SIGNALS, JSON.stringify(profile.student_signals))
      localStorage.removeItem(KEY_QUIZ_SIGNALS)
    } else {
      localStorage.setItem(KEY_QUIZ_SIGNALS, JSON.stringify(profile.student_signals))
    }
  }
  // STPM data (and the exam, the completion, the third route) — left alone on a pending move up
  if (pendingUp) return
  if (profile.stpm_grades && Object.keys(profile.stpm_grades).length > 0) {
    localStorage.setItem(KEY_STPM_GRADES, JSON.stringify(profile.stpm_grades))
  }
  if (profile.stpm_cgpa != null) {
    localStorage.setItem(KEY_STPM_CGPA, String(profile.stpm_cgpa))
  }
  if (profile.stpm_koko != null) {
    localStorage.setItem(KEY_KOKO_SCORE, String(profile.stpm_koko))
  }
  if (profile.muet_band != null) {
    localStorage.setItem(KEY_MUET_BAND, String(profile.muet_band))
  }
  if (profile.exam_type) {
    localStorage.setItem(KEY_EXAM_TYPE, profile.exam_type)
  }
  if (profile.results_exam_type) {
    // Restored for the same reason as its siblings: without it, a browser that has never
    // completed a results form would sync a BLANK over a recorded completion.
    localStorage.setItem(KEY_RESULTS_EXAM_TYPE, profile.results_exam_type)
  }
  // Third results route (S2b): the CGPA as entered, the co-curriculum score and where a Diploma
  // is from — so the results form rebuilds after a login, and the next sync re-sends what is held.
  if (profile.higher_cgpa != null) localStorage.setItem(KEY_HIGHER_CGPA, String(profile.higher_cgpa))
  if (profile.higher_koko != null) localStorage.setItem(KEY_HIGHER_KOKO, String(profile.higher_koko))
  if (profile.higher_institution_type) localStorage.setItem(KEY_HIGHER_INSTITUTION, profile.higher_institution_type)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [hasIdentity, setHasIdentity] = useState(false)
  const [profile, setProfile] = useState<StudentProfile | null>(null)
  // Data Safety S1 v2: the profile the caching effect last copied into localStorage.
  const [cachedProfile, setCachedProfile] = useState<StudentProfile | null>(null)
  const [authGateReason, setAuthGateReason] = useState<AuthGateReason>(null)
  const [authGateCourseId, setAuthGateCourseId] = useState<string | null>(null)
  // TD-458: bumped when another account's data is wiped. React mounts the pages BEFORE this
  // provider's effects learn whose session it is, so a page may already hold the old student's
  // grades in its state; the new key rebuilds every page from the wiped storage. Not a synchronous
  // check at first render: a lapsed session still sits in storage as its owner's (expired) until the
  // refresh fails, exactly like a returning student's, and only the server can tell them apart.
  const [epoch, setEpoch] = useState(0)

  const pathname = usePathname()
  // The STUDENT auth stack must not run on the privileged consoles. They have their own
  // isolated clients, and the student client here would otherwise do two harmful things on
  // /admin/auth/callback: its `detectSessionInUrl` (on by default) claims the `?code=` meant
  // for the admin client and fails to exchange it — it holds no matching PKCE verifier, since
  // the verifier is stored per storageKey — which BURNS the single-use code and leaves the
  // admin callback with no session; and it then signs the visitor in ANONYMOUSLY on an admin
  // page. Whichever client initialises first wins, which is why this reproduced on a local
  // origin and not in production: a race, never a guarantee. (TD-182.)
  //
  // Same guard, same reason, as AuthGateModal's (TD-073), and now the same helper — a bare
  // startsWith('/admin') also swallows '/administrivia'. No admin or sponsor surface consumes
  // this context, so the provider simply stays inert there.
  // Also inert on the design sandbox, for a DIFFERENT reason — it is handed to people outside the
  // organisation and must not create real auth rows. See `isAnonymousAuthSuppressed`.
  const isPrivilegedConsole = isAnonymousAuthSuppressed(pathname)

  useEffect(() => {
    if (isPrivilegedConsole) { setIsLoading(false); return }
    const claim = (s: Session | null) => { if (claimStudentData(realUserId(s))) setEpoch(n => n + 1) }
    getSession()
      .then(async ({ session, error }) => {
        // ⚠ CAPTCHA REPAIR (2026-11-19): NO ANONYMOUS SESSION IS MINTED ANY MORE. This used to call
        // Supabase's anonymous sign-in on every page load with no session — a Turnstile challenge plus a
        // Supabase auth row per visitor, and with the captcha switch on a visible failure for anyone
        // whose browser blocks Cloudflare. Nothing reads the anonymous session: the API ignores
        // anonymous tokens (NRIC gate, profile, quiz signals, sponsor views), every student screen
        // treats "no session" exactly as "anonymous" (`isAnonymous` is true for both, `status` is
        // 'anonymous'), and the sign-in modal starts a fresh Google sign-in, never `linkIdentity`.
        // A browser that already holds an anonymous session keeps it and is handled as before.
        //
        // TD-458: before anything reads or syncs it, data left by another account is wiped. On a
        // session, it is claimed for that session. With NO session, data tagged to an account is
        // another account's — this browser is signed out — so it is dropped, as the anonymous
        // mint's claim used to do. Except offline: the mint could not run offline, so it never
        // wiped there, and that is kept (`sharedPhoneOwner.test.tsx`).
        // ⚠ AND NOT ON AN ERROR. `getSession()` also returns NO session when a token refresh failed
        // on the network or with a 502/503/504 — auth-js keeps the session in storage on those
        // retryable errors and refreshes it later. Wiping then would cost a student on weak data
        // their grades, profile, quiz signals and a half-filled apply form, and TOKEN_REFRESHED does
        // not re-fetch them (storage.ts: a refresh failure must not wipe). So: no session AND no
        // error AND online, or nothing is dropped.
        if (session) claim(session)
        else if (!error && (typeof navigator === 'undefined' || navigator.onLine !== false)) claim(null)
        setSession(session ?? null)

        // Check identity (NRIC) for non-anonymous users
        if (session?.access_token && !session.user?.is_anonymous) {
          try {
            const p = await getProfile({ token: session.access_token })
            setProfile(p)
            setHasIdentity(!!p.nric)
          } catch {
            setProfile(null)
            setHasIdentity(false)
          }
        } else {
          setHasIdentity(false)
        }
        setIsLoading(false)
      })
      .catch(() => setIsLoading(false))

    const {
      data: { subscription },
    } = getSupabase().auth.onAuthStateChange((event, session) => {
      // TD-458: a session that ended without the sign-out button (revoked, refreshed out) leaves its
      // owner's grades and profile tagged; the next sign-in (or the anonymous visitor) drops them here,
      // synchronously, before the auth gate's sync can upload them into the new account.
      if (event === 'SIGNED_OUT' || (event === 'SIGNED_IN' && session)) claim(session)
      setSession(session)
      // Student maintenance S3 (review L1): ANY sign-out path drops the header's "My Bursary" hint.
      // …and this tab's stashed apply form (Mobile M4 audit): a session revoked, refreshed out or
      // signed out in ANOTHER tab never passes through the sign-out button's `clearAll`.
      if (event === 'SIGNED_OUT') { rememberBursaryFile(false); clearStudentTab() }

      // Check identity and restore profile when a non-anonymous user signs in
      if (event === 'SIGNED_IN' && session?.access_token && !session.user?.is_anonymous) {
        getProfile({ token: session.access_token }).then(p => {
          setProfile(p)
          setHasIdentity(!!p.nric)
        }).catch(() => {
          setProfile(null)
          setHasIdentity(false)
        })
      }
    })
    return () => subscription.unsubscribe()
  }, [isPrivilegedConsole])

  // TD-458 (1): the back button after a sign-out. Safari's back-forward cache can show a signed-in
  // page, filled in, from memory; if the browser's data is no longer this session's (signed out:
  // the tag is gone; another account: another tag), reload so the page is rebuilt for who is here.
  useEffect(() => {
    const uid = realUserId(session)
    if (!uid) return
    const onShow = (e: PageTransitionEvent) => {
      try {
        if (e.persisted && localStorage.getItem(KEY_OWNER) !== uid) window.location.reload()
      } catch { /* storage unavailable: no tag was ever written, nothing to compare */ }
    }
    window.addEventListener('pageshow', onShow)
    return () => window.removeEventListener('pageshow', onShow)
  }, [session])

  const showAuthGate = useCallback(
    (reason: NonNullable<AuthGateReason>, options?: AuthGateOptions) => {
      setAuthGateReason(reason)
      setAuthGateCourseId(options?.courseId ?? null)
    },
    []
  )

  const hideAuthGate = useCallback(() => {
    setAuthGateReason(null)
    setAuthGateCourseId(null)
  }, [])

  const refreshProfile = useCallback(async () => {
    const tkn = session?.access_token
    if (!tkn || session?.user?.is_anonymous) return
    try {
      const p = await getProfile({ token: tkn })
      setProfile(p)
      setHasIdentity(!!p.nric)
    } catch {
      // Ignore — profile may not exist yet
    }
  }, [session])

  // Listen for NRIC-required events from API layer
  useEffect(() => {
    const handler = () => showAuthGate('profile')
    window.addEventListener('nric-required', handler)
    return () => window.removeEventListener('nric-required', handler)
  }, [showAuthGate])

  // Resume pending auth action after OAuth redirect (e.g. Google login → callback → dashboard)
  // When status transitions to 'needs-nric' or 'ready', check if an action was pending.
  useEffect(() => {
    if (isLoading) return
    const isAnon = session?.user?.is_anonymous ?? true
    if (isAnon) return // Not yet signed in with a real account

    const pendingStr = localStorage.getItem(KEY_PENDING_AUTH_ACTION)
    if (!pendingStr) return

    try {
      const parsed = JSON.parse(pendingStr)
      const { reason, courseId } = parsed
      if (reason && !isStalePendingAction(parsed)) {   // TD-342: an abandoned sign-in does not resume
        // Restore the auth gate — modal will auto-advance based on status
        showAuthGate(reason, courseId ? { courseId } : undefined)
      }
    } catch { /* malformed — ignore */ }
    // Remove regardless — consumed once
    localStorage.removeItem(KEY_PENDING_AUTH_ACTION)
  }, [isLoading, session, showAuthGate])

  // Cache profile data to localStorage, then say so (`profileCached`): a results page reads this
  // cache, and must not read it before it holds the server's copy (Data Safety S1 v2).
  useEffect(() => {
    if (!profile) return
    cacheProfile(profile)
    setCachedProfile(profile)
  }, [profile])

  const isAnonymous = session?.user?.is_anonymous ?? true

  const status: AuthStatus = isLoading
    ? 'loading'
    : isAnonymous
      ? 'anonymous'
      : hasIdentity
        ? 'ready'
        : 'needs-nric'

  const value: AuthContextValue = {
    session,
    token: session?.access_token ?? null,
    isLoading,
    isAuthenticated: hasIdentity,
    isAnonymous,
    hasSession: !!session,
    status,
    profile,
    profileCached: profile === null || cachedProfile === profile,
    refreshProfile,
    authGateReason,
    authGateCourseId,
    showAuthGate,
    hideAuthGate,
  }

  return (
    <AuthContext.Provider value={value}><Fragment key={epoch}>{children}</Fragment></AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

/**
 * Data Safety S1 v2: may a results page read its saved results from this browser's cache yet?
 *
 * The SPM results page (`onboarding/grades`) reads the cache ONCE, on mount, and shows what the
 * student saved — because it is normally opened from a screen that has already waited for the
 * profile, so the cache already holds the server's copy. Opened straight from a link or a refresh,
 * a page mounts BEFORE `getProfile` returns, reads an empty cache, and never looks again. The other
 * results pages keep the SPM page's way of reading (once, from the cache) and wait for this first.
 *
 * True when signed out, when the profile fetch failed or returned, AND its copy has been written.
 * Outside an AuthProvider (unit tests, the design sandbox) it is true at once.
 */
export function useSavedResultsReady(): boolean {
  const ctx = useContext(AuthContext)
  if (!ctx) return true
  return !ctx.isLoading && ctx.profileCached !== false
}
