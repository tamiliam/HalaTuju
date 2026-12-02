"""TD-843 guard: IC-like numbers in these test files must be obviously fake.

A Malaysian IC is YYMMDD-SS-NNNN. An IC-shaped run (6-2-4 digits, optional single
dash or space) with a valid date is allowed only when it is an agreed fake:
  - birth date 030303 or 000101 (any state, any serial); or
  - state code 14, serial starting with 0, date YY0101 or YYMM01.
Failures print file:line only, never the digits. Later chunks add their files here.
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
    'test_academic_slip_fixes.py',
    'test_access_audit.py',
    'test_admin_detail_payload.py',
    'test_assignable_stage_gate.py',
    'test_assignment.py',
    'test_backfill_verdict_engine_version.py',
    'test_bank_account.py',
    'test_billing_page_accuracy.py',
    'test_billing_usage.py',
    'test_bursary_funds_contract.py',
    'test_chosen_programme_institution.py',
    'test_cleanup_orphan_blobs.py',
    'test_comprehension.py',
    'test_contract_cutover.py',
    'test_corpus_gaps_c2.py',
    'test_current_application_scope.py',
    'test_doc_chips.py',
    'test_doc_chips_str.py',
    'test_doc_parse.py',
    'test_electricity_signatures.py',
    'test_epf_contribution_fallback.py',
    'test_funding_estimate.py',
    'test_genuineness.py',
    'test_guardian_letter_relationship.py',
    'test_household_size_confirm.py',
    'test_imaging.py',
    'test_income_route_reconcile.py',
    'test_income_route_switch.py',
    'test_income_str_consistency.py',
    'test_informal_payslip_followup.py',
    'test_institution_fill.py',
    'test_institution_same_switch.py',
    'test_layer0_check2.py',
    'test_layer0_config_screen.py',
    'test_layer0_questions.py',
    'test_no_gitignored_corpus.py',
    'test_slip_fixtures.py',
]

#: Explicit exceptions: {file: allowed count of non-fake runs}. None for chunk 1.
#: Chunk 2: these ICs go through the claim endpoint's age check (15-23 by calendar year), so a
#: 2003 fake stops passing on 1 January 2027 and a 2000 fake fails now. They stay until that
#: check can be given a fixed "today" in tests (TD-843 chunk 2 note).
EXCEPTIONS = {
    '../../courses/tests/test_nric_claim.py': 19,
    '../../courses/tests/test_profile_fields.py': 6,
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
