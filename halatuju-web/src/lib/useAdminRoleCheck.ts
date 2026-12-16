'use client'

/**
 * TD-1084: the admin console's role check (`admin/role/`), lifted out of `AdminAuthProvider` (batch 47).
 *
 * `heldFor` is the user the CURRENT role was granted to. `generation` moves on every drop (a sign-out, a
 * clear "no") and on shutdown (unmount), so an answer still on its way then decides nothing. `retry` is
 * the one pending re-ask after an answer we did not get, and `since` when that run of "unknown" began.
 *
 * On `unknown` (see `adminRoleAnswer`) the SAME user keeps the role they already hold and we ask again
 * (`ROLE_RETRY_MS`). After `ROLE_UNKNOWN_CAP_MS` without a clear answer the page closes as if denied and
 * the asking stops. A first check, another person or a session with no user id never keeps anything.
 */
import { useCallback, useRef, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import type { AdminRole } from '@/lib/adminAuthCore'
import { readRoleAnswer, ROLE_RETRY_MS, ROLE_UNKNOWN_CAP_MS } from '@/lib/adminRoleAnswer'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

type Retry = { timer: ReturnType<typeof setTimeout> | null; tries: number; since: number | null }
const NO_RETRY: Retry = { timer: null, tries: 0, since: null }

export function useAdminRoleCheck() {
  const [role, setRole] = useState<AdminRole | null>(null)
  const heldFor = useRef<string | null>(null)
  const generation = useRef(0)
  const retry = useRef<Retry>({ ...NO_RETRY })
  /** The session signed in now; the provider writes it on every sign-in change. */
  const latestSession = useRef<Session | null>(null)

  const stopRetry = useCallback(() => {
    if (retry.current.timer) clearTimeout(retry.current.timer)
    retry.current = { ...NO_RETRY }
  }, [])

  const dropRole = useCallback(() => {
    generation.current += 1
    stopRetry()
    heldFor.current = null
    setRole(null)
  }, [stopRetry])

  /** Unmount: nothing still on its way decides anything, and no re-ask fires. */
  const shutdown = useCallback(() => {
    generation.current += 1
    stopRetry()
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
    if (answer.kind === 'unknown' && userId && heldFor.current === userId) {
      const r = retry.current
      const now = Date.now()
      if (r.since === null) r.since = now
      if (now - r.since < ROLE_UNKNOWN_CAP_MS) {
        if (r.timer) return
        const wait = ROLE_RETRY_MS[Math.min(r.tries, ROLE_RETRY_MS.length - 1)]
        r.tries += 1
        r.timer = setTimeout(() => {
          retry.current.timer = null
          const current = latestSession.current
          if (current?.access_token) void checkRoleRef.current(current)
        }, wait)
        return
      }
      // No clear answer for ROLE_UNKNOWN_CAP_MS: close as if denied (falls through).
    }
    dropRole()
  }, [stopRetry, dropRole])
  checkRoleRef.current = checkRole

  return { role, latestSession, checkRole, dropRole, shutdown }
}
