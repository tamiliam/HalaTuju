"""Request #90 P2f1 part 2: the income-chip section of the band-shift report (key document v1.2), and the
``card_chips`` pass-through it reads (``income_doc_payload`` / ``income_chip_rows``). SHADOW: nothing live
calls either. Synthetic data only (invented names and numbers).
"""
import datetime
import io
from collections import Counter
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.scholarship import card_chips, card_chips_income
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.tests.factories import create_document, make_application

COLOURS = {'green', 'amber', 'red', 'grey'}
TODAY = datetime.date(2026, 6, 15)
INVENTED_NAME = 'INVENTED EARNER'
INVENTED_NRIC = '000101-14-5000'      # an agreed fake birth date (TD-843)
SERIALIZER = 'apps.scholarship.serializers.documents.ApplicantDocumentSerializer'


def str_payload(cur='current', **c):
    check = {'name': INVENTED_NAME, 'nric': INVENTED_NRIC, 'status': 'Lulus', 'year': '2026',
             'member': 'father', 'name_status': 'match', 'nric_status': 'match', 'current_status': cur,
             'ic_present': True, **c}
    return {'doc_type': 'str', 'str_check': check, 'authenticity': None}


def slip_payload(period):
    check = {'name': INVENTED_NAME, 'nric': INVENTED_NRIC, 'member': 'father', 'name_status': 'match',
             'nric_status': 'match', 'ic_present': True, 'points': [{'key': 'period', 'value': period}]}
    return {'doc_type': 'salary_slip', 'income_proof_check': check, 'authenticity': None}


class IncomeChipRowsTests(SimpleTestCase):
    """The pass-through itself (coordinator note): direct unit tests, not only through the report."""

    def test_str_current_old_and_new(self):
        rows = card_chips_income.income_chip_rows(str_payload('current'))
        self.assertEqual(dict(rows['new']),
                         {'recipient': 'green', 'ic_no': 'green', 'status': 'green', 'current': 'green'})
        self.assertEqual(dict(rows['old']).get('current'), 'green')

    def test_str_old_year_turns_red_under_v12(self):
        rows = card_chips_income.income_chip_rows(str_payload('stale'))
        self.assertEqual(dict(rows['old']).get('current'), 'amber')      # today: never red
        self.assertEqual(dict(rows['new'])['current'], 'red')            # v1.2: an old Year is red

    def test_str_no_ic_printed_is_a_grey_ic_no(self):
        rows = card_chips_income.income_chip_rows(str_payload('current', nric=''))
        self.assertEqual(dict(rows['new'])['ic_no'], 'grey')

    def test_old_side_is_the_live_fact_chips(self):
        from apps.scholarship import doc_chips
        p = str_payload('stale')
        live = [(c['key'], c['state']) for c in doc_chips.fact_chips(p) if c['kind'] == 'fact']
        self.assertEqual(card_chips_income.income_chip_rows(p)['old'], live)

    def test_salary_slip_date_ages(self):
        with mock.patch('apps.scholarship.doc_chips._slip_today', return_value=TODAY):
            for period, colour in (('Mar 2026', 'green'), ('Feb 2026', 'amber'), ('Jun 2025', 'amber'),
                                   ('May 2025', 'red')):
                with self.subTest(period=period):
                    new = dict(card_chips_income.income_chip_rows(slip_payload(period))['new'])
                    self.assertEqual(new['date'], colour)
                    self.assertEqual((new['name'], new['ic_no']), ('green', 'green'))

    def test_birth_certificate_adds_one_relationship_row_per_earner(self):
        bc = {'child_name': 'INVENTED CHILD', 'child_status': 'match', 'mother_name': 'INVENTED MOTHER',
              'mother_status': 'match', 'father_name': 'INVENTED FATHER', 'father_status': 'match'}
        new = dict(card_chips_income.income_chip_rows({'doc_type': 'birth_certificate', 'bc_check': bc,
                                                'authenticity': None})['new'])
        self.assertEqual((new['relationship_mother'], new['relationship_father']), ('green', 'green'))
        self.assertLessEqual(set(new.values()), COLOURS)

    def test_birth_certificate_with_no_father_named(self):
        bc = {'child_name': 'INVENTED CHILD', 'child_status': 'match', 'mother_name': 'INVENTED MOTHER',
              'mother_status': 'match', 'mother_nric': INVENTED_NRIC, 'father_name': '', 'father_status': ''}
        new = dict(card_chips_income.income_chip_rows({'doc_type': 'birth_certificate', 'bc_check': bc,
                                                'authenticity': None})['new'])
        self.assertEqual((new['relationship_mother'], new['relationship_father']), ('green', 'red'))

    def test_birth_certificate_wrong_type_caps_both_relationship_rows(self):
        bc = {'child_status': 'match', 'mother_status': 'match', 'father_name': 'INVENTED FATHER',
              'father_status': 'match'}
        p = {'doc_type': 'birth_certificate', 'bc_check': bc,
             'authenticity': {'status': 'not_bc', 'reason': ''}}
        new = dict(card_chips_income.income_chip_rows(p)['new'])
        self.assertEqual((new['relationship_mother'], new['relationship_father']), ('red', 'red'))

    def test_no_check_served_gives_no_new_rows(self):
        for dt in ('parent_ic', 'birth_certificate', 'guardianship_letter'):
            with self.subTest(dt=dt):
                self.assertEqual(card_chips_income.income_chip_rows({'doc_type': dt})['new'], [])

    def test_a_non_income_document_gives_no_new_rows(self):
        self.assertEqual(card_chips_income.income_chip_rows({'doc_type': 'invented_kind'}), {'old': [], 'new': []})

    def test_colours_only(self):
        for p in (str_payload('current'), str_payload('stale'), str_payload('unreadable')):
            rows = card_chips_income.income_chip_rows(p)
            self.assertLessEqual({c for _, c in rows['old'] + rows['new']}, COLOURS)

    def test_income_doc_types(self):
        self.assertEqual(card_chips_income.INCOME_DOC_TYPES,
                         ('str', 'salary_slip', 'epf', 'income_support_doc', 'parent_ic', 'birth_certificate',
                          'guardianship_letter'))


