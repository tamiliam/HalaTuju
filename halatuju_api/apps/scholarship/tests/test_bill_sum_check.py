"""TD-1425 (batch 75): the money check on an AI read of a TNB bill (`doc_parse_tnb.check_ai_bill_sums`).

A TNB photo bill whose summary box prints Tunggakan 190.40, Caj Semasa 48.21, Penggenapan -0.01 and
Jumlah Bil 238.60 was handed on by the photo reader and read by the AI with the ARREARS as the current
charge. When the bill text passes the photo reader's own money proof, the AI's two money figures are
set to the proven ones. Synthetic text and reads only; every AI call is mocked.
"""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from apps.scholarship import vision
from apps.scholarship.doc_parse import parse_by_labels
from apps.scholarship.doc_parse_tnb import (BILL_SUM_CHECK_KEY, BILL_SUM_CHECK_VERSION, _one_bill,
                                            _proven_money, _same_period, ai_money_cents, check_ai_bill_sums,
                                            parse_tnb_photo)

# The photo layout (labels on their own lines, "RM <figure>" with a space), with a holder name the
# photo reader cannot prove (no parentage connector), so the reader hands the bill to the AI.
_BILL = """Bil Elektrik Anda
Tenaga Nasional Berhad
Tarikh Bil
05 Mei 2026
Tempoh Bil
04.04.2026 - 03.05.2026
No. Invois
123456789012
TAN AH TESTER
12 JALAN UJIAN
TAMAN TEST
50000 KUALA LUMPUR
WP KUALA LUMPUR
Jumlah Perlu Dibayar
RM 238.60
Tunggakan
RM 190.40
Caj Semasa
RM 48.21
Penggenapan
RM -0.01
Jumlah Bil
RM 238.60
Sila Bayar Sebelum
Butiran Caj
Caj Semasa
48.21
"""
_ON = override_settings(OCR_FIRST_TNB_PHOTO_ENABLED=True)
_SEAM = 'apps.scholarship.vision._call_gemini_json'


def _ai(amount, unpaid='', warnings=None):
    return {'name': 'TAN AH TESTER', 'address': '12 JALAN UJIAN', 'amount': amount, 'unpaid_balance': unpaid,
            'billing_period': '04.04.2026 - 03.05.2026', 'bill_date': '05.05.2026', 'account_no': '',
            'usage_kwh': '', 'tariff': '', 'warnings': list(warnings or [])}


def _read(text, answer, doc_type='electricity_bill'):
    with mock.patch(_SEAM, return_value=answer) as seam:
        out = vision.extract_document_fields(text, doc_type)
    seam.assert_called_once()
    return out


class TestTheProof(SimpleTestCase):
    def test_the_bill_proves_its_summary(self):
        self.assertEqual(_proven_money(_BILL)[1][:2], ('190.40', '48.21'))

    @_ON
    def test_the_photo_reader_hands_this_bill_to_the_ai(self):
        # The money proof passes; the holder step refuses, so the AI reads the bill (live: switch on).
        self.assertIsNone(parse_tnb_photo(_BILL))
        self.assertIsNone(parse_by_labels('electricity_bill', _BILL))

    def test_ai_money_cents(self):
        for value, cents in (('RM48.21', 4821), ('RM 48.21', 4821), ('48.21', 4821), ('RM -0.01', -1),
                             ('-RM0.01', -1), ('RM-0.01', -1), ('1,234.5', 123450), ('rm 190.40', 19040),
                             ('RM190', 19000)):
            with self.subTest(value=value):
                self.assertEqual(ai_money_cents(value), cents)
        for value in ('', None, 'RM', 'abc', 'RM48.21 RM1.00', '--1.00', '-RM-1.00', '48.215'):
            with self.subTest(value=value):
                self.assertIsNone(ai_money_cents(value))


