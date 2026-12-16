import { householdCountedLine } from '@/lib/householdCounted'
import en from '@/messages/en.json'

const t = (key: string, p?: Record<string, string>) => {
  const v = key.split('.').reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], en)
  return typeof v === 'string' ? v.replace(/\{(\w+)\}/g, (_, k) => p?.[k] ?? '') : key
}

describe('householdCountedLine (TD-1054)', () => {
  it('words the list, counts in brackets above one and always for siblings', () => {
    const c = [{ who: 'you', n: 1 }, { who: 'father', n: 1 }, { who: 'mother', n: 1 }, { who: 'siblings', n: 2 }]
    expect(householdCountedLine(c, t)).toBe('Who we counted: You, Your father, Your mother, Brothers and sisters (in school, studying, or at home) (2)')
    expect(householdCountedLine([{ who: 'you', n: 1 }, { who: 'siblings', n: 1 }], t)).toBe('Who we counted: You, Brothers and sisters (in school, studying, or at home) (1)')
    expect(householdCountedLine([{ who: 'other', n: 2 }], t)).toBe('Who we counted: Other people at home (2)')
  })
  it('uses the singular for one and the plural above one', () => {
    expect(householdCountedLine([{ who: 'brother', n: 1 }, { who: 'sister', n: 1 }], t)).toBe('Who we counted: Your brother, Your sister')
    expect(householdCountedLine([{ who: 'brother', n: 2 }, { who: 'sister', n: 3 }], t)).toBe('Who we counted: Your brothers (2), Your sisters (3)')
    expect(householdCountedLine([{ who: 'brother', n: 2 }], t, 'staff')).toBe('Who was counted: Their brothers (2)')
    expect(householdCountedLine([{ who: 'other', n: 1 }], t)).toBe('Who we counted: Another person at home')  })
  it('staff wording speaks about the student', () => {
    expect(householdCountedLine([{ who: 'you', n: 1 }, { who: 'father', n: 1 }], t, 'staff')).toBe('Who was counted: The student, Their father')
  })
  it.each([[null], [undefined], [[]]])('shows nothing for %j', (c) => {
    expect(householdCountedLine(c as never, t)).toBe('')
  })
  it('skips unknown or malformed rows without crashing', () => {
    expect(householdCountedLine([{ who: 'cousin', n: 1 }, { who: 'you', n: 1 }, { who: 'father', n: 0 }, null as never, { who: 5 as never, n: 1 }], t)).toBe('Who we counted: You')
    expect(householdCountedLine([{ who: 'cousin', n: 1 }], t)).toBe('')
  })
})
