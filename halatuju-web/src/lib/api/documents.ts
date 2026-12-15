/**
 * Uploading a document, every per-document check the reader returns for it, the document
 * help coach, referees, and the consent record.
 */
import type { CardNote, IncomeReason } from './cardNotes'
import { apiRequest } from './client'
import type { ApiOptions } from './client'
import { uploadContentType } from '../uploadContentType'

// ── Documents / referee / consent (Sprint 5b) ───────────────────────────

import type { ChipPillWord, DocChipData } from '@/lib/docChips'

export interface ApplicantDocument {
  id: number
  doc_type: string
  // Salary-route income docs: whose IC/payslip/EPF this is ('' for everything else).
  household_member: '' | 'father' | 'mother' | 'guardian' | 'brother' | 'sister'
  original_filename: string
  content_type: string
  size: number
  verification_status: string
  uploaded_at: string
  download_url: string | null
  // H6: replaces this document's slot has used, has left (the server's answer: Remove history and a
  // person's ask included), and the cap (all SERVED; never mirrored). Optional so a payload from an older
  // build still types; `lib/documentReplace` reads them with a fallback.
  replace_count?: number
  replaces_left?: number | null
  replace_limit?: number
  // H6 fix rounds 3-4: true when the slot is shut before consent (at four or at eight uploads): nobody can
  // ask yet, so only support can help and the line names support, not a reviewer.
  replace_support?: boolean | null
  // S13: Vision OCR soft-signal fields (populated only for doc_type='ic')
  vision_nric: string
  vision_name: string
  vision_address: string  // extracted IC address — a soft data point (often outdated), not a check
  vision_run_at: string | null
  // Document chip standard: the SERVED chips, pill and read time (absent on an old payload).
  chips?: DocChipData[]
  chip_pill?: ChipPillWord
  read_at?: string | null
  vision_error: string
  // Server-computed match verdicts (empty when Vision hasn't run)
  vision_nric_verdict: '' | 'match' | 'mismatch' | 'unreadable'
  vision_name_verdict: '' | 'match' | 'partial' | 'mismatch' | 'unreadable'
  // Genuineness fingerprint (verification-assurance): null unless the check ran. Canonical outcome
  // (the backend serializer folds any legacy value): 'genuine' (pass) / 'suspect' (incomplete/cropped/
  // fabricated) / 'not_<type>' (not recognisably that document — e.g. not_ic, not_str, not_results).
  authenticity?: { status: 'genuine' | 'suspect' | 'final_owed' | `not_${string}`; reason: string; doc_seen?: string } | null
  // Supporting-doc soft checks: does the student's/parent's name appear, and
  // (utility bills only) the home address? '' = not run / N/A. Soft, never blocks.
  vision_name_match: '' | 'found' | 'not_found' | 'unreadable'
  vision_address_match: '' | 'found' | 'not_found' | 'unreadable'
  // Document-assist: Gemini-extracted fields + a soft student-facing verdict.
  // {} when not run. student_verdict: ok/name_mismatch/address_mismatch/wrong_doc/
  // unreadable/review_manually. Soft, never blocks.
  vision_fields?: {
    fields?: Record<string, string | string[]>
    // TD-848: no `warnings` here. The model's free text is never served to the student (the officer type has it).
    // H9: set (with doc_seen 'sample_document') when the upload is a stamped SAMPLE, not a real document.
    authenticity?: { status?: string; doc_seen?: string; sample?: boolean }
    student_verdict?: '' | 'ok' | 'name_mismatch' | 'address_mismatch' | 'wrong_doc' | 'unreadable' | 'review_manually'
    error?: string
  }
  // Check-1 Academic: the three clinical checks for a results slip (name / subjects /
  // results), server-computed against the student's own profile. null for other types.
  academic_check?: AcademicCheck | null
  // Third results route S3b: the higher-results upload's check (`higher_results.student_higher_check`)
  // — the read against the results page, and the ONE note the card may show. null for other types.
  higher_check?: HigherCheck | null
  // Third results route S3a: which higher results this upload is ('' for every other document).
  results_kind?: '' | 'stpm' | 'matric' | 'asasi' | 'diploma'
  // Check-1 Pathway: the offer-letter facts (name + IC checks + data points). null
  // unless doc_type=offer_letter.
  pathway_check?: PathwayCheck | null
  // Check-1 Income: an earner IC's OCR'd values + the RELATIONSHIP verdict (does this
  // person link to the student's family). null unless doc_type=parent_ic.
  income_ic_check?: IncomeIcCheck | null
  // Check-1 Income: a member-tagged salary slip / EPF cross-checked against that member's
  // IC (name + IC number) + the income data points. null unless salary_slip/epf w/ member.
  income_proof_check?: IncomeProofCheck | null
  // Check-1 Income: the STR document — recipient vs the earner IC + currency. null unless str.
  str_check?: StrCheck | null
  // Check-1 Income: a utility bill — address (vs home) + monthly bill + unpaid balance.
  utility_check?: UtilityCheck | null
  // Check-1 Income: relationship proof checklists. null unless the matching doc type.
  bc_check?: BcCheck | null
  guardianship_check?: GuardianshipCheck | null
  // Academic: the semester result's check (served to the student too; null unless semester_result). The
  // student card reads only its cgpa_status, to know a semester-reader read.
  semester_check?: SemesterCheck | null
}

