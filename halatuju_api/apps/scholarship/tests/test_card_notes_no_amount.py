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


class NoteCase(TestCase):
    """The helpers, shared with ``test_card_notes_letter_lines``."""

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
        before, after = self._before_after()
        self._nothing_but_words_moved(before, after)
        return before, after

    def _before_after(self):
        with mock.patch.object(card_notes, 'income_paper_words', return_value=(False, False)):
            before = self._served()
        return before, self._served()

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
        # An added line costs nothing, and every item that costs points is still there, but for a letter's Date
        # (dropped, or said as "no monthly amount" at the same cost). ``doc`` is a word: a letter is no payslip.
        def costs(note, skip=()):
            return sorted((i['track'], i['chip'] or '', i['state'], i['points'], i.get('member', '') if i['chip'] !=
                           'withinLimit' else '') for i in note['found'] if i['points'] and i['chip'] not in skip)
        if [i for i in a['found'] if i['chip'] == 'withinLimit']:
            dates = [i for i in b['found'] if i['chip'] == 'date']
            self.assertEqual(costs(b, ('date',)), costs(a, ('date',)))
            self.assertTrue(all(i in a['found'] for i in dates))
        else:
            self.assertEqual(sum(i['points'] for i in a['found']), sum(i['points'] for i in b['found']))

    def _limit(self, note):
        return next(i for i in note['found'] if i['chip'] == 'withinLimit')

    def _says_no_amount(self, case, member, *, date, approve=()):
        before, after = case[0]['note'], case[1]['note']
        self.assertEqual(self._limit(before)['reason'], 'unreadable')
        self.assertEqual(self._limit(after)['reason'], card_notes.NO_AMOUNT)
        self.assertIn('date', [i['chip'] for i in before['found']])
        self.assertEqual('date' in [i['chip'] for i in after['found']], date)
        slip = {'doc': 'salary_slip', 'action': 'check', 'member': member}
        self.assertIn(slip, before['needed'])
        self.assertCountEqual(after['needed'], [*approve, *(dict(n, action='show_amount') if n == slip else n
                                                            for n in before['needed'])])


class NoAmountNoteTests(NoteCase):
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
        self._says_no_amount(case, 'father', date=False, approve=[      # nobody's name is under the signature
            {'doc': 'income_support_doc', 'action': 'check', 'member': 'father'}])

    def test_a_declaration_with_an_amount_and_a_red_date_keeps_its_date(self):
        """No other item speaks for the paper, so without Date the note of a card that is not Certain is empty."""
        name, nric = EARNERS['father']
        case = self._case(seen='declaration', name=name, nric=nric, gross_income='RM 900.00', period='01/2020',
                          issuer_header='KEDAI CONTOH', approver_name='ALI', approver_title='PENGURUS',
                          has_stamp_or_signature='both', has_signature='yes', has_stamp='yes')
        self._as_before(case, (False, True))
        note = case[1]['note']
        self.assertNotEqual(note['band'], 'certain')
        self.assertEqual([(i['doc'], i['chip'], i['state']) for i in note['found'] if i['doc'] == 'salary_slip'],
                         [('salary_slip', 'date', 'red')])
        self.assertIn('salary_slip', [n['doc'] for n in note['needed']])

    def test_a_declaration_beside_an_unread_payslip_has_its_own_line(self):
        """The sum also waits for a paper nobody could read: that keeps its 'unreadable' item, beside the letter's."""
        self._case(seen='declaration', name=EARNERS['father'][0], nric=EARNERS['father'][1])
        self.app.income_working_members = ['father', 'mother']
        self.app.profile_completed_at = timezone.now()      # after submit the card reads the whole household
        self.app.save()
        self._doc('parent_ic', 'mother', vision_name=EARNERS['mother'][0], vision_nric=EARNERS['mother'][1])
        self._doc('salary_slip', 'mother', vision_fields={
            'fields': {'name': EARNERS['mother'][0]}, 'warnings': [], 'student_verdict': 'unreadable', 'error': ''})
        note = self._served()['note']
        self.assertEqual([i['reason'] for i in note['found'] if i['chip'] == 'withinLimit'],
                         [card_notes.NO_AMOUNT, 'unreadable'])
        self.assertNotIn(('father', 'date'), [(i.get('member'), i['chip']) for i in note['found']])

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


class DeclarationFlagTests(TestCase):
    """``is_income_declaration`` is on the OFFICER's document payload and on no student one."""

    def _served(self, doc_type, seen):
        from apps.scholarship.serializers import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        self.app = make_application('shortlisted')
        doc = ApplicantDocument.objects.create(
            application=self.app, doc_type=doc_type, household_member='father', vision_run_at=timezone.now(),
            storage_path=f'{self.app.id}/{doc_type}/{seen}',
            vision_fields={'fields': {}, 'authenticity': {'status': 'suspect', 'doc_seen': seen}})
        self.assertNotIn('is_income_declaration', ApplicantDocumentSerializer(doc).data)
        return AdminApplicantDocumentSerializer(doc).data['is_income_declaration']

    def test_true_for_a_declaration_in_an_income_slot_only(self):
        for doc_type, seen, expected in (
                ('salary_slip', 'declaration', True), ('income_support_doc', 'declaration', True),
                ('salary_slip', 'informal', False), ('salary_slip', 'private', False), ('salary_slip', '', False),
                ('epf', 'declaration', False), ('str', 'declaration', False), ('ic', '', False)):
            with self.subTest(doc_type=doc_type, seen=seen):
                self.assertIs(self._served(doc_type, seen), expected)

    def test_no_student_payload_carries_it(self):
        """Her application payload, and every serializer in the student-facing package by its field names."""
        import json
        from rest_framework.serializers import BaseSerializer
        from apps.scholarship import serializers as student
        self.assertTrue(self._served('salary_slip', 'declaration'))
        payload = student.ApplicationReadSerializer(self.app).data
        self.assertNotIn('is_income_declaration', json.dumps(payload, default=str))
        classes = [c for c in vars(student).values() if isinstance(c, type) and issubclass(c, BaseSerializer)]
        self.assertIn(student.ApplicantDocumentSerializer, classes)
        for cls in classes:
            self.assertNotIn('is_income_declaration', getattr(cls, '_declared_fields', {}), cls.__name__)