class IncomeDocPayloadTests(SimpleTestCase):
    def test_serializer_words_and_no_download_url(self):
        s = mock.MagicMock()
        doc = SimpleNamespace(doc_type='str', vision_fields={}, uploaded_at=TODAY)
        p = card_chips_income.income_doc_payload(doc, s)
        for key in ('doc_type', 'vision_fields', 'authenticity', 'uploaded_at', 'income_proof_check', 'str_check',
                    'support_doc_check', 'income_ic_check', 'bc_check', 'guardianship_check'):
            with self.subTest(key=key):
                self.assertIn(key, p)
        self.assertEqual(p['uploaded_at'], TODAY)
        s.get_str_check.assert_called_once_with(doc)
        s.get_download_url.assert_not_called()

    def test_the_default_is_the_officer_serializer_r1_s4(self):
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        s = card_chips_income._officer_serializer()
        self.assertIsInstance(s, AdminApplicantDocumentSerializer)
        self.assertEqual(s.chip_audience, 'officer')
        fake = mock.MagicMock()
        with mock.patch.object(card_chips_income, '_officer_serializer', return_value=fake) as made:
            p = card_chips_income.income_doc_payload(SimpleNamespace(doc_type='str', vision_fields={}))
        made.assert_called_once_with()
        fake.get_str_check.assert_called_once()
        self.assertIn('figure_refused', p)
        self.assertEqual((p['vision_run_at'], p['vision_error']), (None, None))

    def test_junk_vision_fields_read_as_empty(self):
        p = card_chips_income.income_doc_payload(SimpleNamespace(doc_type='epf', vision_fields=None), mock.MagicMock())
        self.assertEqual(p['vision_fields'], {})
        self.assertIsNone(p['uploaded_at'])


