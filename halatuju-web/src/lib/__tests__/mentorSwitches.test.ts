/**
 * S6d part 2a: the Mentor switches' data layer — the two PATCH bodies, the refusal words, the string coverage.
 * Tested through the public functions (the seam), with `fetch` replaced.
 */
import { patchMentorSwitches } from '@/lib/admin-api'
import { saveStaffPermissions } from '@/lib/admin-api/admins'
import {
  MENTOR_SWITCH_I18N, MENTOR_SWITCH_KEYS, MENTOR_SWITCH_REFUSAL_CODES, mentorSwitchHintKey,
  mentorSwitchRefusalText,
} from '@/lib/mentorSwitches'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const realFetch = global.fetch
let fetchMock: jest.Mock

const respond = (status: number, body: unknown) => {
  fetchMock = jest.fn(async () => ({ ok: status >= 200 && status < 300, status, json: async () => body }))
  global.fetch = fetchMock as unknown as typeof global.fetch
}
afterEach(() => { global.fetch = realFetch })

const call = () => {
  const [url, init] = fetchMock.mock.calls[0] as [string, { method: string; body: string }]
  return { url, method: init.method, body: JSON.parse(init.body) }
}

describe('patchMentorSwitches', () => {
  it.each([true, false])('PATCHes the switches path with dry_run %s', async (dryRun) => {
    respond(200, { id: 7, admin_id: 9, dry_run: dryRun, changed: true, mentor_switches: ['mentor.log'] })
    const out = await patchMentorSwitches(7, ['mentor.log'], { dryRun }, { token: 'tok' })
    const { url, method, body } = call()
    expect(url).toMatch(/\/api\/v1\/admin\/mentors\/7\/switches\/$/)
    expect(method).toBe('PATCH')
    expect(body).toEqual({ mentor_switches: ['mentor.log'], dry_run: dryRun })
    expect(out.mentor_switches).toEqual(['mentor.log'])
  })

  it('throws with the status and code of a refusal', async () => {
    respond(409, { error: 'x', code: 'not_stored' })
    const err = await patchMentorSwitches(7, [], { dryRun: false }, { token: 'tok' })
      .then(() => null, (e: unknown) => e as { status?: number; code?: string })
    expect(err?.status).toBe(409)
    expect(err?.code).toBe('not_stored')
  })
})

describe('saveStaffPermissions and mentor_switches', () => {
  it('sends mentor_switches only when given', async () => {
    respond(200, { id: 1 })
    await saveStaffPermissions(1, ['a'], false, { token: 'tok' })
    expect(call().body).not.toHaveProperty('mentor_switches')
    expect(call().body).toEqual({ permissions: ['a'], dry_run: false, v2: true, powers: true })
    respond(200, { id: 1 })
    await saveStaffPermissions(1, ['a'], true, { token: 'tok' }, ['mentor.notes'])
    expect(call().body).toEqual({
      permissions: ['a'], dry_run: true, v2: true, powers: true, mentor_switches: ['mentor.notes'],
    })
  })

  it('sends an empty list too (both switches off)', async () => {
    respond(200, { id: 1 })
    await saveStaffPermissions(1, ['a'], false, { token: 'tok' }, [])
    expect(call().body.mentor_switches).toEqual([])
  })
})

describe('mentorSwitchRefusalText', () => {
  const t = (key: string) => `T:${key}`
  it.each(MENTOR_SWITCH_REFUSAL_CODES)('words the code %s', (code) => {
    expect(mentorSwitchRefusalText({ status: 400, code, message: 'server' }, t))
      .toBe(`T:admin.mentors.switches.error.${code}`)
  })
  it('says a dropped connection could not be sent', () => {
    expect(mentorSwitchRefusalText({ status: 0, code: 'network_failure' }, t)).toBe('T:admin.mentors.switches.error.network')
    expect(mentorSwitchRefusalText(new Error('Load failed'), t)).toBe('T:admin.mentors.switches.error.network')
    expect(mentorSwitchRefusalText(undefined, t)).toBe('T:admin.mentors.switches.error.network')
  })
  it('says no power for a 403 without a known code', () => {
    expect(mentorSwitchRefusalText({ status: 403, code: 'org_fence', message: 'Forbidden' }, t))
      .toBe('T:admin.mentors.switches.error.forbidden')
  })
  it('falls back to the server sentence, then a generic line', () => {
    expect(mentorSwitchRefusalText({ status: 500, code: 'weird', message: 'Server says no.' }, t)).toBe('Server says no.')
    expect(mentorSwitchRefusalText({ status: 500, message: 'Admin API error: 500' }, t))
      .toBe('T:admin.mentors.switches.error.generic')
  })
})

describe('strings', () => {
  const dig = (o: unknown, path: string) => path.split('.').reduce<unknown>((a, k) => (a as Record<string, unknown>)?.[k], o)
  const locales = { en, ms, ta }
  it.each(Object.entries(locales))('%s has every switch name, hint, note and refusal', (_n, m) => {
    for (const key of MENTOR_SWITCH_KEYS) {
      expect(typeof dig(m, MENTOR_SWITCH_I18N[key])).toBe('string')
      expect(typeof dig(m, mentorSwitchHintKey(key))).toBe('string')
    }
    expect(typeof dig(m, 'admin.mentors.switches.note')).toBe('string')
    for (const code of [...MENTOR_SWITCH_REFUSAL_CODES, 'forbidden', 'generic', 'network']) {
      expect(typeof dig(m, `admin.mentors.switches.error.${code}`)).toBe('string')
    }
  })
  it('names the Team page Permissions tab for a staff mentor', () => {
    expect(en.admin.mentors.switches.error.staff_mentor).toMatch(/Permissions tab/)
  })
})
