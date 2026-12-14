/**
 * Pure logic for the Student Action Centre (Sprint 4).
 *
 * Keeps the maths and the code→i18n-key mapping out of the component so they can
 * be unit-tested in a plain node env (no jsdom/RTL). The component reads these
 * helpers; it never re-implements them.
 *
 * The staff case page loads this file on its first load, for a ticket's words. What only the student's
 * Action Centre uses (order, sections, progress, where a card sends her) lives in `./actionCentreTasks`:
 * keep it there, and do not re-export it from here, or the staff page pays for it again.
 */

import type { ResolutionItem } from '@/lib/api'
import { tOr } from '@/lib/i18n'

/** True for an item the approved table marks Useful (light tone, folded, not in the progress bar).
 *  A missing field (an older payload) reads as Important. */
export function isUseful(item: { weight?: string }): boolean {
  return item.weight === 'useful'
}

// System codes the Action Centre knows how to title/describe from i18n. Officer
// tickets (code like "officer_1") are NOT in this set — they carry their own
// `prompt`, which the component renders verbatim as the title.
export const KNOWN_CODES = [
  'ic_missing',
  'ic_unreadable',
  // Audit fix 1.2: the words `titleSourceFor` swaps in for an IC PDF that could not be opened (never a server code).
  'ic_pdf_locked',
  'ic_pdf_refused',
  'ic_pdf_busy',
  'earner_ic_pdf_locked',
  'earner_ic_pdf_refused',
  'earner_ic_pdf_busy',
  'nric_mismatch',
  'name_mismatch',
  'address_state_mismatch',
  'results_slip_missing',
  'results_slip_unreadable',
  'results_slip_name_mismatch',
  // Third results route S3a — the higher-results upload's tickets (`higher_results.TICKETS`).
  'higher_results_missing',
  'higher_results_unreadable',
  'higher_results_name_mismatch',
  // #388 (2026-10-27) — Check 2 asks a student submitted before S3a for the higher results she
  // holds ("Please upload your STPM results"; `higher_owed.ASK_CODE`, params.results_kind).
  'higher_results_requested',
  // 2026-11-07 — a degree-bound student who declared NO higher results: enter them (the onboarding
  // results page, `onboardingAskFor`) AND upload the document (`higher_owed.DECLARE_ASK_CODE`).
  'higher_results_declare_requested',
  'academic_missing_subjects',
  // Request #62 — an entered subject the slip does not show (please check, never a block).
  'academic_extra_subjects',
  'academic_grade_mismatch',
  // #71 — the slip's letter AND Malay band agree but differ from the typed grade (a confident,
  // by-eye-unnecessary mismatch → a confirm ticket).
  'academic_grade_band_mismatch',
  'income_proof_missing',
  // Income Check-1 (item 3: earner identity + relationship). The officer-only
  // `income_unverified_needs_interview` is NOT here — it's an interview flag, not a to-do.
  'income_earner_undeclared',
  'earner_ic_missing',
  'earner_ic_unreadable',
  'birth_cert_missing',
  'birth_cert_mismatch',
  // #27 — the relationship doc is the wrong type / cropped (not a usable BC / guardianship letter)
  // → a re-upload request for the full, uncropped document.
  'birth_cert_not_genuine',
  'guardianship_letter_not_genuine',
  // #23 — the right kind of document, but NOTHING could be read off it. A separate code from
  // *_not_genuine on purpose: telling a family with a poor scan that their certificate is not
  // genuine is a different (and wrong) message from asking for a clearer copy.
  'birth_cert_unreadable',
  'guardianship_letter_unreadable',
  'father_patronymic_mismatch',
  'guardianship_letter_missing',
  'str_not_current',
  'str_recipient_mismatch',
  'offer_letter_missing',
  'offer_not_official',
  'offer_unreadable',
  'offer_no_identity',
  'offer_name_mismatch',
  'pathway_undeclared',
  'pathway_confirm',
  // TD-161 — the offer is a different pathway TYPE than declared (STPM → PISMP, #43): a one-tap
  // confirm of the switch (PISMP routes to the profile picker to pin the exact aliran/bidang).
  'pathway_type_switch',
  // Check 2 STEP 2 — AI clarify queries (kind='clarify', source='check2').
  'course_unspecified',
  'sibling_level_unknown',
  'device_status_unknown',
  'transport_cost_unknown',
  // #8 — utility-bill consistency clarify queries (dark until CHECK2_STUDENT_QUERIES_ENABLED).
  'utility_holder_unknown',
  'utility_address_mismatch',
  // Full-household-income completeness (reviewer-query automation S1): a parent's income
  // proof (kind='doc') or their work/status when the slot is blank (kind='clarify').
  'father_income_proof_missing',
  'mother_income_proof_missing',
  // Phase 2C (P2) — proof requests generalised to non-parent roster earners.
  'guardian_income_proof_missing',
  'brother_income_proof_missing',
  'sister_income_proof_missing',
  'father_status_unknown',
  'mother_status_unknown',
  // S2 — stale salary slip (doc) + sibling-in-tertiary funding (clarify).
  'income_doc_stale',
  // H3b — the offer / confirmation letter on file is older than the organisation's window → a
  // soft request for a recent confirmation letter (doc; never blocks).
  'recent_letter_needed',
  'sibling_tertiary_funding',
  // Owner 2026-07-08 — a sibling still in school (clarify) + an informal earner's ask-first
  // "payslip/EPF? rough monthly?" (clarify), so neither shows as a raw code / blank title.
  'sibling_school_detail',
  'informal_income_detail',
  // #117 — a retired/unable parent's pension: ask-first (clarify) then, on a "yes", ask for the
  // statement (doc, reuses the salary_slip slot).
  'pension_amount_unknown',
  'father_pension_proof_missing',
  'mother_pension_proof_missing',
  // #12 — the results slip carries no readable exam YEAR → ask which year they sat SPM (clarify).
  // The rest of that request reads the slip; this is the one case the slip cannot settle.
  'spm_year_unknown',
  // S3 — offer carries no readable reporting date → ask when/where to report (clarify).
  'reporting_date_unknown',
  // Phase 2A — a declared informal income needs a flexible supporting doc (kind='doc').
  'declared_income_evidence_missing',
  // Phase 2B — unemployment detail (clarify) + optional EPF corroboration (doc).
  'unemployment_detail_unknown',
  'unemployment_epf_missing',
  // V4 — the nine promoted human ask-themes (audit §E). Doc-requests:
  'school_leaving_cert_missing',
  'semester_result_missing',
  // STPM CGPA C4 — the STPM results are incomplete (fewer than PA + three) / the co-curriculum score
  // needs confirming. Answered on the onboarding STPM page (`onboardingAskFor`), never typed.
  'stpm_grades_incomplete',
  'stpm_koko_confirm',
  'epf_statement_missing',
  // Per-member EPF requests (replace the memberless epf_statement_missing; tagged to the person).
  'father_epf_missing',
  'mother_epf_missing',
  'guardian_epf_missing',
  'brother_epf_missing',
  'sister_epf_missing',
  // TD-285, owner's F1 ruling (2026-09-29): the STR names nobody whose IC is on file and this
  // member has none — "we cannot judge" is not "stranger", so ask for THEIR IC (tagged doc request).
  'father_ic_for_str_missing',
  'mother_ic_for_str_missing',
  'guardian_ic_for_str_missing',
  'brother_ic_for_str_missing',
  'sister_ic_for_str_missing',
  // …and when that member's IC IS on file but the field needed did not read (review F-C).
  'father_ic_for_str_unreadable',
  'mother_ic_for_str_unreadable',
  'guardian_ic_for_str_unreadable',
  'brother_ic_for_str_unreadable',
  'sister_ic_for_str_unreadable',
  'str_needs_recipient_ic', // TD-409 — post-submission ask for a near-miss STR's IC-number page
  'utility_bill_missing',
  // Owner 2026-07-08 — per-bill utility re-upload (missing / stale / unreadable), replacing the
  // either-or utility_bill_missing.
  'water_bill_recheck',
  'electricity_bill_recheck',
  // V4 — clarifies:
  'deceased_parent_detail',
  'informal_work_detail',
  'household_roster_undercount',
  'household_size_confirm',
  'other_scholarships_followup',
  'high_utility_expense',
  // TD-306 — the same ask when no household income is on file (no "RM {income}" to quote).
  'high_utility_expense_noincome',
  // Owner 2026-07-08 — the STR variant of the point-blank high-usage query.
  'high_utility_expense_str',
  // Post-award payout — the bank-details task. The OPEN state renders via the dedicated
  // BankDetailsTask component (special-cased in ActionCentre), but the RESOLVED state falls
  // through to the generic Done card, so it must be a KNOWN code — otherwise it's mistaken
  // for a free-text officer ticket ("From your reviewer" + a blank title).
  'bank_details_missing',
  // Post-award Vircle eWallet setup. Same shape as the bank task: the OPEN state renders via the
  // dedicated VircleTask component, but the RESOLVED state falls through to the generic Done
  // card, so it must be a KNOWN code or it reads as a blank-titled officer ticket.
  'vircle_setup_pending',
] as const