// The three AMBER buckets are the corroboration rules in `income_engine.match_bands.chip_status`,
// and this type had drifted behind them: `check` / `check_near` (the name agrees, the NRIC does
// not — a misread digit off a security-printed JPN document) and, from BrightPath #19,
// `check_name` (the NRIC matches EXACTLY, the name is spelt differently — a transliteration, not
// a different person). All three render partial, never green and never red.
// `check_one` (#23): only ONE of the two cells was present at all, so half the row was
// checked. Amber — never green off a single piece of evidence, never red either.
// `check_both` (#78): both cells read — the name spelt differently AND the number one digit off.
type RelStatus = 'match' | 'mismatch' | 'no_ref' | 'check' | 'check_near' | 'check_name' | 'check_one' | 'check_both'
// #78 (owner 23 Nov 2026): the server's verdict on the LINK the two rows make ("this parent is the
// student's parent"): green confirms it, red asks the student to act, amber / grey go to a person.
// The same scoring the income decision reads (`income_engine.match_bands`); never re-derived here.
type LinkBand = 'green' | 'amber' | 'red' | 'grey'
// TD-742 linkage Phase 1 (owner ruling 25 Nov 2026): the DISPLAY words of a link row, served as
// `display_*` beside the decision fields and read in their place when present (older payloads fall
// back). DISPLAY ONLY: decisions still read the old fields. 'not_read' = this document's own value
// was blank or not a name (a ':' or a label word), so nothing was compared: grey, never green.
type DisplayStatus = 'match' | 'mismatch' | 'no_ref' | 'not_read' | 'check' | 'check_near' | 'check_name'
  | 'check_one' | 'check_both' | 'close'   // chip Sprint 3: a near-match name, amber

export interface BcCheck {
  child_name: string
  child_status: RelStatus     // vs the student (you)
  mother_name: string
  mother_nric: string
  mother_status: RelStatus    // vs the mother's IC
  display_mother_status?: DisplayStatus   // TD-742: what the Mother row shows (falls back to mother_status)
  link: LinkBand              // #78: the child + mother link
  father_name: string
  father_status: RelStatus    // vs your IC patronymic
  bc_number: string
  // #23: the document is on file and is the right KIND, but nothing at all could be read off
  // it. The three statuses above are all `no_ref` in that case, which renders as three greys —
  // indistinguishable from a certificate that checked out. The surface draws one amber instead.
  unreadable?: boolean
}

