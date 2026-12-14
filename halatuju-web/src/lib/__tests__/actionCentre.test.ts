import * as fs from 'fs'
import * as path from 'path'
import {
  isOfficerItem,
  i18nKeyFor,
  titleSourceFor,
  paramsToStrings,
  localiseParams,
  KNOWN_CODES,
  countDigits,
  isUseful,
} from '@/lib/actionCentre'
import {
  iconFor,
  computeProgress,
  attributionFor,
  confirmTargetFor,
  sortByWeight,
  clusterMemberOf,
  latestDocFor,
  needsOfficerEye,
  profilePickerHref,
  isTypedAnswer,
  splitSections,
  whyKeyFor,
} from '@/lib/actionCentreTasks'
import type { ResolutionItem } from '@/lib/api'
import en from '@/messages/en.json'

describe('attributionFor', () => {
  it('a known system/Check-2 code is "From our review assistant"', () => {
    expect(attributionFor({ source: 'system', code: 'birth_cert_missing' })).toBe('assistant')
    expect(attributionFor({ source: 'check2', code: 'transport_cost_unknown' })).toBe('assistant')
    expect(attributionFor({ source: 'system', code: 'pathway_confirm' })).toBe('assistant')
  })

  it('an officer (free-text / unknown code) item is "From your reviewer"', () => {
    expect(attributionFor({ source: 'officer', code: 'officer_1' })).toBe('reviewer')
    expect(attributionFor({ source: 'system', code: 'some_unknown_code' })).toBe('reviewer')
  })
})

// Minimal ticket factory — only the fields the pure helpers read.
function item(over: Partial<ResolutionItem> = {}): ResolutionItem {
  return {
    id: 1,
    fact: 'identity',
    code: 'ic_missing',
    params: {},
    prompt: '',
    kind: 'doc',
    doc_type: 'ic',
    status: 'open',
    source: 'system',
    resolution_text: '',
    created_at: '',
    resolved_at: null,
    ...over,
  }
}

describe('iconFor', () => {
  it('maps each kind to its icon family', () => {
    expect(iconFor('doc')).toBe('document')
    expect(iconFor('explanation')).toBe('chat')
    expect(iconFor('clarify')).toBe('chat')
    expect(iconFor('confirm')).toBe('checklist')
  })
})

describe('sortByWeight', () => {
  it('puts document blockers first and soft clarify questions last', () => {
    const items = [
      item({ id: 1, kind: 'clarify', code: 'sibling_level_unknown' }),
      item({ id: 2, kind: 'doc', code: 'birth_cert_missing' }),
      item({ id: 3, kind: 'confirm', code: 'nric_mismatch' }),
    ]
    expect(sortByWeight(items).map((i) => i.id)).toEqual([2, 3, 1])
  })

  it('is stable within the same weight (preserves server order)', () => {
    const items = [
      item({ id: 10, kind: 'doc' }),
      item({ id: 11, kind: 'doc' }),
    ]
    expect(sortByWeight(items).map((i) => i.id)).toEqual([10, 11])
  })
})

describe('computeProgress', () => {
  it('is 100% complete when nothing was ever raised', () => {
    expect(computeProgress([], [])).toEqual({ done: 0, total: 0, pct: 100 })
  })

  it('counts resolved as done and open+resolved as total', () => {
    const open = [item(), item({ id: 2 })]
    const resolved = [item({ id: 3, status: 'resolved' })]
    expect(computeProgress(open, resolved)).toEqual({ done: 1, total: 3, pct: 33 })
  })

  it('rounds the percentage to a whole number', () => {
    const open = [item()]
    const resolved = [item({ id: 2 }), item({ id: 3 })]
    // 2 of 3 done -> 66.67 -> 67
    expect(computeProgress(open, resolved).pct).toBe(67)
  })

  it('is 100% when all tickets are resolved', () => {
    const resolved = [item({ id: 1 }), item({ id: 2 })]
    expect(computeProgress([], resolved)).toEqual({ done: 2, total: 2, pct: 100 })
  })
})

