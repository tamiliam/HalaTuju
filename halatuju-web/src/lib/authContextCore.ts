'use client'

/**
 * Data Safety S1 v2 — the student auth context's light half: its types, the context object and
 * `useSavedResultsReady`. Nothing here imports Supabase or the API, so the results pages (and the
 * shared SPM block) can read the "cache ready" signal without carrying `AuthProvider` into their
 * bundles (the bundle budget). `auth-context.tsx` re-exports all of it; the provider and `useAuth`
 * stay there.
 */
import { createContext, useContext } from 'react'
import type { Session } from '@supabase/supabase-js'
import type { StudentProfile } from '@/lib/api'

export type AuthGateReason = 'quiz' | 'save' | 'report' | 'eligible' | 'profile' | 'loadmore' | 'apply' | 'application' | null
export type AuthStatus = 'loading' | 'anonymous' | 'needs-nric' | 'ready'

export interface AuthGateOptions {
  courseId?: string
}

export interface AuthContextValue {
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
