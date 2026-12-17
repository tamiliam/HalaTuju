"""TD-1457 Part 1 (salary_doc 1.7.0): a parent's income declaration in the payslip slot names the STUDENT in its
body, while the parent signs it and writes only an IC under the signature. The reader now takes the SIGNER as
"name" / "nric" (never the subject named in the body), leaves the name empty when it is not printed, and reads
the signing date ("Tarikh") as "signed_date". The identity check serves it as the point 'signedDate'; the v1.2
Date chip falls back to it when no pay period is printed. A normal payslip is read and chipped as before.
Every value here is invented (no real name, IC number or document text)."""
import datetime
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips_income as V
from apps.scholarship import doc_chips_student as S
from apps.scholarship.income_engine import identity_checks as ic
from apps.scholarship.model_table import MODELS
from apps.scholarship.vision import schemas

TODAY = datetime.date(2026, 12, 15)
NRIC = '700101-14-5000'          # invented (an agreed fake birth date, TD-843)


def _today():
    return mock.patch('apps.scholarship.doc_chips._slip_today', return_value=TODAY)


class TheReaderTests(SimpleTestCase):
    def test_the_slot_reads_its_named_constants(self):
        self.assertIs(schemas._FIELD_SCHEMAS['salary_slip'], schemas.SALARY_SLIP_SCHEMA)
        self.assertIs(schemas._DOC_HINTS['salary_slip'], schemas.SALARY_SLIP_HINT)

    def test_the_schema_has_the_signing_date_and_gemini_takes_it(self):
        props = schemas.SALARY_SLIP_SCHEMA['properties']
        self.assertEqual(props['signed_date'], {'type': 'string'})
        for key in ('name', 'nric', 'employer', 'currency', 'gross_income', 'net_income', 'gross_income_ytd',
                    'period', 'warnings'):
            self.assertIn(key, props)
        self.assertEqual(schemas.gemini_schema_problems(schemas.SALARY_SLIP_SCHEMA), [])

    def test_the_prompt_names_the_signer_never_the_subject(self):
        hint = schemas.SALARY_SLIP_HINT
        for words in ('DECLARATION', 'AKUAN', 'the person who SIGNS', 'NEVER the person the form is about',
                      'IC number written under the signature', 'leave "name" EMPTY', '"signed_date"', 'Tarikh'):
            self.assertIn(words, hint)

    def test_a_normal_payslip_is_still_the_employee(self):
        hint = schemas.SALARY_SLIP_HINT
        self.assertIn('"name" = the EMPLOYEE\'s / recipient\'s full name', hint)
        self.assertIn('"period" = the pay month/year', hint)
        self.assertIn('leave "signed_date" empty', hint)

    def test_the_salary_model_pins_both_constants(self):
        pins = MODELS['salary_doc']['pins']
        for name in ('SALARY_SLIP_SCHEMA', 'SALARY_SLIP_HINT'):
            self.assertIn(('apps/scholarship/vision/schemas.py', name), pins)


def _slip_doc(**fields):
    return SimpleNamespace(doc_type='salary_slip', application=object(), vision_fields={'fields': fields})


def _check(doc):
    with mock.patch.object(ic, '_proof_member', return_value='father'), \
            mock.patch.object(ic, '_member_ic_doc', return_value=None), \
            mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
            mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
        return ic.student_income_proof_check(doc)


class TheIdentityCheckTests(SimpleTestCase):
    def test_the_signing_date_is_a_point(self):
        got = _check(_slip_doc(nric=NRIC, gross_income='RM900', signed_date='12/11/2026'))
        self.assertEqual(got['points'], [{'key': 'amount', 'value': 'RM900'},
                                         {'key': 'signedDate', 'value': '12/11/2026'}])
        self.assertEqual(got['name'], '')

    def test_a_normal_payslip_serves_what_it_did(self):
        got = _check(_slip_doc(name='SAMPLE EARNER', gross_income='RM2,000', period='Nov 2026'))
        self.assertEqual(got['points'], [{'key': 'amount', 'value': 'RM2,000'},
                                         {'key': 'period', 'value': 'Nov 2026'}])


def _slip(points, **check):
    c = {'name_status': 'no_ref', 'nric': NRIC, 'nric_status': 'match', 'points': points}
    c.update(check)
    return {'doc_type': 'salary_slip', 'income_proof_check': c}


class TheDateChipTests(SimpleTestCase):
    def test_no_period_reads_the_signing_date(self):
        with _today():
            rows = V.v11_income_proof_rows(_slip([{'key': 'signedDate', 'value': '12/11/2026'}]))
        self.assertEqual(rows[-1], ('date', 'verified', 'current', False))

    def test_a_printed_period_wins_over_the_signing_date(self):
        points = [{'key': 'period', 'value': 'May 2025'}, {'key': 'signedDate', 'value': '12/11/2026'}]
        with _today():
            self.assertEqual(V.v11_income_proof_rows(_slip(points))[-1], ('date', 'not', 'stale', False))

    def test_a_normal_payslip_is_unchanged(self):
        with _today():
            self.assertEqual(V.v11_income_proof_rows(_slip([{'key': 'period', 'value': 'Nov 2026'}]))[-1],
                             ('date', 'verified', 'current', False))
            self.assertEqual(V.v11_income_proof_rows(_slip([]))[-1], ('date', 'partial', 'unknown', False))

    def test_the_epf_statement_never_reads_a_signing_date(self):
        doc = {'doc_type': 'epf', 'income_proof_check': {
            'name_status': 'match', 'nric': NRIC, 'nric_status': 'match',
            'points': [{'key': 'signedDate', 'value': '12/11/2026'}]}}
        with _today():
            self.assertEqual(V.v11_income_proof_rows(doc)[-1], ('date', 'partial', 'unknown', False))

    def test_the_student_screen_shows_no_new_plain_chip(self):
        doc = _slip([{'key': 'amount', 'value': 'RM900'}, {'key': 'signedDate', 'value': '12/11/2026'}])
        keys = [chip['key'] for chip in S.chips_for(doc)]
        self.assertNotIn('signedDate', keys)
        self.assertIn('amount', keys)
