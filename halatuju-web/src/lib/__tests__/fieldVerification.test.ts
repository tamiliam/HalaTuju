import { fieldVerifications, shownInstitution } from '../fieldVerification'
import { documentFacts } from '../cockpitDocFacts'
import { readApi } from '@/test/apiSource'

// Minimal document fixtures — only the fields documentFacts() reads for each type.
// The profile ticks read the chips the SERVER serves, so each fixture doc carries `chips`, built from its
// facts the way the server does (a clean match is green; anything else is not). The pin that fact = chip
// on the shared fixture is doc-chip-parity-ticks.test.ts. A doc that already sets `chips` keeps them.
const served = (d: unknown): unknown => {
  const doc = d as Record<string, unknown>
  if ('chips' in doc || doc.doc_type === 'offer_letter') return doc
  const chips = documentFacts(doc as never).map((f) => ({ key: f.key, kind: 'fact', state: f.status === 'verified' ? 'green' : 'amber' }))
  return { ...doc, chips }
}
const app = (documents: unknown[]) => ({ documents: documents.map(served) }) as never
// A tertiary student who named her institution — the tick needs a shown value to vouch for.
const tert = (documents: unknown[]) => ({ documents: documents.map(served), chosen_programme: { institution: 'POLITEKNIK X' } }) as never

