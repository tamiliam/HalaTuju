"""TD-843 guard: IC-like numbers in these test files must be obviously fake.

A Malaysian IC is YYMMDD-SS-NNNN. An IC-shaped run (6-2-4 digits, with up to three
non-digit characters between the parts) with a month of 01-12 and a day of 01-31 is
allowed only when it is an agreed fake: birth date 030303 or 000101 (any state, any
serial). A file in EXCEPTIONS may keep up to a set count of other numbers; each has
its reason. Failures print file:line only, never the digits. Later chunks add their
files here.
"""
import re
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent

#: Files already cleaned. Add each new chunk's files here (a later chunk switches this to a folder glob).
GUARDED_FILES = [
    '../../courses/tests/test_a35_views_split_pinning.py',
    '../../courses/tests/test_admin_export.py',
    '../../courses/tests/test_auth.py',
    '../../courses/tests/test_email_verification.py',
    '../../courses/tests/test_nric_claim.py',
    '../../courses/tests/test_nric_gate.py',
    '../../courses/tests/test_nric_gate_integration.py',
    '../../courses/tests/test_outcomes.py',
    '../../courses/tests/test_phone_verification.py',
    '../../courses/tests/test_profile_fields.py',
    '../../courses/tests/test_quiz.py',
    '../../courses/tests/test_saved_courses.py',
    '../../courses/tests/test_student_search_filter.py',
    '../../reports/tests/test_views.py',
    'factories.py',
    'fixtures/a34_golden_verdicts.json',
    'fixtures/a38_money_goldens.json',
    'fixtures/doc_chip_parity.json',
    'fixtures/slips/slip_a.json',
    'fixtures/slips/slip_b.json',
    'fixtures/slips/slip_c.json',
    'fixtures/slips/slip_d.json',
    'fixtures/slips/slip_e.json',
    'fixtures_epf.py',
    'test_a17_upload_no_overwrite.py',
    'test_a34_golden_documents.py',
    'test_a34_golden_verdicts.py',
    'test_a38_money_goldens.py',
    'test_academic_engine.py',
    'test_academic_slip_fixes.py',
    'test_access_audit.py',
    'test_admin_detail_payload.py',
    'test_admin_scholarship.py',
    'test_ai_outage.py',
    'test_anomaly_engine.py',
    'test_api.py',
    'test_application_search.py',
    'test_assignable_stage_gate.py',
    'test_assignment.py',
    'test_assignment_write_permission.py',
    'test_backfill_untagged_income_docs.py',
    'test_backfill_verdict_engine_version.py',
    'test_bank_account.py',
    'test_bc_parse.py',
    'test_billing_page_accuracy.py',
    'test_billing_usage.py',
    'test_birth_state.py',
    'test_birth_state_followups.py',
    'test_birth_state_td376_377.py',
    'test_bursary_agreement.py',
    'test_bursary_funds_contract.py',
    'test_certificate_parser.py',
    'test_check2_queries.py',
    'test_chosen_programme_institution.py',
    'test_cleanup_orphan_blobs.py',
    'test_comprehension.py',
    'test_confirm_pathway.py',
    'test_consent.py',
    'test_contract_cutover.py',
    'test_contracts.py',
    'test_corpus_gaps_c1.py',
    'test_corpus_gaps_c2.py',
    'test_criteria.py',
    'test_criteria_accessors.py',
    'test_criteria_equivalence.py',
    'test_criteria_readers.py',
    'test_current_application_scope.py',
    'test_decision_reopen.py',
    'test_deferred_holds.py',
    'test_details.py',
    'test_doc_chips.py',
    'test_doc_chips_income.py',
    'test_doc_chips_str.py',
    'test_doc_parse.py',
    'test_doc_signatures.py',
    'test_document_replace_blocker.py',
    'test_document_snapshot.py',
    'test_documents.py',
    'test_electricity_signatures.py',
    'test_epf_contribution_fallback.py',
    'test_eval_doc_recognition.py',
    'test_extract_fields.py',
    'test_fact_bands.py',
    'test_family.py',
    'test_family_profile_link.py',
    'test_funding_estimate.py',
    'test_gap_engine.py',
    'test_gemini_phase2a.py',
    'test_genuineness.py',
    'test_guarantor_ic_pending.py',
    'test_guardian_letter_relationship.py',
    'test_help_engine.py',
    'test_help_view.py',
    'test_helper_characterisation.py',
    'test_household_size_confirm.py',
    'test_ic_capture.py',
    'test_identity_lock.py',
    'test_identity_lock_taking.py',
    'test_imaging.py',
    'test_in_programme.py',
    'test_income_declarations.py',
    'test_income_engine.py',
    'test_income_evidence_homes.py',
    'test_income_route_reconcile.py',
    'test_income_route_switch.py',
    'test_income_str_consistency.py',
    'test_income_whose_str_vouches.py',
    'test_informal_payslip_followup.py',
    'test_institution_fill.py',
    'test_institution_same_switch.py',
    'test_intake_fields.py',
    'test_interview_comms.py',
    'test_interview_scheduling.py',
    'test_layer0_check2.py',
    'test_layer0_config_screen.py',
    'test_layer0_questions.py',
    'test_layer0_snapshot.py',
    'test_matric_parse.py',
    'test_models.py',
    'test_module_flags.py',
    'test_my_activity.py',
    'test_no_gitignored_corpus.py',
    'test_nric_lock_release.py',
    'test_ocr11_empty_read.py',
    'test_ocr15_parent_ic_rules.py',
    'test_ocr15_parent_ic_rules_wiring.py',
    'test_ocr15_parent_ic_text.py',
    'test_ocr15_partb_marker_place.py',
    'test_ocr_first_dryrun_truth.py',
    'test_ocr_keep.py',
    'test_offer_asasi.py',
    'test_offer_course_proof.py',
    'test_offer_date_rule.py',
    'test_offer_empty_pick.py',
    'test_offer_exact.py',
    'test_offer_fresh_read.py',
    'test_offer_h2_review11.py',
    'test_offer_h2_review7.py',
    'test_offer_h2_review9.py',
    'test_offer_ic.py',
    'test_offer_ic_not_printed.py',
    'test_offer_link.py',
    'test_offer_owner_words.py',
    'test_offer_parse_pismp.py',
    'test_offer_parse_s5.py',
    'test_offer_parse_uitm.py',
    'test_offer_parse_ukm.py',
    'test_offer_parse_um.py',
    'test_offer_parse_umk.py',
    'test_offer_parse_umpsa.py',
    'test_offer_parse_ums_s1c.py',
    'test_offer_parse_unimap.py',
    'test_offer_parse_unimas.py',
    'test_offer_parse_unisza.py',
    'test_offer_parse_university.py',
    'test_offer_parse_upsi.py',
    'test_offer_parse_usm.py',
    'test_offer_parse_utem.py',
    'test_offer_parse_uthm.py',
    'test_offer_parse_uum.py',
    'test_offer_parser.py',
    'test_offer_pathway.py',
    'test_offer_read_scorer.py',
    'test_offer_reader.py',
    'test_offer_reader_doors.py',
    'test_offer_reader_doors_more.py',
    'test_offer_realign.py',
    'test_offer_replay.py',
    'test_offer_review_page.py',
    'test_offer_rulings.py',
    'test_offer_s4_dry_run.py',
    'test_offer_s6_narrowing.py',
    'test_offer_s6_review.py',
    'test_offer_s6_review2.py',
    'test_offer_s6_review3.py',
    'test_offer_s6_review4.py',
    'test_offer_s6_review5.py',
    'test_offer_s6_review6.py',
    'test_offer_ums_round3.py',
    'test_one_clean_cluster.py',
    'test_open_cohort_scope.py',
    'test_org_admin_powers.py',
    'test_org_config.py',
    'test_org_gates.py',
    'test_parent_ic_dryrun.py',
    'test_parent_income.py',
    'test_pathway_engine.py',
    'test_pathway_private_arm_switch.py',
    'test_pdf_ink.py',
    'test_pdf_intake.py',
    'test_pension.py',
    'test_phase_c.py',
    'test_poly_diploma_parse.py',
    'test_profile_engine.py',
    'test_profile_refine.py',
    'test_qc_gate.py',
    'test_query_sla.py',
    'test_query_stage_gate.py',
    'test_reextract.py',
    'test_refresh_profiles.py',
    'test_rejection_chip.py',
    'test_reminders.py',
    'test_repair_confirmed_pathway.py',
    'test_replay_guards.py',
    'test_replay_r2.py',
    'test_reporting_date.py',
    'test_reprocess_ic.py',
    'test_req59_parent_ic_second_opinion.py',
    'test_req67_ic_layout.py',
    'test_req67_ic_name_alignment.py',
    'test_req78_decision_links.py',
    'test_req78_match_bands.py',
    'test_request56_name_misread.py',
    'test_reread_academic_ocr.py',
    'test_rerun_rejudge.py',
    'test_reslot_income_doc.py',
    'test_resolution.py',
    'test_results_kind_issuers.py',
    'test_review_nudges.py',
    'test_review_sla.py',
    'test_reviewer_query_s2.py',
    'test_reviewer_reschedule_lead.py',
    'test_round_finished.py',
    'test_salary_signatures.py',
    'test_scholar_money.py',
    'test_scholars_endpoints.py',
    'test_school_leaving_fields.py',
    'test_school_leaving_signatures.py',
    'test_search_term_header.py',
    'test_sentry_scrub.py',
    'test_signature_genuineness_wiring.py',
    'test_slip_check_matrix.py',
    'test_slip_fixtures.py',
    'test_slip_school.py',
    'test_source_console.py',
    'test_spend_report.py',
    'test_sponsor_pool.py',
    'test_sponsorship.py',
    'test_stpm_asks.py',
    'test_stpm_marks.py',
    'test_stpm_parse.py',
    'test_str_ic_slots.py',
    'test_submission_review.py',
    'test_submit_school_guard.py',
    'test_system_health.py',
    'test_tag_override_full_name.py',
    'test_td079_resolution_reads_and_deletes.py',
    'test_td115_slot_constraint.py',
    'test_td119_non_earner_str_card.py',
    'test_td229_contract_per_gift.py',
]

