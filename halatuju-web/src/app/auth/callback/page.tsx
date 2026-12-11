'use client'

import { useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { getSession } from '@/lib/supabase'
import { KEY_PENDING_AUTH_ACTION, isStalePendingAction } from '@/lib/storage'
import { applyPagePath } from '@/lib/applyPagePath'

export default function AuthCallback() {
  const router = useRouter()

  useEffect(() => {
    // Resolve the destination SYNCHRONOUSLY, on mount, before any await. The auth
    // context's "resume" effect reads the same KEY_PENDING_AUTH_ACTION and DELETES
    // it once the session settles — which happens within the delay below. If we
    // read the key after the await it is already gone and we wrongly fall back to
    // /dashboard. That is exactly why repeat logins (NRIC already on file, so the
    // auth gate finishes instantly) flashed the apply page then got bounced to the
    // dashboard, while the first login — paused on the NRIC step — happened to win
    // the race. Reading it here captures the destination before it can be removed.
    let dest = '/dashboard'
    try {
      const pending = localStorage.getItem(KEY_PENDING_AUTH_ACTION)
      if (pending) {
        const parsed = JSON.parse(pending)
        const reason = isStalePendingAction(parsed) ? undefined : parsed?.reason   // TD-342: an abandoned one is not a destination
        // The gift's code survives the Google round trip in sessionStorage (same tab); it rides
        // back in the URL because a bare /scholarship/apply now asks afresh.
        if (reason === 'apply') dest = applyPagePath()
        else if (reason === 'quiz') dest = '/quiz'
        else if (reason === 'application') dest = '/scholarship/application'   // fixed path, not a stored URL
      }
    } catch { /* ignore malformed pending action */ }

    const handle = async () => {
      // Small delay to let Supabase process the OAuth callback
      await new Promise(r => setTimeout(r, 500))
      const { session } = await getSession()
      if (!session) { router.replace('/'); return }
      router.replace(dest)
    }
    handle()
  }, [router])

  return (
    <div className="min-h-screen flex items-center justify-center">
      <div className="text-ground-500">Redirecting...</div>
    </div>
  )
}
