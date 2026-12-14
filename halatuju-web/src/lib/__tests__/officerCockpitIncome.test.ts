import {
  incomeSubSections,
  docIconFor,
  earnerMemberFor,
  viewerKind,
} from '@/lib/officerCockpit'
import { doc, strCheck } from '@/test/officerCockpitFixtures'
import type { AdminApplicantDocument } from '@/lib/admin-api'

// ── incomeSubSections (STR ROUTE / SALARY ROUTE / UTILITY) ─────────────────────
describe('incomeSubSections', () => {
  const ids = (slots: { doc: AdminApplicantDocument | null }[]) => slots.map((s) => s.doc?.id ?? null)

  it('salary route: STR hidden; SALARY has per-member required slots (placeholders); UTILITY the bills', () => {
    const fIc = doc({ id: 1, doc_type: 'parent_ic', household_member: 'father' })
    const water = doc({ id: 9, doc_type: 'water_bill' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father', 'mother'] }, [fIc, water])
    expect(sub.str).toBeNull()
    expect(sub.salary.map((s) => [s.docType, s.member, s.doc?.id ?? null])).toEqual([
      // UPDATED DELIBERATELY 2026-09-07: an EMPTY income slot is no longer called a salary slip.
      // Since 2026-07-25 a payslip, an EPF statement or a declared amount with a support letter
      // all satisfy it, so naming one of the three in a red "Missing" row misstated the ask.
      ['income_evidence', 'father', null],   // spec order: income evidence → IC → EPF
      ['parent_ic', 'father', 1],
      ['income_evidence', 'mother', null],
      ['parent_ic', 'mother', null],
      ['birth_certificate', '', null],   // mother needs a BC
    ])
    expect(ids(sub.utility)).toEqual([9])
  })

  // ── income shown ANY ONE WAY (BrightPath #21, application 144) ──────────────
  //
  // The gate accepted this household on 7 September and the panel still printed
  // "Mother's Salary slip — Missing" in red while her signed income letter sat in the OTHER
  // group. These pin the slot to the RULE rather than to one document.

  it("a support letter IS the mother's income evidence — no Missing row (application 144)", () => {
    const mIc = doc({ id: 1, doc_type: 'parent_ic', household_member: 'mother' })
    const letter = doc({ id: 2, doc_type: 'income_support_doc', household_member: 'mother' })
    const bc = doc({ id: 3, doc_type: 'birth_certificate' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['mother'] }, [mIc, letter, bc])
    expect(sub.salary.map((s) => [s.docType, s.member, s.doc?.id ?? null])).toEqual([
      ['income_support_doc', 'mother', 2],   // the letter, named as itself, in HER cluster
      ['parent_ic', 'mother', 1],
      ['birth_certificate', '', 3],
    ])
    // The whole point: nothing about her income reads as missing.
    expect(sub.salary.some((s) => s.doc === null)).toBe(false)
  })

  it('an EPF statement alone satisfies the slot, and is not then listed a second time', () => {
    const epf = doc({ id: 4, doc_type: 'epf', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father'] }, [epf])
    const epfRows = sub.salary.filter((s) => s.doc?.id === 4)
    expect(epfRows.length).toBe(1)
    expect(epfRows[0].docType).toBe('epf')
    expect(sub.salary.some((s) => s.docType === 'income_evidence')).toBe(false)
  })

  it('a payslip still outranks an EPF, which then shows below as supporting evidence', () => {
    const slip = doc({ id: 5, doc_type: 'salary_slip', household_member: 'father' })
    const epf = doc({ id: 6, doc_type: 'epf', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father'] }, [slip, epf])
    expect(sub.salary.map((s) => [s.docType, s.doc?.id ?? null])).toEqual([
      ['salary_slip', 5],
      ['parent_ic', null],
      ['epf', 6],
    ])
  })

  it('ONE untagged household letter cannot prove TWO earners', () => {
    // A single household-level letter names one wage. If both parents rested on it, the panel
    // would report two incomes evidenced where the family supplied evidence for one.
    const letter = doc({ id: 7, doc_type: 'income_support_doc', household_member: '' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father', 'mother'] }, [letter])
    const evidenceRows = sub.salary.filter(
      (s) => s.docType === 'income_support_doc' || s.docType === 'income_evidence')
    expect(evidenceRows.map((s) => [s.member, s.doc?.id ?? null])).toEqual([
      ['father', 7],            // the first earner claims it
      ['mother', null],         // the second still needs her own — correctly Missing
    ])
  })

  it('STR route with an STR doc: STR sub shows the cluster; SALARY holds supplementary salary docs', () => {
    // Worked example: STR mother (also a cleaner) + a security-guard father. STR letter +
    // mother IC + applicant BC → STR; the cleaner/guard payslips + father IC + EPFs → SALARY.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother' })
    const mIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'mother' })
    const bc = doc({ id: 3, doc_type: 'birth_certificate', household_member: '' })
    const mSlip = doc({ id: 4, doc_type: 'salary_slip', household_member: 'mother' })
    const fSlip = doc({ id: 5, doc_type: 'salary_slip', household_member: 'father' })
    const fIc = doc({ id: 6, doc_type: 'parent_ic', household_member: 'father' })
    const mEpf = doc({ id: 7, doc_type: 'epf', household_member: 'mother' })
    const fEpf = doc({ id: 8, doc_type: 'epf', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'str', income_earner: 'mother' }, [str, mIc, bc, mSlip, fSlip, fIc, mEpf, fEpf])
    // STR cluster: STR proof + mother's IC + applicant BC.
    expect(sub.str?.map((s) => [s.docType, s.doc?.id ?? null])).toEqual([
      ['str', 1], ['parent_ic', 2], ['birth_certificate', 3]])
    // SALARY: everything else (both slips, father's IC, both EPFs) — the mother's IC + STR + BC
    // are NOT duplicated here.
    const salaryIds = ids(sub.salary)
    expect(salaryIds).toEqual(expect.arrayContaining([4, 5, 6, 7, 8]))
    expect(salaryIds).not.toContain(1)   // STR proof stays in STR
    expect(salaryIds).not.toContain(2)   // mother's IC stays in STR
    expect(salaryIds).not.toContain(3)   // applicant BC stays in STR
  })

  it('salary route, father STR while mother is the declared earner: STR files the FATHER IC, not the earner (#45)', () => {
    // #45: the family is on the salary route (mother the declared earner + a slip), but the STR is the
    // FATHER's. The STR sub must show the RECIPIENT's (father's) IC — keyed off the STR's own member
    // tag, not income_earner — while the mother's IC belongs to SALARY.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'father' })
    const fIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'father' })
    const mIc = doc({ id: 3, doc_type: 'parent_ic', household_member: 'mother' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_earner: 'mother', income_working_members: ['father', 'mother'] },
      [str, fIc, mIc])
    const strIcSlot = sub.str?.find((s) => s.docType === 'parent_ic')
    expect(strIcSlot?.member).toBe('father')      // the STR recipient, not the declared earner
    expect(strIcSlot?.doc?.id).toBe(2)
    expect(ids(sub.str ?? [])).not.toContain(3)   // mother's IC is NOT in the STR cluster
    expect(ids(sub.salary)).toContain(3)          // …it belongs to SALARY
  })

  it('salary route: a BLANK-tagged STR resolved to its recipient (father) still files the FATHER IC under STR', () => {
    // Robustness: the STR carries no household_member but the backend name-resolves the recipient
    // (resolved_member=father). The STR parent keys off memberOf (resolved_member || tag), so the
    // filing is correct even when the tag is blank — no fall-back to income_earner.
    const str = doc({ id: 1, doc_type: 'str', household_member: '', resolved_member: 'father' })
    const fIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'father' })
    const mIc = doc({ id: 3, doc_type: 'parent_ic', household_member: 'mother' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_earner: 'mother', income_working_members: ['father', 'mother'] },
      [str, fIc, mIc])
    const strIcSlot = sub.str?.find((s) => s.docType === 'parent_ic')
    expect(strIcSlot?.member).toBe('father')
    expect(strIcSlot?.doc?.id).toBe(2)
    expect(ids(sub.salary)).toContain(3)          // mother's IC in SALARY
  })

  it('4a: STR route derives salary members from the docs present, showing ONLY present docs (supportive)', () => {
    // #80 shape: the STR mother is the earner; the FATHER also has payslips but was never listed as
    // a working member. His docs form a structured Father group — but because this is the STR route
    // his salary docs are SUPPORTIVE, so an absent Father's IC raises NO "Missing" placeholder; only
    // the present salary slip + EPF show. (owner 2026-07-05.)
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother' })
    const mIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'mother' })
    const fSlip = doc({ id: 5, doc_type: 'salary_slip', household_member: 'father' })
    const fEpf = doc({ id: 8, doc_type: 'epf', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'str', income_earner: 'mother', income_working_members: [] },
      [str, mIc, fSlip, fEpf])
    expect(sub.salary.map((s) => [s.docType, s.member, s.doc?.id ?? null])).toEqual([
      ['salary_slip', 'father', 5],
      ['epf', 'father', 8],             // no Father's-IC "Missing" row on the STR route
    ])
  })

  it('4a: a member with ONLY an IC is not pulled into SALARY as a false earner', () => {
    // A blank/father IC alone is not income evidence — it must NOT create a "Missing salary" group
    // (usually it is the STR parent's IC). It still lands in the catch-all so it is never hidden.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother' })
    const mIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'mother' })
    const fIc = doc({ id: 6, doc_type: 'parent_ic', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'str', income_earner: 'mother', income_working_members: [] }, [str, mIc, fIc])
    // no salary_slip placeholder was raised for the father…
    expect(sub.salary.some((s) => s.docType === 'salary_slip')).toBe(false)
    // …but his IC is still visible (catch-all), never dropped.
    expect(ids(sub.salary)).toContain(6)
  })

  it('STR route without any STR doc → STR sub hidden; the payslip earner shows present-only (supportive)', () => {
    // No STR doc → STR sub hidden. The route is STR, so salary docs stay supportive: the mother's
    // present payslip shows with NO compulsory IC/BC "Missing" placeholders.
    const mSlip = doc({ id: 4, doc_type: 'salary_slip', household_member: 'mother' })
    const sub = incomeSubSections({ income_route: 'str', income_earner: 'mother' }, [mSlip])
    expect(sub.str).toBeNull()
    expect(sub.salary.map((s) => [s.docType, s.member, s.doc?.id ?? null])).toEqual([
      ['salary_slip', 'mother', 4],
    ])
  })

  it('SALARY route KEEPS compulsory "Missing" placeholders (salary docs ARE the proof there)', () => {
    // Contrast: on the salary route the same absent Father's IC is required → red placeholder stays.
    const fSlip = doc({ id: 5, doc_type: 'salary_slip', household_member: 'father' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father'] }, [fSlip])
    expect(sub.salary.map((s) => [s.docType, s.doc?.id ?? null])).toEqual([
      ['salary_slip', 5],
      ['parent_ic', null],   // required on the salary route → Missing placeholder kept
    ])
  })

  it('#63: a VALID STR on the salary route makes salary docs supportive (no "Missing")', () => {
    // #63 is on the salary route but holds a genuine approved (Lulus, undated→unconfirmed) STR — the
    // STR proves B40, so the model must NOT demand the mother's salary slip with a red placeholder.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother',
      str_check: strCheck({ current_status: 'unconfirmed' }), authenticity: { status: 'genuine', reason: '' } })
    const mIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'mother' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father', 'mother'] }, [str, mIc])
    expect(sub.str).not.toBeNull()                                         // STR cluster still shows
    expect(sub.salary.some((s) => s.docType === 'salary_slip' && s.doc === null)).toBe(false)  // no Missing
  })

  it('a BREACHED STR (wrong_type) on the salary route → salary docs ARE required (Missing kept)', () => {
    // Contrast: a SALINAN/payslip in the STR slot is breached → the family falls into full salary docs.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother',
      str_check: strCheck({ current_status: 'wrong_type' }) })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['father'] }, [str])
    // UPDATED DELIBERATELY 2026-09-07: the empty slot is now named `income_evidence`, because
    // a payslip, an EPF or a declared amount with a support letter would each satisfy it. THE
    // CLAIM THIS TEST MAKES IS UNCHANGED — a breached STR still drops the family into full
    // salary-route documentation, and the Missing row is still kept.
    expect(sub.salary.some((s) => s.docType === 'income_evidence' && s.doc === null)).toBe(true)
  })

  it('TD-403: an earlier or a later year\'s STR is not this year\'s proof → salary docs ARE required', () => {
    // Mirrors `str_not_breached` (owner 2026-10-26): only THIS year's STR makes the salary docs supportive.
    for (const cs of ['stale', 'future'] as const) {
      const str = doc({ id: 1, doc_type: 'str', household_member: 'mother',
        str_check: strCheck({ current_status: cs }), authenticity: { status: 'genuine', reason: '' } })
      const sub = incomeSubSections(
        { income_route: 'salary', income_working_members: ['father'] }, [str])
      expect(sub.salary.some((s) => s.docType === 'income_evidence' && s.doc === null)).toBe(true)
    }
  })

  it('#63 regression: a salary-route family WITH STR docs still shows them (never hidden)', () => {
    // #63 was mis-switched to the salary route while holding a valid current STR (mother, Lulus)
    // plus an officer-requested copy. The STR sub used to be gated to route==='str', and the
    // SALARY tail didn't sweep `str`, so both STR docs rendered nowhere — invisible to the officer.
    const str1 = doc({ id: 620, doc_type: 'str', household_member: 'mother' })
    const str2 = doc({ id: 1253, doc_type: 'str', household_member: 'mother' })  // officer-requested copy
    const mSlip = doc({ id: 1569, doc_type: 'salary_slip', household_member: 'mother' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['mother'] }, [str1, str2, mSlip])
    // Both STR docs are visible under the STR sub-section…
    expect(sub.str).not.toBeNull()
    expect(sub.str!.filter((s) => s.docType === 'str').map((s) => s.doc?.id)).toEqual([620, 1253])
    // …and NOT duplicated into SALARY; the salary slip still renders.
    expect(ids(sub.salary)).not.toContain(620)
    expect(ids(sub.salary)).not.toContain(1253)
    expect(ids(sub.salary)).toContain(1569)
  })

  it('#63 doc-driven: STR cluster = STR + parent IC + applicant BC; blank father IC resolves under SALARY; mother IC not repeated', () => {
    const str = doc({ id: 1253, doc_type: 'str', household_member: 'mother' })
    const mIc = doc({ id: 623, doc_type: 'parent_ic', household_member: 'mother' })
    const bc = doc({ id: 624, doc_type: 'birth_certificate', household_member: '' })
    // the father's IC was uploaded with a BLANK tag; the backend resolved it by name → father
    const fIc = doc({ id: 1571, doc_type: 'parent_ic', household_member: '', resolved_member: 'father' })
    const mSlip = doc({ id: 1569, doc_type: 'salary_slip', household_member: 'mother' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['mother', 'father'] },
      [str, mIc, bc, fIc, mSlip])
    // STR cluster (doc-driven, even though route=salary): STR proof + mother's IC + applicant's BC
    expect(sub.str?.map((s) => [s.docType, s.doc?.id ?? null])).toEqual([
      ['str', 1253], ['parent_ic', 623], ['birth_certificate', 624]])
    const salaryPairs = sub.salary.map((s) => [s.docType, s.member, s.doc?.id ?? null])
    expect(salaryPairs).toContainEqual(['parent_ic', 'father', 1571])          // blank IC resolved → father
    expect(salaryPairs).not.toContainEqual(['parent_ic', 'mother', 623])       // shared-IC: not repeated
    expect(salaryPairs).toContainEqual(['salary_slip', 'mother', 1569])        // mother also works
  })

  it('guardian STR earner: the guardianship letter sits directly below the guardian IC', () => {
    const str = doc({ id: 1, doc_type: 'str', household_member: 'guardian' })
    const gIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'guardian' })
    const letter = doc({ id: 3, doc_type: 'guardianship_letter', household_member: '' })
    const sub = incomeSubSections(
      { income_route: 'str', income_earner: 'guardian' }, [str, gIc, letter])
    // STR proof → guardian IC → guardianship letter (letter directly below the IC)
    expect(sub.str?.map((s) => s.docType)).toEqual(['str', 'parent_ic', 'guardianship_letter'])
  })

  it('guardian salary earner: the guardianship letter sits directly below the guardian IC', () => {
    const gIc = doc({ id: 1, doc_type: 'parent_ic', household_member: 'guardian' })
    const letter = doc({ id: 2, doc_type: 'guardianship_letter', household_member: '' })
    const gEpf = doc({ id: 3, doc_type: 'epf', household_member: 'guardian' })
    const sub = incomeSubSections(
      { income_route: 'salary', income_working_members: ['guardian'] }, [gIc, letter, gEpf])
    const types = sub.salary.map((s) => s.docType)
    // UPDATED DELIBERATELY 2026-09-07: she has an EPF and no payslip, so the EPF now IS her
    // income evidence and takes the top slot instead of sitting under an empty "salary slip"
    // placeholder. It appears ONCE, not twice. The claim this test exists for is unchanged and
    // still asserted below: the guardianship letter sits directly under the guardian's IC.
    expect(types).toEqual(['epf', 'parent_ic', 'guardianship_letter'])
    const icAt = types.indexOf('parent_ic')
    expect(types[icAt + 1]).toBe('guardianship_letter')   // directly below the IC
  })

  it('invisible-doc guard: any unplaced income doc still lands in the catch-all tail', () => {
    // A guardianship letter with no matching working-member slot must not vanish.
    const gl = doc({ id: 42, doc_type: 'guardianship_letter', household_member: '' })
    const sub = incomeSubSections({ income_route: 'salary', income_working_members: [] }, [gl])
    expect(ids(sub.salary)).toContain(42)
  })

  it('prefers the exactly-tagged earner IC over a blank-tagged one (blank goes to SALARY)', () => {
    // #63 shape: mother is the STR earner (IC tagged 'mother'); a blank-tagged parent_ic is
    // actually the father's — it must NOT be pulled into the STR earner slot.
    const str = doc({ id: 1, doc_type: 'str', household_member: 'mother' })
    const mIc = doc({ id: 2, doc_type: 'parent_ic', household_member: 'mother' })
    const blankIc = doc({ id: 3, doc_type: 'parent_ic', household_member: '' })
    const sub = incomeSubSections(
      { income_route: 'str', income_earner: 'mother' }, [str, mIc, blankIc])
    expect(sub.str?.find((s) => s.docType === 'parent_ic')?.doc?.id).toBe(2)  // exact earner IC
    expect(ids(sub.salary)).toContain(3)                                      // blank IC → SALARY
  })
})

