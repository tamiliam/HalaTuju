"""Request #90, rednotes review 1: an income letter that was READ but shows no monthly amount, beside other papers.
The Income note writes each line from its own group: read with no amount, missing, truly unreadable. Words only: the
band, the total and the gate are checked in ``_nothing_but_words_moved``. Synthetic data only."""
from django.utils import timezone

from apps.scholarship import card_notes
from apps.scholarship.tests.test_card_notes_no_amount import EARNERS, NoteCase


class _LetterCase(NoteCase):
    """The father's letter in the payslip slot, signed and stamped, with no amount on it."""

    APPROVED = {'approver_name': 'ALI BIN ABU', 'approver_title': 'PENGHULU', 'has_stamp': 'yes',
                'has_signature': 'yes', 'has_stamp_or_signature': 'both'}
    UNAPPROVED = {'approver_name': '', 'approver_title': '', 'has_stamp': 'no', 'has_signature': 'no',
                  'has_stamp_or_signature': 'none'}

    def _letter(self, approval=None, *, doc_type='salary_slip', then=None):
        """The note of the father's letter; ``then`` adds papers to the case first."""
        name, nric = EARNERS['father']
        blank = dict.fromkeys(('period', 'employer', 'net_income', 'gross_income', 'issuer_header'), '')
        self._case(doc_type=doc_type, seen='declaration', name=name, nric=nric, **blank,
                   **(self.APPROVED if approval is None else approval))
        self.assertEqual(self.read, (True, True))
        if then:
            then()
        before, after = self._before_after()
        self._nothing_but_words_moved(before, after)
        self._never_wrongly_named(after['note'])
        return after['note']

    def _never_wrongly_named(self, note):
        for item in note['found']:
            if item.get('member') == 'father':
                self.assertNotEqual((item['doc'], item['chip']), ('salary_slip', 'date'))
                self.assertNotEqual(item['doc'], 'salary_slip', 'a letter is no payslip')

    def _mother(self, *, slip=None, seen='payslip'):
        """The mother works too (after submit the card reads the whole household)."""
        self.app.income_working_members = ['father', 'mother']
        self.app.profile_completed_at = timezone.now()
        self.app.save()
        name, nric = EARNERS['mother']
        self._doc('parent_ic', 'mother', vision_name=name, vision_nric=nric)
        if slip is not None:
            self._doc('salary_slip', 'mother', vision_fields=dict(
                {'warnings': [], 'error': '', 'student_verdict': 'ok',
                 'authenticity': {'status': 'suspect', 'doc_seen': seen}}, **slip))

    def _sum_lines(self, note):
        return [(i['reason'], i.get('member', '')) for i in note['found'] if i['chip'] == 'withinLimit']

    def _needs(self, note):
        return [(n['doc'], n['action'], n.get('member', '')) for n in note['needed']]


class LetterBesideOtherPapersTests(_LetterCase):
    def test_the_real_case_alone(self):
        note = self._letter()
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father')])
        self.assertEqual(len(note['found']), 1)
        self.assertEqual(self._needs(note), [('salary_slip', 'show_amount', 'father')])

    def test_beside_a_mother_with_no_payslip(self):
        note = self._letter(then=self._mother)
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father')])
        self.assertIn(('salary_slip', 'missing', 'mother'),
                      [(i['doc'], i['state'], i.get('member')) for i in note['found']])
        self.assertCountEqual([n for n in self._needs(note) if n[0] == 'salary_slip'],
                              [('salary_slip', 'show_amount', 'father'), ('salary_slip', 'upload', 'mother')])

    def test_beside_a_mother_whose_payslip_cannot_be_read(self):
        note = self._letter(then=lambda: self._mother(slip={'fields': {}, 'student_verdict': 'unreadable'}))
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father'), ('unreadable', '')])
        self.assertEqual([n[1] for n in self._needs(note) if n[0] == 'salary_slip' and n[2] == 'father'],
                         ['show_amount'])
        self.assertIn(('salary_slip', 'mother'), [(n[0], n[2]) for n in self._needs(note)])

    def test_only_a_missing_payslip_is_not_an_amount_that_cannot_be_read(self):
        self._case(name=EARNERS['father'][0], employer='SYARIKAT CONTOH')
        self.app.documents.filter(doc_type='salary_slip').delete()
        note = self._served()['note']
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertIn('missing', [i['state'] for i in note['found']])

    def test_letters_from_two_people_have_one_line_each(self):
        name, nric = EARNERS['mother']
        fields = dict(self.APPROVED, name=name, nric=nric)
        note = self._letter(then=lambda: self._mother(slip={'fields': fields}, seen='declaration'))
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father'), ('no_amount', 'mother')])
        self.assertNotIn('date', [i['chip'] for i in note['found']])
        self.assertEqual([n for n in self._needs(note) if n[1] == 'show_amount'],
                         [('salary_slip', 'show_amount', 'father'), ('salary_slip', 'show_amount', 'mother')])

    def test_beside_a_support_paper_that_cannot_be_read(self):
        def unreadable():
            self._doc('income_support_doc', 'father', vision_fields={
                'fields': {}, 'warnings': [], 'student_verdict': 'unreadable', 'error': ''})
        note = self._letter(then=unreadable)
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father')])
        second = [i for i in note['found'] if i['doc'] == 'income_support_doc']
        self.assertEqual([(i['chip'], i['state'], i['points'], i['member']) for i in second],
                         [(None, 'unreadable', 0, 'father')])


class UnapprovedLetterTests(_LetterCase):
    def test_in_the_payslip_slot_needs_approval_and_an_amount(self):
        note = self._letter(self.UNAPPROVED)
        self.assertIn(('income_support_doc', 'type'), [(i['doc'], i['chip']) for i in note['found']])
        self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father'),
                                             ('salary_slip', 'show_amount', 'father')])

    def test_in_the_support_slot_needs_approval_and_an_amount(self):
        note = self._letter(self.UNAPPROVED, doc_type='income_support_doc')
        self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father'),
                                             ('income_support_doc', 'show_amount', 'father')])


class NoLimitOnFileTests(_LetterCase):
    """The sum is not judged at all, so its item is not there to speak for the letter: the letter's own line does."""

    def test_a_letter_with_no_amount_is_still_not_called_old(self):
        from unittest import mock
        with mock.patch('apps.scholarship.criteria_read.income_ceilings', return_value=(None, None, 'any')):
            note = self._letter()
        self.assertEqual(self._sum_lines(note), [('no_amount', 'father')])
        self.assertIn(('salary_slip', card_notes.SHOW_AMOUNT, 'father'), self._needs(note))