export type KnownCode = (typeof KNOWN_CODES)[number]

/** True when a ticket was raised by an officer (free-text) rather than the
 *  system. Officer tickets render `prompt` as their title. We treat anything
 *  with source==='officer', OR a code we don't recognise, as officer-style so a
 *  new/unknown system code still shows something useful instead of a raw key. */
export function isOfficerItem(item: Pick<ResolutionItem, 'source' | 'code'>): boolean {
  if (item.source === 'officer') return true
  return !(KNOWN_CODES as readonly string[]).includes(item.code)
}

/** The i18n key prefix for a system code's title/desc copy. */
export function i18nKeyFor(code: string): string {
  return `scholarship.actionCentre.item.${code}`
}

/** Audit fix 1.2: why an IC PDF could not be opened (the server's `vision_error`). Every other error is not one of these. */
export type IcPdfCode = 'pdf_password' | 'pdf_gate_refused' | 'pdf_render_busy'
const IC_PDF_WORD: Record<IcPdfCode, string> = { pdf_password: 'locked', pdf_gate_refused: 'refused', pdf_render_busy: 'busy' }
export function icPdfCodeOf(error: string | null | undefined): IcPdfCode | undefined {
  return error && error in IC_PDF_WORD ? (error as IcPdfCode) : undefined
}
/** A document as the student page and the staff page serve it (only the fields the IC reason reads). */
type IcReasonDoc = { id?: number; doc_type: string; household_member?: string; vision_error?: string | null; uploaded_at?: string; superseded_at?: string | null }
function latestLive(docs: ReadonlyArray<IcReasonDoc>, docType: string, member: string): IcReasonDoc | null {
  const live = docs.filter((d) => d.doc_type === docType && !d.superseded_at && (d.household_member || '') === member)
  return live.length === 0 ? null : live.reduce((a, b) => {
    const ta = a.uploaded_at || '', tb = b.uploaded_at || ''
    return tb > ta || (tb === ta && (b.id ?? 0) > (a.id ?? 0)) ? b : a
  })
}
/** The true reason for an IC ticket, read off the live IC document of the person the ticket names (a file fault wins over a busy wait).
 *  A ticket naming two people with different reasons gets the general words; a document with no member never speaks for a named one. */
