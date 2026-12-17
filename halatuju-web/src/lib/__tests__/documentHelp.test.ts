import {
  shouldShowCoach, fallbackKeyFor, HELP_VERDICTS,
  helpSignal, readHelpCache, writeHelpCache, clusterDocsFor,
  clusterAnchorKey, clusterDocKey, type StorageLike, type CachedHelp,
} from '@/lib/documentHelp'
import type { ApplicantDocument } from '@/lib/api'
import en from '@/messages/en.json'
import ms from '@/messages/ms.json'
import ta from '@/messages/ta.json'

/** Map-backed fake of the small Storage surface the cache uses (node env, no DOM). */
function fakeStorage(): StorageLike & { map: Map<string, string> } {
  const map = new Map<string, string>()
  return { map, getItem: (k) => map.get(k) ?? null, setItem: (k, v) => { map.set(k, v) } }
}

// Minimal doc factory — only the fields shouldShowCoach reads.
function doc(over: Partial<ApplicantDocument> = {}): ApplicantDocument {
  return {
    id: 1, doc_type: 'salary_slip', original_filename: 'x', content_type: '', size: 0,
    verification_status: 'pending', uploaded_at: '', download_url: null,
    vision_nric: '', vision_name: '', vision_run_at: null, vision_error: '',
    vision_nric_verdict: '', vision_name_verdict: '',
    vision_name_match: '', vision_address_match: '',
    ...over,
  } as ApplicantDocument
}

describe('clusterDocsFor', () => {
  it('STR route: gathers the untagged earner docs (STR + IC + payslip)', () => {
    const docs = [
      doc({ id: 1, doc_type: 'str', household_member: '' }),
      doc({ id: 2, doc_type: 'parent_ic', household_member: '' }),
      doc({ id: 3, doc_type: 'salary_slip', household_member: '' }),
      doc({ id: 9, doc_type: 'ic', household_member: '' }),          // the student's own IC — not income
    ]
    expect(clusterDocsFor(docs, 'father', 'str').map((d) => d.id).sort()).toEqual([1, 2, 3])
  })

  it('STR route + mother: includes the untagged birth certificate', () => {
    const docs = [
      doc({ id: 1, doc_type: 'str', household_member: '' }),
      doc({ id: 2, doc_type: 'birth_certificate', household_member: '' }),
    ]
    expect(clusterDocsFor(docs, 'mother', 'str').map((d) => d.id).sort()).toEqual([1, 2])
  })

  it('salary route: only THIS member’s tagged docs + the untagged relationship doc', () => {
    const docs = [
      doc({ id: 1, doc_type: 'parent_ic', household_member: 'father' }),
      doc({ id: 2, doc_type: 'salary_slip', household_member: 'father' }),
      doc({ id: 3, doc_type: 'parent_ic', household_member: 'mother' }),   // a different member
      doc({ id: 4, doc_type: 'birth_certificate', household_member: '' }), // mother’s rel doc
    ]
    expect(clusterDocsFor(docs, 'father', 'salary').map((d) => d.id).sort()).toEqual([1, 2])
    expect(clusterDocsFor(docs, 'mother', 'salary').map((d) => d.id).sort()).toEqual([3, 4])
  })

  it('returns [] when nothing in the cluster is uploaded', () => {
    expect(clusterDocsFor([doc({ id: 9, doc_type: 'ic' })], 'father', 'str')).toEqual([])
  })
})

describe('clusterAnchorKey (the coach rides under the latest-uploaded cluster doc)', () => {
  it('STR route: returns the most recently uploaded cluster doc, not a later non-cluster one', () => {
    const docs = [
      doc({ id: 1, doc_type: 'str', household_member: '', uploaded_at: '2026-06-01T00:00:00Z' }),
      doc({ id: 2, doc_type: 'parent_ic', household_member: '', uploaded_at: '2026-06-03T00:00:00Z' }),
      doc({ id: 3, doc_type: 'water_bill', household_member: '', uploaded_at: '2026-06-09T00:00:00Z' }), // later, but NOT a cluster doc
    ]
    expect(clusterAnchorKey(docs, 'mother', 'str')).toBe(clusterDocKey('parent_ic', ''))
  })

  it('STR route + mother: moves to the birth certificate once it is the newest cluster upload', () => {
    const docs = [
      doc({ id: 2, doc_type: 'parent_ic', household_member: '', uploaded_at: '2026-06-03T00:00:00Z' }),
      doc({ id: 4, doc_type: 'birth_certificate', household_member: '', uploaded_at: '2026-06-05T00:00:00Z' }),
    ]
    expect(clusterAnchorKey(docs, 'mother', 'str')).toBe(clusterDocKey('birth_certificate', ''))
  })

  it('TD-292: an exact uploaded_at tie goes to the greater id, whatever the list order', () => {
    const t = '2026-06-04T00:00:00Z'
    const ic = doc({ id: 7, doc_type: 'parent_ic', household_member: 'father', uploaded_at: t })
    const slip = doc({ id: 8, doc_type: 'salary_slip', household_member: 'father', uploaded_at: t })
    expect(clusterAnchorKey([ic, slip], 'father', 'salary')).toBe(clusterDocKey('salary_slip', 'father'))
    expect(clusterAnchorKey([slip, ic], 'father', 'salary')).toBe(clusterDocKey('salary_slip', 'father'))
  })

  it('salary route: keys include the member tag', () => {
    const docs = [
      doc({ id: 1, doc_type: 'parent_ic', household_member: 'father', uploaded_at: '2026-06-02T00:00:00Z' }),
      doc({ id: 2, doc_type: 'salary_slip', household_member: 'father', uploaded_at: '2026-06-04T00:00:00Z' }),
    ]
    expect(clusterAnchorKey(docs, 'father', 'salary')).toBe(clusterDocKey('salary_slip', 'father'))
  })

  it('returns "" when the cluster is empty (nothing to anchor)', () => {
    expect(clusterAnchorKey([doc({ id: 9, doc_type: 'ic' })], 'father', 'str')).toBe('')
  })
})

