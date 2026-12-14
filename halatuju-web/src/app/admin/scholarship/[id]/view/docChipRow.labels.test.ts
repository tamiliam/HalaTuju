/**
 * The drawer draws a served chip with `admin.scholarship.docsDrawer.fact.<key>` (docChipRow.tsx `chipText`,
 * `chipFieldName`). A key with no label in one language shows the raw key to an officer, so each key the
 * product code names must be a non-empty string in en, ms and ta. Restores the guard that went with the old
 * officerCockpit test "every chip key has a label in en / ms / ta" (the catalog test in
 * `src/lib/__tests__/chip-words-drift.test.ts` covers the server's side; this one covers the web code's own).
 */
import * as fs from 'fs'
import * as path from 'path'

import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

const LOCALES: Record<string, unknown> = { en, ms, ta }
const fact = (m: unknown) => (m as { admin: { scholarship: { docsDrawer: { fact: Record<string, unknown> } } } }).admin.scholarship.docsDrawer.fact

const LIB = path.join(__dirname, '..', '..', '..', '..', '..', 'lib')
const src = (f: string) => fs.readFileSync(f.includes(path.sep) ? f : path.join(LIB, f), 'utf-8')
const scan = (text: string, re: RegExp) => Array.from(text.matchAll(re)).map((m) => m[1])

/** Keys the code names: the facts built in cockpitDocFacts / higherResultsFacts, the field names and
 *  earners in docChipRow, and the five the offer-letter test used to pin. */
const NAMED = Array.from(new Set([
  ...['type', 'name', 'ic_no', 'pathway', 'reportingDate'],
  ...scan(src('cockpitDocFacts.ts'), /\bkey: '(\w+)'/g),
  ...scan(src('higherResultsFacts.ts'), /\bkey: '(\w+)'/g),
  ...scan(src(path.join(__dirname, 'docChipRow.tsx')), /c\.key === '(\w+)'/g),
  ...['mother', 'father'],
])).sort()

describe('every fact label the drawer code names exists in en, ms and ta', () => {
  it('found the keys (parse sanity)', () => {
    expect(NAMED.length).toBeGreaterThan(15)
    expect(NAMED).toEqual(expect.arrayContaining(['name', 'ic_no', 'statementDate', 'cgpa', 'institution', 'recipient', 'wrongType']))
  })
  it.each(['en', 'ms', 'ta'])('%s: no named key is missing or empty', (l) => {
    const f = fact(LOCALES[l])
    expect(NAMED.filter((k) => typeof f[k] !== 'string' || !(f[k] as string).trim())).toEqual([])
  })
})