export function icPdfCodeFor(
  code: string, docs: ReadonlyArray<IcReasonDoc>, params?: Record<string, unknown> | null,
): IcPdfCode | undefined {
  if (code !== 'ic_unreadable' && code !== 'earner_ic_unreadable') return undefined
  const docType = code === 'ic_unreadable' ? 'ic' : 'parent_ic'
  const named = code === 'earner_ic_unreadable' && Array.isArray(params?.members)
    ? (params!.members as unknown[]).filter((m): m is string => typeof m === 'string' && m !== '') : []
  const members = named.length > 0 ? named
    : [...new Set(docs.filter((d) => d.doc_type === docType && !d.superseded_at).map((d) => d.household_member || ''))]
  const found = members.map((m) => icPdfCodeOf(latestLive(docs, docType, m)?.vision_error))
  if (named.length > 0) return found.every((c) => c === found[0]) ? found[0] : undefined
  return found.find((c) => c && c !== 'pdf_render_busy') ?? found.find(Boolean)
}

/**
 * Resolve the display title for a ticket. Officer tickets (and unknown codes)
 * use their own `prompt`; known system codes return the i18n key for the title
 * (the component runs it through `t()` with the ticket params). Returns a
 * discriminated result so the component knows whether to translate or render
 * raw text.
 */