class TestTheCheckOnTheAiRead(SimpleTestCase):
    @_ON
    def test_the_arrears_read_as_the_charge_is_swapped(self):
        out = _read(_BILL, _ai('RM190.40'))
        self.assertEqual((out['fields']['amount'], out['fields']['unpaid_balance']), ('RM48.21', 'RM190.40'))
        self.assertEqual(out[BILL_SUM_CHECK_KEY], {'version': BILL_SUM_CHECK_VERSION, 'action': 'swapped',
                                                   'changed': ['amount', 'unpaid_balance']})
        self.assertEqual(len(out['warnings']), 1)
        self.assertIn('RM48.21', out['warnings'][0])
        self.assertNotIn('field', out['warnings'][0].lower())
        self.assertEqual(out['fields']['name'], 'TAN AH TESTER')     # nothing else moves

    def test_a_full_swap_and_arrears_in_both_are_swapped(self):
        for unpaid in ('RM48.21', 'RM190.40', '190.40'):
            with self.subTest(unpaid=unpaid):
                out = _read(_BILL, _ai('RM190.40', unpaid))
                self.assertEqual(out[BILL_SUM_CHECK_KEY]['action'], 'swapped')
                self.assertEqual(out['fields']['unpaid_balance'], 'RM190.40')

    def test_a_correct_read_is_left_alone(self):
        for amount, unpaid in (('RM48.21', 'RM190.40'), ('RM 48.21', '190.40'), ('48.21', ''), ('', '')):
            with self.subTest(amount=amount, unpaid=unpaid):
                out = _read(_BILL, _ai(amount, unpaid, warnings=['The bill is slightly blurred.']))
                self.assertNotIn(BILL_SUM_CHECK_KEY, out)
                self.assertEqual((out['fields']['amount'], out['fields']['unpaid_balance']), (amount, unpaid))
                self.assertEqual(out['warnings'], ['The bill is slightly blurred.'])

    def test_any_other_disagreement_takes_the_proven_figures(self):
        # The total as the charge and a stray figure as the arrears: both set from the summary.
        out = _read(_BILL, _ai('RM238.60', 'RM12.00'))
        self.assertEqual((out['fields']['amount'], out['fields']['unpaid_balance']), ('RM48.21', 'RM190.40'))
        self.assertEqual(out[BILL_SUM_CHECK_KEY]['action'], 'corrected')
        self.assertEqual(out[BILL_SUM_CHECK_KEY]['changed'], ['amount', 'unpaid_balance'])

    def test_only_the_disagreeing_figure_changes_and_a_blank_stays_blank(self):
        out = _read(_BILL, _ai('RM48.21', 'RM238.60'))
        self.assertEqual((out['fields']['amount'], out['fields']['unpaid_balance']), ('RM48.21', 'RM190.40'))
        self.assertEqual(out[BILL_SUM_CHECK_KEY]['changed'], ['unpaid_balance'])
        out = _read(_BILL, _ai('RM50.00'))
        self.assertEqual((out['fields']['amount'], out['fields']['unpaid_balance']), ('RM48.21', ''))
        out = _read(_BILL, _ai('RM48.2l'))          # an unreadable figure cannot agree
        self.assertEqual(out['fields']['amount'], 'RM48.21')

    def test_no_total_leaves_the_read_alone(self):
        no_total = _BILL.replace('Jumlah Bil\nRM 238.60\n', 'Jumlah Bil\n')
        self.assertIsNone(_proven_money(no_total))
        out = _read(no_total, _ai('RM190.40'))
        self.assertNotIn(BILL_SUM_CHECK_KEY, out)
        self.assertEqual(out['fields']['amount'], 'RM190.40')

    def test_a_summary_that_does_not_add_up_leaves_the_read_alone(self):
        out = _read(_BILL.replace('Jumlah Bil\nRM 238.60', 'Jumlah Bil\nRM 238.70'), _ai('RM190.40'))
        self.assertEqual(out['fields']['amount'], 'RM190.40')

    def test_rounding_up_and_down(self):
        up = _BILL.replace('RM -0.01', 'RM 0.02').replace('RM 238.60', 'RM 238.63')
        down = _BILL.replace('RM -0.01', 'RM -0.05').replace('RM 238.60', 'RM 238.56')
        bare = _BILL.replace('RM -0.01', 'RM\n-0.01')
        for text in (up, down, bare):
            with self.subTest(text=text[-200:]):
                self.assertEqual(_read(text, _ai('RM190.40'))['fields']['amount'], 'RM48.21')
        too_big = _BILL.replace('RM -0.01', 'RM -0.06').replace('RM 238.60', 'RM 238.55')
        self.assertEqual(_read(too_big, _ai('RM190.40'))['fields']['amount'], 'RM190.40')

    def test_a_negative_charge_proves_nothing(self):
        text = (_BILL.replace('RM 190.40', 'RM 288.61').replace('RM 48.21', 'RM -50.00')
                .replace('Caj Semasa\n48.21', 'Caj Semasa\n-50.00'))
        self.assertIsNone(_proven_money(text))
        self.assertEqual(_read(text, _ai('RM288.61'))['fields']['amount'], 'RM288.61')

    def test_an_itemised_charge_that_differs_proves_nothing(self):
        text = _BILL.replace('Caj Semasa\n48.21', 'Caj Semasa\n190.40')
        self.assertEqual(_read(text, _ai('RM190.40'))['fields']['amount'], 'RM190.40')

    def test_a_non_tnb_bill_is_left_alone(self):
        for text in (_BILL + 'Sarawak\n', _BILL.replace('Tenaga Nasional Berhad', 'SESB'),
                     _BILL.replace('Tenaga Nasional Berhad\n', '').replace('Bil Elektrik Anda\n', 'Bil\n')):
            with self.subTest(text=text[:40]):
                out = _read(text, _ai('RM190.40'))
                self.assertNotIn(BILL_SUM_CHECK_KEY, out)
                self.assertEqual(out['fields']['amount'], 'RM190.40')

    def test_other_document_types_and_errors_are_left_alone(self):
        out = _read(_BILL, {**_ai('RM190.40')}, doc_type='water_bill')
        self.assertNotIn(BILL_SUM_CHECK_KEY, out)
        self.assertEqual(out['fields']['amount'], 'RM190.40')
        out = _read(_BILL, {'_error': 'boom'})
        self.assertEqual(out, {'fields': {}, 'warnings': [], 'error': 'boom'})
        self.assertEqual(check_ai_bill_sums(_BILL, {'fields': {}, 'warnings': [], 'error': 'x'})['error'], 'x')

    def test_an_image_read_has_no_text_to_check(self):
        from apps.scholarship.vision.gemini_read import bill_sum_checked
        out = bill_sum_checked('electricity_bill', '', {'fields': {'amount': 'RM190.40'}, 'warnings': [], 'error': ''})
        self.assertEqual(out['fields']['amount'], 'RM190.40')


