/**
 * Synthetic application data for the sandbox.
 *
 * ⚠ THESE ARE TYPED AGAINST THE REAL INTERFACES ON PURPOSE. A JSON fixture would rot silently the
 * first time a payload changed, and the sandbox would keep showing a screen that no longer exists —
 * which is worse than having no sandbox, because a designer would approve it. Typed, `tsc` breaks
 * the moment the contract moves, and whoever changed the payload fixes the fixture in the same
 * commit. The compiler IS the anti-drift mechanism.
 *
 * ⚠ NOTHING HERE MAY RESEMBLE A REAL PERSON. `sandbox-safety.test.ts` enforces it mechanically:
 * no NRIC-shaped digits, every email on a `.invalid` domain, and no name from the live roster.
 * Identity numbers render as `XXXXXX-XX-XXXX` rather than plausible digits — a designer seeing
 * that knows instantly it is not somebody's real card, and no screenshot of this can ever be
 * mistaken for a leak. The names use *contoh* / *teladan* ("example", "model") for the same
 * reason: they lay out like real Malaysian names and read as obviously synthetic to anyone who
 * speaks the language.
 */
import type {
  ApplicantDocument,
  ApplicationCompleteness,
  ApplicationRequirements,
  ConsentStatus,
  FundingNeed,
  ResolutionItem,
  ScholarshipApplication,
} from '@/lib/api'
import type { ProgrammeConfigItem, ProgrammeConfiguration } from '@/lib/admin-api'

/** Renders in place of any identity number. Deliberately not digit-shaped. */
export const FAKE_NRIC = 'XXXXXX-XX-XXXX'

const completeness: ApplicationCompleteness = {
  quiz_done: true,
  details_done: true,
  funding_done: true,
  documents_done: false,
  consent_done: true,
  address_done: true,
  family_done: true,
  complete: false,
}

/**
 * What BrightPath asks for today — the platform defaults, resolved server-side.
 *
 * ⚠ Kept in the SAME ORDER and shape the API returns (sorted lists), so a designer is looking at
 * a real payload rather than a tidied one. `income_proof` is the aggregate switch over the whole
 * household-income route, not a card.
 */
const fullRequirements: ApplicationRequirements = {
  documents: {
    required: ['ic', 'income_proof', 'offer_letter', 'results_slip'],
    optional: ['electricity_bill', 'photo', 'school_leaving_cert', 'statement_of_intent',
               'water_bill'],
  },
  // Sprint 4: the questions block, seeded defaults — every programme today.
  questions: {
    required: ['address', 'aspirations', 'consent', 'daily_life', 'family_roster', 'fears',
               'funding', 'plans'],
    optional: ['anything_else', 'justification'],
  },
}

/** A leaner programme: identity and results only, no means test, one optional extra —
 *  and a slimmer set of questions: two narrative questions off, the funding questions off
 *  (so the wizard's Funding step disappears entirely — the collapse case a designer must see). */
const leanRequirements: ApplicationRequirements = {
  documents: {
    required: ['ic', 'results_slip'],
    optional: ['statement_of_intent'],
  },
  questions: {
    required: ['address', 'aspirations', 'consent', 'family_roster', 'plans'],
    optional: ['anything_else'],
  },
}

const fundingNeed: FundingNeed = {
  categories: ['tuition', 'transport', 'living'],
  funding_note: 'Yuran pengajian dan pengangkutan harian ke kampus.',
  programme_months: 36,
}

/**
 * One application, mid-flight: submitted, consent given, documents still outstanding. That state
 * is chosen deliberately — a completed application renders every card in its resting state and
 * shows a designer nothing about the screens people actually sit in.
 */
