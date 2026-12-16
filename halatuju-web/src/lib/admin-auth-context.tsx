'use client'

import { readRoleAnswer, ROLE_RETRY_MS } from '@/lib/adminRoleAnswer'
import {
  useState,
  useEffect,
  useCallback,
  useRef,
  type ReactNode,
} from 'react'
import { getAdminSession, getAdminSupabase } from '@/lib/admin-supabase'
import type { Session } from '@supabase/supabase-js'
import { AdminAuthContext, useAdminAuth, type AdminAuthContextValue, type AdminRole } from '@/lib/adminAuthCore'
import type { ProfileCompletion } from '@/lib/admin-api/profiles'

// The context and its hook live in the leaf `adminAuthCore` (no Supabase client); re-exported so the
// sandbox harness and every importer are unchanged.
export { AdminAuthContext, useAdminAuth }

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const PHOTO_REFRESH_MS = 50 * 60 * 1000

export function AdminAuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [role, setRole] = useState<AdminRole | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [photoUrl, setPhotoUrl] = useState<string | null>(null)
  // Staff nudges: the profile completion rides on the same `admin/me/` read as the photo.
  const [profileCompletion, setProfileCompletion] = useState<ProfileCompletion | null>(null)
  const photoFor = useRef<number | null>(null)

  // The header photo: ONE `admin/me/` read per signed-in person per session (the provider lives in
  // the admin layout, so client navigation does not repeat it). A failure leaves the initials.
  const adminId = role?.is_admin ? role.admin_id ?? null : null
  const accessToken = session?.access_token ?? null
  // Review fix L6: signed out → no photo; a DIFFERENT person signed in → the last person's photo is
  // dropped at once, and a late answer for somebody who is no longer signed in is ignored.
  useEffect(() => {
    if (adminId == null) { photoFor.current = null; setPhotoUrl(null); setProfileCompletion(null); return }
    if (!accessToken || photoFor.current === adminId) return
    photoFor.current = adminId
    setPhotoUrl(null)
    setProfileCompletion(null)
    const asked = adminId
    fetch(`${API_BASE}/api/v1/admin/me/`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .then((res) => (res.ok ? res.json() : null))
      .then((me) => {
        if (photoFor.current !== asked) return
        setPhotoUrl(me?.photo_url ?? null)
        setProfileCompletion(me?.completion ?? null)
      })
      .catch(() => {})
  }, [adminId, accessToken])

  // TD-438: the photo link is signed for about an hour, so a tab left open re-asks `admin/me/` for a
  // fresh one every 50 minutes (photo only; the completion nudge is left as it was).
  const tokenRef = useRef<string | null>(null)
  tokenRef.current = accessToken
  useEffect(() => {
    if (adminId == null) return
    const timer = setInterval(() => {
      const token = tokenRef.current
      if (!token) return
      const asked = adminId
      fetch(`${API_BASE}/api/v1/admin/me/`, { headers: { Authorization: `Bearer ${token}` } })
        .then((res) => (res.ok ? res.json() : null))
        .then((me) => { if (me && photoFor.current === asked) setPhotoUrl(me.photo_url ?? null) })
        .catch(() => {})
    }, PHOTO_REFRESH_MS)
    return () => clearInterval(timer)
  }, [adminId])

  // TD-1084: the role check on a token renewal. `heldFor` is the user the CURRENT role was granted to;
  // `generation` moves on every drop (a sign-out, a clear "no") and on unmount, so an answer still on its
  // way then decides nothing; `retry` is the one pending re-ask after an answer we did not get.
  const heldFor = useRef<string | null>(null)
  const generation = useRef(0)
  const retry = useRef<{ timer: ReturnType<typeof setTimeout> | null; tries: number }>({ timer: null, tries: 0 })
  const latestSession = useRef<Session | null>(null)

  const stopRetry = useCallback(() => {
    if (retry.current.timer) clearTimeout(retry.current.timer)
    retry.current = { timer: null, tries: 0 }
  }, [])

  const dropRole = useCallback(() => {
    generation.current += 1
    stopRetry()
    heldFor.current = null
    setRole(null)
  }, [stopRetry])

  const checkRoleRef = useRef<(s: Session) => Promise<void>>(async () => {})
  const checkRole = useCallback(async (s: Session) => {
    const gen = generation.current
    const answer = await readRoleAnswer(() => fetch(`${API_BASE}/api/v1/admin/role/`, {
      headers: { Authorization: `Bearer ${s.access_token}`, 'Content-Type': 'application/json' },
    }))
    const userId = s.user?.id ?? null
    // Dropped meanwhile, or an answer about somebody who is no longer the one signed in: ignore it.
    if (gen !== generation.current || userId !== (latestSession.current?.user?.id ?? null)) return
    if (answer.kind === 'granted') {
      stopRetry()
      heldFor.current = userId
      setRole(answer.role)
      return
    }
    // No answer from the server, for the SAME person who already holds a role: keep that role (never a
    // new one) and ask again. A first check, another person, or a clear "no" closes the page.
    if (answer.kind === 'unknown' && userId && heldFor.current === userId) {
      if (retry.current.timer) return
      const wait = ROLE_RETRY_MS[Math.min(retry.current.tries, ROLE_RETRY_MS.length - 1)]
      retry.current.tries += 1
      retry.current.timer = setTimeout(() => {
        retry.current.timer = null
        const now = latestSession.current
        if (now?.access_token) void checkRoleRef.current(now)
      }, wait)
      return
    }
    dropRole()
  }, [stopRetry, dropRole])
  checkRoleRef.current = checkRole

  const refreshRole = useCallback(async () => {
    if (session?.access_token) {
      await checkRole(session)
    }
  }, [session, checkRole])

  useEffect(() => {
    getAdminSession()
      .then(async ({ session }) => {
        setSession(session ?? null)
        latestSession.current = session ?? null
        if (session?.access_token) {
          await checkRole(session)
        }
        setIsLoading(false)
      })
      .catch(() => setIsLoading(false))

    const {
      data: { subscription },
    } = getAdminSupabase().auth.onAuthStateChange(async (event, session) => {
      setSession(session)
      latestSession.current = session
      if (session?.access_token) {
        await checkRole(session)
      } else {
        dropRole()
      }
    })
    return () => {
      subscription.unsubscribe()
      generation.current += 1
      stopRetry()
    }
  }, [checkRole, dropRole, stopRetry])

  const value: AdminAuthContextValue = {
    session,
    token: session?.access_token ?? null,
    isLoading,
    isAdminAuthenticated: !!session && !!role?.is_admin,
    role,
    refreshRole,
    photoUrl,
    setPhotoUrl,
    profileCompletion,
    setProfileCompletion,
  }

  return (
    <AdminAuthContext.Provider value={value}>{children}</AdminAuthContext.Provider>
  )
}