def _figures(out):
    return out['fields']['amount'], out['fields']['unpaid_balance']


# An OLDER bill printed before the newer one in the same text (review M1): a different period and box.
_OLDER = (_BILL.replace('RM 190.40', 'RM 100.00').replace('RM 48.21', 'RM 50.00').replace('RM -0.01', 'RM 0.00')
          .replace('RM 238.60', 'RM 150.00').replace('Caj Semasa\n48.21', 'Caj Semasa\n50.00')
          .replace('04.04.2026 - 03.05.2026', '04.03.2026 - 03.04.2026').replace('05 Mei 2026', '05 Apr 2026'))


class TestRoundTwo(SimpleTestCase):
    """rev75 round 1: one bill only, the same period, an off switch, a blank amount filled, sign and shape cases."""

    def test_two_bills_in_one_text_prove_nothing(self):
        self.assertIsNotNone(_proven_money(_OLDER + _BILL))       # the first box alone would pass
        for answer in (_ai('RM48.21', 'RM190.40'), _ai('RM190.40')):
            with self.subTest(answer=answer['amount']):
                out = _read(_OLDER + _BILL, answer)
                self.assertNotIn(BILL_SUM_CHECK_KEY, out)
                self.assertEqual(out['fields']['amount'], answer['amount'])
        out = _read(_BILL + 'Jumlah Bil\nRM 10.00\n', _ai('RM190.40'))   # a second Jumlah Bil box too
        self.assertEqual(out['fields']['amount'], 'RM190.40')

    def test_a_read_of_another_period_is_left_alone(self):
        # Round 4 (rev75c): a blank AI period moved to this list; it no longer passes as "the same bill".
        for period in ('04.03.2026 - 03.04.2026', 'April 2026', '04/04/2026 - 03/05/2026', ''):
            with self.subTest(period=period):
                out = _read(_BILL, {**_ai('RM190.40'), 'billing_period': period})
                self.assertNotIn(BILL_SUM_CHECK_KEY, out)
                self.assertEqual(out['fields']['amount'], 'RM190.40')
        for period in ('04.04.2026 03.05.2026', '04.04.2026-03.05.2026'):
            with self.subTest(period=period):
                out = _read(_BILL, {**_ai('RM190.40'), 'billing_period': period})
                self.assertEqual(out['fields']['amount'], 'RM48.21')

    def test_the_off_switch(self):
        from apps.scholarship.doc_parse_tnb import bill_sum_check_on
        for value, on in ((False, False), ('0', False), ('off', False), (' False ', False), ('no', False),
                          (True, True), ('1', True), ('', True), (None, True)):
            with self.subTest(value=value), override_settings(BILL_SUM_CHECK_ENABLED=value):
                self.assertEqual(bill_sum_check_on(), on)
                self.assertEqual(_read(_BILL, _ai('RM190.40'))['fields']['amount'], 'RM48.21' if on else 'RM190.40')

    def test_a_blank_amount_is_filled_when_the_unpaid_balance_is_corrected(self):
        out = _read(_BILL, _ai('', 'RM12.00'))
        self.assertEqual(_figures(out), ('RM48.21', 'RM190.40'))
        self.assertEqual(out[BILL_SUM_CHECK_KEY]['changed'], ['amount', 'unpaid_balance'])

    def test_credit_arrears(self):
        credit = _BILL.replace('RM 190.40', 'RM -20.00').replace('RM 238.60', 'RM 28.20')
        self.assertEqual(_proven_money(credit)[1][:2], ('-20.00', '48.21'))
        self.assertNotIn(BILL_SUM_CHECK_KEY, _read(credit, _ai('RM48.21', 'RM-20.00')))
        self.assertEqual(_figures(_read(credit, _ai('RM48.21', 'RM20.00'))), ('RM48.21', 'RM-20.00'))
        self.assertEqual(_figures(_read(credit, _ai('RM28.20'))), ('RM48.21', ''))

    def test_zero_arrears(self):
        zero = _BILL.replace('RM 190.40', 'RM 0.00').replace('RM 238.60', 'RM 48.20')
        self.assertNotIn(BILL_SUM_CHECK_KEY, _read(zero, _ai('RM48.21', 'RM0.00')))
        self.assertNotIn(BILL_SUM_CHECK_KEY, _read(zero, _ai('RM48.21', '')))
        out = _read(zero, _ai('RM0.00'))
        self.assertEqual((_figures(out), out[BILL_SUM_CHECK_KEY]['action']), (('RM48.21', 'RM0.00'), 'swapped'))

    def test_the_total_printed_before_its_label(self):
        shape = _BILL.replace('RM -0.01\nJumlah Bil\nRM 238.60\n', 'RM -0.01\nRM 238.60\nJumlah Bil\n')
        self.assertEqual(_proven_money(shape)[1][:2], ('190.40', '48.21'))
        self.assertEqual(_figures(_read(shape, _ai('RM190.40'))), ('RM48.21', 'RM190.40'))