export interface GuardianshipCheck {
  guardian_name: string
  guardian_nric: string
  guardian_status: RelStatus  // vs the guardian's IC
  ward_name: string
  ward_status: RelStatus      // vs the student (you)
  link: LinkBand              // #78: the ward + guardian link
  doc_kind: string
  unreadable?: boolean        // #23 — nothing read ≠ nothing wrong
}

// V1: the declared-income supporting doc — whether it READ as real evidence (officer chip).
// It names the EARNER, not the student, so there is no student name-match; the read is the signal.
export interface SupportDocCheck {
  name: string
  amount: string
  issuer: string
  kind: string
  read_status: 'read' | 'unread'
}

export interface StrCheck {
  name: string
  nric: string
  status: string
  year: string
  member: string
  // Household-level (owner 2026-07-07): 'match' iff the recipient's name/nric hits ANY
  // parent/guardian's IC (each field independently — see _str_recipient_household_match).
  name_status: 'match' | 'mismatch' | 'no_ref'
  nric_status: 'match' | 'mismatch' | 'no_ref'
  // TD-742: what the Recipient / IC No rows show (fall back to name_status / nric_status).
  display_name_status?: DisplayStatus
  display_nric_status?: DisplayStatus
  // 'current' = approved (Lulus/Diluluskan/Layak) AND a current year; 'stale' = older year;
  // 'rejected' = a clear negative status; 'unconfirmed' = no approval shown (e.g. a SALINAN
  // application record) or approval we can't tie to a current year — not proof on its own.
  // 'wrong_type' = the file is not an STR document at all; 'unreadable' = we could not read it.
  // The backend has always emitted both (verdict_engine.py) and officerCockpit.ts handles both;
  // only this union lagged, which the type check found on 2026-09-18 (TD-221).
  // TD-403 (2026-10-26): the year is THIS calendar year; 'future' = a page for a LATER year (likely
  // next year's application status) — not this year's proof, and never shown as the family's fault.
  // TD-718 (2026-11-24): 'not_approved' = the status reads "Permohonan Diterima" / "Dalam Proses"
  // (incl. "Dalam Proses Rayuan") — the application was only received, or is still in process. Red; salary route applies.
  current_status: 'current' | 'stale' | 'future' | 'rejected' | 'unconfirmed' | 'unknown' | 'wrong_type' | 'unreadable'
    | 'not_approved'
  ic_present: boolean
  // TD-309: the roster members whose IC would settle whose STR this is (`str_ic_slots` — the
  // same rule Check 2 asks from). 'missing' = no IC on file; 'unreadable' = on file, unread.
  // Optional: a payload from before TD-309 has none.
  ic_slots?: {
    missing: Exclude<ApplicantDocument['household_member'], ''>[]
    unreadable: Exclude<ApplicantDocument['household_member'], ''>[]
  }
}

export interface IncomeIcCheck {
  nric: string
  name: string
  address: string
  member: string
  // RELATIONSHIP to the student (patronymic / birth cert / letter):
  // 'match' | 'mismatch' | 'unknown' (no patronymic / no member) | 'pending' (not read)
  name_status: 'match' | 'mismatch' | 'unknown' | 'pending'
  readable: boolean
  // Cross-check against the cluster's income proof (the reason the IC is uploaded): does this
  // IC's holder match the STR / salary slip? 'match' | 'mismatch' | 'no_ref' (no proof yet).
  proof_kind?: 'str' | 'salary_slip' | 'epf' | ''
  proof_name_status?: 'match' | 'mismatch' | 'no_ref'
  proof_nric_status?: 'match' | 'mismatch' | 'no_ref'
  // IC-NUMBER chain: the earner was confirmed by the BC's printed parent IC number matching the
  // income proof's number — so the earner is verified even when this card is the wrong family
  // member's. `wrong_card` = the chain held BUT the card here disagrees with the proof (a soft
  // caveat: "looks like a different family member's IC; we verified the earner another way").
  chain_verified?: boolean
  wrong_card?: boolean
  // TD-742 (ruling 3): what the card shows. A disagreement with the proof shows on the PROOF, so
  // these are 'match' or 'no_ref', and 'mismatch' only on the field that makes this a wrong card;
  // `display_wrong_card` only when the card's own number is far from the chained number, or its own
  // row is red against the birth certificate. Fall back to the above.
  display_proof_name_status?: 'match' | 'mismatch' | 'no_ref'
  display_proof_nric_status?: 'match' | 'mismatch' | 'no_ref'
  display_wrong_card?: boolean
  /** Request #87 (b), officer only: the father's card fits the name pattern (a hint, never a link). */
  display_name_pattern?: boolean
  // TD-390: the card needed the AI second opinion and our outage skipped it (a half read).
  deferred?: boolean
  // The CLUSTER coach verdict for this member (relationship + coherence across their IC +
  // income proofs); '' when the cluster is consistent. Drives the single per-member coach.
  cluster_status?: string
}