export const sandboxApplication: ScholarshipApplication = {
  id: 1001,
  cohort_code: 'sandbox-2026',
  cohort_name: 'Sandbox Intake 2026',
  profile_id: 'sandbox-profile-0001',
  exam_type: 'spm',
  spm_a_count: 6,
  stpm_pngk: null,
  household_income: 2400,
  household_size: 6,
  receives_str: true,
  receives_jkm: false,
  intended_pathway: 'diploma',
  intends_tertiary_2026: true,
  consent_to_contact: true,
  status: 'submitted',
  bucket: 'shortlist',
  support_paused: false,
  in_maintenance: false,
  has_file: false,
  can_record_results: false,
  closure_reason: '',
  acknowledged_at: '2026-02-02T09:00:00Z',
  submitted_at: '2026-02-01T08:30:00Z',
  updated_at: '2026-02-10T11:15:00Z',
  profile_completed_at: '2026-02-01T08:30:00Z',
  info_request_note: '',
  info_requested_at: null,

  aspirations: 'Saya ingin menjadi jurutera awam dan membantu membina kemudahan air bersih di kampung saya.',
  plans: 'Menyambung diploma kejuruteraan awam, kemudian bekerja sambil menyambung ijazah.',
  fears: 'Saya bimbang kos pengangkutan ke kampus setiap hari melebihi kemampuan keluarga.',
  justification: 'Pendapatan keluarga bergantung pada kerja harian bapa yang tidak menentu.',

  first_in_family: true,
  parents_occupation: 'Buruh binaan; suri rumah',
  siblings_studying_count: 2,
  family_context: 'Enam orang dalam satu rumah sewa dua bilik.',
  daily_life: 'Saya membantu ibu menjaga adik selepas sekolah sebelum mengulang kaji pada waktu malam.',

  father_name: 'Ahmad bin Contoh',
  father_occupation: 'construction_worker',
  father_occupation_other: '',
  mother_name: 'Siti binti Teladan',
  mother_occupation: 'homemaker',
  mother_occupation_other: '',
  other_family_members: [
    { role: 'brother', occupation: 'student' },
    { role: 'sister', occupation: 'student' },
  ],

  income_route: 'str',
  income_earner: 'father',
  income_working_members: ['father'],
  siblings_in_school: 2,
  siblings_in_tertiary: 0,

  address: 'No. 12, Jalan Contoh 3, Taman Teladan',
  postal_code: '43000',
  city: 'Kajang',
  preferred_state: 'Selangor',

  funding_need: fundingNeed,
  completeness,
  requirements: fullRequirements,
  notify_email: 'aisyah@sandbox.invalid',
  contact_phone: '+60000000000',
  form_data: {},
}

/**
 * The SAME application as configured by a leaner programme — no means test, no offer letter, and
 * the extras trimmed to one.
 *
 * This exists so the sandbox can show both ends of Layer 0 side by side. A designer looking only
 * at the full form would style a page that half our tenants never render, and the reviewer of a
 * configuration sprint would have nothing to check the "less" case against except a passing test.
 *
 * Only `requirements` differs from `sandboxApplication` — spread, not retyped, so the two can
 * never drift into being two different students.
 */
export const sandboxApplicationLeanProgramme: ScholarshipApplication = {
  ...sandboxApplication,
  id: 1002,
  cohort_name: 'Sandbox Intake 2026 — lean programme',
  requirements: leanRequirements,
}

/**
 * Documents in mixed states — uploaded and verified, uploaded and pending, and outright missing —
 * because a designer needs to see the empty card, the busy card and the settled card side by side.
 * `authenticity` is populated on the IC only; that is how the real payload behaves.
 */
export const sandboxDocuments: ApplicantDocument[] = [
  {
    id: 5001,
    doc_type: 'ic',
    household_member: '',
    original_filename: 'kad-pengenalan.jpg',
    content_type: 'image/jpeg',
    size: 842_113,
    verification_status: 'verified',
    uploaded_at: '2026-02-01T09:05:00Z',
    download_url: null,
    vision_nric: FAKE_NRIC,
    vision_name: 'AISYAH BINTI CONTOH',
    vision_address: 'NO. 12, JALAN CONTOH 3, TAMAN TELADAN',
    vision_run_at: '2026-02-01T09:06:00Z',
    vision_error: '',
    vision_nric_verdict: 'match',
    vision_name_verdict: 'match',
    authenticity: { status: 'genuine', reason: 'Full card visible, both sides legible.' },
    vision_name_match: 'found',
    vision_address_match: 'found',
  },
  {
    id: 5002,
    doc_type: 'results_slip',
    household_member: '',
    original_filename: 'keputusan-spm.pdf',
    content_type: 'application/pdf',
    size: 331_902,
    verification_status: 'pending',
    uploaded_at: '2026-02-03T14:40:00Z',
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
  },
  {
    id: 5003,
    doc_type: 'str',
    household_member: 'father',
    original_filename: 'str-kelulusan.pdf',
    content_type: 'application/pdf',
    size: 118_440,
    verification_status: 'verified',
    uploaded_at: '2026-02-04T10:12:00Z',
    download_url: null,
    vision_nric: '',
    vision_name: 'AHMAD BIN CONTOH',
    vision_address: '',
    vision_run_at: '2026-02-04T10:13:00Z',
    vision_error: '',
    vision_nric_verdict: '',
    vision_name_verdict: 'match',
    authenticity: { status: 'genuine', reason: 'Approval status visible.' },
    vision_name_match: 'found',
    vision_address_match: '',
  },
]

export const sandboxConsent: ConsentStatus = {
  is_minor: false,
  consent_version: 'v3',
  consents: [
    {
      id: 7001,
      consent_type: 'data_processing',
      version: 'v3',
      granted_by: 'self',
      guardian_name: '',
      guardian_relationship: '',
      guardian_nric: '',
      is_active: true,
      granted_at: '2026-02-01T08:29:00Z',
    },
  ],
  student_name: 'Aisyah binti Contoh',
  student_nric: FAKE_NRIC,
  student_gender: 'female',
  parent_ic_vision_nric: '',
  parent_ic_vision_name: '',
  // Empty = consent is ready to give. The blocked state is worth seeing too, so the
  // Documents surface swaps this for `blockedConsent` below.
  blockers: [],
}