describe('isOfficerItem', () => {
  it('is true for officer-sourced tickets', () => {
    expect(isOfficerItem({ source: 'officer', code: 'officer_1' })).toBe(true)
  })

  it('is true for unknown system codes (defensive)', () => {
    expect(isOfficerItem({ source: 'system', code: 'brand_new_code' })).toBe(true)
  })

  it('is false for known system codes', () => {
    for (const code of KNOWN_CODES) {
      expect(isOfficerItem({ source: 'system', code })).toBe(false)
    }
  })
})

// Regression guard (owner 2026-07-08): a code with per-item i18n copy but NOT registered in
// KNOWN_CODES is silently treated as a free-text officer ticket — so the student sees a BLANK
// title/desc and the officer sees the raw code (electricity_bill_recheck showed as its own code).
// Every `scholarship.actionCentre.item.*` code MUST be a KNOWN_CODE, and vice versa, so new
// student-facing copy can never ship without its frontend registration.
describe('KNOWN_CODES ↔ actionCentre.item i18n parity', () => {
  const itemCodes = Object.keys(
    (en as { scholarship: { actionCentre: { item: Record<string, unknown> } } })
      .scholarship.actionCentre.item,
  )
  const known = new Set(KNOWN_CODES as readonly string[])

  it('every item copy code is registered in KNOWN_CODES (no blank-title tasks)', () => {
    const orphanCopy = itemCodes.filter((c) => !known.has(c))
    expect(orphanCopy).toEqual([])
  })

  it('every KNOWN_CODE has item copy (except the bank task, which renders its own component)', () => {
    const missingCopy = (KNOWN_CODES as readonly string[])
      .filter((c) => c !== 'bank_details_missing' && !itemCodes.includes(c))
    expect(missingCopy).toEqual([])
  })
})

describe('i18nKeyFor', () => {
  it('namespaces under scholarship.actionCentre.item', () => {
    expect(i18nKeyFor('ic_missing')).toBe('scholarship.actionCentre.item.ic_missing')
  })
})

describe('titleSourceFor', () => {
  it('returns raw prompt for officer tickets', () => {
    const src = titleSourceFor({ source: 'officer', code: 'officer_2', prompt: 'Please call us' })
    expect(src).toEqual({ kind: 'raw', text: 'Please call us' })
  })

  it('returns i18n title + desc keys for known system codes', () => {
    const src = titleSourceFor({ source: 'system', code: 'nric_mismatch', prompt: '' })
    expect(src).toEqual({
      kind: 'i18n',
      titleKey: 'scholarship.actionCentre.item.nric_mismatch.title',
      descKey: 'scholarship.actionCentre.item.nric_mismatch.desc',
    })
  })

  it('reuses the bank card title for the resolved bank-details task (not a raw blank prompt)', () => {
    const src = titleSourceFor({ source: 'system', code: 'bank_details_missing', prompt: '' })
    expect(src).toEqual({
      kind: 'i18n',
      titleKey: 'scholarship.actionCentre.bank.title',
      descKey: 'scholarship.actionCentre.bank.intro',
    })
  })
})

describe('bank-details task attribution', () => {
  it('is the review assistant, never "from your reviewer"', () => {
    // Regression: bank_details_missing was missing from KNOWN_CODES, so the resolved
    // Done card was mislabelled as a free-text officer ticket ("From your reviewer").
    expect(isOfficerItem({ source: 'system', code: 'bank_details_missing' })).toBe(false)
    expect(attributionFor({ source: 'system', code: 'bank_details_missing' })).toBe('assistant')
  })
})