export interface IncomeProofCheck {
  name: string
  nric: string
  // Data points shown on the card. Salary: amount + period. EPF: monthlyContribution +
  // totalAccumulated + year (so the lifetime balance is never read as monthly income).
  points: { key: string; value: string }[]
  member: string
  // vs the member's IC: 'match' | 'mismatch' | 'no_ref' (that member's IC not uploaded / not read)
  name_status: 'match' | 'mismatch' | 'no_ref' | 'close'   // chip Sprint 3: 'close' reads amber
  nric_status: 'match' | 'mismatch' | 'no_ref'
  // TD-742: what the Name / IC No rows show — THIS slip's own values (fall back to the above).
  display_name_status?: DisplayStatus
  display_nric_status?: DisplayStatus
  ic_present: boolean
  // #374 / ruling 2A: what an INFORMAL payslip or declaration form still lacks to count; absent on older payloads.
  approval_missing?: ('header' | 'approver')[]
}

export interface UtilityCheck {
  name: string
  address: string
  monthly_bill: string
  unpaid_balance: string
  // vs the home address: 'found' | 'not_found' | 'unreadable' | '' (not run)
  address_status: string
  // bill date vs the review date, a 3-tier traffic light: 'current' (≤3 months) |
  // 'ageing' (3–6 months) | 'stale' (>6 months) | 'unknown' (no readable date)
  current_status: 'current' | 'ageing' | 'stale' | 'unknown'
  // the bill's point-in-time as a standardised 'MMM YYYY' (e.g. 'May 2026'), '' when undated
  bill_month: string
  // combined household per-capita B40 proxy (both bills): 'reasonable' (the normal case) |
  // 'high' (> RM60/head, officer signal) | 'partial' (only one bill) | 'unknown' (no data)
  reasonable_status: 'reasonable' | 'high' | 'partial' | 'unknown'
  // which bills informed the reasonable verdict
  reasonable_detail: 'both' | 'water_only' | 'electricity_only' | ''
  // 'arrears' when unpaid balance exceeds the current charge (hardship signal); '' = hide
  outstanding_status: 'arrears' | ''
  // 'unrelated' = bill in a name that is neither the student nor any uploaded parent IC
  name_note: 'unrelated' | ''
}

export type SlipCheckStatus = 'match' | 'partial' | 'mismatch' | 'unreadable' | 'uncertain' | 'pending'