/** The same consent state with work outstanding — the checklist a student actually meets first. */
export const sandboxConsentBlocked: ConsentStatus = {
  ...sandboxConsent,
  // Request #90 P2d2: a red Academic card blocks through its card code, and reads its note row.
  blockers: ['academic_unverifiable', 'income_proof_missing'],
  card_notes: [{
    card: 'academic', band: 'unverifiable', points: 60, waiting: false, blocks: true,
    blockCode: 'academic_unverifiable', rules: [], kind: 'needed',
    found: [{ doc: 'results_slip', track: 'spm_slip', chip: null, state: 'missing', reason: '', points: 60 }],
    needed: [{ doc: 'results_slip', action: 'upload' }],
  }],
}

// ── The apply form's "My Results" step (BrightPath request #14) ──────────────────────────────
//
// The step DISPLAYS results; it never collects them. Which of its two states a student lands in
// is decided by `profileAcademicSummary`, and that reads ONLY where the declared exam points:
//
//     hasData = examType === 'stpm' ? stpmCgpa != null : (grades && keys > 0)
//
// So the three profiles below are not three designs. They are the same screen answering the same
// question about three students, and the third is the one worth looking at.

/** Sat SPM, results on file. The ordinary case: a count of A's, and an offer to correct them. */
export const sandboxProfileSpm = {
  name: 'Nurul Contoh binti Teladan',
  school: 'SMK Contoh',
  exam_type: 'spm' as const,
  gender: 'female' as const,
  nationality: 'malaysian' as const,
  grades: {
    bm: 'A', eng: 'A+', math: 'A', hist: 'A-', moral: 'A',
    sci: 'A+', b_tamil: 'A', ekonomi: 'B+', poa: 'B', lit_tamil: 'A+',
  },
  coq_score: 7.15,
  stpm_grades: {},
  preferred_state: 'Selangor',
}

/** Sat STPM, CGPA on file. The other ordinary case — the step shows the PNGK instead. */
export const sandboxProfileStpm = {
  ...sandboxProfileSpm,
  name: 'Aiman Contoh bin Teladan',
  gender: 'male' as const,
  exam_type: 'stpm' as const,
  stpm_grades: { PA: 'A', MATH_T: 'A-', PHYSICS: 'A', CHEMISTRY: 'A-' },
  stpm_cgpa: 3.75,
  muet_band: 4,
}

/**
 * ⚠ THE ONE TO LOOK AT. A Form Six student: she sat SPM, holds ten SPM grades, and is sitting
 * STPM now — so at "Choose Your Exam" she answered STPM, meaning the exam she is heading FOR.
 *
 * She has no STPM results because she has not sat them. `hasData` therefore looks for a CGPA,
 * finds none, and the step tells her **"We don't have your results yet"** — with her ten grades in
 * the database the whole time. The button it offers her goes back to "Choose Your Exam", the
 * screen that produced the declaration, so picking STPM again returns her to an STPM grades form
 * she has nothing to put in. One live applicant is in this state today.
 */
export const sandboxProfileFormSix = {
  ...sandboxProfileSpm,
  name: 'Kavitha Contoh a/p Teladan',
  exam_type: 'stpm' as const,
  // No stpm_grades, no stpm_cgpa, no muet_band — nothing has been sat yet.
}

/** No application yet, so the apply form renders instead of redirecting a returning applicant. */
export const sandboxNoApplications = { total_count: 0, applications: [] }

// ── The Action Centre (Layer 1 F2a) ─────────────────────────────────────────────────────────────
// Chosen to put every TONE the repaint touches on one screen at once: an open upload task and an
// explanation task (the ground + brand states), the officer-hold card (info), and two finished
// tasks (positive). Without the hold item the info tone never renders and the surface would be
// signed off without anyone seeing half of it.

const ticket = (
  id: number, kind: ResolutionItem['kind'], code: string, prompt: string,
  extra: Partial<ResolutionItem> = {},
): ResolutionItem => ({
  id,
  fact: code,
  code,
  params: {},
  prompt,
  kind,
  doc_type: kind === 'doc' ? code : '',
  status: 'open',
  source: 'system',
  resolution_text: '',
  created_at: '2026-08-20T02:00:00Z',
  resolved_at: null,
  ...extra,
})