describe('docIconFor — per-doc-type glyph', () => {
  it('gives a distinct glyph per type, default for unknown', () => {
    expect(docIconFor('ic')).toBe('🪪')
    expect(docIconFor('results_slip')).toBe('🎓')
    expect(docIconFor('str')).toBe('💵')
    expect(docIconFor('water_bill')).toBe('💧')
    expect(docIconFor('something_else')).toBe('📄')   // safe default
  })
})

describe('earnerMemberFor — earner-IC label member', () => {
  it('uses the doc household_member tag (salary route)', () => {
    expect(earnerMemberFor('parent_ic', 'father', 'salary', '')).toBe('father')
  })
  it('falls back to the application income_earner for the UNTAGGED STR-route earner IC', () => {
    expect(earnerMemberFor('parent_ic', '', 'str', 'mother')).toBe('mother')
  })
  it('returns empty when it cannot be derived', () => {
    expect(earnerMemberFor('parent_ic', '', 'salary', '')).toBe('')
    expect(earnerMemberFor('ic', '', 'str', 'mother')).toBe('')   // not an earner IC
  })
  it('person-qualifies all STR income docs (str/salary_slip/epf), tag or earner fallback', () => {
    expect(earnerMemberFor('salary_slip', 'father', 'salary', '')).toBe('father')   // by tag
    expect(earnerMemberFor('str', '', 'str', 'mother')).toBe('mother')              // STR earner fallback
    expect(earnerMemberFor('epf', '', 'str', 'mother')).toBe('mother')
    expect(earnerMemberFor('salary_slip', '', 'str', 'father')).toBe('father')
  })
})

describe('viewerKind — how the in-cockpit viewer renders a doc', () => {
  it('pdf by content-type or extension', () => {
    expect(viewerKind('application/pdf', 'x')).toBe('pdf')
    expect(viewerKind('', 'STR.PDF')).toBe('pdf')
  })
  it('image for jpeg/png/etc', () => {
    expect(viewerKind('image/jpeg', 'a.jpg')).toBe('image')
    expect(viewerKind('image/png', 'b')).toBe('image')
    expect(viewerKind('', 'photo.JPEG')).toBe('image')
  })
  it('heic/heif is unsupported (browsers cannot render it)', () => {
    expect(viewerKind('image/heic', 'IMG.HEIC')).toBe('unsupported')
    expect(viewerKind('', 'pic.heif')).toBe('unsupported')
  })
  it('unknown types are unsupported', () => {
    expect(viewerKind('application/octet-stream', 'blob')).toBe('unsupported')
  })
})
