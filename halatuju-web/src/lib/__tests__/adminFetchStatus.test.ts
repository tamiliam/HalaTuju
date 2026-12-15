/**
 * THE READ PATH CARRIES THE HTTP STATUS — it did not until 2026-10-05, and every detail screen
 * in the console loads by GET.
 *
 * `adminMutate` (the WRITE path) has attached `status` and `code` to the thrown `Error` since it
 * was written, because a refused write has to be told apart from a broken one. `adminFetch` (the
 * READ path) threw a BARE `Error` with neither, so a 404 — a record that is gone, or one the
 * organisation fence refuses to admit exists — arrived at the caller indistinguishable from a
 * dropped connection. A screen could only ever say "something failed", which is why five of them
 * said four different things.
 *
 * ⚠ **IT IS TESTED THROUGH THE PUBLIC FUNCTION, NOT BY IMPORTING `adminFetch`.** The helper is
 * private to `lib/admin-api/` on purpose (its own docblock says a test reaching for it is
 * reaching past the seam), so the claim is made where callers stand: `getPartnerStudent`, one of
 * the five GETs this sprint fixed the screen for.
 */
import { getPartnerStudent, recordVerdict } from '@/lib/admin-api'
import { NETWORK_FAILURE_MESSAGE } from '@/lib/admin-api/client'

const realFetch = global.fetch

const respond = (status: number, body: unknown) => {
  global.fetch = jest.fn(async () => ({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  })) as unknown as typeof global.fetch
}

afterEach(() => {
  global.fetch = realFetch
  jest.restoreAllMocks()
})

it('attaches status and code to a 404 on a GET', async () => {
  respond(404, { error: 'Student not found', code: 'not_found' })
  const err = await getPartnerStudent('999999', { token: 'tok' })
    .then(() => null, (e: unknown) => e as Error & { status?: number; code?: string })
  expect(err).toBeInstanceOf(Error)
  expect(err?.status).toBe(404)
  expect(err?.code).toBe('not_found')
  // The message is unchanged — callers that only ever read `.message` are untouched.
  expect(err?.message).toBe('Student not found')
})

it('carries a 500 too, so "gone" and "broken" are distinguishable at the call site', async () => {
  // ⚠ THE POINT OF THE CHANGE. Before it, these two were the same object.
  respond(500, {})
  const err = await getPartnerStudent('7', { token: 'tok' })
    .then(() => null, (e: unknown) => e as Error & { status?: number })
  expect(err?.status).toBe(500)
  expect(err?.message).toBe('Admin API error: 500')
})

it('falls back to the server error string when no code is sent — same shape as adminMutate', async () => {
  respond(403, { error: 'org_fence' })
  const err = await getPartnerStudent('7', { token: 'tok' })
    .then(() => null, (e: unknown) => e as Error & { status?: number; code?: string })
  expect(err?.status).toBe(403)
  expect(err?.code).toBe('org_fence')
})

it('still resolves the body on a 200', async () => {
  // The floor: a guard that only ever watched the failure path would pass if the helper threw on
  // everything.
  respond(200, { supabase_user_id: 'uid-1', name: 'Test Student 07' })
  await expect(getPartnerStudent('7', { token: 'tok' }))
    .resolves.toMatchObject({ name: 'Test Student 07' })
})

// ── Request #61: the WRITE path marks "no answer came back" once, for every browser ─────────────
it.each(['Load failed', 'Failed to fetch', 'NetworkError when attempting to fetch resource.'])(
  'a fetch that rejects (%s) is marked network_failure, status 0, with the one fixed sentence', async (msg) => {
    global.fetch = jest.fn(async () => { throw new TypeError(msg) }) as unknown as typeof global.fetch
    const err = await recordVerdict(7, { officer_verdict: {}, finalise: true } as never, { token: 'tok' })
      .then(() => null, (e: unknown) => e as Error & { status?: number; code?: string })
    expect(err?.code).toBe('network_failure')
    expect(err?.status).toBe(0)
    expect(err?.message).toBe(NETWORK_FAILURE_MESSAGE)
    expect(err?.message).not.toContain(msg)
  })

it('Safari and Chrome wording give the same sentence, in plain British English', async () => {
  const msgs: string[] = []
  for (const browser of ['Load failed', 'Failed to fetch']) {
    global.fetch = jest.fn(async () => { throw new TypeError(browser) }) as unknown as typeof global.fetch
    const e = await recordVerdict(7, { officer_verdict: {} } as never, { token: 'tok' })
      .then(() => null, (x: unknown) => x as Error)
    msgs.push(e?.message ?? '')
  }
  expect(msgs[0]).toBe(msgs[1])
  expect(msgs[0]).toBe('No answer came back. The change may already be saved. Reload the page and check before pressing again.')
})

it('a refused write is NOT a network failure — it keeps the server code', async () => {
  respond(403, { error: 'Not your applicant.', code: 'not_reviewer' })
  const err = await recordVerdict(7, { officer_verdict: {}, finalise: true } as never, { token: 'tok' })
    .then(() => null, (e: unknown) => e as Error & { status?: number; code?: string })
  expect(err?.code).toBe('not_reviewer')
  expect(err?.status).toBe(403)
})