class IncomeTallyRenderTests(SimpleTestCase):
    def test_tally_keeps_open_and_submitted_apart(self):
        cases = [{'id': 1, 'submitted': False, 'cells': Counter({('str', 'current', 'amber', 'red'): 1})},
                 {'id': 2, 'submitted': True, 'cells': Counter({('str', 'current', 'amber', 'red'): 2})},
                 {'id': 3, 'submitted': False, 'cells': Counter({('str', 'current', 'green', 'green'): 1,
                                                                ('epf', 'date', '-', 'red'): 1})}]
        t = R.income_tally(cases)
        self.assertEqual(t[('str', 'open', 'current')], Counter({('amber', 'red'): 1, ('green', 'green'): 1}))
        self.assertEqual(t[('str', 'submitted', 'current')], Counter({('amber', 'red'): 2}))
        self.assertEqual(t[('epf', 'open', 'date')], Counter({('-', 'red'): 1}))

    def test_render_literal_lines(self):
        t = {('epf', 'open', 'date'): Counter({('-', 'red'): 1}),
             ('str', 'submitted', 'current'): Counter({('amber', 'red'): 2}),
             ('str', 'open', 'current'): Counter({('amber', 'red'): 1, ('green', 'green'): 1})}
        lines = R.render_income(t)
        self.assertTrue(lines[0].startswith('income_chips key document v1.2 (request #90 P2f1): '))
        self.assertTrue(lines[0].endswith('green amber red grey -'))
        self.assertEqual(lines[1:], [
            '[income str] open current:',
            '  green     1     0     0     0     0',
            '  amber     0     0     1     0     0',
            '[income str] submitted current:',
            '  amber     0     0     2     0     0',
            '[income epf] open date:',
            '  -         0     0     1     0     0',
        ])

    def test_relationship_rows_say_if_this_parent_is_the_earner_r2_s_b(self):
        """The payload serves no declared earner, so a birth certificate is counted for both parents; the
        report says each is only "if this parent is the earner"."""
        t = {('birth_certificate', 'open', 'relationship_father'): Counter({('-', 'red'): 1}),
             ('birth_certificate', 'open', 'child'): Counter({('green', 'green'): 1})}
        self.assertEqual(R.render_income(t)[1:], [
            '[income birth_certificate] open child:',
            '  green     1     0     0     0     0',
            '[income birth_certificate] open relationship_father (if this parent is the earner):',
            '  -         0     0     1     0     0',
        ])

    def test_render_nothing_is_the_heading_only(self):
        self.assertEqual(len(R.render_income({})), 1)


class IncomeCommandTests(TestCase):
    def _run(self, *args):
        out = io.StringIO()
        call_command('band_shift_report', '--allow-sqlite', *args, stdout=out)
        return out.getvalue()

    def test_income_section_counts_only_no_personal_data(self):
        open_app = make_application('shortlisted')
        done = make_application('profile_complete')
        create_document(open_app, 'str', storage_path='test/str.jpg')
        check = str_payload('stale')['str_check']
        with mock.patch(f'{SERIALIZER}.get_str_check', return_value=check):
            text = self._run('--ids', f'{open_app.id},{done.id}')
        self.assertIn('[income str] open current:', text)
        self.assertIn('[income str] open current:\n  amber     0     0     1     0     0', text)  # amber -> red
        self.assertIn('income_chip_failed=0 ids=', text)
        self.assertIn('errors=0', text)
        self.assertNotIn('[income str] submitted', text)
        for value in (INVENTED_NAME, INVENTED_NRIC, INVENTED_NRIC.replace('-', ''), 'str.jpg'):
            with self.subTest(value=value):
                self.assertNotIn(value, text)
        for app in (open_app, done):
            p = app.profile
            for value in (p.name, p.nric, p.nric.replace('-', '')):
                with self.subTest(value=value):
                    self.assertNotIn(value, text)

    def test_existing_lines_come_first_and_income_comes_after(self):
        make_application('shortlisted')
        lines = self._run().splitlines()
        heading = next(i for i, ln in enumerate(lines) if ln.startswith('income_chips key document v1.2'))
        self.assertTrue(lines[heading - 1].startswith('submitted_errors='))
        self.assertTrue(lines[-1].startswith('income_chip_failed='))

    def test_an_income_failure_never_sets_the_exit_code(self):
        open_app = make_application('shortlisted')
        with mock.patch.object(R, 'income_case', side_effect=RuntimeError('boom')):
            text = self._run()                                  # no SystemExit
        self.assertIn(f'income_chip_failed=1 ids={open_app.id}', text)
        self.assertIn('errors=0', text)
        self.assertNotIn('boom', text)

    def test_an_income_failure_names_the_exception_class_r1_s9(self):
        open_app = make_application('shortlisted')
        with mock.patch.object(R, 'income_case', side_effect=KeyError('invented secret text')):
            text = self._run()
        self.assertIn(f'income_chip_failed=1 ids={open_app.id}:KeyError\n', text)
        self.assertNotIn('invented secret text', text)

    def test_the_report_reads_the_officer_payload_r1_s4(self):
        open_app = make_application('shortlisted')
        create_document(open_app, 'str', storage_path='test/str.jpg')
        with mock.patch.object(card_chips_income, '_officer_serializer', wraps=card_chips_income._officer_serializer) as made:
            text = self._run('--ids', str(open_app.id))
        made.assert_called_with()                             # the report's, and the verdict's Income card (live since P2f2c)
        self.assertIn('income_chip_failed=0 ids=', text)
