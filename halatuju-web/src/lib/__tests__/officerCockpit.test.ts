import {
  BAND_ORDER,
  BAND_TONE,
  factBandOf,
  groupDocumentsByFact,
  spmExamYear,
} from '@/lib/officerCockpit'
import { acadCheck, doc, fact } from '@/test/officerCockpitFixtures'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import enMessages from '@/messages/en.json'
import msMessages from '@/messages/ms.json'
import taMessages from '@/messages/ta.json'

// ── The served band (F2: the band is computed on the server, `fact_bands.py`) ───────

describe('the served fact band', () => {
  it('draws each band in its colour; both red bands share the red', () => {
    expect(BAND_TONE).toEqual({
      certain: 'green', probable: 'blue', unsure: 'amber', unverifiable: 'red', ruleNotMet: 'red' })
    expect([...BAND_ORDER]).toEqual(['certain', 'probable', 'unsure', 'unverifiable', 'ruleNotMet'])
  })

  it('reads the served band of a fact', () => {
    const bands = { identity: 'certain', pathway: 'ruleNotMet', income: 'unverifiable' }
    expect(factBandOf(bands, 'identity')).toBe('certain')
    expect(factBandOf(bands, 'pathway')).toBe('ruleNotMet')
    expect(factBandOf(bands, 'income')).toBe('unverifiable')
  })

  it('reads unsure when the band is missing or unknown (an older API during a deploy)', () => {
    expect(factBandOf(undefined, 'identity')).toBe('unsure')
    expect(factBandOf({}, 'academic')).toBe('unsure')
    expect(factBandOf({ academic: 'green' }, 'academic')).toBe('unsure')
    expect(factBandOf({ academic: 'toString' }, 'academic')).toBe('unsure')
  })

  it('keeps a gap fact red when the band is missing (new web on an older API)', () => {
    expect(factBandOf(undefined, 'income', 'gap')).toBe('unverifiable')
    expect(factBandOf({}, 'income', 'gap')).toBe('unverifiable')
    expect(factBandOf(undefined, 'income', 'verified')).toBe('unsure')
    expect(factBandOf(undefined, 'income', null)).toBe('unsure')
    // a served band always wins over the raw status
    expect(factBandOf({ income: 'probable' }, 'income', 'gap')).toBe('probable')
  })

  it('has every band and hint key in en, ms and ta', () => {
    for (const m of [enMessages, msMessages, taMessages] as any[]) {
      const v = m.admin.scholarship.verdict
      for (const k of BAND_ORDER) {
        expect(v.band[k]).toBeTruthy()
        expect(v.bandHint[k]).toBeTruthy()
      }
    }
    expect((enMessages as any).admin.scholarship.verdict.band.ruleNotMet).toBe('Rule not met')
  })
})

// ── groupDocumentsByFact ──────────────────────────────────────────────────────