# Review round 2 probes: the older bill with inline labels, or with variant labels on their own lines.
_OLDER_INLINE = _OLDER.replace('Tunggakan\nRM 100.00', 'Tunggakan RM 100.00').replace('Jumlah Bil\nRM 150.00',
                                                                                     'Jumlah Bil RM 150.00')
_OLDER_VARIANT = _OLDER.replace('Tunggakan\n', 'Tunggakan (RM)\n').replace('Jumlah Bil\n', 'Jumlah Bil Anda\n')
_OLDER_READ = {**_ai('RM50.00', 'RM100.00'), 'billing_period': '04.03.2026 - 03.04.2026'}


class TestExactlyOneBill(SimpleTestCase):
    """rev75 round 2: the check acts only on a text that holds exactly one bill."""

    def _left_alone(self, text, answer):
        out = _read(text, answer)
        self.assertNotIn(BILL_SUM_CHECK_KEY, out)
        self.assertEqual(_figures(out), (answer['amount'], answer['unpaid_balance']))

    def test_an_older_bill_first_with_inline_or_variant_labels(self):
        for label, older in (('inline', _OLDER_INLINE), ('variant', _OLDER_VARIANT)):
            with self.subTest(older=label):
                self._left_alone(older + _BILL, _OLDER_READ)           # the AI read the older bill right
                self._left_alone(older + _BILL, _ai('RM190.40'))      # even a wrong read: not one bill

    def test_a_blank_period_with_the_older_bill_second(self):
        self._left_alone(_BILL + _OLDER_INLINE, {**_OLDER_READ, 'billing_period': ''})
        self._left_alone(_BILL + _OLDER_VARIANT, {**_OLDER_READ, 'billing_period': ''})

    def test_a_single_bill_with_inline_labels_is_refused(self):
        # One bill, but the photo proof needs each label on its own line: no proof, so the read stands.
        inline = _BILL.replace('Tunggakan\nRM 190.40', 'Tunggakan RM 190.40')
        self.assertIsNone(_proven_money(inline))
        self._left_alone(inline, _ai('RM190.40'))

    def test_the_period_must_come_before_the_box(self):
        period = 'Tempoh Bil\n04.04.2026 - 03.05.2026\n'
        late = _BILL.replace(period, '') + period
        self.assertIsNotNone(_proven_money(late))
        self._left_alone(late, _ai('RM190.40'))

    def test_a_blank_amount_beside_a_read_arrears_is_filled(self):
        out = _read(_BILL, _ai('', 'RM190.40'))
        self.assertEqual(_figures(out), ('RM48.21', 'RM190.40'))
        self.assertEqual(out[BILL_SUM_CHECK_KEY], {'version': BILL_SUM_CHECK_VERSION, 'action': 'filled',
                                                   'changed': ['amount']})

    def test_an_unknown_switch_value_stays_on_and_is_logged_once(self):
        from apps.scholarship import doc_parse_tnb
        with mock.patch.object(doc_parse_tnb, '_SWITCH_WARNED', set()), \
                override_settings(BILL_SUM_CHECK_ENABLED='maybe'):
            with self.assertLogs('apps.scholarship.doc_parse_tnb', 'WARNING') as logs:
                self.assertTrue(doc_parse_tnb.bill_sum_check_on())
                self.assertTrue(doc_parse_tnb.bill_sum_check_on())
            self.assertEqual(len(logs.records), 1)


