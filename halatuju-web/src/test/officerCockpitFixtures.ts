import type { AdminVerdictFact, AdminApplicantDocument } from '@/lib/admin-api'

/**
 * Shared fixtures for the officerCockpit*.test.ts files (TD-810 split of officerCockpit.test.ts).
 * Builders only: no test lives here. Every value is invented.
 */

export function fact(
  f: AdminVerdictFact['fact'],
  status: AdminVerdictFact['status'],
  evidenceCodes: string[] = [],
): AdminVerdictFact {
  return {
    fact: f,
    status,
    evidence: evidenceCodes.map((code) => ({ code, params: {} })),
    unresolved: [],
  }
}

export function doc(over: Partial<AdminApplicantDocument> = {}): AdminApplicantDocument {
  return {
    id: 1,
    doc_type: 'ic',
    original_filename: 'ic.pdf',
    content_type: 'application/pdf',
    size: 1024,
    verification_status: 'pending',
    download_url: null,
    vision_nric: '',
    vision_name: '',
    vision_address: '',
    vision_run_at: null,
    vision_error: '',
    vision_nric_verdict: '',
    vision_name_verdict: '',
    vision_name_match: '',
    vision_address_match: '',
    ...over,
  }
}

export const icCheck = (o: Partial<NonNullable<AdminApplicantDocument['income_ic_check']>>) =>
  ({ nric: '', name: '', address: '', member: '', name_status: 'pending', readable: false, ...o } as NonNullable<AdminApplicantDocument['income_ic_check']>)
export const strCheck = (o: Partial<NonNullable<AdminApplicantDocument['str_check']>>) =>
  ({ name: '', nric: '', status: '', year: '', amount: '', member: '', name_status: 'no_ref', nric_status: 'no_ref', current_status: 'current', ic_present: false, ...o } as NonNullable<AdminApplicantDocument['str_check']>)
// The real union, so a status the backend cannot send is a TYPE error here, not a silent pass.
export type StrStatus = NonNullable<AdminApplicantDocument['str_check']>['current_status']
export const acadCheck = (o: Partial<NonNullable<AdminApplicantDocument['academic_check']>>) =>
  ({ name: 'pending', subjects: 'pending', results: 'pending', candidate_name: '', exam: '', exam_year: '', missing: [], mismatched: [], uncertain: [], slip_count: 1, ...o } as NonNullable<AdminApplicantDocument['academic_check']>)
