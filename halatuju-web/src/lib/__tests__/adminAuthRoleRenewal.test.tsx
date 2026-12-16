/**
 * @jest-environment jsdom
 *
 * TD-1084: a sign-in token renewal re-asks `admin/role/`. When that check fails WITHOUT an answer (a
 * network blip, a 5xx) the admin page stays open for the same person and asks again; a real "no" (the
 * role removed, the token refused, a sign-out) still closes it; an error never grants a role that was not
 * already held by this same person.
 */
import { act, render, screen, waitFor } from '@testing-library/react'
import { AdminAuthProvider, useAdminAuth } from '@/lib/admin-auth-context'

type Sess = { access_token: string; user?: { id: string } } | null
type Cb = (event: string, session: Sess) => void
let authCb: Cb = () => {}
const U1: Sess = { access_token: 'tok-1', user: { id: 'u1' } }
let mockInitial: Sess = U1
jest.mock('@/lib/admin-supabase', () => ({
  getAdminSession: () => Promise.resolve({ session: mockInitial }),
  getAdminSupabase: () => ({ auth: { onAuthStateChange: (cb: Cb) => {
    authCb = cb
    return { data: { subscription: { unsubscribe: () => {} } } }
  } } }),
}))

type Reply = { status: number; body?: unknown } | 'throw'
let roleReplies: Reply[] = []
const STAFF: Reply = { status: 200, body: { is_admin: true, role: 'admin', admin_id: 1, admin_name: 'A' } }
const NOT_STAFF: Reply = { status: 200, body: { is_admin: false, withdrawn: false } }

function answer(r: Reply) {
  if (r === 'throw') return Promise.reject(new TypeError('Failed to fetch'))
  return Promise.resolve({ ok: r.status < 300, status: r.status, json: () => Promise.resolve(r.body) })
}

const roleCalls = () =>
  (global.fetch as jest.Mock).mock.calls.filter(([u]) => String(u).endsWith('/admin/role/'))

function Show() {
  const { isAdminAuthenticated, role } = useAdminAuth()
  return (
    <>
      <p data-testid="in">{isAdminAuthenticated ? 'open' : 'closed'}</p>
      <p data-testid="role">{role?.role ?? 'none'}</p>
    </>
  )
}
const page = () => screen.getByTestId('in').textContent

async function signedInAsStaff() {
  roleReplies = [STAFF, STAFF]   // getAdminSession + INITIAL_SESSION-style first check
  const view = render(<AdminAuthProvider><Show /></AdminAuthProvider>)
  await waitFor(() => expect(page()).toBe('open'))
  return view
}

async function renew(token: string, user = 'u1') {
  await act(async () => { authCb('TOKEN_REFRESHED', { access_token: token, user: { id: user } }) })
}

beforeEach(() => {
  mockInitial = U1
  roleReplies = []
  global.fetch = jest.fn((url: string) => {
    if (String(url).endsWith('/admin/role/')) return answer(roleReplies.shift() ?? STAFF)
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ photo_url: null }) })
  }) as unknown as typeof fetch
})

afterEach(() => { jest.useRealTimers() })

describe('a renewal whose role check gets no answer keeps the page', () => {
  it('a network blip on the renewal does not close the admin page', async () => {
    await signedInAsStaff()
    roleReplies = ['throw']
    await renew('tok-1b')
    await new Promise((r) => setTimeout(r, 20))
    expect(page()).toBe('open')
    expect(screen.getByTestId('role').textContent).toBe('admin')
  })

  it('a 503 on the renewal does not close the admin page', async () => {
    await signedInAsStaff()
    roleReplies = [{ status: 503, body: { code: 'sign_in_retry' } }]
    await renew('tok-1b')
    await new Promise((r) => setTimeout(r, 20))
    expect(page()).toBe('open')
  })

  it('asks again later with the newest token, and a later "no" then closes the page', async () => {
    await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = ['throw', NOT_STAFF]
    const before = roleCalls().length
    await renew('tok-1b')
    expect(page()).toBe('open')
    await act(async () => { jest.advanceTimersByTime(5_000) })
    await waitFor(() => expect(page()).toBe('closed'))
    expect(roleCalls().length).toBe(before + 2)
    expect(roleCalls().at(-1)?.[1]?.headers?.Authorization).toBe('Bearer tok-1b')
  })

  it('keeps asking while the server stays silent, and a later yes keeps the page', async () => {
    await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = ['throw', { status: 502 }, STAFF]
    const before = roleCalls().length
    await renew('tok-1b')
    await act(async () => { jest.advanceTimersByTime(5_000) })
    await act(async () => { jest.advanceTimersByTime(15_000) })
    await waitFor(() => expect(roleCalls().length).toBe(before + 3))
    expect(page()).toBe('open')
    await act(async () => { jest.advanceTimersByTime(120_000) })
    expect(roleCalls().length).toBe(before + 3)   // a clear answer stops the asking
  })
})

