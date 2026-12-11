/**
 * The bursary form no longer asks "My family receives JKM assistance". The question, its tooltip,
 * its summary label and the officer-cockpit anomaly that fired on it are gone from all three
 * languages. (The API still accepts and ignores a stray `receives_jkm`.)
 */
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

type Tree = { [k: string]: Tree | string }

const has = (tree: Tree, path: string): boolean => {
  let node: Tree | string | undefined = tree
  for (const part of path.split('.')) {
    if (typeof node !== 'object' || node === null || !(part in node)) return false
    node = node[part]
  }
  return true
}

const DELETED = [
  'scholarship.apply.jkmLabel',
  'scholarship.apply.tip.jkm',
  'scholarship.summary.field.receivesJkm',
  'admin.scholarship.anomaly.jkm_high_income',
  'admin.scholarship.anomaly.jkm_high_income.fact',
  'admin.scholarship.anomaly.jkm_high_income.question',
]

describe.each([['en', en], ['ms', ms], ['ta', ta]])('%s messages', (_lang, messages) => {
  it.each(DELETED)('holds no %s', (key) => {
    expect(has(messages as unknown as Tree, key)).toBe(false)
  })
  it('still holds the STR question beside it', () => {
    expect(has(messages as unknown as Tree, 'scholarship.apply.strLabel')).toBe(true)
    expect(has(messages as unknown as Tree, 'scholarship.summary.field.receivesStr')).toBe(true)
  })
})
