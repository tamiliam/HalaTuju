import { formatIc, maskIc, validateIc, stripDashes, IC_ERROR_KEYS } from '../ic-utils'
import en from '../../messages/en.json'
import ms from '../../messages/ms.json'
import ta from '../../messages/ta.json'

describe('formatIc', () => {
  it('formats 12 digits with dashes', () => {
    expect(formatIc('030303010123')).toBe('030303-01-0123')
  })
  it('partial input: 6 digits', () => {
    expect(formatIc('030303')).toBe('030303')
  })
  it('partial input: 8 digits', () => {
    expect(formatIc('03030301')).toBe('030303-01')
  })
  it('strips non-digits', () => {
    expect(formatIc('030303-01-0123')).toBe('030303-01-0123')
  })
  it('truncates beyond 12 digits', () => {
    expect(formatIc('03030301012356')).toBe('030303-01-0123')
  })
})

describe('maskIc', () => {
  it('masks all but last 4 digits', () => {
    expect(maskIc('030303-01-0123')).toBe('****-**-0123')
  })
  it('returns original if too short', () => {
    expect(maskIc('030303')).toBe('030303')
  })
})

describe('stripDashes', () => {
  it('removes dashes', () => {
    expect(stripDashes('030303-01-0123')).toBe('030303010123')
  })
})

describe('validateIc', () => {
  // validateIc works the age out from today. The fake dates here are born 2003 (age 23 on the
  // pinned day) and 2000 (age 26), so the clock is pinned. Every edge of the age rule is in
  // icAgeParity.test.ts, against the table the server reads too.
  beforeAll(() => {
    jest.useFakeTimers()
    jest.setSystemTime(new Date('2026-06-15T12:00:00'))
  })
  afterAll(() => {
    jest.useRealTimers()
  })

  it('accepts valid IC (born 2003, state 01)', () => {
    expect(validateIc('030303-01-0123')).toBeNull()
  })
  it('accepts valid IC (born 2003, state 14)', () => {
    expect(validateIc('030303-14-0124')).toBeNull()
  })
  it('rejects wrong length', () => {
    expect(validateIc('03030301')).toBe('bad_length')
  })
  it('rejects invalid month', () => {
    expect(validateIc('031315-01-0123')).toBe('bad_date')
  })
  it('rejects invalid day', () => {
    expect(validateIc('030332-01-0123')).toBe('bad_date')
  })
  it('rejects too young (born 2003, seen in 2017 = 14 that year)', () => {
    jest.setSystemTime(new Date('2017-06-15T12:00:00'))
    const answer = validateIc('030303-01-0123')
    jest.setSystemTime(new Date('2026-06-15T12:00:00'))
    expect(answer).toBe('age_range')
  })
  it('rejects too old (born 2000 = age 26)', () => {
    expect(validateIc('000101-01-0123')).toBe('age_range')
  })
  it('rejects invalid state code', () => {
    expect(validateIc('030303-99-0123')).toBe('bad_state')
  })
  it('accepts foreign-born code 71', () => {
    expect(validateIc('030303-71-0123')).toBeNull()
  })
})

describe('the age and IC messages are words in all three languages', () => {
  const at = (m: any, key: string) => key.split('.').reduce((o, k) => o?.[k], m) as string
  it.each(Object.entries(IC_ERROR_KEYS))('%s has words in en, ms and ta', (_code, key) => {
    for (const m of [en, ms, ta]) expect(at(m, key)).toEqual(expect.any(String))
    expect(at(ms, key)).not.toBe(at(en, key))
    expect(at(ta, key)).not.toBe(at(en, key))
  })
  it('each of the four codes has its own key, and the length one says 12 digits', () => {
    expect(new Set(Object.values(IC_ERROR_KEYS)).size).toBe(4)
    expect(IC_ERROR_KEYS.bad_length).toBe('apiErrors.nricLength')
    expect(IC_ERROR_KEYS.bad_length).not.toBe(IC_ERROR_KEYS.bad_date)
    expect(at(en, IC_ERROR_KEYS.bad_length)).toBe('IC number must be 12 digits')
    expect(at(en, 'apiErrors.invalidNricFormat')).toBe('Invalid NRIC format')
  })
  it('the age sentence still says 15 to 25', () => {
    expect(at(en, IC_ERROR_KEYS.age_range)).toMatch(/15.25/)
  })
})