describe('a real loss of access still closes the page', () => {
  it('the role removed (200, is_admin false) on a renewal closes it', async () => {
    await signedInAsStaff()
    roleReplies = [NOT_STAFF]
    await renew('tok-1b')
    await waitFor(() => expect(page()).toBe('closed'))
    expect(screen.getByTestId('role').textContent).toBe('none')
  })

  it('a refused token (401) on a renewal closes it', async () => {
    await signedInAsStaff()
    roleReplies = [{ status: 401, body: { detail: 'invalid token' } }]
    await renew('tok-1b')
    await waitFor(() => expect(page()).toBe('closed'))
  })

  it('a sign-out closes it and stops any pending retry; a late answer does not reopen it', async () => {
    await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = ['throw']
    await renew('tok-1b')
    const before = roleCalls().length
    await act(async () => { authCb('SIGNED_OUT', null) })
    expect(page()).toBe('closed')
    await act(async () => { jest.advanceTimersByTime(120_000) })
    expect(roleCalls().length).toBe(before)
    expect(screen.getByTestId('role').textContent).toBe('none')
  })

  it('an answer that arrives after a sign-out does not bring the role back', async () => {
    await signedInAsStaff()
    let release: (v: unknown) => void = () => {}
    ;(global.fetch as jest.Mock).mockImplementationOnce(() => new Promise((r) => { release = r }))
    await renew('tok-1b')
    await act(async () => { authCb('SIGNED_OUT', null) })
    await act(async () => { release({ ok: true, status: 200, json: () => Promise.resolve(STAFF.body) }) })
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.getByTestId('role').textContent).toBe('none')
  })
})

describe('round 2: overlapping checks, unmount, no user id, the cap', () => {
  it('two checks for the same person overlap: a 403 lands first and closes; a late yes does not reopen', async () => {
    await signedInAsStaff()
    let release: (v: unknown) => void = () => {}
    ;(global.fetch as jest.Mock).mockImplementationOnce(() => new Promise((r) => { release = r }))
    await renew('tok-1b')                              // its answer is held back
    roleReplies = [{ status: 403, body: { detail: 'no' } }]
    await renew('tok-1c')                              // the 403 lands first
    await waitFor(() => expect(page()).toBe('closed'))
    await act(async () => { release({ ok: true, status: 200, json: () => Promise.resolve(STAFF.body) }) })
    await new Promise((r) => setTimeout(r, 20))
    expect(page()).toBe('closed')
    expect(screen.getByTestId('role').textContent).toBe('none')
  })

  it('unmounting stops the re-ask timer', async () => {
    const view = await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = ['throw']
    await renew('tok-1b')
    const before = roleCalls().length
    view.unmount()
    await act(async () => { jest.advanceTimersByTime(120_000) })
    expect(roleCalls().length).toBe(before)
  })

  it('a session with no user id that already held a role gets no answer and closes', async () => {
    mockInitial = { access_token: 'tok-1' }            // granted to a session that carries no user id
    await signedInAsStaff()
    roleReplies = ['throw']
    await act(async () => { authCb('TOKEN_REFRESHED', { access_token: 'tok-1b' }) })
    await waitFor(() => expect(page()).toBe('closed'))
  })

  it('no clear answer for about 15 minutes closes the page and stops the asking', async () => {
    await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = Array.from({ length: 60 }, () => 'throw' as const)
    await renew('tok-1b')
    for (let minute = 0; minute < 14; minute += 1) {
      await act(async () => { jest.advanceTimersByTime(60_000) })
    }
    expect(page()).toBe('open')                         // still within the cap
    for (let minute = 0; minute < 3; minute += 1) {
      await act(async () => { jest.advanceTimersByTime(60_000) })
    }
    expect(page()).toBe('closed')
    const after = roleCalls().length
    await act(async () => { jest.advanceTimersByTime(30 * 60_000) })
    expect(roleCalls().length).toBe(after)
  })
})

describe('an error never grants', () => {
  it('a first check with no answer leaves the page closed', async () => {
    roleReplies = ['throw', 'throw']
    render(<AdminAuthProvider><Show /></AdminAuthProvider>)
    await new Promise((r) => setTimeout(r, 20))
    expect(page()).toBe('closed')
    expect(screen.getByTestId('role').textContent).toBe('none')
  })

  it('a different person whose check gets no answer does not inherit the last role', async () => {
    await signedInAsStaff()
    roleReplies = ['throw']
    await act(async () => { authCb('SIGNED_IN', { access_token: 'tok-2', user: { id: 'u2' } }) })
    await waitFor(() => expect(page()).toBe('closed'))
    expect(screen.getByTestId('role').textContent).toBe('none')
  })

  it('a session without a user id is never carried over on an error', async () => {
    await signedInAsStaff()
    roleReplies = ['throw']
    await act(async () => { authCb('TOKEN_REFRESHED', { access_token: 'tok-1b' }) })
    await waitFor(() => expect(page()).toBe('closed'))
  })
})

