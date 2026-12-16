/**
 * TD-1084: what one `admin/role/` answer means. A clear "no" is `denied`; not hearing the server is
 * `unknown` (never a grant).
 */
import { readRoleAnswer } from '@/lib/adminRoleAnswer'

const reply = (status: number, body?: unknown) => () =>
  Promise.resolve({
    ok: status >= 200 && status < 300,
    status,
    json: () => (body === undefined ? Promise.reject(new SyntaxError('no json')) : Promise.resolve(body)),
  } as unknown as Response)

it('a staff answer is granted, with a leftover finance / qc login read as its team label', async () => {
  const a = await readRoleAnswer(reply(200, { is_admin: true, role: 'admin', admin_id: 7 }))
  expect(a).toEqual({ kind: 'granted', role: { is_admin: true, role: 'admin', admin_id: 7 } })
  const b = await readRoleAnswer(reply(200, { is_admin: true, role: 'qc' }))
  expect(b.kind).toBe('granted')
  expect(b.kind === 'granted' && b.role.role).not.toBe('qc')
})

it.each([
  ['the role was removed (200, is_admin false)', reply(200, { is_admin: false, withdrawn: false })],
  ['the token was refused (401)', reply(401, { detail: 'bad token' })],
  ['forbidden (403)', reply(403, { detail: 'no' })],
  ['another 4xx (404)', reply(404, {})],
])('a clear "no" is denied: %s', async (_label, ask) => {
  expect(await readRoleAnswer(ask)).toEqual({ kind: 'denied' })
})

it.each([
  ['the request threw (a network blip)', () => Promise.reject(new TypeError('Failed to fetch'))],
  ['the request timed out (AbortSignal.timeout)', () =>
    Promise.reject(new DOMException('The operation was aborted due to timeout', 'TimeoutError'))],
  ['a 503 (the first sign-in asks to retry)', reply(503, { code: 'sign_in_retry' })],
  ['a 500', reply(500, {})],
  ['a 502 from the proxy', reply(502)],
  ['a 429', reply(429, {})],
  ['a 408', reply(408, {})],
  ['a 200 whose body is not JSON', reply(200)],
  ['a 200 without is_admin', reply(200, { hello: 1 })],
])('not hearing the server is unknown, never granted: %s', async (_label, ask) => {
  expect(await readRoleAnswer(ask as () => Promise<Response>)).toEqual({ kind: 'unknown' })
})