export function titleSourceFor(
  item: Pick<ResolutionItem, 'source' | 'code' | 'prompt'> & Partial<Pick<ResolutionItem, 'params'>>,
  pdfCode?: IcPdfCode,
):
  | { kind: 'raw'; text: string }
  | { kind: 'i18n'; titleKey: string; descKey: string } {
  // The bank-details task has no `item.<code>` copy block (its OPEN card is the dedicated
  // BankDetailsTask component); reuse the bank card's own title so the RESOLVED Done card
  // reads "Add your bank account for payment" (struck-through) instead of a blank line.
  if (item.code === 'bank_details_missing') {
    return {
      kind: 'i18n',
      titleKey: 'scholarship.actionCentre.bank.title',
      descKey: 'scholarship.actionCentre.bank.intro',
    }
  }
  if (isOfficerItem(item)) {
    // An unknown code with no prompt would paint a blank card: use a generic title instead.
    if (!item.prompt) {
      return {
        kind: 'i18n',
        titleKey: 'scholarship.actionCentre.generic.title',
        descKey: 'scholarship.actionCentre.generic.desc',
      }
    }
    return { kind: 'raw', text: item.prompt }
  }
  // 2026-11-07 (app 278): her higher-results document is already on file (the server's
  // `params.doc_on_file`, kept current by every Check-2 sync), so the ask is only to ENTER them.
  const pdfWord = pdfCode && (item.code === 'ic_unreadable' || item.code === 'earner_ic_unreadable')
    ? item.code.replace('_unreadable', `_pdf_${IC_PDF_WORD[pdfCode]}`) : ''
  const base = pdfWord ? i18nKeyFor(pdfWord)
    : item.code === 'higher_results_declare_requested' && item.params?.doc_on_file === true
    ? `${i18nKeyFor(item.code)}.onFile` : i18nKeyFor(item.code)
  return {
    kind: 'i18n',
    titleKey: `${base}.title`,
    descKey: `${base}.desc`,
  }
}

/** The two higher-results asks the server may raise or keep open after the interview
 *  (`higher_owed.LATE_ASK_STATUSES`): the cockpit's "querying closed" line must not deny them. */
export const LATE_HIGHER_ASKS: ReadonlySet<string> = new Set(['higher_results_requested', 'higher_results_declare_requested'])

/**
 * TD-306 — a ticket's title/description, never with a raw `{placeholder}` in it.
 *
 * `interpolateMessage` (under `t()`) leaves a placeholder it has no value for UNTOUCHED, on purpose:
 * a dozen pages call `t(key).replace('{n}', …)` afterwards and rely on it. A ticket's copy has no
 * second pass, so an unfilled placeholder here would reach the student literally ("RM {income}").
 * So (review F3): a DESCRIPTION with an unfilled placeholder is dropped whole — the card shows its
 * title alone, never a sentence with a hole in it ("you were taking , … for ( at )"). A TITLE
 * with one loses just the placeholder (rare: the member-tagged titles always carry their member).
 * Either warns outside production so the missing param is seen. Filled copy comes back exactly as
 * `t()` gave it. Kept small on purpose: it is on `/scholarship/application`'s first load, which
 * sits on its budget.
 */