export const sandboxResolutionItems = {
  open: [
    // A returned document (it was sent once and could not be used): 'We need this again'.
    ticket(1, 'doc', 'payslip', 'We could not read the payslip you sent. Please send a clearer photo.', {
      params: { attempts: 1 },
    }),
    ticket(2, 'explanation', 'income_gap', 'Tell us in your own words how the household manages month to month.'),
    // The circuit-breaker card: no upload button, no coach, no retry note.
    ticket(3, 'doc', 'utility_bill', 'A person is looking at this now.', {
      params: { needs_officer_eye: true },
    }),
  ],
  resolved: [
    // A typed answer: with the reviewer, so it sits under 'Sent, we are checking', not 'Done'.
    ticket(6, 'explanation', 'transport_cost_unknown', 'How do you get to college each day?', {
      status: 'resolved', resolved_at: '2026-08-24T02:00:00Z', resolution_text: 'By bus, about RM 6 a day.',
    }),
    ticket(4, 'doc', 'ic', 'Identity card received.', {
      status: 'resolved', resolved_at: '2026-08-22T02:00:00Z',
    }),
    ticket(5, 'confirm', 'address', 'Home address confirmed.', {
      status: 'resolved', resolved_at: '2026-08-23T02:00:00Z',
    }),
  ],
  set_aside: [],
}

/** H7: one OPTIONAL ask (a water bill re-ask: the server serves `decline_reasons`) beside one required ask. */
export const sandboxResolutionItemsOptional = {
  open: [
    ticket(11, 'doc', 'water_bill', 'We could not match the water bill to your address. Send a recent one if you have it.', {
      source: 'check2', params: {},
      decline_reasons: ['no_water_bill', 'landlord_pays', 'shared_meter', 'lost_bill', 'other'],
    }),
    ticket(12, 'doc', 'payslip', "Please send your father's latest payslip.", { source: 'check2' }),
  ],
  resolved: [],
  set_aside: [],
}

/** Nothing left to do — the calm "we'll be in touch" state, which is a different card entirely. */
export const sandboxResolutionItemsClear = { open: [], resolved: sandboxResolutionItems.resolved, set_aside: [] }

// ── "What we ask for" (Layer 0 Sprint 5) ────────────────────────────────────────────────────────
// The catalogue as the endpoint returns it: 9 documents + 10 questions, the six core rows locked.
// `state` is the programme's own choice; `default_state` is what a new programme starts with.

const CORE = new Set(['ic', 'results_slip', 'offer_letter', 'income_proof', 'family_roster', 'consent'])

function catalogueItem(
  kind: ProgrammeConfigItem['kind'], code: string, state: ProgrammeConfigItem['state'],
): ProgrammeConfigItem {
  const label_key = kind === 'document' ? `scholarship.docs.type.${code}` : `admin.programme.question.${code}`
  return { kind, code, label_key, is_core: CORE.has(code), default_state: state, state }
}

const CATALOGUE: ProgrammeConfigItem[] = [
  catalogueItem('document', 'ic', 'required'),
  catalogueItem('document', 'results_slip', 'required'),
  catalogueItem('document', 'offer_letter', 'required'),
  catalogueItem('document', 'income_proof', 'required'),
  catalogueItem('document', 'electricity_bill', 'optional'),
  catalogueItem('document', 'water_bill', 'optional'),
  catalogueItem('document', 'school_leaving_cert', 'optional'),
  catalogueItem('document', 'statement_of_intent', 'off'),
  catalogueItem('document', 'photo', 'off'),
  catalogueItem('question', 'family_roster', 'required'),
  catalogueItem('question', 'address', 'required'),
  catalogueItem('question', 'aspirations', 'required'),
  catalogueItem('question', 'plans', 'required'),
  catalogueItem('question', 'daily_life', 'optional'),
  catalogueItem('question', 'fears', 'optional'),
  catalogueItem('question', 'funding', 'required'),
  catalogueItem('question', 'consent', 'required'),
  catalogueItem('question', 'justification', 'optional'),
  catalogueItem('question', 'anything_else', 'off'),
]

/** A full-strength programme, part-way through a cohort: 41 students still in flight. */
export const sandboxProgrammeConfiguration: ProgrammeConfiguration = {
  programme: { code: 'contoh', name: 'Biasiswa Contoh', organisation: 'Yayasan Contoh' },
  live_applicants: 41,
  items: CATALOGUE,
  sources: [
    { code: 'contoh-a', name: 'Persatuan Contoh A', on: true },
    { code: 'contoh-b', name: 'Yayasan Contoh B', on: false },
  ],
}

/** A leaner programme with nobody in flight: everything not core switched off. */
export const sandboxProgrammeConfigurationLean: ProgrammeConfiguration = {
  programme: { code: 'ringkas', name: 'Bantuan Ringkas', organisation: 'Yayasan Contoh' },
  live_applicants: 0,
  items: CATALOGUE.map((i) => (i.is_core ? i : { ...i, state: 'off' })),
  sources: [],
}