describe('confirmTargetFor', () => {
  it('routes academic grade/subject facts to the grades editor', () => {
    expect(confirmTargetFor('academic_missing_subjects')).toBe('grades')
    expect(confirmTargetFor('academic_grade_mismatch')).toBe('grades')
  })

  it('routes the results SLIP (a document) to documents, not the grades editor', () => {
    expect(confirmTargetFor('results_slip_missing')).toBe('documents')
    expect(confirmTargetFor('results_slip_unreadable')).toBe('documents')
    expect(confirmTargetFor('results_slip_name_mismatch')).toBe('documents')
  })

  it('routes pathway/story facts to story', () => {
    expect(confirmTargetFor('pathway')).toBe('story')
  })

  it('routes identity / income / anything else to documents', () => {
    expect(confirmTargetFor('identity')).toBe('documents')
    expect(confirmTargetFor('income')).toBe('documents')
    expect(confirmTargetFor('')).toBe('documents')
  })
})

describe('paramsToStrings', () => {
  it('stringifies numeric params', () => {
    expect(paramsToStrings({ count: 3, name: 'Aisyah' })).toEqual({ count: '3', name: 'Aisyah' })
  })

  it('handles null/undefined', () => {
    expect(paramsToStrings(undefined)).toEqual({})
    expect(paramsToStrings(null)).toEqual({})
  })
})

describe('localiseParams', () => {
  // Fake translator: returns the member label after the last dot, capitalised.
  const t = (key: string) => {
    const m = key.split('.').pop() || ''
    return m.charAt(0).toUpperCase() + m.slice(1)
  }

  it('localises + joins the income `members` array', () => {
    expect(localiseParams({ members: ['father', 'brother'] }, t)).toEqual({ members: 'Father, Brother' })
  })

  it('a single-member STR gap renders one label', () => {
    expect(localiseParams({ members: ['mother'] }, t)).toEqual({ members: 'Mother' })
  })

  it('passes other params through as strings', () => {
    expect(localiseParams({ name: 'Aisyah', count: 2 }, t)).toEqual({ name: 'Aisyah', count: '2' })
  })

  it('renders pathway codes as display labels (TD-161 switch card)', () => {
    // declared_pathway / offer_pathway route through scholarship.actionCentre.pathwayName.<code>
    // so the card reads "STPM"/"PISMP", not the raw code.
    expect(localiseParams({ declared_pathway: 'stpm', offer_pathway: 'pismp' }, t))
      .toEqual({ declared_pathway: 'Stpm', offer_pathway: 'Pismp' })
  })

  it('names the PISMP bidang/course instead of the generic programme', () => {
    // A resolved PISMP offer → the specific course name; otherwise the raw bidang.
    expect(localiseParams(
      { offer_pathway: 'pismp', programme: 'Program Ijazah (PISMP)', course_name: 'Bahasa Tamil Pendidikan Rendah (SJKT)' }, t,
    )).toMatchObject({ programme: 'Bahasa Tamil Pendidikan Rendah (SJKT)' })
    expect(localiseParams(
      { offer_pathway: 'pismp', programme: 'Program Ijazah (PISMP)', bidang: 'BAHASA INGGERIS' }, t,
    )).toMatchObject({ programme: 'BAHASA INGGERIS' })
  })

  it('handles null/undefined', () => {
    expect(localiseParams(undefined, t)).toEqual({})
    expect(localiseParams(null, t)).toEqual({})
  })
})

describe('profilePickerHref (TD-161 aliran hand-off)', () => {
  it('carries the inferred aliran as ?aliran so the picker pre-selects it', () => {
    expect(profilePickerHref({ params: { aliran_hint: 'sjkt' } })).toBe('/profile?aliran=sjkt#pathway')
  })
  it('falls back to bare /profile with no hint', () => {
    expect(profilePickerHref({ params: {} })).toBe('/profile#pathway')
    expect(profilePickerHref({ params: null } as never)).toBe('/profile#pathway')
  })
})