export interface AcademicCheck {
  name: SlipCheckStatus
  // 'not_spm' (third results route S4, #43): the SPM card holds a HIGHER result (`higher_kind`), so
  // nothing was compared with the SPM grades — neither a match nor a mismatch. The card then draws
  // the S4 note instead of the SPM checklist (`cards.tsx`), so the checklist never meets it.
  // 'not_compared' (request #62, owner 2026-11-06): a tertiary student with no usable SPM prereq -
  // nothing to compare the slip with, so the checklist shows no row and no badge for it.
  subjects: SlipCheckStatus | 'not_spm' | 'not_compared'
  results: SlipCheckStatus | 'not_spm' | 'not_compared'
  candidate_name: string
  exam: string
  exam_year: string
  exam_year_status?: '' | 'current' | 'off'   // route-aware (`exam_years`, 2026-11-01): current→green, off→amber
  missing: string[]
  /** Request #62: subjects the student entered that a fully read slip does not show (please check).
   *  Optional: a half-deployed pair (old api) simply has none. */
  extra?: string[]
  mismatched: { subject: string; typed: string; slip: string }[]
  uncertain: { subject: string; typed: string; slip: string; band: string }[]
  slip_count: number
  /** S4 (#43): set when the SPM card holds STPM / Matriculation / Asasi / Diploma results. */
  higher_kind?: '' | 'stpm' | 'matric' | 'asasi' | 'diploma'
  /** S4 (D15 + D12): "Move it to … results" is on offer (the higher card is shown, not submitted). */
  move_offered?: boolean
  actions_open?: boolean
  /** TD-733: the school the SPM slip prints ('' when its text was not kept) and its match against
   *  the student's own school. Absent on an old api and on a higher result in the SPM card. */
  school?: string
  school_status?: 'match' | 'partial' | 'mismatch' | 'no_ref'
}

/** Third results route S3b — a higher-results document against the results page (server-built). */
export interface HigherCheck {
  name: 'match' | 'partial' | 'mismatch' | 'unreadable' | 'pending'
  candidate_name: string
  exam: string
  kind_held: string
  kind_detected: string
  /** TD-734: the college the document prints ('' when none, or an issuer). Shown as read, no tick. */
  institution?: string
  /** '' = we cannot tell (never a disagreement). */
  kind_status: '' | 'match' | 'different' | 'spm'
  cgpa_slip: number | null
  cgpa_entered: number | null
  cgpa_status: 'match' | 'mismatch' | 'unreadable' | 'pending'
  /** 'not_compared' (2026-11-07): an upload she never declared — nothing to compare, grey. */
  grades_status: '' | 'match' | 'mismatch' | 'pending' | 'not_compared'
  missing: string[]
  /** Printed STPM subjects no name rule recognises (an STPM read only); optional for an older api. */
  unrecognised?: string[]
  mismatched: { subject: string; typed: string; slip: string }[]
  readable: boolean | null
  /** The ONE note to show (D13), never a block: (D) an SPM slip here, (B) another higher kind, (C) differences. */
  note: '' | 'spm_slip' | 'kind_differs' | 'grades_differ'
  note_kind: string
  note_path: string
  /** The note's actions (move it / SPM only) — open only before the Step-4 Submit (review fix 1+2). */
  actions_open?: boolean
  /** The STPM sitting year ('' for a transcript that prints none) and its route-aware currency
   *  (`exam_years`, owner 2026-11-01): 'current' → green, 'off' → amber, '' → no colour. */
  exam_year?: string
  exam_year_status?: '' | 'current' | 'off'
}

export interface SemesterCheck {
  name: string
  nric: string
  cgpa: string
  name_status: 'match' | 'partial' | 'mismatch' | 'no_ref' | 'not_legible' | 'not_on_page'
  nric_status: 'match' | 'mismatch' | 'no_ref' | 'not_legible' | 'not_on_page' | 'not_printed'
  /** Semester method (study 3.3): only a read by the semester reader serves these four. An old read has none. */
  institution?: string
  institution_status?: 'shown' | 'not_legible' | 'not_shown' | 'untied' | ''
  kind_status?: 'match' | 'not_semester_result' | ''
  /** 'check_latest' (officer only, review r4/r5): the CGPA may not be the latest semester's (amber): read off
   *  page 1 of a file of more pages, or off pages 2 to 4 of a file longer than four. The student is served
   *  'read' instead. */
  cgpa_status?: 'read' | 'check_latest' | 'not_legible' | 'not_printed' | ''
  /** Officer only (review r4): the term the CGPA was printed for, '' when none. Never served to the student. */
  cgpa_term?: string
}

