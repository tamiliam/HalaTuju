/**
 * The officer cockpit's fixture — Layer 1 F7c.
 *
 * ⚠ WHY THIS FILE EXISTS. `admin/scholarship/[id]` is the biggest surface in the product (3,500
 * lines, 537 colour utilities) and it is the ONLY one repainted in this arc that nobody has ever
 * looked at. F5 converted it; F7 cannot honestly claim "every surface reviewed in both modes"
 * until it can be mounted. The sandbox forbids a hand-written approximation — so this is the real
 * page, mounted against real-shaped data, and the only concession made to it is the optional
 * `applicationId` prop that stands in for the route param.
 *
 * ⚠ NOBODY HERE IS A PERSON. Invented names, an invented school, an invented IC that is not a
 * valid checksum, and figures chosen to exercise the cards rather than to describe anybody.
 *
 * ⚠ THE STATE IS CHOSEN TO LIGHT UP THE MOST CARDS AT ONCE, which is the opposite of what a unit
 * test wants and exactly what a design surface needs: assigned, interviewed, one open resolution
 * item, one amber verdict fact, a scheduled interview, a part-verified document set. A case at
 * `submitted` would render a third of the screen and prove nothing about the rest.
 *
 * Two things are deliberately NULL and neither is an oversight:
 *   `sponsor_profile` — a case only has one after award, and it is its own surface's job.
 *   `bursary_agreement` — dark behind its own flag, so the panel does not render anyway.
 */
import { FAKE_NRIC } from './scholarship'
import type {
  AdminScholarshipDetail,
  AdminInterviewSession,
  VerdictCaseSummary,
} from '@/lib/admin-api'

const T = (days: number) =>
  new Date(Date.now() - days * 86_400_000).toISOString()