describe('needsOfficerEye (circuit-breaker escalation, Phase 4)', () => {
  it('true only when the flag is boolean-true', () => {
    expect(needsOfficerEye(item({ params: { needs_officer_eye: true } }))).toBe(true)
  })

  it('false for a normal open task (no flag)', () => {
    expect(needsOfficerEye(item())).toBe(false)
    expect(needsOfficerEye(item({ params: { attempts: 2 } }))).toBe(false)
  })

  it('false for a non-boolean or falsy value (never a truthy-string trap)', () => {
    // A JSON false round-trips as a boolean; a stray string must not read as escalated.
    expect(needsOfficerEye(item({ params: { needs_officer_eye: false } }))).toBe(false)
    expect(needsOfficerEye(item({ params: { needs_officer_eye: 'true' } }))).toBe(false)
  })
})

describe('countDigits (bank account-number floor, code-health S3 #9)', () => {
  it('counts digits across formatting', () => {
    expect(countDigits('1234567890')).toBe(10)
    expect(countDigits('12-3456 7890')).toBe(10)
  })
  it('flags a truncated OCR fragment (<5 digits) that the API would reject', () => {
    expect(countDigits('123')).toBe(3)
    expect(countDigits('12a4')).toBe(3)
    expect(countDigits('')).toBe(0)
  })
})

describe('clusterMemberOf (V6 income cluster coach key, audit #15)', () => {
  it('salary route: uses the per-person request tag from params', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'salary_slip', params: { household_member: 'father' } }),
      'salary', '',
    )).toBe('father')
  })
  it('STR route with no member tag: falls back to the declared earner', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'str', params: {} }),
      'str', 'mother',
    )).toBe('mother')
  })
  it('a params member wins over the STR earner', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'birth_certificate', params: { household_member: 'guardian' } }),
      'str', 'mother',
    )).toBe('guardian')
  })
  it('a non-cluster doc type is not a cluster task', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'results_slip', params: { household_member: 'father' } }),
      'salary', '',
    )).toBe('')
  })
  it('a non-doc kind is never a cluster task', () => {
    expect(clusterMemberOf(
      item({ kind: 'explanation', doc_type: 'str', params: { household_member: 'father' } }),
      'str', 'father',
    )).toBe('')
  })
  it('an unknown member value is rejected', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'epf', params: { household_member: 'cousin' } }),
      'salary', '',
    )).toBe('')
  })
  it('salary route with no member and no STR earner yields none', () => {
    expect(clusterMemberOf(
      item({ kind: 'doc', doc_type: 'salary_slip', params: {} }),
      'salary', 'father',
    )).toBe('')
  })
})

describe('latestDocFor (V6 reload-persistent coach, audit #15a)', () => {
  const doc = (id: number, doc_type: string, uploaded_at: string) =>
    ({ id, doc_type, uploaded_at }) as unknown as import('@/lib/api').ApplicantDocument
  it('returns the most recently uploaded doc of the type', () => {
    const docs = [doc(1, 'results_slip', '2026-07-01T00:00:00Z'), doc(2, 'results_slip', '2026-07-03T00:00:00Z')]
    expect(latestDocFor(docs, 'results_slip')?.id).toBe(2)
  })
  it('ignores other doc types', () => {
    const docs = [doc(1, 'ic', '2026-07-05T00:00:00Z'), doc(2, 'results_slip', '2026-07-01T00:00:00Z')]
    expect(latestDocFor(docs, 'results_slip')?.id).toBe(2)
  })
  it('returns null when nothing matches', () => {
    expect(latestDocFor([doc(1, 'ic', '2026-07-01T00:00:00Z')], 'offer_letter')).toBeNull()
  })
  it('TD-292: an exact uploaded_at tie goes to the greater id, whatever the list order', () => {
    const t = '2026-07-03T00:00:00Z'
    expect(latestDocFor([doc(7, 'results_slip', t), doc(8, 'results_slip', t)], 'results_slip')?.id).toBe(8)
    expect(latestDocFor([doc(8, 'results_slip', t), doc(7, 'results_slip', t)], 'results_slip')?.id).toBe(8)
  })
})

