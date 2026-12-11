'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import type { Session } from '@supabase/supabase-js'
import { getAdminSupabase, ADMIN_STORAGE_KEY } from '@/lib/admin-supabase'
import { oauthOriginMismatchAtEntry } from '@/lib/oauthOrigin'
import { enforceSingleScope } from '@/lib/sessionPolicy'
import { adminReturnTarget, takeRememberedAdminNext } from '@/lib/adminReturnPath'
import { effectiveRole } from '@/lib/navigation'
import { useT } from '@/lib/i18n'

export default function AdminAuthCallbackPage() {
  const router = useRouter()
  const { t } = useT()
  const [error, setError] = useState<string | null>(null)
  const [detail, setDetail] = useState<string>('')
  // S6b: a `sign_in_retry` answer is a hiccup, not a refusal. The session is kept, and this
  // counter re-runs the effect when the person presses Try again.
  const [retryable, setRetryable] = useState(false)
  const [attempt, setAttempt] = useState(0)
  // #86: the remembered `next`, taken (and so cleared) ONCE per mount, before any path can return —
  // an error leaves nothing behind for a later sign-in, and the dev StrictMode second run of the
  // effect reads this ref, not the already-emptied store.
  const nextRef = useRef<string | null | undefined>(undefined)

  useEffect(() => {
    if (nextRef.current === undefined) nextRef.current = takeRememberedAdminNext()
    /*
     * FIRST, before the client exists. Constructing it starts `detectSessionInUrl`, whose
     * exchange attempt DELETES the verifier whether it succeeds or fails — so after this line
     * an absent verifier no longer means "it was never here". Asking later turned every
     * unrelated exchange failure into a confident accusation about the origin. Ask now, keep
     * the answer, and let the rest of the flow proceed normally. (TD-182 follow-up.)
     */
    const startedElsewhere = oauthOriginMismatchAtEntry(window.location.search, ADMIN_STORAGE_KEY)

    const supabase = getAdminSupabase()

    /**
     * Get the session, exchanging the PKCE `?code=` ourselves if the client's own
     * `detectSessionInUrl` has not already done it.
     *
     * Relying on auto-detect alone is a race we do not control: another supabase client on the
     * page can reach the URL first, and supabase-js consumes the single-use code on the attempt
     * whether or not it holds the matching verifier. Claiming it explicitly is idempotent — if
     * auto-detect already succeeded there is a session and we never call exchange at all.
     *
     * The REASON is surfaced rather than swallowed. "Authentication failed. Please try again."
     * told nobody anything, including me: it cost several rounds of guessing at a failure the
     * page already knew the cause of. A code like `invalid_grant` is diagnostic, not sensitive.
     */
    type Resolved = { session: Session | null; reason: string; mismatch?: boolean }

    const resolveSession = async (): Promise<Resolved> => {
      const { data: { session: existing } } = await supabase.auth.getSession()
      if (existing) return { session: existing, reason: '' }

      const code = new URLSearchParams(window.location.search).get('code')
      if (!code) return { session: null, reason: 'no code in callback URL' }

      /*
       * The origin answer was taken at entry (above). Use it only when the exchange has actually
       * failed — it explains WHY, it does not predict THAT. Supabase's own text for this case
       * advises adopting `@supabase/ssr` to hold the verifier in cookies, which fixes nothing
       * (cookies are host-scoped too) and has already produced three wrong diagnoses on TD-182.
       */
      const { data, error: exErr } = await supabase.auth.exchangeCodeForSession(code)
      if (data?.session) return { session: data.session, reason: '' }
      return {
        session: null,
        reason: exErr?.message ?? 'exchange returned no session',
        mismatch: startedElsewhere,
      }
    }

    resolveSession().then(async ({ session, reason, mismatch }) => {
      if (!session) {
        setError(mismatch
          ? t('errors.authOriginMismatch', { host: window.location.host })
          : t('errors.authFailed'))
        setDetail(reason)
        return
      }

      try {
        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/v1/admin/role/`,
          {
            headers: {
              Authorization: `Bearer ${session.access_token}`,
              'Content-Type': 'application/json',
            },
          }
        )
        const role = await res.json()
        if (role?.code === 'sign_in_retry') {
          setRetryable(true)
          setError(t('errors.signInRetry'))
          return
        }
        if (!role.is_admin) {
          // Clear ONLY this admin-scope session. `scope: 'local'` matters: the default
          // (global) revokes EVERY session for this Supabase user — so a person who is
          // also a signed-in sponsor (same Google identity, other tab) would be kicked
          // out of the sponsor portal just for landing here. Same as the other signOuts.
          await supabase.auth.signOut({ scope: 'local' })
          // `withdrawn`: this Google account's own staff access was revoked or its invitation
          // cancelled (staff lifecycle, 2026-10-09) — said to the holder only.
          setError(t(role.withdrawn ? 'errors.accessWithdrawn' : 'errors.noAdminAccess'))
          return
        }
        // One privileged scope per identity (super exempt): ends an active sponsor session.
        await enforceSingleScope('admin', {
          token: session.access_token,
          isSuper: effectiveRole(role) === 'super',
        })
        // Reviewers/viewers have no partner-org dashboard — send them to their workspace
        // (Applications); org admins/super keep the dashboard; a reviewer with an
        // incomplete profile is held on /admin/profile until they finish onboarding. #86: the page the
        // login was sent from, kept across the OAuth hop, wins over the landing when it is safe.
        router.replace(adminReturnTarget(role, nextRef.current))
        return
      } catch {
        setError(t('errors.adminVerifyFailed'))
        return
      }
    })
  }, [router, attempt])

  if (error) {
    return (
      <main className="min-h-screen flex items-center justify-center">
        <div className="px-4 text-center">
          <p className="text-critical-600 mb-4">{error}</p>
          {detail && (
            <p className="mb-4 break-all font-mono text-xs text-ground-400">{detail}</p>
          )}
          {retryable && (
            <button
              type="button"
              data-testid="callback-try-again"
              onClick={() => { setError(null); setDetail(''); setRetryable(false); setAttempt((n) => n + 1) }}
              className="mb-3 mr-4 inline-flex min-h-11 items-center text-primary-600 hover:underline"
            >
              {t('common.retry')}
            </button>
          )}
          <Link href="/admin/login" className="inline-flex min-h-11 items-center text-primary-600 hover:underline">
            {t('login.backToLogin')}
          </Link>
        </div>
      </main>
    )
  }

  return (
    <main className="min-h-screen flex items-center justify-center">
      <p className="text-ground-600">{t('login.completingSignIn')}</p>
    </main>
  )
}
