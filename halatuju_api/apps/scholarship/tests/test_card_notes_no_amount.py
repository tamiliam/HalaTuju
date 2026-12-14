"""Request #90: the Income card note when the paper in the payslip slot was READ but shows no monthly amount.
Words only: each case compares the card with and without ``income_paper_words``. Synthetic data only."""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship import card_chips_income, card_notes
from apps.scholarship.card_points_income import income_card_score
from apps.scholarship.income_paper_words import income_paper_words
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_student

EARNERS = {'father': ('RAMAN A/L SIVA', '700101-14-1111'), 'mother': ('MALA A/P KUMAR', '720202-14-2222')}
WORDS = ('found', 'needed')       # the only keys the new answer may change


class NoAmountNoteTests(TestCase):
    def setUp(self):
        patcher = mock.patch('apps.scholarship.criteria_read.income_ceilings', return_value=(5860, 1584, 'any'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _case(self, member='father', doc_type='salary_slip', seen='', verdict='ok', error='', **fields):
        """``(before, after)``: the Income note without and with the new answer, on one earner's paper."""
        self.app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN', household_size=5),
                                    income_route='salary', income_earner=member, income_working_members=[member])
        name, nric = EARNERS[member]
        self._doc('parent_ic', member, vision_name=name, vision_nric=nric)
        self._doc('birth_certificate', '', vision_fields={'error': '', 'fields': {
            'child_name': 'ANIS A/P RAMAN', 'father_name': EARNERS['father'][0], 'mother_name': EARNERS['mother'][0],
            'father_nric': EARNERS['father'][1], 'mother_nric': EARNERS['mother'][1]}})
        status = {'declaration': 'suspect', 'informal': 'suspect'}.get(seen, 'genuine')
        self._doc(doc_type, member, vision_fields={
            'fields': fields, 'warnings': [], 'student_verdict': verdict, 'error': error,
            'authenticity': {'status': status, 'doc_seen': seen or 'payslip'}})
        self.read = income_paper_words(self.app, member, doc_type)
        with mock.patch.object(card_notes, 'income_paper_words', return_value=(False, False)):
            before = self._served()
        after = self._served()
        self._nothing_but_words_moved(before, after)
        return before, after

    def _doc(self, doc_type, member, **kw):
        ApplicantDocument.objects.create(
            application=self.app, doc_type=doc_type, household_member=member, vision_run_at=timezone.now(),
            storage_path=f'{self.app.id}/{doc_type}/x', **kw)

    def _served(self):
        """The note, with the score, the chips and the gate's blocks read beside it."""
        from apps.scholarship.services import consent_blockers
        routes = card_chips_income.income_card_input(self.app)
        score = income_card_score(routes)
        verdict = [{'fact': 'income', 'band': score['band'], 'points': score['points'],
                    'waiting': score['waiting']}]
        notes = card_notes.card_notes(self.app, verdict, with_income=True)
        row = next((n for n in notes if n['card'] == 'income'), None)
        return {'routes': routes, 'score': score, 'gate': consent_blockers(self.app), 'note': row}

    def _nothing_but_words_moved(self, before, after):
        for key in ('routes', 'score', 'gate'):
            self.assertEqual(before[key], after[key], key)
        a, b = before['note'], after['note']
        self.assertEqual({k: v for k, v in a.items() if k not in WORDS},
                         {k: v for k, v in b.items() if k not in WORDS})
        kept = [(i['doc'], i['chip'], i['state'], i['points']) for i in b['found']]
        self.assertEqual(kept, [(i['doc'], i['chip'], i['state'], i['points']) for i in a['found']
                                if i['chip'] != 'date' or i in b['found']])

    def _limit(self, note):
        return next(i for i in note['found'] if i['chip'] == 'withinLimit')

    def _says_no_amount(self, case, member, *, date):
        before, after = case[0]['note'], case[1]['note']
        self.assertEqual(self._limit(before)['reason'], 'unreadable')
        self.assertEqual(self._limit(after)['reason'], card_notes.NO_AMOUNT)
        self.assertIn('date', [i['chip'] for i in before['found']])
        self.assertEqual('date' in [i['chip'] for i in after['found']], date)
        slip = {'doc': 'salary_slip', 'action': 'check', 'member': member}
        self.assertIn(slip, before['needed'])
        self.assertCountEqual(after['needed'], [dict(n, action='show_amount') if n == slip else n
                                                for n in before['needed']])

    def test_a_declaration_with_no_amount(self):
        for member in EARNERS:
            with self.subTest(member=member):
                name, nric = EARNERS[member]
                case = self._case(member, seen='declaration', name=name, nric=nric)
                self.assertEqual(self.read, (True, True))
                self._says_no_amount(case, member, date=False)

    def test_a_declaration_stored_as_wrong_doc(self):
        case = self._case(seen='declaration', verdict='wrong_doc', has_stamp_or_signature='signature')
        self.assertEqual(self.read, (True, True))
        self._says_no_amount(case, 'father', date=False)

    def test_a_payslip_shaped_paper_with_no_amount_keeps_its_date(self):
        case = self._case(name=EARNERS['father'][0], nric=EARNERS['father'][1], employer='SYARIKAT CONTOH')
        self.assertEqual(self.read, (True, False))
        self._says_no_amount(case, 'father', date=True)

    def _as_before(self, case, read=(False, False)):
        self.assertEqual(self.read, read)
        self.assertEqual(case[0], case[1])

    def test_an_unreadable_payslip_reads_as_before(self):
        case = self._case(verdict='unreadable', error='empty_answer')
        self._as_before(case)
        self.assertEqual(self._limit(case[1]['note'])['reason'], 'unreadable')

    def test_a_printed_amount_that_was_refused_reads_as_before(self):
        case = self._case(name=EARNERS['father'][0], gross_income='RM 1,000.00', net_income='RM 9,000.00')
        self._as_before(case)
        self.assertEqual(self._limit(case[1]['note'])['reason'], 'unreadable')

    def test_an_informal_pay_paper_with_its_amount_reads_as_before(self):
        today = timezone.localdate()
        name, nric = EARNERS['father']
        case = self._case(seen='informal', name=name, nric=nric, gross_income='RM 1,500.00',
                          net_income='RM 1,500.00', period=today.strftime('%m/%Y'), issuer_header='KEDAI CONTOH',
                          has_stamp_or_signature='stamp', approver_name='ALI', approver_title='PENGURUS')
        self._as_before(case)
        self.assertEqual(case[1]['score']['band'], 'probable')

    def test_a_paper_still_waiting_or_failed_is_not_read(self):
        for verdict, error in (('review_manually', ''), ('', ''), ('review_manually', 'rate_limited')):
            with self.subTest(verdict=verdict, error=error):
                self._as_before(self._case(seen='declaration', verdict=verdict, error=error), (False, True))

    def test_the_support_letter_slot_reads_its_own_amount_field(self):
        name = EARNERS['father'][0]
        self._case(doc_type='income_support_doc', name=name, issuer='KEDAI CONTOH')
        self.assertEqual(self.read, (True, False))
        self._case(doc_type='income_support_doc', name=name, issuer='KEDAI CONTOH', amount='RM 900')
        self.assertEqual(self.read, (False, False))