describe('groupDocumentsByFact', () => {
  it('places the student ic in identity', () => {
    const groups = groupDocumentsByFact([doc({ doc_type: 'ic' })])
    expect(groups.identity).toHaveLength(1)
    expect(groups.income).toHaveLength(0)
  })

  it('places results_slip AND semester_result in academic', () => {
    const groups = groupDocumentsByFact([
      doc({ id: 1, doc_type: 'results_slip' }), doc({ id: 2, doc_type: 'semester_result' })])
    expect(groups.academic).toHaveLength(2)
  })

  it('places statement_of_intent / photo / school_leaving_cert in additional', () => {
    const groups = groupDocumentsByFact(['statement_of_intent', 'photo', 'school_leaving_cert']
      .map((t, i) => doc({ id: i, doc_type: t })))
    expect(groups.additional).toHaveLength(3)
    expect(groups.other).toHaveLength(0)
  })

  it('places the income support letter in INCOME, not the other bucket', () => {
    // It sat in `other` beneath a comment calling it a "reviewer-requested extra" — true when
    // written, false since 2026-07-25, when a declared amount plus this letter became one of the
    // four ways income may be proved. On application 144 that filed the mother's only income
    // evidence in the junk drawer while the income panel above printed her salary slip as
    // Missing (BrightPath #21).
    const groups = groupDocumentsByFact([doc({ doc_type: 'income_support_doc' })])
    expect(groups.income).toHaveLength(1)
    expect(groups.other).toHaveLength(0)
  })

  it('leaves bank statements and reviewer-requested extras in other', () => {
    // The widening is one document type, not the whole bucket.
    const groups = groupDocumentsByFact(['bank_statement', 'reference_letter', 'other']
      .map((t, i) => doc({ id: i, doc_type: t })))
    expect(groups.other).toHaveLength(3)
    expect(groups.income).toHaveLength(0)
  })

  it('orders academic: SPM results slip on top, semester (CGPA) slip below', () => {
    const groups = groupDocumentsByFact(['semester_result', 'results_slip']
      .map((t, i) => doc({ id: i, doc_type: t })))
    expect(groups.academic.map((d) => d.doc_type)).toEqual(['results_slip', 'semester_result'])
  })

  it('orders additional: school-leaving cert → statement of intent → photo', () => {
    // fed out of order, must come back in the fixed order
    const groups = groupDocumentsByFact(['photo', 'statement_of_intent', 'school_leaving_cert']
      .map((t, i) => doc({ id: i, doc_type: t })))
    expect(groups.additional.map((d) => d.doc_type)).toEqual([
      'school_leaving_cert', 'statement_of_intent', 'photo'])
  })

  it('places bank_statement / reference_letter / other in other', () => {
    // UPDATED DELIBERATELY 2026-09-07: `income_support_doc` was in this list and has moved to
    // INCOME — it is one of the four ways income may be proved (see the test below). The rest of
    // the bucket is unchanged, which is the point of keeping this assertion narrow.
    const groups = groupDocumentsByFact(['bank_statement', 'reference_letter', 'other']
      .map((t, i) => doc({ id: i, doc_type: t })))
    expect(groups.other).toHaveLength(3)
    expect(groups.additional).toHaveLength(0)
  })

  it('places income docs AND the parent ic in income', () => {
    // The parent/guardian IC moved to income — it confirms the earner whose name
    // the STR / salary slip / EPF are issued in. The relationship docs (birth cert /
    // guardianship letter) link that earner to the student, so they're income too.
    const incomeTypes = ['parent_ic', 'str', 'epf', 'salary_slip', 'birth_certificate',
                         'guardianship_letter', 'water_bill', 'electricity_bill']
    const docs = incomeTypes.map((t, i) => doc({ id: i, doc_type: t }))
    const groups = groupDocumentsByFact(docs)
    expect(groups.income).toHaveLength(8)
    expect(groups.other).toHaveLength(0)
    expect(groups.identity).toHaveLength(0)
  })

  it('places offer_letter in pathway', () => {
    const groups = groupDocumentsByFact([doc({ doc_type: 'offer_letter' })])
    expect(groups.pathway).toHaveLength(1)
  })

  it('places unrecognised types in other', () => {
    const groups = groupDocumentsByFact([doc({ doc_type: 'some_future_type' })])
    expect(groups.other).toHaveLength(1)
  })

  it('handles an empty list', () => {
    const groups = groupDocumentsByFact([])
    expect(groups.identity).toHaveLength(0)
    expect(groups.other).toHaveLength(0)
  })

  it('diverts superseded docs to the superseded bucket, out of every fact group', () => {
    const groups = groupDocumentsByFact([
      doc({ id: 1, doc_type: 'ic' }),                                    // live
      doc({ id: 2, doc_type: 'ic', superseded_at: '2026-07-04T00:00:00Z' }),  // replaced
      doc({ id: 3, doc_type: 'str', superseded_at: '2026-07-04T00:00:00Z' }), // replaced income doc
    ])
    expect(groups.identity).toHaveLength(1)   // only the live IC
    expect(groups.income).toHaveLength(0)     // the replaced STR is NOT a live income input
    expect(groups.superseded.map((d) => d.id)).toEqual([2, 3])
  })
})

// ── spmExamYear (the year that qualifies the merit score) ─────────────────────

describe('spmExamYear', () => {
  const slip = (o: Partial<NonNullable<AdminApplicantDocument['academic_check']>>, rest = {}) =>
    doc({ doc_type: 'results_slip', academic_check: acadCheck(o), ...rest })

  it('reads the year and its currency off the live results slip', () => {
    expect(spmExamYear([slip({ exam_year: '2023', exam_year_status: 'off' })]))
      .toEqual({ year: '2023', status: 'off' })
  })

  it('reports an expected sitting as current, so the ordinary case still shows a year', () => {
    expect(spmExamYear([slip({ exam_year: '2025', exam_year_status: 'current' })]))
      .toEqual({ year: '2025', status: 'current' })
  })

  it('is null when the slip carries no readable year — a bare merit score is the honest render', () => {
    expect(spmExamYear([slip({ exam_year: '' })])).toBeNull()
  })

  it('is null when there is no results slip at all', () => {
    expect(spmExamYear([doc({ doc_type: 'ic' })])).toBeNull()
    expect(spmExamYear([])).toBeNull()
    expect(spmExamYear(undefined)).toBeNull()
  })

  it('IGNORES a superseded slip — a replaced document must never qualify the score', () => {
    expect(spmExamYear([slip({ exam_year: '2022' }, { superseded_at: '2026-08-01T00:00:00Z' })]))
      .toBeNull()
  })

  it('prefers the live slip when a superseded one sits beside it', () => {
    expect(spmExamYear([
      slip({ exam_year: '2022' }, { id: 1, superseded_at: '2026-08-01T00:00:00Z' }),
      slip({ exam_year: '2025', exam_year_status: 'current' }, { id: 2 }),
    ])).toEqual({ year: '2025', status: 'current' })
  })

  it('falls back to no currency when the application has no cohort to compare against', () => {
    expect(spmExamYear([slip({ exam_year: '2024' })])).toEqual({ year: '2024', status: '' })
  })
})