describe('round 3: the reviewer\'s guard tests, a first load that asks twice, the time limit', () => {
  it('X1 a late yes for the last person after a new person was granted does not swap the role', async () => {
    await signedInAsStaff()
    let release: (v: unknown) => void = () => {}
    ;(global.fetch as jest.Mock).mockImplementationOnce(() => new Promise((r) => { release = r }))
    await renew('tok-1b')                                   // u1's answer held back
    roleReplies = [{ status: 200, body: { is_admin: true, role: 'reviewer', admin_id: 2, admin_name: 'B' } }]
    await act(async () => { authCb('SIGNED_IN', { access_token: 'tok-2', user: { id: 'u2' } }) })
    await waitFor(() => expect(screen.getByTestId('role').textContent).toBe('reviewer'))
    await act(async () => { release({ ok: true, status: 200, json: () => Promise.resolve(STAFF.body) }) })
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.getByTestId('role').textContent).toBe('reviewer')
  })

  it('X2 an answer that lands after unmount starts no re-ask', async () => {
    const view = await signedInAsStaff()
    jest.useFakeTimers()
    let release: (v: unknown) => void = () => {}
    ;(global.fetch as jest.Mock).mockImplementationOnce(() => new Promise((_r, rej) => { release = rej }))
    await renew('tok-1b')
    view.unmount()
    await act(async () => { release(new TypeError('Failed to fetch')) })
    const before = roleCalls().length
    await act(async () => { jest.advanceTimersByTime(120_000) })
    expect(roleCalls().length).toBe(before)
  })

  it('X3 two blips at once keep one re-ask, and a sign-out stops every one', async () => {
    await signedInAsStaff()
    jest.useFakeTimers()
    roleReplies = ['throw', 'throw']
    await renew('tok-1b')
    await renew('tok-1c')
    await act(async () => { authCb('SIGNED_OUT', null) })
    const before = roleCalls().length
    await act(async () => { authCb('SIGNED_IN', { access_token: 'tok-1d', user: { id: 'u1' } }) })
    roleReplies = [NOT_STAFF, NOT_STAFF, NOT_STAFF, NOT_STAFF]
    await act(async () => { jest.advanceTimersByTime(120_000) })
    expect(roleCalls().length).toBe(before + 1)              // only the sign-in check, no leaked re-ask
  })

  it('a first load that asks twice: a blip lands first, the later yes still opens the page', async () => {
    let release: (v: unknown) => void = () => {}
    let held = false
    ;(global.fetch as jest.Mock).mockImplementation((url: string) => {
      if (!String(url).endsWith('/admin/role/')) {
        return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ photo_url: null }) })
      }
      if (!held) {                                          // the first check's answer is held back
        held = true
        return new Promise((r) => { release = r })
      }
      return answer(roleReplies.shift() ?? STAFF)
    })
    roleReplies = ['throw']
    render(<AdminAuthProvider><Show /></AdminAuthProvider>)
    await act(async () => { authCb('INITIAL_SESSION', U1) })
    await waitFor(() => expect(roleCalls().length).toBe(2))
    await new Promise((r) => setTimeout(r, 20))
    expect(page()).toBe('closed')                           // the blip landed first: nothing held, no access yet
    await act(async () => { release({ ok: true, status: 200, json: () => Promise.resolve(STAFF.body) }) })
    await waitFor(() => expect(page()).toBe('open'))
    expect(screen.getByTestId('role').textContent).toBe('admin')
  })

  it('a renewal check carries a time limit (an abort signal)', async () => {
    await signedInAsStaff()
    await renew('tok-1b')
    const init = roleCalls().at(-1)?.[1] as RequestInit | undefined
    expect(init?.signal).toBeDefined()
    expect(init?.signal?.aborted).toBe(false)
  })
})

describe('round 4: a first check has no time limit (an API cold start)', () => {
  it('a first check carries no time limit', async () => {
    await signedInAsStaff()
    const first = roleCalls()
    expect(first.length).toBeGreaterThan(0)
    for (const [, init] of first) expect((init as RequestInit | undefined)?.signal).toBeUndefined()
  })

  it('a cold start: the first yes arrives after the limit would have fired, and the page opens', async () => {
    const limit = new AbortController()
    const spy = jest.spyOn(AbortSignal, 'timeout').mockImplementation(() => limit.signal)
    try {
      let release: (v: unknown) => void = () => {}
      ;(global.fetch as jest.Mock).mockImplementation((url: string, init?: RequestInit) => {
        if (!String(url).endsWith('/admin/role/')) {
          return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ photo_url: null }) })
        }
        return new Promise((res, rej) => {
          release = res
          init?.signal?.addEventListener('abort', () =>
            rej(new DOMException('The operation was aborted due to timeout', 'TimeoutError')))
        })
      })
      render(<AdminAuthProvider><Show /></AdminAuthProvider>)
      await waitFor(() => expect(roleCalls().length).toBe(1))
      await act(async () => { limit.abort() })              // the time limit would fire here
      await new Promise((r) => setTimeout(r, 20))
      await act(async () => { release({ ok: true, status: 200, json: () => Promise.resolve(STAFF.body) }) })
      await waitFor(() => expect(page()).toBe('open'))
      expect(screen.getByTestId('role').textContent).toBe('admin')
    } finally {
      spy.mockRestore()
    }
  })
})