export const sandboxCockpitApplication: AdminScholarshipDetail = {
  id: 1,
  name: 'Nurul Aina binti Contoh',
  school: 'SMK Bandar Contoh',
  nric: FAKE_NRIC,
  nric_verified: true,
  // The common case a reviewer sees. (The masked FAKE_NRIC has no real code; the server would
  // call it unreadable — the sandbox shows the usual line instead.)
  birth_state: { kind: 'state', state: 'selangor', code: '10', label: 'Born in: Selangor (IC code 10)',
                 meets_rule: null, warning: '' },
  mentoring_candidate: false,
  verified_at: T(9),
  verified_by: 'reviewer@sandbox.invalid',
  verify_checklist: { identity: true, academic: true, income: true, pathway: false },
  profile_id: 'sandbox-profile-1',
  declaration_name: 'NURUL AINA BINTI CONTOH',
  qualification: 'SPM',
  spm_a_count: 7,
  merit_score: 91.4,
  stpm_pngk: null,
  household_income: 2450,
  household_size: 6,
  receives_str: true,
  income_route: 'str',
  income_earner: 'father',
  income_working_members: ['father'],
  receives_jkm: false,
  intended_pathway: 'matric',
  intends_tertiary_2026: true,
  aspirations: 'I would like to become a chemical engineer and work on water treatment at home.',
  plans: 'Matriculation first, then a degree at a public university.',
  fears: 'That the cost of moving away will fall on my father alone.',
  justification: 'My results are strong and the fees are the only thing standing in the way.',
  address: 'No 12, Jalan Contoh 3, Taman Sandbox',
  postal_code: '43000',
  city: 'Kajang',
  preferred_state: 'Selangor',
  contact_phone: '0123456789',
  contact_email: 'aina@sandbox.invalid',
  notify_email: 'aina@sandbox.invalid',
  verified_email: 'aina@sandbox.invalid',
  preferred_call_language: 'ms',
  referral_source: 'school',
  source: { id: 4, code: 'smk-contoh', name: 'SMK Bandar Contoh' },
  witness_org: null,
  guardians: [
    { name: 'Encik Contoh bin Sandbox', phone: '0198887777', relationship: 'father' },
    { name: 'Puan Contoh binti Fixture', phone: '0198886666', relationship: 'mother' },
  ],
  muet_band: null,
  coq_score: 6.5,
  grades: { bm: 'A', eng: 'A-', math: 'A+', addmath: 'A', phy: 'A', chem: 'A+', bio: 'B+' },
  stpm_grades: {},
  spm_prereq_grades: { math: 'A+', chem: 'A+' },
  first_in_family: true,
  parents_occupation: 'Lorry driver; homemaker',
  siblings_studying_count: 3,
  siblings_in_school: 2,
  siblings_in_tertiary: 1,
  family_context: 'Six of us at home. My eldest brother is in his second year at a polytechnic.',
  daily_life: 'I take the bus at 6am and study at the school library until it closes.',
  consent_to_contact: true,
  declared_at: T(12),
  pathway_certainty: 'sure',
  chosen_pathway: 'matric',
  chosen_programme: { id: 'matric-sains', name: 'Matrikulasi Sains' },
  chosen_programme_display: { title: 'Matrikulasi', stream: 'Sains' },
  pre_u_track: 'matric',
  // Served by the api (TD-280). 'matric' is a PATHWAY code, not a track code, so the server
  // resolves no label for it — exactly as the browser's own lookup used to resolve none.
  pre_u_track_label: null,
  pre_u_institution: 'Kolej Matrikulasi Selangor',
  uncertainty_reasons: [],
  uncertainty_note: '',
  pathways_considered: ['matric', 'stpm'],
  top_choices: [
    { rank: 1, course_id: 'um-001', course_name: 'Kejuruteraan Kimia', institution: 'Universiti Malaya' },
    { rank: 2, course_id: 'utm-001', course_name: 'Kejuruteraan Awam', institution: 'Universiti Teknologi Malaysia' },
  ],
  upu_status: 'applied',
  field_of_study: 'engineering',
  other_scholarships: ['jpa'],
  other_scholarships_text: 'Applied, still waiting.',
  help_university: 'Fees and hostel.',
  help_scholarship: 'Someone to check my UPU choices.',
  anything_else: '',
  status: 'interviewed',
  // POST-AWARD-CUT: served per viewer (`may_write_case`); the sandbox officer may act on this case.
  can_write: true,
  can_cancel_decline: true,
  can_tranche: true,
  bucket: 'shortlisted',
  shortlist_reason: 'Strong results, income well inside B40.',
  rejection_category: '',
  rejected_at: null,
  rejected_by: '',
  rejection_comments: '',
  reporting_date: null,
  closure_reason: '',
  pending_rejection_category: '',
  decline_due_at: null,
  award_due_at: null,
  submitted_at: T(12),
  funding_need: {
    categories: ['fees', 'living', 'transport'],
    funding_note: 'Hostel deposit is due before the semester starts.',
    programme_months: 12,
  },
  anomalies: [
    { code: 'utility_high_vs_income', params: { utility: 380, percent: 16 } },
  ],
  interview_agenda: [
    { code: 'utility_high_vs_income', kind: 'anomaly', params: { utility: 380, percent: 16 } },
    { code: 'household_size_confirm', kind: 'open_query', params: { described: 6 } },
    { code: 'motivation', kind: 'motivation', params: {} },
  ],
  verdict: [
    // #90 P2d1: Identity, Academic and Pathway carry their card band, points and waiting flag.
    { fact: 'identity', status: 'verified', evidence: [{ code: 'ic_name_match', params: {} }], unresolved: [], band: 'certain', points: 0, waiting: false },
    { fact: 'academic', status: 'verified', evidence: [{ code: 'slip_read', params: { aCount: 7 } }], unresolved: [], band: 'certain', points: 0, waiting: false },
    {
      fact: 'income',
      status: 'review',
      evidence: [{ code: 'str_approved', params: {} }],
      unresolved: [{ code: 'payslip_stale', params: { months: 5 } }],
    },
    {
      fact: 'pathway',
      status: 'gap',
      evidence: [{ code: 'pathway_declared', params: { pathway: 'Bachelor of Chemical Engineering — Universiti Malaya' } }],
      unresolved: [{ code: 'offer_letter_missing', params: {} }],
      band: 'unverifiable',
      points: 18,
      waiting: false,
    },
  ],
  submission_review: {
    ledger: [
      { claim: 'household_income', value: 'RM 2,450', source: 'STR approval', verification: 'verified' },
      { claim: 'household_size', value: '6', source: 'Student', verification: 'reported' },
      { claim: 'first_in_family', value: 'Yes', source: 'Student', verification: 'student_words' },
      { claim: 'offer_letter', value: 'Not yet', source: '—', verification: 'unverified' },
    ],
    completeness: [{ code: 'offer_letter_missing' }],
    consistency: [{ code: 'utility_high_vs_income', params: { utility: 380, percent: 16 } }],
  },
  query_sla: {
    deadline: T(-2),
    lapsed: false,
    open_count: 1,
    days_left: 2,
    ready_for_assignment: true,
    proceeding_with_open_queries: false,
    clarify_overflow: 0,
  },
  funding_estimate: {
    pathway: 'matric',
    known: true,
    monthly: 420,
    months: 12,
    total: 5040,
    variable: false,
    practical: true,
  },
  interview_gaps: [
    {
      code: 'income_stability',
      question: 'How steady has your father’s work been over the last year?',
      why: 'The payslip is five months old, so the current figure is unverified.',
    },
  ],
  interview_gaps_run_at: T(4),
  household_check: {
    income: { documented_total: 2450, all_known: true, genuine: true, stated: 2450, matches: true },
    size: { described: 6, stated: 6, accounted: true, overcount: false, confirmed: false },
  },
  documents: [
    {
      id: 11,
      doc_type: 'ic',
      original_filename: 'mykad-front.jpg',
      content_type: 'image/jpeg',
      size: 482_133,
      verification_status: 'verified',
      download_url: null,
      vision_nric: FAKE_NRIC,
      vision_name: 'NURUL AINA BINTI CONTOH',
      vision_address: 'NO 12 JALAN CONTOH 3 TAMAN SANDBOX 43000 KAJANG',
      vision_run_at: T(11),
      vision_error: '',
      vision_nric_verdict: 'match',
      vision_name_verdict: 'match',
      vision_name_match: 'found',
      vision_address_match: 'found',
      authenticity: { status: 'genuine', reason: 'Security features present.', doc_seen: 'MyKad' },
    },
    {
      id: 12,
      doc_type: 'payslip',
      household_member: 'father',
      resolved_member: 'father',
      original_filename: 'payslip-april.pdf',
      content_type: 'application/pdf',
      size: 91_004,
      verification_status: 'review',
      download_url: null,
      vision_nric: '',
      vision_name: '',
      vision_address: '',
      vision_run_at: T(11),
      vision_error: '',
      vision_nric_verdict: '',
      vision_name_verdict: '',
      vision_name_match: '',
      vision_address_match: '',
      authenticity: { status: 'likely_genuine', reason: 'Employer letterhead readable.' },
    },
    {
      id: 13,
      doc_type: 'spm_result',
      original_filename: 'spm-slip.pdf',
      content_type: 'application/pdf',
      size: 210_887,
      verification_status: 'verified',
      download_url: null,
      vision_nric: '',
      vision_name: 'NURUL AINA BINTI CONTOH',
      vision_address: '',
      vision_run_at: T(11),
      vision_error: '',
      vision_nric_verdict: '',
      vision_name_verdict: 'match',
      vision_name_match: 'found',
      vision_address_match: '',
    },
  ],
  referees: [
    {
      id: 3,
      name: 'Cikgu Rahmah',
      role: 'Class teacher',
      relationship: 'teacher',
      phone: '0135554444',
      email: 'rahmah@sandbox.invalid',
    },
  ],
  consents: [
    {
      id: 5,
      consent_type: 'guardian',
      version: '2026-06-01',
      granted_by: 'guardian',
      guardian_name: 'Encik Contoh bin Sandbox',
      guardian_relationship: 'father',
      is_active: true,
      granted_at: T(12),
    },
  ],
  sponsor_profile: null,
  profile_completed_at: T(12),
  completeness: {
    quiz_done: true,
    details_done: true,
    funding_done: true,
    documents_done: false,
    consent_done: true,
    address_done: true,
    guardian_docs_done: true,
    family_done: true,
    complete: false,
  },
  consent_blockers: [],
  // #90 P2d1: the served bands and the one row under the tiles (the Pathway card, no offer letter).
  // The case is submitted, so nothing new blocks: the row says what would make it Certain.
  ai_fact_bands: { identity: 'certain', academic: 'certain', income: 'probable', pathway: 'unverifiable' },
  ai_card_notes: [
    {
      card: 'pathway', band: 'unverifiable', points: 18, waiting: false, blocks: false, blockCode: null,
      found: [{ doc: 'offer_letter', track: 'offer', chip: null, state: 'missing', reason: '', points: 18 }],
      rules: [], kind: 'toCertain', needed: [{ doc: 'offer_letter', action: 'upload' }],
    },
  ],
  nudge: { applicable: false, sent_at: null, available: false, available_at: null },
  interview_session: null,     // set by `sandboxCockpitInterview` through the endpoint
  assigned_to_id: 7,
  assigned_to_name: 'Balan Reviewer',
  assigned_at: T(6),
  info_request_note: '',
  info_requested_at: null,
  ai_verdict_snapshot: [
    { fact: 'identity', status: 'verified', evidence: [], unresolved: [] },
    { fact: 'academic', status: 'verified', evidence: [], unresolved: [] },
    { fact: 'income', status: 'review', evidence: [], unresolved: [] },
    { fact: 'pathway', status: 'gap', evidence: [], unresolved: [] },
  ],
  officer_verdict: {},
  // LL2b: as the server serves it while no verdict is recorded (nothing in doubt, never checked by the QC).
  second_look: { in_doubt: [], answers: null },
  verdict_reason: '',
  verdict_decided_by: '',
  verdict_decided_at: null,
  recommended_by: '',
  verified_by_name: 'Balan Reviewer',
  verdict_decided_by_name: '',
  recommended_by_name: '',
  rejected_by_name: '',
  resolution_items: [
    {
      id: 21,
      fact: 'income',
      code: 'payslip_stale',
      params: { months: 5 },
      prompt: 'Ask for a payslip from the last three months.',
      kind: 'doc',
      doc_type: 'payslip',
      status: 'open',
      source: 'system',
      resolution_text: '',
      created_at: T(5),
      resolved_at: null,
    },
  ],
  award_amount: null,
  proposed_award_amount: '2000.00',
  award_disqualifier: null,
  interview_schedule: {
    enabled: true,
    status: 'booked',
    start: T(-3),
    meeting_url: 'https://meet.sandbox.invalid/sandbox',
    meeting_provider: 'meet',
    booked_slot_id: 31,
    slots: [],
    reschedule_cutoff_hours: 24,
    // The booking grid as the server serves it (Org Config Sprint D) — the sandbox tenant
    // deliberately runs a NON-default window so the picker's served path is what is on show.
    slot_window_start_min: 9 * 60,
    slot_window_end_min: 18 * 60,
    slot_step_min: 30,
    slot_min_lead_hours: 24,
    interview_duration_min: 30,
  },
  decision_reopened_at: null,
  decision_reopen_reason: '',
  last_decision_reopen: null,
  assigned_to_corrections: 0,
  bursary_agreement_enabled: false,
  bursary_agreement: null,
  disbursements: [],
  maintenance_substate: 'on_track',
  closed_at: null,
  closed_by: '',
  recommended_at: null,
  awarded_at: null,
  active_at: null,
  maintenance_at: null,
}