// Backend-emitter guard (lesson 674, sprint sup1): every system query code the backend can send must
// be a KNOWN_CODE, or its card renders a raw key. Reads the backend SOURCE read-only (no import).
describe('backend system query codes ⊆ KNOWN_CODES', () => {
  const dir = path.resolve(__dirname, '../../../../halatuju_api/apps/scholarship')
  const read = (f: string) => fs.readFileSync(path.join(dir, f), 'utf-8').split('\r\n').join('\n')
  const block = (src: string, name: string): string => {
    const m = src.match(new RegExp(String.raw`^${name} = \{[\s\S]*?^\}`, 'm'))
    if (!m) throw new Error(`${name} block not found`)
    return m[0]
  }
  const keys = (b: string) => [...b.matchAll(/^\s+'([a-z0-9_]+)':/gm)].map((m) => m[1])
  const vals = (b: string) => [...b.matchAll(/:\s*'([a-z0-9_]+)'/g)].map((m) => m[1])
  const consts = (src: string, names: string[]) =>
    names.map((n) => {
      const m = src.match(new RegExp(String.raw`^${n}\s*=\s*'([a-z0-9_]+)'`, 'm'))
      if (!m) throw new Error(`${n} not found`)
      return m[1]
    })

  // Income S1 step 0 moved the ask catalogue (CLARIFY_SPECS, DOC_SPECS, the _MEMBER_* maps) to check2_specs.py.
  const check2 = read('check2_specs.py')
  const emitted = new Set<string>([
    ...keys(block(read('resolution.py'), 'CODE_TO_TICKET')),
    ...keys(block(read('higher_results.py'), 'TICKETS')),
    ...keys(block(check2, 'CLARIFY_SPECS')),
    ...keys(block(check2, 'DOC_SPECS')),
    ...[...(read('check2_confirms.py').match(/^_PATHWAY_QUERY_KINDS = \{[^}]*\}/m)?.[0] ?? '').matchAll(/'([a-z_]+)':/g)].map((m) => m[1]),
    ...vals(block(check2, '_MEMBER_EPF_CODE')),
    ...vals(block(check2, '_MEMBER_PROOF_CODE')),
    ...vals(block(check2, '_MEMBER_PENSION_CODE')),
    ...consts(read('stpm_asks.py'), ['GRADES_CODE', 'KOKO_CODE']),
    ...consts(read('higher_owed.py'), ['ASK_CODE', 'DECLARE_ASK_CODE']),
    ...consts(read('resolution_postaward.py'), ['BANK_DETAILS_CODE', 'VIRCLE_CODE']),
    ...consts(read('high_utility_variant.py'), ['PLAIN', 'NOINCOME', 'STR']),
    ...consts(read('recent_letter.py'), ['CODE']),   // H3b: DOC_SPECS keys it by the constant
  ])
  // Per-member "STR needs this person's IC" codes are built by an f-string in check2_specs.
  for (const m of [...block(check2, '_MEMBER_PROOF_CODE').matchAll(/'([a-z]+)':\s*'/g)].map((x) => x[1])) {
    for (const k of ['missing', 'unreadable']) emitted.add(`${m}_ic_for_str_${k}`)
  }

  it('reads a believable number of codes (the extraction itself did not break)', () => {
    expect(emitted.size).toBeGreaterThan(80)
    expect(emitted.has('ic_missing')).toBe(true)
    expect(emitted.has('father_ic_for_str_missing')).toBe(true)
    expect(emitted.has('vircle_setup_pending')).toBe(true)
    expect(emitted.has('pathway_type_switch')).toBe(true)   // H3b: read from check2_confirms.py
  })

  it('every emitted code is a KNOWN_CODE', () => {
    const known = new Set(KNOWN_CODES as readonly string[])
    expect([...emitted].filter((c) => !known.has(c)).sort()).toEqual([])
  })
})

describe('titleSourceFor: unknown code with no prompt', () => {
  it('falls back to the generic i18n title instead of a blank card', () => {
    expect(titleSourceFor({ source: 'system', code: 'brand_new_code', prompt: '' })).toEqual({
      kind: 'i18n',
      titleKey: 'scholarship.actionCentre.generic.title',
      descKey: 'scholarship.actionCentre.generic.desc',
    })
  })

  it('still shows an officer prompt verbatim when there is one', () => {
    expect(titleSourceFor({ source: 'system', code: 'brand_new_code', prompt: 'Call us' }))
      .toEqual({ kind: 'raw', text: 'Call us' })
  })
})

describe('H5 sections, honest progress, why line', () => {
  const typed = (over: Partial<ResolutionItem> = {}) =>
    item({ id: 20, kind: 'explanation', doc_type: '', code: 'transport_cost_unknown', status: 'resolved', resolution_text: 'Bus fare', ...over })

  it('a typed answer is not a one-tap confirm', () => {
    expect(isTypedAnswer({ kind: 'explanation', resolution_text: 'x' })).toBe(true)
    expect(isTypedAnswer({ kind: 'clarify', resolution_text: 'x' })).toBe(true)
    expect(isTypedAnswer({ kind: 'confirm', resolution_text: 'confirmed' })).toBe(false)
    expect(isTypedAnswer({ kind: 'confirm', resolution_text: 'My new address' })).toBe(true)
    expect(isTypedAnswer({ kind: 'doc', resolution_text: '' })).toBe(false)
  })

  it('splits open into Needs you and a hold into Sent; resolved into Done or Sent', () => {
    const hold = item({ id: 2, params: { needs_officer_eye: true } })
    const secs = splitSections([item(), hold], [item({ id: 3, status: 'resolved' }), typed()])
    expect(secs.needs.map((i) => i.id)).toEqual([1])
    expect(secs.sent.map((e) => [e.item.id, e.kind])).toEqual([[2, 'officer'], [20, 'answer']])
    expect(secs.done.map((i) => i.id)).toEqual([3])
  })

  it('progress counts only checked items: a sent typed answer is not done yet', () => {
    expect(computeProgress([item()], [item({ id: 3, status: 'resolved' }), typed()]))
      .toEqual({ done: 1, total: 3, pct: 33 })
  })

  it('whyKeyFor names the document, else a generic line, and every key exists in en', () => {
    expect(whyKeyFor({ kind: 'doc', doc_type: 'ic' })).toBe('documentsTab.actionCentre.why.ic')
    expect(whyKeyFor({ kind: 'doc', doc_type: 'something_new' })).toBe('documentsTab.actionCentre.why.doc')
    expect(whyKeyFor({ kind: 'confirm', doc_type: '' })).toBe('documentsTab.actionCentre.why.confirm')
    expect(whyKeyFor({ kind: 'explanation', doc_type: '' })).toBe('documentsTab.actionCentre.why.answer')
    const why = (en as any).documentsTab.actionCentre.why as Record<string, string>
    for (const k of ['ic', 'results_slip', 'bank_statement', 'semester_result', 'doc', 'confirm', 'answer']) {
      expect(why[k]).toBeTruthy()
    }
  })
})

describe('Income S2: Important and Useful tiers', () => {
  const useful = (id: number, code: string, doc_type: string) =>
    item({ id, code, doc_type, source: 'check2', fact: 'income', weight: 'useful' })
  // The roadmap fixture: 2 Important + 5 Useful, served with the Useful ones first.
  const fixture = () => [
    useful(1, 'water_bill_recheck', 'water_bill'),
    useful(2, 'electricity_bill_recheck', 'electricity_bill'),
    item({ id: 3, code: 'father_income_proof_missing', doc_type: 'salary_slip', source: 'check2', weight: 'important' }),
    useful(4, 'father_epf_missing', 'epf'),
    useful(5, 'mother_epf_missing', 'epf'),
    item({ id: 6, kind: 'clarify', code: 'transport_cost_unknown', doc_type: '', source: 'check2', weight: 'important' }),
    useful(7, 'school_leaving_cert_missing', 'school_leaving_cert'),
  ]

  it('isUseful reads the served tier; a missing field is Important', () => {
    expect(isUseful({ weight: 'useful' })).toBe(true)
    expect(isUseful({ weight: 'important' })).toBe(false)
    expect(isUseful({})).toBe(false)
  })

  it('sorts by tier first, kind second: the 2 Important items lead', () => {
    // The Important clarify (6) now sits above every Useful document; Useful keep server order.
    expect(sortByWeight(fixture()).map((i) => i.id)).toEqual([3, 6, 1, 2, 4, 5, 7])
  })

  it('without a tier the old kind order holds (an older payload)', () => {
    const items = [item({ id: 1, kind: 'clarify', code: 'x' }), item({ id: 2, kind: 'doc' })]
    expect(sortByWeight(items).map((i) => i.id)).toEqual([2, 1])
  })

  it('splitSections puts Important in Needs you and Useful in its own group', () => {
    const secs = splitSections(fixture(), [])
    expect(secs.needs.map((i) => i.id)).toEqual([3, 6])
    expect(secs.useful.map((i) => i.id)).toEqual([1, 2, 4, 5, 7])
    expect(secs.sent).toEqual([])
    expect(secs.done).toEqual([])
  })

  it('a Useful item handed to a person still shows as Sent, not in the Useful group', () => {
    const hold = useful(8, 'water_bill_recheck', 'water_bill')
    hold.params = { needs_officer_eye: true }
    const secs = splitSections([hold], [])
    expect(secs.useful).toEqual([])
    expect(secs.sent.map((e) => [e.item.id, e.kind])).toEqual([[8, 'officer']])
  })

  it('a resolved Useful item still lands in Done', () => {
    const secs = splitSections([], [useful(9, 'father_epf_missing', 'epf')])
    expect(secs.done.map((i) => i.id)).toEqual([9])
  })

  it('progress is not lowered by unanswered Useful items', () => {
    // 2 Important open, 5 Useful open -> 0 of 2 (not 0 of 7).
    expect(computeProgress(fixture(), [])).toEqual({ done: 0, total: 2, pct: 0 })
    // The Important payslip done, the 5 Useful still open -> a full bar.
    const payslipDone = item({ id: 3, code: 'father_income_proof_missing', doc_type: 'salary_slip', status: 'resolved', weight: 'important' })
    expect(computeProgress(fixture().filter(isUseful), [payslipDone]))
      .toEqual({ done: 1, total: 1, pct: 100 })
  })

  it('answering a Useful item never raises the bar either', () => {
    const open = [item({ id: 1, weight: 'important' })]
    expect(computeProgress(open, [useful(2, 'water_bill_recheck', 'water_bill')]))
      .toEqual({ done: 0, total: 1, pct: 0 })
  })

  it('only Useful items open: nothing counts, the bar is full', () => {
    expect(computeProgress(fixture().filter(isUseful), [])).toEqual({ done: 0, total: 0, pct: 100 })
  })
})

// The staff case page sits on its first-load budget. It needs a ticket's words (`actionCentre`), never the
// student's task helpers (`actionCentreTasks`): an import or a re-export there brings back about 0.9 kB.
describe('the student-only helpers stay off the staff case page', () => {
  const src = path.resolve(__dirname, '../..')
  const importsTasks = (file: string) => /from\s+['"][^'"]*actionCentreTasks['"]/.test(fs.readFileSync(file, 'utf-8'))

  it('actionCentre.ts does not import or re-export them', () => {
    expect(importsTasks(path.join(src, 'lib/actionCentre.ts'))).toBe(false)
    expect(importsTasks(path.join(src, 'components/ActionCentre.tsx'))).toBe(true) // the pattern finds a real import
  })

  it('no file of the case page imports them', () => {
    const page = path.join(src, 'app/admin/scholarship/[id]')
    const files = (fs.readdirSync(page, { recursive: true }) as string[])
      .filter((f) => /\.tsx?$/.test(f) && !/\.test\.tsx?$/.test(f))
    expect(files.length).toBeGreaterThan(30)
    expect(files.filter((f) => importsTasks(path.join(page, f)))).toEqual([])
  })
})
