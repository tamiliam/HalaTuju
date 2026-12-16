/**
 * TD-1084: what one `admin/role/` answer MEANS for the console (2026-12-17, batch 47).
 *
 * Three answers, never two:
 *  - `granted` — the server said this person is staff (200, `is_admin: true`).
 *  - `denied`  — the server said no: 200 with `is_admin: false` (the role was removed, the invitation
 *                withdrawn), or 401 / 403 (the token was refused), or any other 4xx.
 *  - `unknown` — we did not hear the server: the request threw (a network blip), a 5xx (including the
 *                first sign-in's retryable 503), 408 / 429, or a body that is not a role answer.
 *
 * `unknown` NEVER grants anything: the provider only lets a person KEEP the role the server already
 * gave this same person, and asks again (`ROLE_RETRY_MS`, for at most `ROLE_UNKNOWN_CAP_MS`, then the page
 * closes as denied; `useAdminRoleCheck`). A first check, or a check for somebody else,
 * that ends `unknown` reads as no access, exactly as before. The server stays the fence on every call.
 */
import { teamLabelRole } from '@/lib/staffRole'
import type { AdminRole } from '@/lib/adminAuthCore'

export type RoleAnswer =
  | { kind: 'granted'; role: AdminRole }
  | { kind: 'denied' }
  | { kind: 'unknown' }

const DENIED: RoleAnswer = { kind: 'denied' }
const UNKNOWN: RoleAnswer = { kind: 'unknown' }

/** Waits before asking again after an `unknown` (the last one repeats until a clear answer). */
export const ROLE_RETRY_MS = [5_000, 15_000, 30_000, 60_000]

/** After this long with no clear answer (counted from the first `unknown`), the page closes as denied. */
export const ROLE_UNKNOWN_CAP_MS = 15 * 60 * 1000

/** One role check that hangs this long is abandoned; the abort (a TimeoutError) reads as `unknown`. */
export const ROLE_FETCH_TIMEOUT_MS = 15_000

/** A status that says "we did not reach a decision", not "no". */
function isTransientStatus(status: number): boolean {
  return status >= 500 || status === 408 || status === 429
}

export async function readRoleAnswer(ask: () => Promise<Response>): Promise<RoleAnswer> {
  let res: Response
  try {
    res = await ask()
  } catch {
    return UNKNOWN
  }
  if (!res.ok) return typeof res.status === 'number' && isTransientStatus(res.status) ? UNKNOWN : DENIED
  let data: unknown
  try {
    data = await res.json()
  } catch {
    return UNKNOWN
  }
  if (!data || typeof data !== 'object' || typeof (data as AdminRole).is_admin !== 'boolean') return UNKNOWN
  const role = data as AdminRole
  if (!role.is_admin) return DENIED
  // S6c: a leftover finance / qc login (before the D3 data step) reads as the Admin / Reviewer it became
  if (!role.role) return { kind: 'granted', role }
  return { kind: 'granted', role: { ...role, role: teamLabelRole(role.role) as AdminRole['role'] } }
}
