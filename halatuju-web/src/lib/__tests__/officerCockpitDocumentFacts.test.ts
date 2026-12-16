import {
  documentFacts,
  utilityBillValues,
  schoolLeavingValues,
  higherCollegeRead,
} from '@/lib/officerCockpit'
import { acadCheck, doc, fact, icCheck, strCheck, type StrStatus } from '@/test/officerCockpitFixtures'
import type { AdminApplicantDocument } from '@/lib/admin-api'
import type { HigherCheck } from '@/lib/api/documents'
import type { IncomeProofCheck } from '@/lib/api'

// ── documentFacts (per-doc coloured labels — only what the doc provides) ───────

describe('documentFacts', () => {
  it('identity IC → Name + IC No', () => {
    expect(documentFacts(doc({ doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match' })))
      .toEqual([{ key: 'name', status: 'verified' }, { key: 'ic_no', status: 'verified' }])
  })

  it('father earner IC → Name, IC No, Relationship (patronymic)', () => {
    expect(documentFacts(doc({ doc_type: 'parent_ic', income_ic_check: icCheck({ member: 'father', name_status: 'match', readable: true }) })))
      .toEqual([{ key: 'name', status: 'verified' }, { key: 'ic_no', status: 'verified' }, { key: 'relationship', status: 'verified' }])
  })

  it('mother earner IC → Name + IC No only (relationship lives on the birth certificate)', () => {
    expect(documentFacts(doc({ doc_type: 'parent_ic', income_ic_check: icCheck({ member: 'mother', name_status: 'unknown', readable: true }) })).map((f) => f.key))
      .toEqual(['name', 'ic_no'])
  })

  it('request #62 review 2: a not-compared slip draws Subjects and Results GREY, never amber', () => {
    expect(documentFacts(doc({ doc_type: 'results_slip', academic_check: acadCheck({ name: 'match', subjects: 'not_compared', results: 'not_compared' }) })))
      .toEqual([{ key: 'name', status: 'verified' }, { key: 'subjects', status: 'unknown' }, { key: 'results', status: 'unknown' }])
  })

  it('results slip → Name, Subjects, Results from the 3-check', () => {
    expect(documentFacts(doc({ doc_type: 'results_slip', academic_check: acadCheck({ name: 'match', subjects: 'partial', results: 'match' }) })))
      .toEqual([{ key: 'name', status: 'verified' }, { key: 'subjects', status: 'partial' }, { key: 'results', status: 'verified' }])
  })

  it('TD-733: a slip school is a tick only, never a chip (owner 25 Nov), whether it matches or not', () => {
    const base = { name: 'match', subjects: 'match', results: 'match' } as const
    for (const school_status of ['match', 'mismatch', 'no_ref'] as const) {
      expect(documentFacts(doc({ doc_type: 'results_slip', academic_check: acadCheck({ ...base, school: 'SMK X', school_status }) }))
        .map((f) => f.key)).toEqual(['name', 'subjects', 'results'])
    }
  })

  it('TD-734: higherCollegeRead gives the live higher-results college, or empty', () => {
    const hd = (institution: string, rest = {}) => doc({ doc_type: 'higher_results', higher_check: { institution } as HigherCheck, ...rest })
    expect(higherCollegeRead([hd(' KOLEJ MATRIKULASI PAHANG ')])).toBe('KOLEJ MATRIKULASI PAHANG')
    expect(higherCollegeRead([hd('X', { superseded_at: '2026-11-01' })])).toBe('')
    expect(higherCollegeRead([hd('')])).toBe('')
    expect(higherCollegeRead(undefined)).toBe('')
  })

  it('higher results (STPM exact-read S3) → its own facts, plus the Genuine chip once an STPM page is scored', () => {
    const hc: HigherCheck = { name: 'match', candidate_name: '', exam: '', kind_held: 'stpm', kind_detected: 'stpm',
      kind_status: 'match', cgpa_slip: 3.5, cgpa_entered: 3.5, cgpa_status: 'match', grades_status: '',
      missing: [], mismatched: [], readable: true, note: '', note_kind: '', note_path: '' }
    const base = [{ key: 'name', status: 'verified' }, { key: 'type', status: 'verified' }, { key: 'cgpa', status: 'verified' }]
    const higher = (authenticity: AdminApplicantDocument['authenticity']) =>
      doc({ doc_type: 'higher_results', higher_check: hc, authenticity })
    expect(documentFacts(higher(null))).toEqual(base)                                     // not scored: unchanged
    expect(documentFacts(higher({ status: 'genuine', reason: '', doc_seen: 'stpm_slip' }))).toEqual(base)
    expect(documentFacts(higher({ status: 'not_higher_results', reason: '', doc_seen: 'x' })))   // ruling 1A
      .toEqual([{ key: 'name', status: 'not' }, { key: 'type', status: 'verified' }, { key: 'cgpa', status: 'not' },
        { key: 'wrongType', status: 'not' }])   // name + cgpa capped; type uncapped
    expect(documentFacts(higher({ status: 'suspect', reason: '', doc_seen: 'stpm_slip' })))
      .toEqual([...base, { key: 'genuine', status: 'partial' }])
  })

  it('a non-final Matric / Diploma page (M4b ruling B) → a neutral "final transcript owed" fact, never a genuineness doubt', () => {
    const hc: HigherCheck = { name: 'match', candidate_name: '', exam: '', kind_held: 'matric', kind_detected: 'matric',
      kind_status: 'match', cgpa_slip: 3.5, cgpa_entered: 3.5, cgpa_status: 'match', grades_status: '',
      missing: [], mismatched: [], readable: true, note: '', note_kind: '', note_path: '' }
    const facts = documentFacts(doc({ doc_type: 'higher_results', higher_check: hc,
      authenticity: { status: 'final_owed', reason: '', doc_seen: 'matric_result_slip' } }))
    expect(facts).toEqual([{ key: 'name', status: 'verified' }, { key: 'type', status: 'verified' },
      { key: 'cgpa', status: 'verified' }, { key: 'finalOwed', status: 'unknown' }])
    expect(facts.some((f) => f.key === 'genuine' || f.key === 'wrongType')).toBe(false)
  })

  it('school-leaving cert → School/Name/IC match chips + Behaviour quality chip (owner 2026-07-15)', () => {
    const d = doc({ doc_type: 'school_leaving_cert', school_leaving_check: {
      school: 'SMK SEKSYEN 10', school_status: 'match', name: 'A B', name_status: 'partial',
      nric: '1', nric_status: 'mismatch', kelakuan: 'TERPUJI', kelakuan_status: 'good',
      activities: 'Ketua Pengawas; berdisiplin' } })
    expect(documentFacts(d)).toEqual([
      { key: 'school', status: 'verified' },     // school match → green
      { key: 'name', status: 'partial' },        // partial → amber
      { key: 'ic_no', status: 'not' },           // NRIC mismatch → red
      { key: 'behaviour', status: 'verified' },  // good conduct → green
    ])
    // clean case: the school + conduct VALUES are hidden (redundant with the green chips); the notes
    // (activities) are no longer a drawer value at all (TD-817: they show in the Checks panel only).
    expect(schoolLeavingValues(d)).toEqual([])
  })

  it('school-leaving cert discrepancies → red chips + the value surfaces for the officer', () => {
    const d = doc({ doc_type: 'school_leaving_cert', school_leaving_check: {
      school: 'SMK OTHER', school_status: 'mismatch', name: 'A B', name_status: 'match',
      nric: '1', nric_status: 'match', kelakuan: 'KURANG MEMUASKAN', kelakuan_status: 'bad',
      activities: '' } })
    expect(documentFacts(d).find((f) => f.key === 'school')!.status).toBe('not')     // mismatch → red
    expect(documentFacts(d).find((f) => f.key === 'behaviour')!.status).toBe('not')  // poor conduct → red
    // poor conduct → its value surfaces (the notes never show in the drawer, TD-817); the mismatched school
    // shows only in the opened document's Checks panel (chip S5 Phase D: no school in the drawer)
    expect(schoolLeavingValues(d).map((v) => v.labelKey)).toEqual(['behaviour'])
  })

  it('school-leaving cert not read yet → no facts, no values', () => {
    expect(documentFacts(doc({ doc_type: 'school_leaving_cert' }))).toEqual([])
    expect(schoolLeavingValues(doc({ doc_type: 'school_leaving_cert' }))).toEqual([])
  })

  it('str → Name, IC No, Status, Year (keys recipient / ic_no / status / current; chip Sprint 4)', () => {
    expect(documentFacts(doc({ doc_type: 'str', str_check: strCheck({ nric: '030303010001', name_status: 'match', nric_status: 'mismatch', current_status: 'stale' }) })))
      .toEqual([
        { key: 'recipient', status: 'verified' },
        { key: 'ic_no', status: 'not' },
        { key: 'status', status: 'unknown' },    // 'stale' = another year's page, read or not (TD-403) → grey
        { key: 'current', status: 'partial' },   // …but a prior-year cycle → amber
      ])
  })

  it('TD-718: a received / appeal-pending STR → Status chip RED, like a SALINAN; Current stays grey', () => {
    const facts = (s: StrStatus) =>
      documentFacts(doc({ doc_type: 'str', str_check: strCheck({ name_status: 'match', nric_status: 'match', current_status: s }) }))
    for (const s of ['not_approved', 'wrong_type'] as StrStatus[]) {
      expect(facts(s).find((f) => f.key === 'status')!.status).toBe('not')       // red, never "Lulus"
      expect(facts(s).find((f) => f.key === 'current')!.status).toBe('unknown')  // no date claim
    }
  })

  it('a wrong-type STR (not_str) caps Name, IC No and Status red; the Year keeps its own colour', () => {
    const d = doc({ doc_type: 'str', authenticity: { status: 'not_str', reason: 'x' },
      str_check: strCheck({ name: 'TEST STUDENT ONE', nric: '000000-00-0000', name_status: 'match', nric_status: 'match', current_status: 'current' }) })
    const f = (k: string) => documentFacts(d).find((x) => x.key === k)!.status
    expect(f('type')).toBe('not')
    expect(f('recipient')).toBe('not')
    expect(f('ic_no')).toBe('not')
    expect(f('status')).toBe('not')
    expect(f('current')).toBe('verified')   // the Year is not capped: it is judged by its own word
  })

  it('a real MySTR page with no approval (genuine + wrong_type) gets no Type fact', () => {
    const facts = documentFacts(doc({ doc_type: 'str', authenticity: { status: 'genuine', reason: '' },
      str_check: strCheck({ name_status: 'match', nric_status: 'match', current_status: 'wrong_type' }) }))
    expect(facts.some((f) => f.key === 'type')).toBe(false)
    expect(facts.find((f) => f.key === 'status')!.status).toBe('not')
  })

  it('no IC No fact when no number was read (nric empty)', () => {
    const keys = documentFacts(doc({ doc_type: 'str', str_check: strCheck({ nric: '', name_status: 'match', current_status: 'current' }) }))
      .map((f) => f.key)
    expect(keys).toEqual(['recipient', 'status', 'current'])
  })

  it('str Year chip (chip Sprint 4): dated this year green, any other read amber, never red; not an approval grey', () => {
    const cur = (s: StrStatus) =>
      documentFacts(doc({ doc_type: 'str', str_check: strCheck({ current_status: s }) }))
        .find((f) => f.key === 'current')!.status
    expect(cur('current')).toBe('verified')      // 🟢 dated this cycle
    expect(cur('stale')).toBe('partial')         // 🟡 prior-year (a real concern)
    expect(cur('future')).toBe('partial')        // 🟡 a LATER year's page (TD-403) — not this year's
    expect(cur('unconfirmed')).toBe('partial')   // 🟡 approved but no date (chip Sprint 4)
    expect(cur('unreadable')).toBe('partial')    // 🟡 couldn't tell (chip Sprint 4)
    expect(cur('not_approved')).toBe('unknown')  // ⚪ not an approval (Status chip carries the red)
    expect(cur('unknown')).toBe('unknown')       // ⚪ not read yet
    expect(cur('rejected')).toBe('unknown')      // ⚪ date n/a (Status chip carries the red)
    expect(cur('wrong_type')).toBe('unknown')    // ⚪ date n/a (Status chip carries the red)
  })

  it('str Status chip = approval (Lulus), distinct from currency/date', () => {
    const stat = (s: StrStatus) =>
      documentFacts(doc({ doc_type: 'str', str_check: strCheck({ current_status: s }) }))
        .find((f) => f.key === 'status')!.status
    expect(stat('current')).toBe('verified')     // 🟢 Lulus
    expect(stat('stale')).toBe('unknown')        // ⚪ an earlier year's page, read status or not (TD-403)
    expect(stat('unconfirmed')).toBe('verified') // 🟢 Lulus (just no date)
    expect(stat('rejected')).toBe('not')         // 🔴 Ditolak
    expect(stat('wrong_type')).toBe('not')       // 🔴 not an STR — no approval to show
    expect(stat('unreadable')).toBe('partial')   // 🟡 cropped — couldn't read the status line
    expect(stat('future')).toBe('unknown')       // ⚪ a later year's status says nothing about this year
  })

  it('utility bill → Name, Address, Date (chip Sprint 2; Reasonable / Outstanding are not chips)', () => {
    const util = (o: Partial<NonNullable<AdminApplicantDocument['utility_check']>>) =>
      ({ name: '', address: '', monthly_bill: '', unpaid_balance: '', address_status: '',
        current_status: 'unknown', bill_month: '', reasonable_status: 'unknown', reasonable_detail: '',
        outstanding_status: '', name_note: '', ...o } as NonNullable<AdminApplicantDocument['utility_check']>)
    const facts = (o: Partial<NonNullable<AdminApplicantDocument['utility_check']>>) =>
      documentFacts(doc({ doc_type: 'water_bill', utility_check: util(o) }))
    // A family holder, address found, a recent bill → all three green; arrears add no chip.
    expect(facts({ name: 'SAMPLE HOLDER', address_status: 'found', current_status: 'current',
      reasonable_status: 'reasonable', outstanding_status: 'arrears' }))
      .toEqual([
        { key: 'name', status: 'verified' },
        { key: 'address', status: 'verified' },
        { key: 'date', status: 'verified' },
      ])
    // No name on the bill → grey; 'unrelated' → red (even with no name served).
    expect(facts({}).find((f) => f.key === 'name')?.status).toBe('unknown')
    expect(facts({ name_note: 'unrelated' }).find((f) => f.key === 'name')?.status).toBe('not')
    // ONE Date chip: current green, ageing amber, stale red, unknown AMBER.
    const date = (s: string) => facts({ current_status: s as 'current' }).find((f) => f.key === 'date')?.status
    expect([date('current'), date('ageing'), date('stale'), date('unknown')]).toEqual(['verified', 'partial', 'not', 'partial'])
    // Address: only a genuine 'mismatch' is red; couldn't-confirm words are amber; blank is grey.
    const addr = (s: string) => facts({ address_status: s }).find((f) => f.key === 'address')?.status
    expect([addr('found'), addr('mismatch'), addr('unconfirmed'), addr('unreadable'), addr('not_found'), addr('')])
      .toEqual(['verified', 'not', 'partial', 'partial', 'partial', 'unknown'])
  })

  it('returns [] when the check has not run', () => {
    expect(documentFacts(doc({ doc_type: 'str' }))).toEqual([])
  })

  it('utilityBillValues → labelled key values, empties skipped, arrears none-vs-amount', () => {
    const base = { name: 'X', address: '12 Jln', monthly_bill: '29.93', unpaid_balance: '',
      address_status: 'found', current_status: 'current', bill_month: 'May 2026',
      reasonable_status: 'reasonable', reasonable_detail: '', outstanding_status: '',
      name_note: '' } as NonNullable<AdminApplicantDocument['utility_check']>
    // Amount RM-prefixed; period is the standardised bill_month (preferred over the raw bill_date);
    // bill read but no arrears → 'none'. Account no is deliberately NOT a value (even when extracted).
    expect(utilityBillValues(doc({ doc_type: 'electricity_bill', utility_check: base,
      vision_fields: { fields: { bill_date: 'Mar 2026', billing_period: 'ignored', account_no: '210262' } } } as Partial<AdminApplicantDocument>)))
      .toEqual([
        { labelKey: 'amount', value: 'RM29.93' },
        { labelKey: 'period', value: 'May 2026' },
        { labelKey: 'arrears', valueKey: 'none' },
      ])
    // A positive Tunggakan shows the amount (trailing zero preserved), not 'none'.
    expect(utilityBillValues(doc({ doc_type: 'water_bill',
      utility_check: { ...base, monthly_bill: 'RM40', unpaid_balance: '64.90', bill_month: 'Feb 2026' },
      vision_fields: {} } as Partial<AdminApplicantDocument>)))
      .toEqual([
        { labelKey: 'amount', value: 'RM40' },
        { labelKey: 'period', value: 'Feb 2026' },
        { labelKey: 'arrears', value: 'RM64.90' },
      ])
    // Undated (bill_month '') → falls back to the raw bill_date / billing_period.
    expect(utilityBillValues(doc({ doc_type: 'water_bill', utility_check: { ...base, bill_month: '' },
      vision_fields: { fields: { billing_period: 'Q1 2026' } } } as Partial<AdminApplicantDocument>))
      .find((v) => v.labelKey === 'period')?.value).toBe('Q1 2026')
    // A non-utility doc (no utility_check) → [].
    expect(utilityBillValues(doc({ doc_type: 'str' }))).toEqual([])
  })

  it('utilityBillValues → a figure stored as a number gives the same values as the string and does not throw', () => {
    const mk = (monthly_bill: unknown, bill_date: unknown, unpaid_balance: unknown) => doc({ doc_type: 'water_bill',
      utility_check: { name: 'X', address: '', monthly_bill, unpaid_balance, address_status: 'found',
        current_status: 'current', bill_month: '', reasonable_status: 'reasonable', reasonable_detail: '',
        outstanding_status: '', name_note: '' },
      vision_fields: { fields: { bill_date } } } as unknown as Partial<AdminApplicantDocument>)
    const asText = utilityBillValues(mk('29.93', '2026', '64.9'))
    expect(() => utilityBillValues(mk(29.93, 2026, 64.9))).not.toThrow()
    expect(utilityBillValues(mk(29.93, 2026, 64.9))).toEqual(asText)
    expect(asText).toEqual([
      { labelKey: 'amount', value: 'RM29.93' },
      { labelKey: 'period', value: '2026' },
      { labelKey: 'arrears', value: 'RM64.9' },
    ])
    // Zero / NaN / boolean / object are treated as empty, never thrown on.
    expect(utilityBillValues(mk(0, NaN, true))).toEqual([])
  })

  it('electricity bill scored not_electricity_bill → red "Wrong type" chip + capped reads', () => {
    // The #83 case: a water bill (or MyKad/junk) in the electricity slot. The genuineness scorer
    // returns not_electricity_bill → the same red wrongType chip every other doc shows, and the
    // utility reads (off the wrong document) are capped red.
    const util = { name: '', address: '', monthly_bill: '', unpaid_balance: '', address_status: 'found',
      current_status: 'current', reasonable_status: 'reasonable', reasonable_detail: '',
      outstanding_status: '', name_note: '' } as NonNullable<AdminApplicantDocument['utility_check']>
    const facts = documentFacts(doc({ doc_type: 'electricity_bill', utility_check: util,
      authenticity: { status: 'not_electricity_bill', reason: 'water bill in the slot' } }))
    // chip Sprint 2: on a bill the genuineness chip is the Type chip, drawn first
    expect(facts.map((f) => [f.key, f.status])).toEqual([['type', 'not'], ['name', 'not'], ['address', 'not'], ['date', 'not']])
  })

  it('electricity bill scored genuine → no chip (renders normally)', () => {
    const util = { name: '', address: '', monthly_bill: '', unpaid_balance: '', address_status: 'found',
      current_status: 'current', reasonable_status: 'reasonable', reasonable_detail: '',
      outstanding_status: '', name_note: '' } as NonNullable<AdminApplicantDocument['utility_check']>
    const facts = documentFacts(doc({ doc_type: 'electricity_bill', utility_check: util,
      authenticity: { status: 'genuine', reason: '' } }))
    expect(facts.some((f) => f.key === 'type' || f.key === 'wrongType')).toBe(false)
    expect(facts.find((f) => f.key === 'address')?.status).toBe('verified')
  })

  // ── IC-NUMBER chain (Item D): a wrong card in the slot, but the earner verified elsewhere ──
  it('parent_ic: wrong_card surfaces an amber caveat instead of the relationship label', () => {
    // #9: father's IC in the mother slot, but the chain verified the mother from the BC + STR.
    const facts = documentFacts(doc({ doc_type: 'parent_ic',
      income_ic_check: icCheck({ member: 'mother', readable: true, name_status: 'match',
                                 chain_verified: true, wrong_card: true }) }))
    expect(facts).toEqual([
      { key: 'name', status: 'verified' },     // the card is still legible
      { key: 'ic_no', status: 'verified' },
      { key: 'wrong_card', status: 'partial' },  // …but it's a different family member's
    ])
  })

  it('parent_ic: chain-verified with the RIGHT card shows no wrong-card caveat', () => {
    expect(documentFacts(doc({ doc_type: 'parent_ic',
      income_ic_check: icCheck({ member: 'mother', readable: true, name_status: 'match',
                                 chain_verified: true, wrong_card: false }) })).map((f) => f.key))
      .toEqual(['name', 'ic_no'])
  })

  // ── TD-742 (owner ruling 25 Nov 2026): the served DISPLAY words win, the old fields are the fallback ──
  it('TD-742 parent_ic: display_wrong_card false hides a decision-side wrong_card (case 177 shape)', () => {
    // A junk STR recipient (':') made the decision say wrong_card; the card's own number is the
    // chained number, so the display says no wrong card.
    expect(documentFacts(doc({ doc_type: 'parent_ic',
      income_ic_check: icCheck({ member: 'mother', readable: true, name_status: 'match',
                                 chain_verified: true, wrong_card: true, display_wrong_card: false }) })).map((f) => f.key))
      .toEqual(['name', 'ic_no'])
  })

  it('TD-742 str: a recipient not read is grey, never the forced green', () => {
    expect(documentFacts(doc({ doc_type: 'str', str_check: strCheck({ nric: '030303010001',
      name_status: 'match', nric_status: 'match', display_name_status: 'not_read', display_nric_status: 'match' }) })).slice(0, 2))
      .toEqual([
        { key: 'recipient', status: 'unknown' },
        { key: 'ic_no', status: 'verified' },
      ])
  })

  it('TD-742 str: an older payload without display fields reads the decision fields', () => {
    expect(documentFacts(doc({ doc_type: 'str', str_check: strCheck({ nric: '030303010001',
      name_status: 'match', nric_status: 'match' }) })).slice(0, 2))
      .toEqual([
        { key: 'recipient', status: 'verified' },
        { key: 'ic_no', status: 'verified' },
      ])
  })

  it('genuineness gate: an IC flagged not_ic (WRONG TYPE) reads RED with a Wrong-type chip', () => {
    // an EPF uploaded into the IC slot — the scorer says not_ic (wrong document); its reads are off
    // the wrong paper → red, and the chip is 'wrongType' (red), never a green "Verified".
    const icFacts = documentFacts(doc({ doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match',
      authenticity: { status: 'not_ic', reason: 'EPF statement, not a MyKad' } }))
    expect(icFacts).toEqual([
      { key: 'name', status: 'not' }, { key: 'ic_no', status: 'not' }, { key: 'wrongType', status: 'not' }])
    const parentFacts = documentFacts(doc({ doc_type: 'parent_ic',
      income_ic_check: icCheck({ member: 'father', name_status: 'match', readable: true }),
      authenticity: { status: 'not_ic', reason: 'EPF, not MyKad' } }))
    expect(parentFacts.map((f) => f.key)).toEqual(['name', 'ic_no', 'wrongType'])
    expect(parentFacts.every((f) => f.status === 'not')).toBe(true)
  })

  it('a SUSPECT IC keeps its Name/IC reads + an AMBER Genuine chip (suspect never caps)', () => {
    // A cropped-but-real MyKad: the name/IC that matched still read green; only the Genuine chip is
    // amber "we aren't sure". (The identity VERDICT still caps at Unsure — that is a separate signal.)
    const facts = documentFacts(doc({ doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match',
      authenticity: { status: 'suspect', reason: 'glare / cropped' } }))
    expect(facts).toEqual([
      { key: 'name', status: 'verified' }, { key: 'ic_no', status: 'verified' },
      { key: 'genuine', status: 'partial' }])
  })

  it('a SUSPECT STR keeps its variable chips + an AMBER Type chip (suspect never caps; chip Sprint 4)', () => {
    const facts = documentFacts(doc({ doc_type: 'str',
      str_check: strCheck({ name_status: 'match', nric_status: 'match', current_status: 'current' }),
      authenticity: { status: 'suspect', reason: 'thin signatures' } }))
    expect(facts.find((f) => f.key === 'recipient')!.status).toBe('verified')
    expect(facts.find((f) => f.key === 'status')!.status).toBe('verified')
    expect(facts).toContainEqual({ key: 'type', status: 'partial' })
    expect(facts.some((f) => f.status === 'not')).toBe(false)   // suspect reds NOTHING
  })

  it('a SUSPECT results slip keeps the academic reads (green) + an AMBER Genuine chip', () => {
    // #121: values are all there and match — the reviewer sees them stand; only genuineness is amber
    // ("we aren't sure the slip is genuine", usually a cropped footer). Missing reads would be grey.
    const facts = documentFacts(doc({ doc_type: 'results_slip',
      academic_check: acadCheck({ name: 'match', subjects: 'match', results: 'match' }),
      authenticity: { status: 'suspect', reason: 'cropped footer — QR/Pengarah missing' } }))
    expect(facts.filter((f) => ['name', 'subjects', 'results'].includes(f.key))
      .every((f) => f.status === 'verified')).toBe(true)
    expect(facts).toContainEqual({ key: 'genuine', status: 'partial' })
  })

  it('a WRONG-TYPE results slip DOES cap the reads red + a Wrong-type chip', () => {
    const facts = documentFacts(doc({ doc_type: 'results_slip',
      academic_check: acadCheck({ name: 'match', subjects: 'match', results: 'match' }),
      authenticity: { status: 'not_results_slip', reason: 'this is an offer letter' } }))
    expect(facts.filter((f) => ['name', 'subjects', 'results'].includes(f.key))
      .every((f) => f.status === 'not')).toBe(true)
    expect(facts).toContainEqual({ key: 'wrongType', status: 'not' })
  })

  // Chip Clean 2: the web no longer works out salary slip / EPF chips (the drawer and cards draw the served
  // chips, and no profile tick reads these types). Only the shared Type chip, if any, comes back.
  it('salary slip and EPF: no income chips are worked out any more', () => {
    const check = { name: 'X', nric: '000000-00-0011', name_status: 'match', nric_status: 'match',
      member: 'father', ic_present: true, points: [{ key: 'amount', value: '2000' }, { key: 'period', value: 'Apr 2099' }] } as IncomeProofCheck
    for (const dt of ['salary_slip', 'epf']) {
      expect(documentFacts(doc({ doc_type: dt, income_proof_check: check }))).toEqual([])
      const keys = documentFacts(doc({ doc_type: dt, income_proof_check: check,
        authenticity: { status: `not_${dt}`, reason: 'x' } })).map((f) => f.key)
      expect(keys.some((k) => ['name', 'ic_no', 'date', 'amount', 'contribution'].includes(k))).toBe(false)
    }
  })
})