describe('shouldShowCoach', () => {
  it('is false for an unchecked doc', () => {
    expect(shouldShowCoach(doc())).toBe(false)
  })

  it('is false for a good supporting verdict', () => {
    expect(shouldShowCoach(doc({ vision_fields: { student_verdict: 'ok' } }))).toBe(false)
  })

  it('is true for each non-good supporting verdict', () => {
    for (const v of ['name_mismatch', 'address_mismatch', 'wrong_doc', 'unreadable', 'review_manually'] as const) {
      expect(shouldShowCoach(doc({ vision_fields: { student_verdict: v } }))).toBe(true)
    }
  })

  it('is false for a clean IC (nric match), true for nric/name/unreadable problems', () => {
    const ran = { vision_run_at: '2026-05-31T00:00:00Z', doc_type: 'ic' }
    expect(shouldShowCoach(doc({ ...ran, vision_nric_verdict: 'match', vision_name_verdict: 'partial' }))).toBe(false)
    expect(shouldShowCoach(doc({ ...ran, vision_nric_verdict: 'mismatch' }))).toBe(true)
    expect(shouldShowCoach(doc({ ...ran, vision_nric_verdict: 'match', vision_name_verdict: 'mismatch' }))).toBe(true)
    expect(shouldShowCoach(doc({ ...ran, vision_nric_verdict: 'unreadable' }))).toBe(true)
  })

  it('ignores IC verdicts before Vision has run', () => {
    expect(shouldShowCoach(doc({ doc_type: 'ic', vision_nric_verdict: 'mismatch', vision_run_at: null }))).toBe(false)
  })

  it('shows the coach for a results slip that read uncertain, not for a clean one', () => {
    const slip = (results: string) =>
      doc({ doc_type: 'results_slip',
        academic_check: { name: 'match', subjects: 'match', results } } as Partial<ApplicantDocument>)
    expect(shouldShowCoach(slip('uncertain'))).toBe(true)   // a grade we couldn't be sure of
    expect(shouldShowCoach(slip('mismatch'))).toBe(true)
    expect(shouldShowCoach(slip('match'))).toBe(false)      // clean read → no coach (incl. a clean rotated slip)
  })

  it('falls back to deterministic presence checks when doc-assist did not run', () => {
    expect(shouldShowCoach(doc({ vision_name_match: 'not_found' }))).toBe(true)
    expect(shouldShowCoach(doc({ vision_name_match: 'found', vision_address_match: 'not_found' }))).toBe(true)
    expect(shouldShowCoach(doc({ vision_name_match: 'found' }))).toBe(false)
  })

  it('income IC anchors the cluster coach: shows iff cluster_status is non-empty', () => {
    const icDoc = (cluster_status: string) =>
      doc({ doc_type: 'parent_ic', vision_run_at: '2026-06-05T00:00:00Z',
        income_ic_check: { nric: '', name: 'X', address: '', member: 'father',
          name_status: 'match', readable: true, cluster_status } } as Partial<ApplicantDocument>)
    expect(shouldShowCoach(icDoc(''))).toBe(false)                         // consistent cluster → quiet
    expect(shouldShowCoach(icDoc('income_proof_person_mismatch'))).toBe(true)
    expect(shouldShowCoach(icDoc('income_relationship_mismatch'))).toBe(true)
  })

  it('shows the STR coach for every currency coach-state (V2 #16), not just stale/rejected', () => {
    const str = (current_status: string) =>
      doc({ doc_type: 'str', str_check: { current_status, ic_present: true } } as Partial<ApplicantDocument>)
    for (const s of ['wrong_type', 'unreadable', 'unconfirmed', 'stale', 'rejected']) {
      expect(shouldShowCoach(str(s))).toBe(true)
    }
    expect(shouldShowCoach(str('current'))).toBe(false)   // fine currency + IC present → quiet
  })

  it('income proof coaches ONLY when the member IC is missing (no second Gopal)', () => {
    const proof = (ic_present: boolean) =>
      doc({ doc_type: 'salary_slip',
        income_proof_check: { name: 'X', nric: '', points: [{ key: 'amount', value: '2500' }], member: 'father',
          name_status: 'match', nric_status: 'no_ref', ic_present } } as Partial<ApplicantDocument>)
    expect(shouldShowCoach(proof(false))).toBe(true)   // no IC yet → "add the IC" nudge
    expect(shouldShowCoach(proof(true))).toBe(false)   // IC present → the IC anchors the coach
  })

  it('#374: an unapproved informal slip is NOT coached with the IC present (bundle budget) — the checklist asks', () => {
    const form = (approval_missing: ('header' | 'approver')[]) =>
      doc({ doc_type: 'salary_slip',
        income_proof_check: { name: 'X', nric: '', points: [], member: 'father', name_status: 'match',
          nric_status: 'no_ref', ic_present: true, approval_missing } } as Partial<ApplicantDocument>)
    expect(shouldShowCoach(form(['approver']))).toBe(false)
  })
})