#: Explicit exceptions: {file: allowed count of non-fake runs}. Chunk 1 has none.
#: Chunk 2: these ICs go through the claim endpoint's age check (15-23 by calendar year), so a
#: 2003 fake stops passing on 1 January 2027 and a 2000 fake fails now. They stay until that
#: check can be given a fixed "today" in tests (TD-843 chunk 2 note).
EXCEPTIONS = {
    '../../courses/tests/test_nric_claim.py': 19,
    '../../courses/tests/test_profile_fields.py': 6,
    # Chunk 3: the minor-age cases need a birth year of 2009 or later and no agreed fake has one;
    # the birth-state files and test_criteria_readers.py push the numbers through the claim
    # endpoint's 15-23 age check.
    'test_anomaly_engine.py': 1,
    'test_birth_state.py': 2,
    'test_birth_state_followups.py': 3,
    'test_birth_state_td376_377.py': 7,
    'test_bursary_agreement.py': 1,
    'test_consent.py': 2,
    'test_criteria_readers.py': 2,
    'test_details.py': 1,
    # Chunk 4: the parent-IC rule files test the parent-older-than-the-student age rule, the bad-date
    # and leap-year rules and one-digit birth-year misreads, which no agreed fake date can carry; a
    # few other numbers must stay a minor, or keep a different distance from a neighbour.
    'test_guarantor_ic_pending.py': 1,
    'test_in_programme.py': 1,
    'test_income_evidence_homes.py': 1,
    'test_ocr15_parent_ic_rules.py': 32,
    'test_ocr15_parent_ic_rules_wiring.py': 11,
    # Chunk 5: three IC-age cases need a real age or a bad date (30 February, born 2020, born 1940), and
    # two numbers are not ICs at all (a phone number that only looks like one, a six-year-old test case).
    'test_offer_ic.py': 3,
    'test_offer_parse_ukm.py': 2,
    'test_offer_parse_umk.py': 1,
    # Chunk 6: the parent-IC files keep parents older than the student (the 15-year rule, so a 000101
    # parent cannot sit beside a 030303 student), one father's card in the name-alignment file goes
    # through the same parent read (2 hits, one person), and one number is a deliberate fullwidth copy
    # kept to test non-ASCII digits.
    'test_offer_ums_round3.py': 1,
    'test_parent_ic_dryrun.py': 6,
    'test_req59_parent_ic_second_opinion.py': 18,
    'test_req67_ic_name_alignment.py': 2,
    # Chunk 7: one number is a deliberate minor (born 2010) for the under-18 sponsorship rules, which no
    # agreed fake date can carry.
    'test_sponsorship.py': 1,
}

_RUN = re.compile(r'(?<!\d)(\d{2})(\d{2})(\d{2})\D{0,3}(\d{2})\D{0,3}(\d{4})(?!\d)')


def _is_fake(m):
    return m.group(1) + m.group(2) + m.group(3) in ('030303', '000101')


def _offenders(rel):
    out = []
    text = (TESTS_DIR / rel).read_text(encoding='utf-8')
    for n, line in enumerate(text.splitlines(), 1):
        for m in _RUN.finditer(line):
            if 1 <= int(m.group(2)) <= 12 and 1 <= int(m.group(3)) <= 31 and not _is_fake(m):
                out.append(n)
    return out


@pytest.mark.parametrize('rel', GUARDED_FILES)
def test_no_real_looking_ic(rel):
    bad = _offenders(rel)
    allowed = EXCEPTIONS.get(rel, 0)
    assert len(bad) <= allowed, (
        'IC-like number that is not an agreed fake at: '
        + ', '.join('%s:%d' % (rel, n) for n in bad))


def test_guard_files_exist():
    assert GUARDED_FILES
    for rel in GUARDED_FILES:
        assert (TESTS_DIR / rel).is_file(), rel