class TestRoundFour(SimpleTestCase):
    """rev75c: the bill words counted in the whole text, a non-blank matching AI period, a numeric switch.
    Each failing case leaves the AI read alone: no stamp, the AI's own figures kept."""

    def _left_alone(self, text, answer):
        self.assertIsNotNone(_proven_money(text))      # the money proof alone would still pass
        out = _read(text, answer)
        self.assertNotIn(BILL_SUM_CHECK_KEY, out)
        self.assertEqual(_figures(out), (answer['amount'], answer['unpaid_balance']))

    def test_a1_a_bill_word_count_that_is_wrong(self):
        wrong = {'no Tempoh Bil': _BILL.replace('Tempoh Bil\n', ''),
                 'Tunggakan twice': _BILL + 'Notis tunggakan elektrik\n',
                 'Jumlah Bil twice': _BILL + 'Jumlah bil bulan lalu\n',
                 'Penggenapan twice': _BILL + 'Penggenapan dibawa\n',
                 'Caj Semasa three times': _BILL + 'Caj semasa termasuk cukai\n',
                 'Tarikh Bil twice': _BILL + 'Tarikh bil seterusnya\n',
                 'No. Invois twice': _BILL + 'No Invois lama\n'}
        period = _ai('')['billing_period']
        for label, text in wrong.items():
            with self.subTest(label):
                self.assertFalse(_one_bill(text))
                if label != 'no Tempoh Bil':      # only the count refuses (without it no period is read)
                    self.assertTrue(_same_period(period, _proven_money(text)[0]))
                self._left_alone(text, _ai('RM190.40'))

    def test_a1_the_counts_are_case_blind_and_inside_any_line(self):
        self.assertTrue(_one_bill(_BILL))
        self._left_alone(_BILL + 'sila jelaskan TUNGGAKAN anda\n', _ai('RM190.40'))
        self.assertEqual(_read(_BILL + 'Terima kasih\n', _ai('RM190.40'))['fields']['amount'], 'RM48.21')

    def test_a2_a_blank_ai_period(self):
        for period in ('', '   ', None):
            with self.subTest(period=period):
                self._left_alone(_BILL, {**_ai('RM190.40'), 'billing_period': period})

    def test_a3_an_ai_period_that_does_not_match(self):
        for period in ('04.04.2026 - 04.05.2026', '05.04.2026 - 03.05.2026', '03.05.2026 - 04.04.2026'):
            with self.subTest(period=period):
                self._left_alone(_BILL, {**_ai('RM190.40'), 'billing_period': period})

    def test_a_number_switch_is_read_as_bool(self):
        from apps.scholarship import doc_parse_tnb
        with mock.patch.object(doc_parse_tnb, '_SWITCH_WARNED', set()):
            for value, on in ((0, False), (0.0, False), (1, True), (2, True), (-1, True), (0.5, True)):
                with self.subTest(value=value), override_settings(BILL_SUM_CHECK_ENABLED=value):
                    self.assertEqual(doc_parse_tnb.bill_sum_check_on(), on)
                    self.assertEqual(_read(_BILL, _ai('RM190.40'))['fields']['amount'],
                                     'RM48.21' if on else 'RM190.40')
            self.assertEqual(doc_parse_tnb._SWITCH_WARNED, set())    # a number is never "unknown"


