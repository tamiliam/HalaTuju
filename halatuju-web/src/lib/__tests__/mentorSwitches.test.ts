/**
 * S6d part 2a / part 3: the Mentor switches' data layer — the one door's PATCH body, the Team editor's plain
 * body, the refusal words, the string coverage.
 * Tested through the public functions (the seam), with `fetch` replaced.
 */
import { patchMentorSwitches } from '@/lib/admin-api'
import { saveStaffPermissions } from '@/lib/admin-api/admins'
import {
  MENTOR_SWITCH_DEFAULT_ON, MENTOR_SWITCH_I18N, MENTOR_SWITCH_KEYS, MENTOR_SWITCH_NOT_ACTIVE_LINE,
  MENTOR_SWITCH_NOT_ACTIVE_TAG, MENTOR_SWITCH_REFUSAL_CODES, mentorSwitchConsequence, mentorSwitchHintKey,
  mentorSwitchInactive, mentorSwitchRefusalText,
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
    respond(200, { id: 7, admin_id: 9, dry_run: dryRun, changed: true, mentor_switches: ['mentor.assigned'], affected_scholars: 0 })
    const out = await patchMentorSwitches(7, ['mentor.assigned'], { dryRun }, { token: 'tok' })
    const { url, method, body } = call()
    expect(url).toMatch(/\/api\/v1\/admin\/mentors\/7\/switches\/$/)
    expect(method).toBe('PATCH')
    expect(body).toEqual({ mentor_switches: ['mentor.assigned'], dry_run: dryRun })
    expect(out.mentor_switches).toEqual(['mentor.assigned'])
  })

  it('throws with the status and code of a refusal', async () => {
    respond(409, { error: 'x', code: 'not_stored' })
    const err = await patchMentorSwitches(7, [], { dryRun: false }, { token: 'tok' })
      .then(() => null, (e: unknown) => e as { status?: number; code?: string })
    expect(err?.status).toBe(409)
    expect(err?.code).toBe('not_stored')
  })
})

describe('saveStaffPermissions carries no mentor switches (S6d part 3: one Mentors door)', () => {
  it('sends the permission set alone and takes no fifth argument', async () => {
    respond(200, { id: 1 })
    await saveStaffPermissions(1, ['a'], false, { token: 'tok' })
    expect(call().body).toEqual({ permissions: ['a'], dry_run: false, v2: true, powers: true })
    expect(saveStaffPermissions.length).toBeLessThanOrEqual(4)
  })
})

