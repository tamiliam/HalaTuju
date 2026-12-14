/**
 * The age rule for opening an account (owner ruling Q2, 14 Dec 2026; TD-870), held to the SERVER's
 * table of cases. `apps/courses/tests/test_ic_age.py` reads the same file, so one case that the two
 * sides answer differently fails here or there.
 */
import { icAgeRefusal, validateIc } from '@/lib/ic-utils'
import { readApi } from '@/test/apiSource'

interface Case { today: string; birth: string; answer: string; why: string }
const cases: Case[] = JSON.parse(readApi('apps/courses/tests/fixtures/ic_age_cases.json')).cases

const AGE_MESSAGE = 'IC number must belong to a student aged 15\u201325'
const MESSAGES: Record<string, string | null> = {
  ok: null, too_young: AGE_MESSAGE, too_old: AGE_MESSAGE, bad_date: 'Invalid date of birth in IC number',
}

beforeAll(() => { jest.useFakeTimers() })
afterAll(() => { jest.useRealTimers() })

test('parse sanity - the table was really found', () => {
  expect(cases.length).toBeGreaterThanOrEqual(25)
  expect(new Set(cases.map((c) => c.answer))).toEqual(new Set(Object.keys(MESSAGES)))
})

test.each(cases)('$birth on $today: $answer ($why)', ({ today, birth, answer }) => {
  expect(icAgeRefusal(birth, today) ?? 'ok').toBe(answer)
  jest.setSystemTime(new Date(`${today}T12:00:00+08:00`))
  expect(validateIc(`${birth}-14-0001`)).toBe(MESSAGES[answer])
})

test('the rule turns at midnight in Malaysia, wherever the phone is', () => {
  jest.setSystemTime(new Date('2029-03-02T23:59:59+08:00'))
  expect(validateIc('030303-14-0001')).toBeNull()
  jest.setSystemTime(new Date('2029-03-03T00:00:00+08:00'))
  expect(validateIc('030303-14-0001')).toBe(AGE_MESSAGE)
})

test('the Malaysian date is used, not the machine\'s own date', () => {
  // 00:00 on 3 March in Malaysia is still 2 March (08:00) in Los Angeles (UTC-8). Jest cannot change
  // the real time zone from inside a test (setting TZ here is ignored), so the machine's local-date
  // getters are made to read as Los Angeles. Code that read the local date would say "not too old".
  const la = (d: Date) => new Date(d.getTime() - 8 * 60 * 60 * 1000)
  const spies = [
    jest.spyOn(Date.prototype, 'getFullYear').mockImplementation(function (this: Date) { return la(this).getUTCFullYear() }),
    jest.spyOn(Date.prototype, 'getMonth').mockImplementation(function (this: Date) { return la(this).getUTCMonth() }),
    jest.spyOn(Date.prototype, 'getDate').mockImplementation(function (this: Date) { return la(this).getUTCDate() }),
  ]
  try {
    jest.setSystemTime(new Date('2029-03-03T00:00:00+08:00'))
    expect(new Date().getDate()).toBe(2) // the forced zone really differs from Malaysia
    expect(validateIc('030303-14-0001')).toBe(AGE_MESSAGE)
  } finally {
    spies.forEach((s) => s.mockRestore())
  }
})

test('the server says the same age range', () => {
  expect(readApi('apps/courses/profile_claim.py')).toContain("'IC number must belong to a student aged 15-25'")
})

test.each(['en', 'ms', 'ta'])('the %s message names the same age range', (lang) => {
  const words = jest.requireActual(`@/messages/${lang}.json`).apiErrors.nricAgeRange
  expect(words).toContain('15\u201325')
})
