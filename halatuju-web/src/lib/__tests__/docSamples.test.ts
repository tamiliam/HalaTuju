/**
 * H8: the sample-document map. Every document type the server knows (except "other") has a drawn sample,
 * the file is really in public/, and no drawing sits there unused.
 */
import * as fs from 'fs'
import * as path from 'path'

import { DOC_TYPES } from '@/lib/scholarship'
import { SAMPLE_FILE, sampleFor, samplesFor, samplePath } from '@/lib/docSamples'
import { pyChoiceValues, readApi } from '@/test/apiSource'

const PUBLIC = path.resolve(__dirname, '..', '..', '..', 'public')
const onDisk = (name: string) => fs.existsSync(path.join(PUBLIC, 'samples', `${name}.svg`))
const SERVER_TYPES = pyChoiceValues(readApi('apps/scholarship/models/documents.py'), 'DOC_TYPES')

describe('samplesFor', () => {
  it('STR has two samples, the approval letter first, then the MySTR screen; both files exist', () => {
    expect(samplesFor('str')).toEqual(['str_letter', 'str_portal'])
    samplesFor('str').forEach((n) => expect(onDisk(n)).toBe(true))
    expect(onDisk('str')).toBe(false)
  })

  it('every other type has exactly one sample, the same one sampleFor gives', () => {
    for (const d of SERVER_TYPES.filter((x) => x !== 'other' && x !== 'str')) {
      expect(samplesFor(d)).toEqual([sampleFor(d)])
    }
    expect(samplesFor('higher_results', 'matric')).toEqual(['higher_results_matric'])
  })

  it('"other" and unknown types have none', () => {
    expect(samplesFor('other')).toEqual([])
    expect(samplesFor('no_such_type')).toEqual([])
  })

  it('returns a copy, so a caller cannot change the list', () => {
    samplesFor('str').push('x')
    expect(samplesFor('str')).toEqual(['str_letter', 'str_portal'])
  })
})

describe('sampleFor', () => {
  it('read the server list (parse sanity)', () => {
    expect(SERVER_TYPES.length).toBeGreaterThanOrEqual(19)
    expect(SERVER_TYPES).toContain('other')
  })

  it.each(SERVER_TYPES.filter((d) => d !== 'other'))('%s has a sample whose file exists in public/', (docType) => {
    const name = sampleFor(docType)
    expect(name).toBeTruthy()
    expect(onDisk(name as string)).toBe(true)
    expect(samplePath(name as string)).toBe(`/samples/${name}.svg`)
  })

  it('"other" and unknown types have none', () => {
    expect(sampleFor('other')).toBeNull()
    expect(sampleFor('no_such_type')).toBeNull()
  })

  it('every type the web lists is covered', () => {
    for (const d of DOC_TYPES) expect(sampleFor(d)).toBeTruthy()
  })

  it('a parent IC shows the MyKad sample; income proofs show their own', () => {
    expect(sampleFor('parent_ic')).toBe('mykad')
    expect(sampleFor('ic')).toBe('mykad')
    expect(sampleFor('salary_slip')).toBe('payslip')
    expect(sampleFor('epf')).toBe('epf_statement')
    expect(sampleFor('str')).toBe('str_letter')
    expect(sampleFor('bank_statement')).toBe('bank_statement')
    expect(sampleFor('income_support_doc')).toBe('income_support_doc')
  })

  it('higher results picks the Matriculation drawing only for matric', () => {
    expect(sampleFor('higher_results', 'matric')).toBe('higher_results_matric')
    expect(sampleFor('higher_results', 'stpm')).toBe('higher_results_stpm')
    expect(sampleFor('higher_results')).toBe('higher_results_stpm')
    expect(onDisk('higher_results_matric')).toBe(true)
  })

  it('every drawing in public/samples is used by the map', () => {
    const used = new Set([...Object.values(SAMPLE_FILE), 'higher_results_matric', ...samplesFor('str')])
    const files = fs.readdirSync(path.join(PUBLIC, 'samples')).filter((f) => f.endsWith('.svg')).map((f) => f.slice(0, -4))
    expect(files.sort()).toEqual([...used].sort())
  })
})
