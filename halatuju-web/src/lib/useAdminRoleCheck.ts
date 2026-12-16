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
 * the asking stops. A first check, another person or a session with no user id never keeps anything; their
 * `unknown` closes the page WITHOUT moving `generation`, so a clear answer still on its way can decide.
 * A renewal check (the person already holds the role) gives up after `ROLE_FETCH_TIMEOUT_MS` (read as
 * `unknown`); a first check has no time limit, so a slow API cold start does not throw away a real yes.
 */
import { useCallback, useRef, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import type { AdminRole } from '@/lib/adminAuthCore'
import {
  readRoleAnswer, ROLE_FETCH_TIMEOUT_MS, ROLE_RETRY_MS, ROLE_UNKNOWN_CAP_MS,
} from '@/lib/adminRoleAnswer'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

/** A role check that hangs gives up after ROLE_FETCH_TIMEOUT_MS and reads as `unknown` (the fetch throws). */
function roleFetchSignal(): { signal?: AbortSignal } {
  if (typeof AbortSignal === 'undefined' || typeof AbortSignal.timeout !== 'function') return {}
  return { signal: AbortSignal.timeout(ROLE_FETCH_TIMEOUT_MS) }
}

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
      // Only a renewal (this person already holds the role) gives up after the time limit; a FIRST check
      // waits, so a slow cold-start yes still opens the page (round 4, M1).
      ...(s.user?.id && heldFor.current === s.user.id ? roleFetchSignal() : {}),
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
    if (answer.kind === 'unknown' && !(userId && heldFor.current === userId)) {
      // Nothing held for this person: no access now, but no generation bump either, so a clear answer
      // still on its way for this same person (a first load asks twice) can yet decide.
      stopRetry()
      heldFor.current = null
      setRole(null)
      return
    }
    if (answer.kind === 'unknown') {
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
    // "denied", or the cap ran out: close, and nothing still on its way decides anything.
    dropRole()
  }, [stopRetry, dropRole])
  checkRoleRef.current = checkRole

  return { role, latestSession, checkRole, dropRole, shutdown }
}