describe('fieldVerifications', () => {
  it('returns nothing when there are no documents', () => {
    expect(fieldVerifications(app([]))).toEqual({})
  })

  it('a not_str page with current_status current gives no str tick', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'str', authenticity: { status: 'not_str', reason: 'x' },
        str_check: { name: 'TEST STUDENT ONE', nric: '', name_status: 'match', nric_status: 'match', current_status: 'current' } },
    ]))
    expect(fv.str).toBeUndefined()
  })

  it('ticks name + nric from a matched MyKad, sourced to mykad', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match' },
    ]))
    expect(fv.name).toEqual({ source: 'mykad' })
    expect(fv.nric).toEqual({ source: 'mykad' })
  })

  it('ticks only the fact that matches (name match, nric mismatch → name only)', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'mismatch' },
    ]))
    expect(fv.name).toEqual({ source: 'mykad' })
    expect(fv.nric).toBeUndefined()
  })

  it('ticks school from a matched school-leaving certificate', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'school_leaving_cert', school_leaving_check: { school_status: 'match', name_status: 'match', nric_status: 'match', kelakuan_status: 'good' } },
    ]))
    expect(fv.school).toEqual({ source: 'schoolLeavingCert' })
  })

  it('does NOT tick school on a school mismatch', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'school_leaving_cert', school_leaving_check: { school_status: 'mismatch', name_status: 'match', nric_status: 'match', kelakuan_status: 'good' } },
    ]))
    expect(fv.school).toBeUndefined()
  })

  it('ticks school from a matched SPM results slip (TD-733), sourced to the slip', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'match', school: 'SMK X', school_status: 'match' } },
    ]))
    expect(fv.school).toEqual({ source: 'resultsSlip' })
  })

  it('prefers the school-leaving certificate when the certificate and the slip both match', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'match', school: 'SMK X', school_status: 'match' } },
      { doc_type: 'school_leaving_cert', school_leaving_check: { school_status: 'match', name_status: 'match', nric_status: 'match', kelakuan_status: 'good' } },
    ]))
    expect(fv.school).toEqual({ source: 'schoolLeavingCert' })
  })

  it('does NOT tick school from a slip on partial, mismatch or no school read, nor from a higher result in the slot', () => {
    for (const school_status of ['partial', 'mismatch', 'no_ref'] as const) {
      const fv = fieldVerifications(app([
        { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'match', school: 'SMK X', school_status } },
      ]))
      expect(fv.school).toBeUndefined()
    }
    const higher = fieldVerifications(app([
      { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'not_spm', results: 'not_spm', higher_kind: 'stpm', school: 'SMK X', school_status: 'match' } },
    ]))
    expect(higher.school).toBeUndefined()
    const wrongType = fieldVerifications(app([
      { doc_type: 'results_slip', authenticity: { status: 'not_results_slip', reason: '', doc_seen: 'x' },
        academic_check: { name: 'match', subjects: 'match', results: 'match', school: 'SMK X', school_status: 'match' } },
    ]))
    expect(wrongType.school).toBeUndefined()                 // a wrong-type upload backs nothing
  })

  it('ticks grades from a matched results slip', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'match' } },
    ]))
    expect(fv.grades).toEqual({ source: 'resultsSlip' })
  })

  it('does NOT tick grades when the subjects do not check out, even if every grade matches (app 262)', () => {
    for (const subjects of ['mismatch', 'missing', 'pending', undefined]) {
      const fv = fieldVerifications(app([
        { doc_type: 'results_slip', academic_check: { name: 'match', subjects, results: 'match' } },
      ]))
      expect(fv.grades).toBeUndefined()
    }
  })

  it('ticks a Matric / Asasi / Diploma CGPA when the uploaded results read the same CGPA (owner 2026-11-06)', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'higher_results', higher_check: { name: 'match', kind_status: 'match', cgpa_status: 'match' } },
    ]))
    expect(fv.higherCgpa).toEqual({ source: 'higherResults' })
  })

  it('does NOT tick that CGPA when it differs, is unread, is pending, or the upload is superseded', () => {
    for (const cgpa_status of ['mismatch', 'unreadable', 'pending', '']) {
      expect(fieldVerifications(app([
        { doc_type: 'higher_results', higher_check: { name: 'match', kind_status: 'match', cgpa_status } },
      ])).higherCgpa).toBeUndefined()
    }
    expect(fieldVerifications(app([
      { doc_type: 'higher_results', superseded_at: '2026-11-01', higher_check: { cgpa_status: 'match' } },
    ])).higherCgpa).toBeUndefined()
  })

  it('TD-858: a wrong-type higher-results page gives no CGPA tick; a genuine one still does', () => {
    const higher_check = { name: 'match', kind_status: 'match', cgpa_status: 'match', grades_status: 'match' }
    for (const status of ['not_higher_results', 'not_spm_slip']) {
      expect(fieldVerifications(app([
        { doc_type: 'higher_results', authenticity: { status }, higher_check },
      ])).higherCgpa).toBeUndefined()
    }
    expect(fieldVerifications(app([
      { doc_type: 'higher_results', authenticity: { status: 'genuine' }, higher_check },
    ])).higherCgpa).toEqual({ source: 'higherResults' })
  })

  it('TD-858: a wrong-type school-leaving certificate gives no School tick; a genuine one still does', () => {
    const school_leaving_check = { school_status: 'match', name_status: 'match', nric_status: 'match', kelakuan_status: 'good' }
    expect(fieldVerifications(app([
      { doc_type: 'school_leaving_cert', authenticity: { status: 'not_school_leaving_cert' }, school_leaving_check },
    ])).school).toBeUndefined()
    expect(fieldVerifications(app([
      { doc_type: 'school_leaving_cert', authenticity: { status: 'genuine' }, school_leaving_check },
    ])).school).toEqual({ source: 'schoolLeavingCert' })
  })

  it('does NOT tick grades on a grade mismatch with matching subjects', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'mismatch' } },
    ]))
    expect(fv.grades).toBeUndefined()
  })

  it('ticks chosenProgramme + reportingDate from a genuine offer that carries a reporting date', () => {
    // reporting_official NOT required — the reporting date is READ off the offer (the #137 case).
    const fv = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { name: 'match', ic: 'match', pathway: 'match', reporting_date: '22 Jun 2026', reporting_official: false } },
    ]))
    expect(fv.chosenProgramme).toEqual({ source: 'offerLetter' })
    expect(fv.reportingDate).toEqual({ source: 'offerLetter' })
  })

  it('ticks preUInstitution when a genuine offer institution matches the declared one', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { institution_status: 'match' } },
    ]))
    expect(fv.preUInstitution).toEqual({ source: 'offerLetter' })
  })

  it('does NOT tick preUInstitution on an institution clash / unknown', () => {
    expect(fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { institution_status: 'clash' } },
    ])).preUInstitution).toBeUndefined()
    expect(fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { institution_status: 'unknown' } },
    ])).preUInstitution).toBeUndefined()
  })

  it('STILL ticks preUInstitution when the school matches but the pathway is a mismatch — owner 2026-09-10', () => {
    // ⚠ REVERSED. This case used to assert `toBeUndefined()`: a matching school was suppressed
    // whenever anything else about the offer disagreed, so "a green tick can't contradict a red
    // Pathway chip" (#117 — the school matches, the STREAM clashes). That guard was an
    // implementation choice copied forward, never an owner ruling, and it conflates two questions.
    // Owner, 2026-09-10: *"I wonder if we could only tick the institution, as they do match."*
    //
    // A tick answers "was THIS field verified against the letter?"; the chip answers "does this
    // document establish the declared pathway?". A Semester-3 STPM student who changed stream has
    // a genuinely verified school AND a genuinely open pathway question — the screen should say
    // both, not hide the true half.
    const fv = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { institution_status: 'match', pathway: 'mismatch' } },
    ]))
    expect(fv.preUInstitution).toEqual({ source: 'offerLetter' })
  })

  it('a pathway mismatch cannot CREATE a tick — the institution verdict still rules', () => {
    // ⚠ THE HALF THAT KEEPS IT HONEST. Removing the guard must not tick a field that disagrees.
    // Measured on the four live records reading `mismatch` (2026-09-10): #33, #99 and #120 gain
    // the tick because their school really matches; #14 gains nothing, because "Temeloh" really
    // is not "TEMERLOH".
    expect(fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { institution_status: 'clash', pathway: 'mismatch' } },
    ])).preUInstitution).toBeUndefined()
    expect(fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'clash', pathway: 'mismatch' } },
    ])).institution).toBeUndefined()
  })

  it('ticks tertiary institution when a genuine offer institution matches the chosen programme', () => {
    const fv = fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'match' } },
    ]))
    expect(fv.institution).toEqual({ source: 'offerLetter' })
  })

  it('does NOT tick tertiary institution on a clash / unknown', () => {
    expect(fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'clash' } },
    ])).institution).toBeUndefined()
    expect(fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'unknown' } },
    ])).institution).toBeUndefined()
    // ⚠ The third case here used to be `chosen_institution_status: 'match', pathway: 'mismatch'`
    // → undefined. Reversed 2026-09-10 with its pre-U twin; it now ticks, and lives in the test
    // above. `chosen_institution_status` already returns 'unknown' for an institution copied off
    // the letter itself, so dropping the pathway guard cannot tick an unverified value.
  })

  it('STILL ticks tertiary institution when the institution matches but the pathway is a mismatch', () => {
    expect(fieldVerifications(tert([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'match', pathway: 'mismatch' } },
    ])).institution).toEqual({ source: 'offerLetter' })
  })

  // Owner, 2026-10-30: a value that IS the letter's own is backed by the letter. The engine answers
  // `unknown` for a course copied off the offer; the shown value still matches what it prints.
  const ownOffer = (pc: Record<string, unknown>) => ({ doc_type: 'offer_letter', authenticity: { status: 'genuine' },
    pathway_check: { name: 'match', ic: 'match', pathway: 'unknown', chosen_institution_status: 'unknown',
      programme: 'SARJANA MUDA PERAKAUNAN (KEPUJIAN)', institution: 'UiTM CAWANGAN SABAH, KAMPUS KOTA KINABALU', ...pc } })
  const copied = { chosen_programme: { source: 'offer_letter_auto', course_name: 'Sarjana Muda Perakaunan (Kepujian)',
    institution: 'UITM CAWANGAN SABAH KAMPUS KOTA KINABALU' }, pre_u_institution: 'KM Labuan' }

  it('ticks a course and institution copied off her own offer letter (the engine says unknown)', () => {
    const fv = fieldVerifications({ documents: [ownOffer({})], ...copied } as never)
    expect(fv.chosenProgramme).toEqual({ source: 'offerLetter' })
    expect(fv.institution).toEqual({ source: 'offerLetter' })
  })

  it('does NOT tick from an offer that is not hers, is fake, or is for a different course', () => {
    for (const doc of [
      ownOffer({ name: 'mismatch' }),
      ownOffer({ ic: 'mismatch' }),
      ownOffer({ pathway: 'mismatch' }),
      { ...ownOffer({}), authenticity: { status: 'not_offer_letter' } },
      { ...ownOffer({}), superseded_at: '2026-07-01T00:00:00Z' },
    ]) {
      const fv = fieldVerifications({ documents: [doc], ...copied } as never)
      expect(fv.chosenProgramme).toBeUndefined()
      expect(fv.institution).toBeUndefined()
    }
  })

  it('an IC the letter does not print (unreadable) does not stop the letter backing her', () => {
    const fv = fieldVerifications({ documents: [ownOffer({ ic: 'unreadable' })], ...copied } as never)
    expect(fv.chosenProgramme).toEqual({ source: 'offerLetter' })
    expect(fv.institution).toEqual({ source: 'offerLetter' })
  })

  it('never ticks a blank institution, even on the catalogue\'s match (the old ticked "—")', () => {
    expect(fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { chosen_institution_status: 'match' } },
    ])).institution).toBeUndefined()
  })

  it('does NOT tick a shown value the letter does not print', () => {
    const fv = fieldVerifications({ documents: [ownOffer({})],
      chosen_programme: { course_name: 'Sarjana Muda Ekonomi', institution: 'UMS' } } as never)
    expect(fv.chosenProgramme).toBeUndefined()
    expect(fv.institution).toBeUndefined()
  })

  it('shows her offer letter\'s institution, ticked, when she named none (never a ticked "—")', () => {
    const app = { documents: [ownOffer({ pathway: 'match', chosen_institution_status: 'match' })],
      chosen_programme: { course_id: 'UH6212001', course_name: 'Ijazah' }, pre_u_institution: '' }
    expect(shownInstitution(app as never)).toBe('UiTM CAWANGAN SABAH, KAMPUS KOTA KINABALU')
    expect(fieldVerifications(app as never).institution).toEqual({ source: 'offerLetter' })
    // Her own institution, when she named one, always wins over the letter's.
    expect(shownInstitution({ ...app, pre_u_institution: 'KM Labuan' } as never)).toBe('KM Labuan')
    // No usable letter → nothing shown, and nothing to tick.
    expect(shownInstitution({ ...app, documents: [ownOffer({ pathway: 'mismatch' })] } as never)).toBe('')
  })

  it('a SUSPECT offer still ticks (only a genuine FAKE fails) — owner 2026-07-16', () => {
    const suspect = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'suspect' },
        pathway_check: { pathway: 'match', institution_status: 'match', reporting_date: '22 Jun 2026' } },
    ]))
    expect(suspect.chosenProgramme).toEqual({ source: 'offerLetter' })
    expect(suspect.preUInstitution).toEqual({ source: 'offerLetter' })
    expect(suspect.reportingDate).toEqual({ source: 'offerLetter' })
  })

  it('a FAKE (not_offer_letter) offer ticks nothing — its fields are meaningless', () => {
    const fake = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'not_offer_letter' },
        pathway_check: { pathway: 'match', institution_status: 'match', reporting_date: '22 Jun 2026' } },
    ]))
    expect(fake.chosenProgramme).toBeUndefined()
    expect(fake.preUInstitution).toBeUndefined()
    expect(fake.reportingDate).toBeUndefined()
  })

  it('does NOT tick reportingDate when the offer carries no reporting date', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: { name: 'match', ic: 'match', pathway: 'match' } },
    ]))
    expect(fv.reportingDate).toBeUndefined()
  })

  it('ticks address from a utility bill whose address is found', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'water_bill', utility_check: { address_status: 'found' } },
    ]))
    expect(fv.address).toEqual({ source: 'utilityBill' })
  })

  // Request #45: the tick means the CONTACT name matches a read parent IC — the server names the
  // matching ICs in `guardian_ic_name_match` — not merely that some parent IC was read.
  const readableParentIc = { id: 11, doc_type: 'parent_ic', income_ic_check: { readable: true, member: 'father', name_status: 'match' } }

  it('ticks parentName when the server matched the contact name to a readable parent IC', () => {
    const fv = fieldVerifications({ documents: [readableParentIc], guardian_ic_name_match: [11] } as never)
    expect(fv.parentName).toEqual({ source: 'parentIc' })
  })

  it('does NOT tick parentName for a readable parent IC whose name is someone else (app 171)', () => {
    // The father's IC is read; the contact name is the mother's → the server matched nothing.
    expect(fieldVerifications({ documents: [readableParentIc], guardian_ic_name_match: [] } as never).parentName).toBeUndefined()
    // An api revision that predates #45 sends no field at all → still no tick (never a guess).
    expect(fieldVerifications(app([readableParentIc])).parentName).toBeUndefined()
  })

  it('does NOT tick parentName from a matched id whose card is not an IC, or is superseded', () => {
    const notIc = { ...readableParentIc, authenticity: { status: 'not_ic' } }
    const old = { ...readableParentIc, superseded_at: '2026-07-01T00:00:00Z' }
    for (const d of [notIc, old]) {
      expect(fieldVerifications({ documents: [d], guardian_ic_name_match: [11] } as never).parentName).toBeUndefined()
    }
  })

  // ACCEPTED RISK, pinned: a document the server served with no chips (fallback `chips: []`, pill 'unread')
  // gives no tick, whatever the old facts would have said.
  describe('a document with no served chips gives no tick', () => {
    const none = (d: Record<string, unknown>) => fieldVerifications({ documents: [{ ...d, chips: [] }] } as never)
    it('identity (name, NRIC)', () => {
      const fv = none({ doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match' })
      expect(fv.name).toBeUndefined()
      expect(fv.nric).toBeUndefined()
    })
    it('school certificate', () => {
      expect(none({ doc_type: 'school_leaving_cert', school_leaving_check: { school_status: 'match', name_status: 'match', nric_status: 'match', kelakuan_status: 'good' } }).school).toBeUndefined()
    })
    it('grades', () => {
      expect(none({ doc_type: 'results_slip', academic_check: { name: 'match', subjects: 'match', results: 'match' } }).grades).toBeUndefined()
    })
    it('CGPA', () => {
      expect(none({ doc_type: 'higher_results', higher_check: { name: 'match', kind_status: 'match', cgpa_status: 'match' } }).higherCgpa).toBeUndefined()
    })
    it('address', () => {
      expect(none({ doc_type: 'water_bill', utility_check: { address_status: 'found' } }).address).toBeUndefined()
      expect(none({ doc_type: 'electricity_bill', utility_check: { address_status: 'found' } }).address).toBeUndefined()
    })
    it('STR', () => {
      expect(none({ doc_type: 'str', str_check: { name_status: 'match', nric_status: 'match', current_status: 'current' } }).str).toBeUndefined()
    })
    it('a chip that is not a green fact chip does not tick either (wrong kind, amber, or missing key)', () => {
      const ic = { doc_type: 'ic' }
      const mk = (chips: unknown[]) => fieldVerifications({ documents: [{ ...ic, chips }] } as never).name
      expect(mk([{ key: 'name', kind: 'fact', state: 'amber' }])).toBeUndefined()
      expect(mk([{ key: 'name', kind: 'plain', state: 'green' }])).toBeUndefined()
      expect(mk([{ key: 'ic_no', kind: 'fact', state: 'green' }])).toBeUndefined()
      expect(mk([{ key: 'name', kind: 'fact', state: 'green' }])).toEqual({ source: 'mykad' })
    })
  })

  it('the offer ticks do not read the served chips: they tick with chips empty and are not made by green chips', () => {
    const offer = { doc_type: 'offer_letter', authenticity: { status: 'genuine' },
      pathway_check: { pathway: 'match', institution_status: 'match', reporting_date: '22 Jun 2026' } }
    const fv = fieldVerifications({ documents: [{ ...offer, chips: [] }] } as never)
    expect(fv.chosenProgramme).toEqual({ source: 'offerLetter' })
    expect(fv.preUInstitution).toEqual({ source: 'offerLetter' })
    expect(fv.reportingDate).toEqual({ source: 'offerLetter' })
    const bare = { doc_type: 'offer_letter', authenticity: { status: 'genuine' }, pathway_check: {},
      chips: [{ key: 'pathway', kind: 'fact', state: 'green' }, { key: 'institution', kind: 'fact', state: 'green' }] }
    expect(fieldVerifications({ documents: [bare] } as never)).toEqual({})
  })

  // Owner rule (Doc 7 Q-B / tick (c)): parentName stays on the old rule (documentFacts + guardian_ic_name_match).
  it('parentName ticks on the old rule even when the served chips are empty or the Name chip is not green', () => {
    for (const chips of [[], [{ key: 'name', kind: 'fact', state: 'grey' }], undefined]) {
      const d = { ...readableParentIc, ...(chips ? { chips } : {}) }
      expect(fieldVerifications({ documents: [d], guardian_ic_name_match: [11] } as never).parentName).toEqual({ source: 'parentIc' })
      expect(fieldVerifications({ documents: [d], guardian_ic_name_match: [] } as never).parentName).toBeUndefined()
    }
    // A green served Name chip alone, with no server match, does not tick it.
    const green = { ...readableParentIc, chips: [{ key: 'name', kind: 'fact', state: 'green' }] }
    expect(fieldVerifications({ documents: [green] } as never).parentName).toBeUndefined()
  })

  // Non-circular: on every switched-type case of the shared fixture, the SERVED officer chips give the same ticks
  // as chips built by the old documentFacts rule.
  it('served fixture chips give the same ticks as the old documentFacts rule', () => {
    const cases: { name: string; doc: Record<string, unknown>; chips: unknown[] }[] =
      JSON.parse(readApi('apps/scholarship/tests/fixtures/doc_chip_parity.json')).cases
    const switched = ['ic', 'school_leaving_cert', 'results_slip', 'higher_results', 'water_bill', 'electricity_bill', 'str']
    let n = 0
    for (const c of cases.filter((x) => switched.includes(x.doc.doc_type as string))) {
      const fromServed = fieldVerifications({ documents: [{ ...c.doc, chips: c.chips }] } as never)
      const fromFacts = fieldVerifications({ documents: [served(c.doc)] } as never)
      expect({ case: c.name, ticks: fromServed }).toEqual({ case: c.name, ticks: fromFacts })
      n++
    }
    expect(n).toBeGreaterThanOrEqual(20)
  })

  it('ticks str only when approved AND current', () => {
    const current = fieldVerifications(app([
      { doc_type: 'str', str_check: { name_status: 'match', nric_status: 'match', current_status: 'current' } },
    ]))
    expect(current.str).toEqual({ source: 'strDoc' })

    const undated = fieldVerifications(app([
      { doc_type: 'str', str_check: { name_status: 'match', nric_status: 'match', current_status: 'unconfirmed' } },
    ]))
    expect(undated.str).toBeUndefined() // approved but not dated → no tick
  })

  it('ignores a superseded (replaced) document', () => {
    const fv = fieldVerifications(app([
      { doc_type: 'ic', vision_name_verdict: 'match', vision_nric_verdict: 'match', superseded_at: '2026-07-01T00:00:00Z' },
    ]))
    expect(fv.name).toBeUndefined()
  })
})
