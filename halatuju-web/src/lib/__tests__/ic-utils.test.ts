import { formatIc, maskIc, validateIc, stripDashes } from '../ic-utils'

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
    expect(validateIc('03030301')).toBe('IC number must be 12 digits')
  })
  it('rejects invalid month', () => {
    expect(validateIc('031315-01-0123')).toBe('Invalid date of birth in IC number')
  })
  it('rejects invalid day', () => {
    expect(validateIc('030332-01-0123')).toBe('Invalid date of birth in IC number')
  })
  it('rejects too young (born 2003, seen in 2017 = 14 that year)', () => {
    jest.setSystemTime(new Date('2017-06-15T12:00:00'))
    const answer = validateIc('030303-01-0123')
    jest.setSystemTime(new Date('2026-06-15T12:00:00'))
    expect(answer).toBe('IC number must belong to a student aged 15\u201325')
  })
  it('rejects too old (born 2000 = age 26)', () => {
    expect(validateIc('000101-01-0123')).toBe('IC number must belong to a student aged 15\u201325')
  })
  it('rejects invalid state code', () => {
    expect(validateIc('030303-99-0123')).toBe('Invalid state code in IC number')
  })
  it('accepts foreign-born code 71', () => {
    expect(validateIc('030303-71-0123')).toBeNull()
  })
})