export interface SchoolLeavingCheck {
  school: string
  school_status: 'match' | 'partial' | 'mismatch' | 'no_ref'
  name: string
  name_status: 'match' | 'partial' | 'mismatch' | 'no_ref'
  nric: string
  nric_status: 'match' | 'mismatch' | 'no_ref'
  kelakuan: string
  kelakuan_status: 'good' | 'concern' | 'bad' | 'unknown'
  activities: string
}

export interface PathwayCheck {
  name: SlipCheckStatus
  // 'not_printed': the issuer leaves the IC off its letters by design (UUM, UPSI; owner-approved).
  ic: SlipCheckStatus | 'not_printed'
  candidate_name: string
  candidate_nric: string
  programme: string
  institution: string
  issuer: string
  offer_date: string
  intake: string
  reporting_date?: string                 // report/registration date = course start
  reporting_official?: boolean            // validated official registration summons (the bonus)
  intake_year?: string                    // parsed course-start year
  intake_year_status?: '' | 'current' | 'off'   // vs cohort year: current→green, off→amber
  address: string
  // Offer-vs-declared reconciliation (Check-1 pathway): does the offer match the
  // college/programme the student declared at apply time?
  pathway?: 'match' | 'mismatch' | 'unknown'
  // Offer exact-read S6: the student declared nothing and a GENUINE offer set the pick itself
  // (`chosen_programme.source == 'offer_letter_auto'`) — the Pathway CHIP reads green; `pathway` stays
  // 'unknown' so no tick / verdict / Check 2 query is earned from the letter agreeing with itself.
  pathway_set_by_offer?: boolean
  // The institution dimension on its own — drives the cockpit's Pre-U Institution verified tick.
  institution_status?: 'match' | 'clash' | 'unknown'
  // The offer institution vs the SHOWN chosen_programme.institution — drives the TERTIARY
  // (poly / UA diploma / asasi / PISMP) Institution tick, where pre_u_institution is blank.
  chosen_institution_status?: 'match' | 'clash' | 'unknown'
  declared_programme?: string
  declared_institution?: string
  // The course-switch note: set on the LIVE offer when it replaced a genuinely different prior
  // offer (any→any). Null when there was no switch. Surfaced even after the student confirms.
  switched_from?: { programme: string; institution: string } | null
  // H3a, owner ruling "1A" (2026-11-15): the gift's course-start years, set ONLY when this course
  // started outside them (live offer). A short reason for the student, never a block: a reviewer
  // still decides. Null for an unknown year or a gift with no setting.
  start_year_note?: { years: number[] } | null
}

export interface ConsentStatus {
  is_minor: boolean
  consent_version: string
  consents: {
    id: number
    consent_type: string
    version: string
    granted_by: string
    guardian_name: string
    guardian_relationship: string
    guardian_nric: string
    is_active: boolean
    granted_at: string
  }[]
  // S19 — student context for parent-voice consent text interpolation.
  student_name: string
  student_nric: string
  student_gender: '' | 'male' | 'female'   // '' when NRIC unparseable; FE falls back to neutral pronoun
  // S19 — parent_ic Vision OCR values for the FE's live name+NRIC mismatch check.
  // Empty strings when parent_ic not uploaded yet or OCR hasn't run.
  parent_ic_vision_nric: string
  parent_ic_vision_name: string
  // Every unmet precondition for giving consent (empty = ready). Consent is the
  // final step: profile complete + required documents uploaded + the uploaded IC
  // readable and matching the student's name/NRIC. The FE renders these as a
  // checklist and keeps the consent button disabled until the list is empty.
  blockers: string[]
  /** Request #90 P2c: the rows under the Identity, Academic and Pathway cards (codes; the screens word
   *  them). Before submit only; empty after submit or for a Certain card. Optional for an older API. */
  card_notes?: CardNote[]
  /** Request #90 P2f2d1c: why the Income card is red, as codes (an amount that cannot be read, with its earner
   *  and document type; or the limit). Never points or figures. Optional for an older API. */
  income_reasons?: IncomeReason[]
}

