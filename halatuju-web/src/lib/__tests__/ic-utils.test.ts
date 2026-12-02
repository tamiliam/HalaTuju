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
  // validateIc takes the age from new Date().getFullYear(). The fake dates here are born
  // 2003 (age 23 in 2026) and 2000 (age 26), so pin the clock to 2026 or these cases
  // would start to fail on 1 January 2027.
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
  // Kept as a non-fake value on purpose: no fake date in the set can express an under-age
  // holder. It passes because the DOB part is valid and the clock is pinned to 2026 (age 14).
  it('rejects too young (born 2012 = age 14)', () => {
    expect(validateIc('120601-01-1234')).toBe('IC number must belong to a student aged 15\u201323')
  })
  it('rejects too old (born 2000 = age 26)', () => {
    expect(validateIc('000101-01-0123')).toBe('IC number must belong to a student aged 15\u201323')
  })
  it('rejects invalid state code', () => {
    expect(validateIc('030303-99-0123')).toBe('Invalid state code in IC number')
  })
  it('accepts foreign-born code 71', () => {
    expect(validateIc('030303-71-0123')).toBeNull()
  })
})