describe('mentorSwitchRefusalText', () => {
  const t = (key: string) => `T:${key}`
  it.each(MENTOR_SWITCH_REFUSAL_CODES)('words the code %s', (code) => {
    expect(mentorSwitchRefusalText({ status: 400, code, message: 'server' }, t))
      .toBe(`T:admin.mentors.switches.error.${code}`)
  })
  it('words has_scholars with its count (part 3b: the reviewer\'s has_open_cases, for mentors)', () => {
    const tn = (key: string, p?: Record<string, string | number>) => (p ? `T:${key}(${p.n})` : `T:${key}`)
    const refused = (n?: unknown) => mentorSwitchRefusalText(
      { status: 409, code: 'has_scholars', message: 'server', body: n === undefined ? {} : { affected_scholars: n } }, tn)
    expect(refused(1)).toBe('T:admin.mentors.switches.error.has_scholars.one(1)')
    expect(refused(3)).toBe('T:admin.mentors.switches.error.has_scholars.many(3)')
    expect(refused()).toBe('T:admin.mentors.switches.error.has_scholars.some')
  })
  it('the patch throws has_scholars with the count kept on the body', async () => {
    respond(409, { error: 'x', code: 'has_scholars', affected_scholars: 2, scholars_now: 2 })
    const err = await patchMentorSwitches(7, [], { dryRun: true }, { token: 'tok' })
      .then(() => null, (e: unknown) => e as { status?: number; code?: string; body?: Record<string, unknown> })
    expect([err?.status, err?.code, err?.body?.affected_scholars]).toEqual([409, 'has_scholars', 2])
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

describe('the two keys (part 3c: Super mentor, the reviewer\'s Quality check)', () => {
  it('lists them in the reviewer\'s order, Super mentor second', () => {
    expect(MENTOR_SWITCH_KEYS).toEqual(['mentor.assigned', 'mentor.super'])
  })
  it('defaults Mentor assigned students ON and Super mentor OFF', () => {
    expect(MENTOR_SWITCH_DEFAULT_ON).toEqual(['mentor.assigned'])
    expect(MENTOR_SWITCH_DEFAULT_ON).not.toContain('mentor.super')
  })
  it('reads "not active yet" off the served box only', () => {
    const box = { keys: [...MENTOR_SWITCH_KEYS], held: ['mentor.assigned'], inactive: ['mentor.super'] }
    expect(mentorSwitchInactive(box, 'mentor.super')).toBe(true)
    expect(mentorSwitchInactive(box, 'mentor.assigned')).toBe(false)
    expect(mentorSwitchInactive({}, 'mentor.super')).toBe(false)     // an api from before 3c: no inactive list
    expect(mentorSwitchInactive(null, 'mentor.super')).toBe(false)
  })
  it('sends Super mentor in the PATCH body like any other key', async () => {
    respond(200, { id: 7, admin_id: 9, dry_run: false, changed: true,
      mentor_switches: ['mentor.assigned', 'mentor.super'], affected_scholars: 0 })
    await patchMentorSwitches(7, ['mentor.assigned', 'mentor.super'], { dryRun: false }, { token: 'tok' })
    expect(call().body).toEqual({ mentor_switches: ['mentor.assigned', 'mentor.super'], dry_run: false })
  })
})

describe('mentorSwitchConsequence', () => {
  const t = (key: string, p?: Record<string, string | number>) => (p ? `T:${key}(${p.n})` : `T:${key}`)
  it.each([[0, 'T:admin.mentors.switches.affects.none'], [1, 'T:admin.mentors.switches.affects.one(1)'],
    [4, 'T:admin.mentors.switches.affects.many(4)']])('words %s current scholars', (n, said) => {
    expect(mentorSwitchConsequence({ affected_scholars: n as number }, t)).toBe(said)
  })
  it('says none for a plan without a count', () => {
    expect(mentorSwitchConsequence(null, t)).toBe('T:admin.mentors.switches.affects.none')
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
    expect(typeof dig(m, MENTOR_SWITCH_NOT_ACTIVE_TAG)).toBe('string')
    expect(typeof dig(m, MENTOR_SWITCH_NOT_ACTIVE_LINE)).toBe('string')
    for (const n of ['none', 'one', 'many']) expect(typeof dig(m, `admin.mentors.switches.affects.${n}`)).toBe('string')
    for (const n of ['one', 'many', 'some']) {
      expect(typeof dig(m, `admin.mentors.switches.error.has_scholars.${n}`)).toBe('string')
    }
    expect(dig(m, 'admin.mentors.switches.error.has_scholars.many')).toContain('{n}')
    expect(dig(m, 'admin.mentors.switches.affects.many')).toContain('{n}')
    expect(typeof dig(m, 'admin.scholars.mentoring.error.mentor_switched_off')).toBe('string')
    expect(dig(m, 'admin.mentors.switches.log')).toBeUndefined()        // part 3b: one switch, not two
    expect(dig(m, 'admin.mentors.switches.notes')).toBeUndefined()
    for (const code of [...MENTOR_SWITCH_REFUSAL_CODES, 'forbidden', 'generic', 'network']) {
      expect(typeof dig(m, `admin.mentors.switches.error.${code}`)).toBe('string')
    }
  })
  it('en carries the owner\'s words (10 Dec 2026)', () => {
    const sw = en.admin.mentors.switches
    expect([sw.assigned, sw.assignedHint, sw.note]).toEqual(['Mentor assigned students',
      'Meet and support the scholars assigned to them: open their files, log meetings and concerns, add activity notes.',
      'On by default. Switching it off stops everything this mentor does with the scholars assigned to them.'])
    expect(sw.error.has_scholars.many).toContain('hand the scholars to another mentor first')
    expect([sw.super, sw.superHint, sw.notActiveYet, sw.notActiveYetLine]).toEqual(['Super mentor',
      'See the mentoring of every scholar in the organisation, and review and act on what mentors escalate. '
        + 'Off by default.',
      'Not active yet', 'It does nothing yet: it starts working when this feature is built.'])
  })
  it.each(Object.entries(locales))('%s never says "staff" in the Mentor switches\' words (owner, 10 Dec)', (_n, m) => {
    expect(JSON.stringify(dig(m, 'admin.mentors.switches')).toLowerCase()).not.toContain('staff')
  })
  it.each(Object.entries(locales))('%s no longer words a staff_mentor refusal (every mentor uses this door)', (_n, m) => {
    expect(dig(m, 'admin.mentors.switches.error.staff_mentor')).toBeUndefined()
    expect(MENTOR_SWITCH_REFUSAL_CODES as readonly string[]).not.toContain('staff_mentor')
  })
})