class TestTheStampIsKept(SimpleTestCase):
    @_ON
    def test_the_labelled_read_carries_the_stamp_and_the_record_keeps_it(self):
        from apps.scholarship.vision import field_extraction
        self.assertIn(BILL_SUM_CHECK_KEY, field_extraction._EX_KEPT)
        doc = SimpleNamespace(doc_type='electricity_bill', application=None)
        with mock.patch(_SEAM, return_value=_ai('RM190.40')):
            ex = field_extraction._read_labelled_doc(doc, {'text': _BILL, 'error': None}, lambda: None)
        self.assertEqual(ex['capture'], 'ai')
        self.assertEqual(ex['fields']['amount'], 'RM48.21')
        self.assertEqual(ex[BILL_SUM_CHECK_KEY]['action'], 'swapped')


class TestTheStampIsOfficerOnly(TestCase):
    """Review M2: the stamp is a machine record for the officer; the student's payload never carries it."""

    def test_the_student_payload_drops_the_stamp(self):
        from django.utils import timezone

        from apps.scholarship.models import ApplicantDocument
        from apps.scholarship.serializers import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        from apps.scholarship.tests.factories import make_application
        app = make_application('shortlisted')
        stamp = {'version': BILL_SUM_CHECK_VERSION, 'action': 'swapped', 'changed': ['amount', 'unpaid_balance']}
        doc = ApplicantDocument.objects.create(
            application=app, doc_type='electricity_bill', vision_run_at=timezone.now(),
            storage_path=f'{app.id}/electricity_bill/x',
            vision_fields={'fields': {'amount': 'RM48.21', 'unpaid_balance': 'RM190.40'}, 'warnings': [],
                           'error': '', BILL_SUM_CHECK_KEY: stamp})
        self.assertNotIn(BILL_SUM_CHECK_KEY, ApplicantDocumentSerializer(doc).data['vision_fields'])
        self.assertEqual(AdminApplicantDocumentSerializer(doc).data['vision_fields'][BILL_SUM_CHECK_KEY], stamp)


# ── downstream: the officer's utility figures read the corrected bill ────────────────────────────

class _QS(list):
    def order_by(self, *a, **k):
        return self

    def first(self):
        return self[0] if self else None

    def exists(self):
        return bool(self)


class _Docs:
    def __init__(self, docs):
        self._docs = docs

    def filter(self, doc_type=None, **kw):
        return _QS([d for d in self._docs if d.doc_type == doc_type])


def _app_with_bill(fields, household_size=2, income=200):
    doc = SimpleNamespace(doc_type='electricity_bill', vision_fields={'fields': fields, 'student_verdict': 'ok'},
                          vision_address_match='', vision_name='')
    app = SimpleNamespace(profile=SimpleNamespace(household_size=household_size, household_income=income,
                                                  name=''))
    app.documents = _Docs([doc])
    doc.application = app
    return app


class TestDownstream(SimpleTestCase):
    def _corrected_fields(self):
        return _read(_BILL, _ai('RM190.40'))['fields']

    def test_utility_figures_read_the_current_charge(self):
        from apps.scholarship.income_engine import utility_monthly_total, utility_per_capita
        app = _app_with_bill(self._corrected_fields(), household_size=3)
        self.assertEqual(utility_monthly_total(app), 48.21)
        self.assertEqual(utility_per_capita(app)['per_capita'], 16.07)    # 48.21 / 3, not 190.40 / 3

    def test_the_arrears_signal_fires_on_the_tunggakan(self):
        from apps.scholarship.income_engine import utility_hardship
        self.assertTrue(utility_hardship(_app_with_bill(self._corrected_fields())))
        self.assertFalse(utility_hardship(_app_with_bill(_ai('RM190.40'))))   # the old read lost it

    def test_the_bills_vs_income_ratio_uses_the_corrected_charge(self):
        from apps.scholarship.anomaly_engine import _detect_utility_high_vs_income
        found = _detect_utility_high_vs_income(_app_with_bill(self._corrected_fields(), income=200))
        self.assertEqual(found.params['utility'], 48.21)
        self.assertEqual(found.params['percent'], 24)
        old = _detect_utility_high_vs_income(_app_with_bill(_ai('RM190.40'), income=200))
        self.assertEqual(old.params['percent'], 95)
