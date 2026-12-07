/** S6b: a refused Resend keeps its `code` (and status) so the screen can word it. */
import { resendAdminInvite } from '../admin-api/admins'

afterEach(() => { jest.restoreAllMocks() })

it('throws an error carrying the served code and status', async () => {
  global.fetch = jest.fn().mockResolvedValue({
    ok: false, status: 409, json: async () => ({ error: 'x', code: 'no_intended_role' }),
  }) as unknown as typeof fetch
  await expect(resendAdminInvite(7, { token: 't' })).rejects.toMatchObject({ code: 'no_intended_role', status: 409 })
})

it('a 502 with no body still throws with the status', async () => {
  global.fetch = jest.fn().mockResolvedValue({
    ok: false, status: 502, json: async () => { throw new Error('no body') },
  }) as unknown as typeof fetch
  await expect(resendAdminInvite(7, { token: 't' })).rejects.toMatchObject({ status: 502, code: '' })
})