export function itemCopy(
  t: (key: string, params?: Record<string, string>) => string,
  src: { titleKey: string; descKey: string },
  params?: Record<string, string>,
): { title: string; desc: string } {
  const title = t(src.titleKey, params)
  const desc = t(src.descKey, params)
  const gap = /\{\w+\}/
  if (gap.test(title + desc) && process.env.NODE_ENV !== 'production') {
    console.warn(`[actionCentre] unfilled placeholder in ${src.titleKey}: ${title} / ${desc}`)
  }
  return { title: title.replace(/\{\w+\}/g, ''), desc: gap.test(desc) ? '' : desc }
}

/** Convert ticket params (string|number values) to the string map `t()` wants. */
export function paramsToStrings(
  params: Record<string, string | number | boolean> | undefined | null,
): Record<string, string> {
  const out: Record<string, string> = {}
  if (!params) return out
  for (const [k, v] of Object.entries(params)) out[k] = String(v)
  return out
}

/**
 * Like `paramsToStrings`, but t-aware so the income reason codes' `members` list
 * (e.g. ['father','brother']) renders as localized, joined labels ("Father, Elder
 * brother") instead of raw codes. Used by both the student Action Centre and the
 * officer verdict tile so a member-tagged income gap reads naturally in en/ms/ta.
 */
export function localiseParams(
  params: Record<string, string | number | boolean | string[]> | undefined | null,
  t: (key: string) => string,
): Record<string, string> {
  const out: Record<string, string> = {}
  if (!params) return out
  for (const [k, v] of Object.entries(params)) {
    if (k === 'members' && Array.isArray(v)) {
      out[k] = v.map((m) => t(`scholarship.docs.income.wizard.member.${m}`)).join(', ')
    } else if ((k === 'declared_pathway' || k === 'offer_pathway') && typeof v === 'string' && v) {
      // TD-161: render the pathway CODE (stpm/pismp/…) as its display label ("STPM"/"PISMP") so the
      // pathway_type_switch card reads naturally; fall back to the raw code for an unmapped value.
      // ⚠ TD-259: this was `t(…) || String(v)`, which NEVER falls back — `t` returns the key
      // itself when it cannot resolve one, and a key is a truthy string. `tOr` knows that.
      out[k] = tOr(t, `scholarship.actionCentre.pathwayName.${v}`, String(v))
    } else if (k === 'results_kind' && typeof v === 'string' && v) {
      // #388: the held kind (stpm/matric/…) as its word, for "Please upload your {kind} results".
      out.kind = tOr(t, `documentsTab.higher.kind.${v}`, String(v))
      out[k] = String(v)
    } else if (k === 'programme' && typeof v === 'string' && params?.offer_pathway === 'pismp') {
      // PISMP: the generic "Program Ijazah…(PISMP)" isn't useful — the letter states the BIDANG. Show
      // the resolved course name (or the raw bidang) so the card names the actual specialisation.
      const cn = typeof params.course_name === 'string' ? params.course_name : ''
      const bd = typeof params.bidang === 'string' ? params.bidang : ''
      out[k] = cn || bd || String(v)
    } else {
      out[k] = String(v)
    }
  }
  return out
}

// Code-health S3 #9: the API refuses an account number with fewer than 5 digits
// (a fat-finger / truncated-OCR fragment must never become a payout target). The
// form mirrors that floor client-side so the student sees WHICH field is wrong
// inline, before the round-trip.
// The FLOOR matches, and since TD-264 (owner ruling 2026-09-19) so does the word
// DIGIT: the api was narrowed to ASCII `0-9`, which is what `\d` means here. A
// digit-LIKE character (a superscript, an Arabic-Indic numeral) is not counted on
// either side, and is not a separate error — it just fails to reach the floor.
// drift-test: halatuju-web/src/lib/__tests__/payoutAccountDrift.test.ts
export function countDigits(s: string): number {
  return (s.match(/\d/g) || []).length
}
