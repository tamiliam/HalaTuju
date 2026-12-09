'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import BrandLogo from '@/components/BrandLogo'
import Link from 'next/link'
import {
  adminSignInWithPassword,
  adminSignInWithGoogle,
  adminResetPassword,
} from '@/lib/admin-supabase'
import { enforceSingleScope, consumeSuperseded } from '@/lib/sessionPolicy'
import { enforceCanonicalOrigin } from '@/lib/oauthOrigin'
import { adminReturnTarget, nextFromSearch, rememberAdminNext } from '@/lib/adminReturnPath'
import { pendingPasswordChange, tempPasswordExpired } from '@/lib/invitations'
import { useT } from '@/lib/i18n'
import { captchaErrorText } from '@/lib/captchaAuth'
import { effectiveRole } from '@/lib/navigation'

type Step = 'login' | 'forgot' | 'forgot-sent'

export default function AdminLoginPage() {
  const router = useRouter()
  const { t } = useT()
  const captchaWords = { blocked: t('admin.loginCaptcha.blocked'), failed: t('admin.loginCaptcha.failed'), google: t('admin.loginCaptcha.google') }
  const [step, setStep] = useState<Step>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // ⚠ ONE EXTRA LINE UNDER A FAILED SIGN-IN, NEVER A SPECIFIC "your invitation was cancelled"
  // (staff lifecycle, 2026-10-09). Saying that to whoever typed an address would tell a stranger
  // which addresses were ever invited, so the hint is the same for every failure.
  const [hint, setHint] = useState(false)
  // Shown when this partner session was ended because the same account signed into the
  // sponsor portal (one active privileged scope per identity, except super admins).
  const [superseded, setSuperseded] = useState(false)
  useEffect(() => { setSuperseded(consumeSuperseded('admin')) }, [])
  // A sign-in must start on the canonical host, because PKCE keeps its verifier per ORIGIN and
  // `127.0.0.1:3000` is a different vault from `localhost:3000` (TD-182). Inert in production,
  // where the hostname is never a loopback literal.
  useEffect(() => { enforceCanonicalOrigin() }, [])

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setHint(false)

    const { data, error } = await adminSignInWithPassword(email, password)

    if (error) {
      // A failed security check gets plain words (never Supabase's raw "captcha protection"),
      // and no "you were invited" hint — the password was never even tried.
      const captcha = captchaErrorText(error, captchaWords, true)
      setError(captcha ?? error.message)
      setHint(!captcha)
      setLoading(false)
      return
    }

    if (data.session) {
      // Check admin role
      try {
        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/api/v1/admin/role/`,
          {
            headers: {
              Authorization: `Bearer ${data.session.access_token}`,
              'Content-Type': 'application/json',
            },
          }
        )
        const role = await res.json()
        // S6b: a transient hiccup while the server settled this sign-in (HTTP 503,
        // `sign_in_retry`) is NOT "no admin access". Say "try again", keep the form.
        if (role?.code === 'sign_in_retry') {
          const { adminSignOut } = await import('@/lib/admin-supabase')
          await adminSignOut()
          setError(t('errors.signInRetry'))
          setLoading(false)
          return
        }
        if (!role.is_admin) {
          // `withdrawn` is about THIS signed-in account only, so it may be said plainly.
          setError(t(role.withdrawn ? 'errors.accessWithdrawn' : 'errors.noAdminAccess'))
          setHint(!role.withdrawn)
          const { adminSignOut } = await import('@/lib/admin-supabase')
          await adminSignOut()
          setLoading(false)
          return
        }
        // One privileged scope per identity (super exempt): ends an active sponsor session.
        await enforceSingleScope('admin', {
          token: data.session.access_token,
          isSuper: effectiveRole(role) === 'super',
        })
        // Temp-password expiry (owner 2026-07-14). An UNCHANGED temp password
        // (must_change_password) older than the TTL is refused here — a clear message beats the
        // generic "invalid credentials" they'd hit once the daily expire-temp-passwords cron has
        // rotated it dead. The cron is the hard boundary; this gate closes the ≤24h window before
        // it runs and gives the friendly "ask for a resend" prompt. Recovery = the owner Resends.
        // ⚠ The TTL is SERVED on the role payload, resolved for the caller's organisation
        // (Org Config Sprint C) — never a hard-coded mirror of the platform's 7.
        // TD-322: the flag is read from app_metadata (server-written), see pendingPasswordChange.
        const pending = pendingPasswordChange(data.session.user)
        if (pending.owed
            && tempPasswordExpired(pending.issuedAt, role.temp_password_ttl_days ?? 7)) {
          const { adminSignOut } = await import('@/lib/admin-supabase')
          await adminSignOut()
          setError(t('errors.tempPasswordExpired'))
          setLoading(false)
          return
        }
        // They just signed in with the temporary password we emailed them — make them choose
        // their own before they go anywhere. (Google signers never typed it, so the callback
        // route deliberately does NOT do this.)
        if (pending.owed) {
          router.push('/admin/set-password')
          return
        }
        // Reviewers/viewers have no partner-org dashboard — send them to their workspace
        // (Applications); org admins/super keep the dashboard; a reviewer with an
        // incomplete profile is held on /admin/profile until they finish onboarding. #86: a safe
        // `?next=` (the page that sent them here, e.g. an emailed case link) wins over the landing.
        router.push(adminReturnTarget(role, nextFromSearch(window.location.search)))
        return
      } catch {
        setError(t('errors.adminVerifyFailed'))
        setLoading(false)
        return
      }
    }

    setLoading(false)
  }

  const handleGoogleLogin = async () => {
    setLoading(true)
    setError(null)
    rememberAdminNext(nextFromSearch(window.location.search))   // #86: back through the OAuth hop
    const { error } = await adminSignInWithGoogle()
    if (error) {
      setError(error.message)
      setLoading(false)
    }
  }

  const handleForgotPassword = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    const { error } = await adminResetPassword(email)
    if (error) {
      // The reset step has no Google button on screen, so no "continue with Google" line.
      setError(captchaErrorText(error, captchaWords, false) ?? error.message)
      setLoading(false)
      return
    }

    setStep('forgot-sent')
    setLoading(false)
  }

  return (
    <main className="min-h-screen bg-gradient-to-b from-info-50 to-ground-0 flex items-center justify-center py-8 md:py-0">
      <div className="w-full max-w-md px-4 md:px-6">
        <div className="flex items-center justify-center gap-2 mb-8">
          <BrandLogo width={90} height={48} />
          <span className="text-lg font-bold text-primary-600">Partner</span>
        </div>

        {/* Mobile M6a (rule 15): no card on a phone; the form sits on the 16 px gutter. */}
        <div className="md:bg-ground-0 md:rounded-2xl md:border md:border-ground-200 md:p-8 md:shadow-sm">
          {step === 'login' && (
            <>
              <h1 className="text-2xl font-bold text-ground-900 text-center mb-2">
                {t('admin.loginTitle')}
              </h1>
              <p className="text-ground-600 text-center mb-8">
                {t('admin.loginSubtitle')}
              </p>

              {superseded && (
                <div className="bg-caution-50 border border-caution-200 rounded-lg p-4 mb-6">
                  <p className="text-caution-800 text-sm">{t('admin.signedOutElsewhere')}</p>
                </div>
              )}

              {error && (
                <div className="bg-critical-50 border border-critical-200 rounded-lg p-4 mb-6">
                  <p className="text-critical-600 text-sm">{error}</p>
                  {hint && <p className="mt-1 text-ground-600 text-sm">{t('errors.invitedHint')}</p>}
                </div>
              )}

              <form onSubmit={handleLogin} className="space-y-4 mb-6">
                <div>
                  <label className="block text-sm font-medium text-ground-700 mb-1">{t('admin.email')}</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="admin@organisation.com"
                    className="w-full min-h-12 px-3 py-2 border border-ground-300 rounded-lg focus:ring-2 focus:ring-info-500 focus:border-info-500"
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-ground-700 mb-1">{t('admin.password')}</label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={t('admin.enterPassword')}
                    className="w-full min-h-12 px-3 py-2 border border-ground-300 rounded-lg focus:ring-2 focus:ring-info-500 focus:border-info-500"
                    required
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading || !email || !password}
                  className="w-full bg-brand-fill text-brand-fill-ink py-3 rounded-lg font-medium hover:bg-brand-fill-hover transition-colors disabled:opacity-50"
                >
                  {loading ? t('admin.signingIn') : t('admin.signIn')}
                </button>
              </form>

              <button
                onClick={() => { setStep('forgot'); setError(null) }}
                className="w-full min-h-11 text-sm text-ground-500 hover:text-ground-700 mb-4"
              >
                {t('admin.forgotPassword')}
              </button>

              <div className="relative mb-6">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-ground-200" />
                </div>
                <div className="relative flex justify-center text-sm">
                  <span className="px-4 bg-ground-0 text-ground-500">{t('login.or')}</span>
                </div>
              </div>

              <button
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
                {t('admin.signInGoogle')}
              </button>
            </>
          )}

          {step === 'forgot' && (
            <>
              <h1 className="text-2xl font-bold text-ground-900 text-center mb-2">{t('admin.resetPassword')}</h1>
              <p className="text-ground-600 text-center mb-8">{t('admin.resetSubtitle')}</p>

              {error && (
                <div className="bg-critical-50 border border-critical-200 rounded-lg p-4 mb-6">
                  <p className="text-critical-600 text-sm">{error}</p>
                </div>
              )}

              <form onSubmit={handleForgotPassword} className="space-y-4">
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="admin@organisation.com"
                  className="w-full min-h-12 px-3 py-2 border border-ground-300 rounded-lg focus:ring-2 focus:ring-info-500 focus:border-info-500"
                  required
                />
                <button
                  type="submit"
                  disabled={loading || !email}
                  className="w-full bg-brand-fill text-brand-fill-ink py-3 rounded-lg font-medium hover:bg-brand-fill-hover transition-colors disabled:opacity-50"
                >
                  {loading ? t('admin.sending') : t('admin.sendResetLink')}
                </button>
                <button
                  type="button"
                  onClick={() => { setStep('login'); setError(null) }}
                  className="w-full min-h-11 text-sm text-ground-500 hover:text-ground-700"
                >
                  {t('login.backToLogin')}
                </button>
              </form>
            </>
          )}

          {step === 'forgot-sent' && (
            <div className="text-center">
              <h1 className="text-2xl font-bold text-ground-900 mb-2">{t('admin.checkEmail')}</h1>
              <p className="text-ground-600 mb-6">
                {t('admin.resetSent')} <strong>{email}</strong>
              </p>
              <button
                onClick={() => { setStep('login'); setError(null) }}
                className="inline-flex min-h-11 items-center text-primary-600 hover:underline text-sm"
              >
                {t('login.backToLogin')}
              </button>
            </div>
          )}
        </div>

        <div className="text-center mt-6">
          <Link href="/" className="inline-flex min-h-11 items-center text-sm text-ground-500 hover:text-primary-600 transition-colors">
            {t('admin.backToHome')}
          </Link>
        </div>
      </div>
    </main>
  )
}