export async function signUploadDocument(
  docType: string,
  options?: ApiOptions
): Promise<{ upload_url: string; storage_path: string; doc_type: string }> {
  return apiRequest('/api/v1/scholarship/documents/sign-upload/', {
    method: 'POST',
    body: JSON.stringify({ doc_type: docType }),
    ...options,
  })
}

/** Direct PUT of the file bytes to the signed Supabase Storage URL (not our API). */
export async function uploadFileToSignedUrl(uploadUrl: string, file: File): Promise<void> {
  const resp = await fetch(uploadUrl, {
    method: 'PUT',
    body: file,
    headers: { 'Content-Type': uploadContentType(file) },   // no upsert: signed without overwrite (A1.7)
  })
  if (!resp.ok) throw new Error(`Upload failed: ${resp.status}`)
}

type RecordedDocument = ApplicantDocument & {
  match_verdict?: 'ok' | 'mismatch' | 'unreadable' | 'pending' | 'insufficient'
  kept_previous?: boolean
  /** A2.3: true while the document's read has not run yet. */
  reading?: boolean
}

/** A2.3 (TD-519): run a just-recorded document's read now. Safe to repeat — the server reads it
 *  once, and any other call gets the document and its verdict as they stand. */
export async function readDocument(id: number, options?: ApiOptions): Promise<RecordedDocument> {
  return apiRequest(`/api/v1/scholarship/documents/${id}/read/`, { method: 'POST', ...options })
}

/** Record an uploaded file. Since A2.3 the upload answers at once with `reading: true` and the read
 *  is asked for straight after, so callers still get the read's verdict. If that second call fails
 *  (a dropped line), the upload stands and the server reads it within 15 minutes: the caller gets
 *  the recorded document with `match_verdict: 'pending'` (the "still checking" state). */
export async function recordDocument(
  payload: { doc_type: string; storage_path: string; household_member?: string; request_code?: string; replace?: boolean; original_filename?: string; content_type?: string; size?: number },
  options?: ApiOptions
): Promise<RecordedDocument> {
  const recorded: RecordedDocument = await apiRequest('/api/v1/scholarship/documents/', {
    method: 'POST',
    body: JSON.stringify(payload),
    ...options,
  })
  if (!recorded?.reading || recorded.id == null) return recorded
  try {
    return await readDocument(recorded.id, options)
  } catch {
    return recorded
  }
}

/** The organisation's upload limits, SERVED with the document list (Org Config Sprint E).
 *  Optional so a payload cached from an older build still types — read them through
 *  `documentLimits.limitsFrom`, which falls back per field. */
export interface DocumentLimits {
  max_doc_size_mb?: number
  max_docs_per_application?: number
  max_other_docs?: number
}

/** H5: the documents stage lock, served with the list. `locked` once the interview has concluded;
 *  `open_doc_types` are the few types still asked for after that (bank statement, funded semester
 *  results, late higher results); `open_asks` are the single papers we asked for (type + person). drift-test: apps/scholarship/tests/test_documents_stage_lock.py */
export interface DocumentLock { locked: boolean; open_doc_types: string[]; open_asks?: OpenAsk[] }
/** A paper we asked for that may still be uploaded after the lock: that type, for that person (the server's
 *  `open_asks`; `household_member` is '' for the student's own paper). */
export interface OpenAsk { doc_type: string; household_member: string; code: string }

export async function listDocuments(
  options?: ApiOptions,
): Promise<{ documents: ApplicantDocument[]; limits?: DocumentLimits; reading?: number; lock?: DocumentLock }> {
  return apiRequest('/api/v1/scholarship/documents/', options)
}