/** A SUBMITTED interview, so the findings card renders filled rather than as an empty form. */
export const sandboxCockpitInterview: AdminInterviewSession = {
  id: 41,
  status: 'submitted',
  findings: {
    utility_high_vs_income: {
      verdict: 'resolved',
      rationale: 'The bill covers the family stall downstairs as well; the mother showed the meter split.',
    },
    motivation: { verdict: 'strong', rationale: 'Clear about why chemical engineering, not vague.' },
  },
  rubric: { motivation: 4, clarity: 4, resilience: 5, fit: 4 },
  overall_note: 'Recommend. The only gap is documentary, not about the student.',
  interviewer_name: 'Balan Reviewer',
  started_at: T(3),
  submitted_at: T(3),
  updated_at: T(3),
}

/** Check 2's briefing. Its own card, and one of F5's four judgement calls (INFO, not a category). */
export const sandboxCockpitCaseSummary: VerdictCaseSummary = {
  // `enabled` is the flag the card reads FIRST — false renders nothing at all, which would have
  // hidden one of F5's four judgement calls from the very review this surface exists for.
  enabled: true,
  summary: 'Results are strong and the income evidence is inside B40 on an approved STR. '
    + 'The single open item is a payslip older than three months.',
  cached: true,
  model: 'sandbox',
}
