/**
 * Finish 5: the offer chip keys the web knows come from ONE list (`OFFER_CHIP_KEYS`); this fails when the
 * server's catalog sends an offer chip key the web does not know, or the web lists one the server never
 * sends. Also pins that every field the officer's offer Checks panel reads is a field the server sends.
 */
import * as fs from 'fs'
import * as path from 'path'

import { API_ROOT, readApi } from '@/test/apiSource'
import { OFFER_CHIP_KEYS, knownOfferChips } from '@/lib/offerStudentChips'
import type { DocChipData } from '@/lib/docChips'

const CATALOG = JSON.parse(fs.readFileSync(
  path.join(API_ROOT, 'apps', 'scholarship', 'tests', 'fixtures', 'chip_words.json'), 'utf-8'))
const served: string[] = CATALOG.families.offer_letter.student_keys
const listed: string[] = Object.values(OFFER_CHIP_KEYS).flat()

describe('offer chip keys: the web list against the server catalog', () => {
  it('the web knows every offer chip key the server can send', () => {
    expect(served.filter((k) => !listed.includes(k))).toEqual([])
  })
  it('the web lists no offer chip key the server no longer sends', () => {
    expect(listed.filter((k) => !served.includes(k))).toEqual([])
  })
  it('the card draws only the keys it knows', () => {
    const mk = (key: string) => ({ key } as DocChipData)
    expect(knownOfferChips([mk('name'), mk('brandNew'), mk('date')]).map((c) => c.key)).toEqual(['name', 'date'])
  })
})

// The keys of the dict the API offer engine really returns: the dict literal `student_offer_check` returns
// (`pathway_engine.py`); the serializer's `get_pathway_check` then adds `switched_from` and `start_year_note`.
function servedPathwayCheckKeys(): string[] {
  const engine = readApi('apps/scholarship/pathway_engine.py')
  const start = engine.indexOf('def student_offer_check(')
  const end = engine.indexOf('\n# ', start)
  const body = engine.slice(start, end)
  const ret = body.slice(body.lastIndexOf('    return {'))
  return Array.from(new Set(Array.from(ret.matchAll(/^ {8}'([a-z_]+)':/gm)).map((m) => m[1])))
}

// The ONLY panel fields not in that dict: the serializer adds this one (`documents.py`, get_pathway_check).
const ADDED_BY_SERIALIZER = ['switched_from']

describe('the officer offer Checks panel reads only fields the server sends', () => {
  const served = servedPathwayCheckKeys()
  const panel = fs.readFileSync(path.join(__dirname, '..', 'offerChecks.ts'), 'utf-8')
  const fields = Array.from(new Set(Array.from(panel.matchAll(/\bc\.([a-z_]+)/g)).map((m) => m[1])))
  it('the served key list was read (parse sanity)', () => {
    expect(served.length).toBeGreaterThan(15)
    expect(served).toEqual(expect.arrayContaining(['name', 'ic', 'candidate_name', 'reporting_date', 'declared_programme']))
  })
  it('the serializer still adds the exempt field', () => {
    expect(readApi('apps/scholarship/serializers/documents.py')).toContain("chk['switched_from']")
  })
  it.each(fields)('%s is a key of the dict the API returns', (f) => {
    expect(served.includes(f) || ADDED_BY_SERIALIZER.includes(f)).toBe(true)
  })
  it('the exemption list holds only fields the panel reads, and none the engine already sends', () => {
    expect(ADDED_BY_SERIALIZER.filter((f) => !fields.includes(f) || served.includes(f))).toEqual([])
  })
})