describe('fallbackKeyFor', () => {
  it('maps each known verdict to its namespaced key', () => {
    for (const v of HELP_VERDICTS) {
      expect(fallbackKeyFor(v)).toBe(`scholarship.docs.help.fallback.${v}`)
    }
  })

  it('defaults unknown/undefined to the generic warm copy', () => {
    expect(fallbackKeyFor(undefined)).toBe('scholarship.docs.help.fallback.generic')
    expect(fallbackKeyFor('weird')).toBe('scholarship.docs.help.fallback.generic')
  })
})

describe('helpSignal + advice cache (Gopal sticks, only re-fires after a re-upload)', () => {
  const aiHelp: CachedHelp = { source: 'ai', message: 'Try a clearer photo.', verdict: 'nric_mismatch' }

  it('signal changes only when verdict-relevant state changes', () => {
    const base = doc({ vision_run_at: 't1', vision_name_match: 'not_found' })
    expect(helpSignal(base)).toBe(helpSignal(doc({ vision_run_at: 't1', vision_name_match: 'not_found' })))
    // a re-upload (new vision_run_at) changes the signal → cache miss → Gopal re-fires
    expect(helpSignal(base)).not.toBe(helpSignal(doc({ vision_run_at: 't2', vision_name_match: 'not_found' })))
  })

  it('round-trips cached advice for the same signal (reload reuses it, no re-fetch)', () => {
    const s = fakeStorage()
    writeHelpCache(7, 'sig-A', aiHelp, s)
    expect(readHelpCache(7, 'sig-A', s)).toEqual(aiHelp)
  })

  it('misses on a different signal (a re-upload) and a different doc', () => {
    const s = fakeStorage()
    writeHelpCache(7, 'sig-A', aiHelp, s)
    expect(readHelpCache(7, 'sig-B', s)).toBeNull()   // signal changed → re-fire
    expect(readHelpCache(8, 'sig-A', s)).toBeNull()   // different document
  })

  it('is safe when storage is unavailable (SSR / disabled)', () => {
    expect(readHelpCache(7, 'sig-A', null)).toBeNull()
    expect(() => writeHelpCache(7, 'sig-A', aiHelp, null)).not.toThrow()
  })

  it('ignores corrupt / bad-shaped cache entries', () => {
    const s = fakeStorage()
    s.map.set('halatuju_doc_help_7_sig-A', '{not json')
    expect(readHelpCache(7, 'sig-A', s)).toBeNull()
    s.map.set('halatuju_doc_help_7_sig-B', JSON.stringify({ source: 'bogus' }))
    expect(readHelpCache(7, 'sig-B', s)).toBeNull()
  })
})

describe('request #87: bc_not_own', () => {
  const fb = (m: unknown) =>
    (m as { scholarship: { docs: { help: { fallback: Record<string, string> } } } })
      .scholarship.docs.help.fallback.bc_not_own
  it('is a coach verdict with fallback copy in en, ms and ta', () => {
    expect(HELP_VERDICTS).toContain('bc_not_own')
    for (const m of [en, ms, ta]) expect(fb(m)).toBeTruthy()
  })
  it('gives one action: the student\'s OWN birth certificate, no "or"', () => {
    expect(fb(en)).toMatch(/YOUR birth certificate, the one that names you as the child/)
    expect(fb(en)).not.toMatch(/\bor\b/)
    expect(fb(ms)).not.toMatch(/\batau\b/)
    expect(fb(ta)).not.toMatch(/அல்லது/)
  })
})

describe('TD-1457: declaration_signer_missing', () => {
  const fb = (m: unknown) =>
    (m as { scholarship: { docs: { help: { fallback: Record<string, string> } } } })
      .scholarship.docs.help.fallback.declaration_signer_missing
  it('is a coach verdict with fallback copy in en, ms and ta', () => {
    expect(HELP_VERDICTS).toContain('declaration_signer_missing')
    expect(fallbackKeyFor('declaration_signer_missing')).toBe('scholarship.docs.help.fallback.declaration_signer_missing')
    for (const m of [en, ms, ta]) expect(fb(m)).toBeTruthy()
  })
  it('asks for the signer\'s name or IC number, never a clearer photo', () => {
    expect(fb(en)).toMatch(/signer's name or IC number/)
    expect(fb(en)).not.toMatch(/blurr|clearer/i)
  })
})