export async function deleteDocument(id: number, options?: ApiOptions): Promise<{ status: string }> {
  return apiRequest(`/api/v1/scholarship/documents/${id}/`, { method: 'DELETE', ...options })
}

/** Third results route S3b (D13): "Move it to SPM results slip" — re-file a higher-results upload
 *  that reads as an SPM slip into the SPM slot (the file and its read are kept). */
export async function refileToSpm(documentId: number, options?: ApiOptions): Promise<{ status: string }> {
  return apiRequest('/api/v1/scholarship/results/refile-to-spm/', {
    method: 'POST', body: JSON.stringify({ document_id: documentId }), ...options,
  })
}

/** Third results route S4 (D15): "Move it to STPM results" — the reverse of `refileToSpm`: a document
 *  in the SPM card that reads as higher results is re-filed into the higher-results card (the file
 *  kept; read again on the server). Refused after submit (409) and where no higher card is shown. */
export async function refileToHigher(documentId: number, options?: ApiOptions): Promise<{ status: string; results_kind: string }> {
  return apiRequest('/api/v1/scholarship/results/refile-to-higher/', {
    method: 'POST', body: JSON.stringify({ document_id: documentId }), ...options,
  })
}

/** Third results route S3b (D13): "Continue with SPM results only" — the server removes the higher
 *  results entered (SPM untouched) and, when given, re-files the SPM slip from the higher card. */
export async function continueWithSpmOnly(
  documentId: number | null, options?: ApiOptions,
): Promise<{ status: string; cleared: string; refiled: boolean }> {
  return apiRequest('/api/v1/scholarship/results/spm-only/', {
    method: 'POST', body: JSON.stringify({ document_id: documentId }), ...options,
  })
}

// "Cikgu Gopal" document-help coach. `source`: 'ai' = warm Gemini message;
// 'fallback' = AI off/throttled → show pre-written i18n copy keyed by `verdict`;
// 'none' = nothing to help with (good/unchecked doc). Soft, never blocks.
export interface GradeDiff {
  subject: string
  typed: string
  slip: string
}

export interface DocumentHelp {
  message: string
  source: 'ai' | 'fallback' | 'none'
  verdict?: string
  model_used?: string
  /** For a slip grade mismatch: the exact subject(s) that differ, so the coach can name them. */
  grade_diffs?: GradeDiff[]
  /** Request #62: the entered subjects the slip does not show, so the coach can name them. */
  extra_subjects?: string[]
}

export async function getDocumentHelp(
  id: number,
  lang?: string,
  options?: ApiOptions
): Promise<DocumentHelp> {
  const q = lang ? `?lang=${encodeURIComponent(lang)}` : ''
  return apiRequest(`/api/v1/scholarship/documents/${id}/help/${q}`, options)
}

// The single per-earner income-cluster coach (one Gopal for the whole cluster: the earner's
// IC + STR / payslip + relationship doc). Same shape as the per-document helper.
export async function getIncomeHelp(
  member: string,
  lang?: string,
  options?: ApiOptions
): Promise<DocumentHelp> {
  const q = lang ? `?lang=${encodeURIComponent(lang)}` : ''
  return apiRequest(`/api/v1/scholarship/income/${encodeURIComponent(member)}/help/${q}`, options)
}

export async function getConsentStatus(options?: ApiOptions): Promise<ConsentStatus> {
  return apiRequest('/api/v1/scholarship/consent/', options)
}

export async function recordConsent(
  payload: {
    consent_type?: string; locale?: string; granted_by?: string;
    guardian_name?: string; guardian_relationship?: string;
    // S19 — typed NRIC; validated against parent_ic Vision OCR at the view layer.
    guardian_nric?: string;
  },
  options?: ApiOptions
): Promise<unknown> {
  return apiRequest('/api/v1/scholarship/consent/', {
    method: 'POST',
    body: JSON.stringify(payload),
    ...options,
  })
}

