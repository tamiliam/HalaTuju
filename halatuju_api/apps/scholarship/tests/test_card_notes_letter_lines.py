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


class _PaperCase(_LetterCase):
    """Papers that are no letter without an amount: each note is read off the finished card."""

    def _note(self):
        """The note served now; the score, the chips and the gate are the same with and without the paper words."""
        before, after = self._before_after()
        for key in ('routes', 'score', 'gate'):
            self.assertEqual(before[key], after[key], key)
        return after['note']

    def _father(self, doc_type='salary_slip', *, seen='', status='genuine', verdict='ok', **fields):
        """The father's one income paper, everything else on file and good."""
        self._case(name=EARNERS['father'][0])
        self.app.documents.filter(doc_type='salary_slip').delete()
        self._add(doc_type, seen=seen, status=status, verdict=verdict, **fields)

    def _add(self, doc_type, member='father', *, seen='', status='genuine', verdict='ok', **fields):
        self._doc(doc_type, member, vision_fields={
            'fields': fields, 'warnings': [], 'student_verdict': verdict, 'error': '',
            'authenticity': {'status': status, 'doc_seen': seen or 'payslip'}})

    def _items(self, note, doc):
        return [(i['chip'], i['state'], i['reason']) for i in note['found'] if i['doc'] == doc]


class StillWaitingChoiceTests(_PaperCase):
    """Item 1: the father's payslip waits to be read beside his letter, which is the paper the card scores."""

    def test_a_waiting_payslip_the_card_does_not_score_is_not_called_unreadable(self):
        def papers():
            self._mother()                      # her payslip is missing, so the sum is red and not waiting
            self.app.documents.filter(doc_type='salary_slip', household_member='father').delete()
            self._doc('salary_slip', 'father', vision_fields={
                'fields': {}, 'warnings': [], 'student_verdict': 'review_manually', 'error': 'rate_limited'})
        self._father()
        papers()
        name, nric = EARNERS['father']
        self._add('income_support_doc', name=name, nric=nric, issuer='KEDAI CONTOH', **self.APPROVED)
        served = self._served()
        household = served['routes'][0]['entries']
        self.assertEqual([c['doc'] for c in household[0]['any_of']], ['salary_slip', 'income_support_doc'])
        self.assertIn({'doc': 'salary_slip', 'member': 'father'}, household[-1]['unread'])
        note = self._note()
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertNotIn(('salary_slip', 'clearer', 'father'), self._needs(note))


class AmountWasReadTests(_PaperCase):
    """Item 2: the amount is on the paper and was read; it is not counted for another reason."""

    def _support(self, approval, **extra):
        name, nric = EARNERS['father']
        self._father('income_support_doc', seen='letter', **dict(
            {'name': name, 'nric': nric, 'amount': 'RM 900', 'issuer': 'KEDAI CONTOH'}, **approval, **extra))
        return self._note()

    def test_an_unapproved_letter(self):
        note = self._support(self.UNAPPROVED)
        self.assertEqual(self._items(note, 'income_support_doc'), [('type', 'red', 'unapproved')])
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father')])

    def test_a_letter_whose_approval_was_never_read(self):
        from apps.scholarship import income_declaration
        for gave_up in (False, True):
            with self.subTest(gave_up=gave_up):
                name, nric = EARNERS['father']
                self._father('income_support_doc', seen='letter', name=name, nric=nric, amount='RM 900',
                             issuer='KEDAI CONTOH')
                doc = self.app.documents.get(doc_type='income_support_doc')
                if gave_up:
                    doc.vision_fields.update({income_declaration.APPROVAL_ERROR: 'x',
                                              income_declaration.APPROVAL_UNTIL: 1})
                    doc.save()
                self.assertIs(income_declaration.approval_expired(doc), gave_up)
                self.assertIs(income_declaration.approval_unchecked(doc), not gave_up)
                note = self._note()
                self.assertEqual(self._sum_lines(note), [('', '')])
                self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father')])

    def test_a_bank_statement_needs_a_letter_with_the_amount(self):
        note = self._support({}, kind='bank_statement', issuer_header='MAYBANK')
        self.assertEqual(self._items(note, 'income_support_doc'), [])
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertEqual(self._needs(note), [('income_support_doc', 'show_amount', 'father')])

    def test_a_figure_that_is_not_clearly_monthly_is_still_unreadable(self):
        note = self._support(self.APPROVED, period='daily')
        self.assertEqual(self._sum_lines(note), [('unreadable', '')])
        self.assertEqual(self._needs(note), [('income_support_doc', 'clearer', 'father')])

    def test_a_refused_payslip_figure_is_still_unreadable(self):
        name, nric = EARNERS['father']
        self._father(name=name, nric=nric, gross_income='RM 1,000.00', net_income='RM 9,000.00')
        self.assertEqual(self._sum_lines(self._note()), [('unreadable', '')])


class UnreadablePayPaperNameTests(_PaperCase):
    """Item 3: the Name or IC No of the pay paper cannot be read. The tie is scored on the parent's IC, but the IC
    is good: the note names the pay paper."""

    def _slip(self, months_old, **fields):
        today = timezone.localdate()
        month = today.year * 12 + today.month - 1 - months_old
        period = f'{month % 12 + 1:02d}/{month // 12}'
        return dict({'gross_income': 'RM 1,500.00', 'net_income': 'RM 1,400.00', 'period': period,
                     'employer': 'SYARIKAT CONTOH'}, **fields)

    def _never_blames_the_ic(self, note, doc):
        self.assertNotIn('parent_ic', [i['doc'] for i in note['found']] + [n['doc'] for n in note['needed']])
        blamed = [i for i in note['found'] if i['doc'] == doc and i['chip'] in ('name', 'ic_no')]
        self.assertTrue(blamed)
        self.assertEqual({(i['track'], i['reason'], i['member']) for i in blamed},
                         {('parent_ic', 'unreadable', 'father')})

    def test_a_recent_payslip_needs_a_clearer_copy(self):
        self._father(**self._slip(0))
        note = self._note()
        self._never_blames_the_ic(note, 'salary_slip')
        self.assertEqual(self._needs(note), [('salary_slip', 'clearer', 'father')])

    def test_clearer_wins_over_check_when_the_date_was_not_read(self):
        self._father(**dict(self._slip(0), period=''))
        note = self._note()
        self.assertIn(('date', 'amber', 'unknown'), self._items(note, 'salary_slip'))
        self._never_blames_the_ic(note, 'salary_slip')
        self.assertEqual(self._needs(note), [('salary_slip', 'clearer', 'father')])

    def test_an_old_payslip_keeps_the_recent_payslip_ask(self):
        """A new recent payslip cures both faults, so a clearer copy of the old one is not asked for."""
        for months, state, reason in ((6, 'amber', 'older'), (20, 'red', 'stale')):
            with self.subTest(months=months):
                self._father(**self._slip(months))
                note = self._note()
                self.assertIn(('date', state, reason), self._items(note, 'salary_slip'))
                self._never_blames_the_ic(note, 'salary_slip')
                self.assertEqual(self._needs(note), [('salary_slip', 'check', 'father')])

    def test_the_wrong_paper_is_not_asked_for_again_in_a_clearer_copy(self):
        self._father(status='not_salary_slip', **dict(self._slip(0), period=''))
        note = self._note()
        self.assertIn(('type', 'red', 'not_salary_slip'), self._items(note, 'salary_slip'))
        self.assertEqual(self._needs(note), [('salary_slip', 'check', 'father')])

    def test_an_epf_statement_follows_the_same_rule(self):
        for date, action in (('', 'clearer'), ('01/2020', 'check')):
            with self.subTest(date=date):
                self._father('epf', statement_date=date, monthly_contribution='RM 360.00')
                note = self._note()
                self._never_blames_the_ic(note, 'epf')
                self.assertIn(('epf', action, 'father'), self._needs(note))
                self.assertNotIn('parent_ic', [n[0] for n in self._needs(note)])

    def test_an_ic_that_cannot_be_read_itself_is_still_blamed(self):
        name, nric = EARNERS['father']
        self._father(**self._slip(0, name=name, nric=nric))
        self.app.documents.filter(doc_type='parent_ic').update(vision_nric='')
        note = self._note()
        self.assertIn(('ic_no', 'red', 'not_readable'), self._items(note, 'parent_ic'))
        self.assertIn(('parent_ic', 'clearer', 'father'), self._needs(note))


class UnapprovedLetterWithAnAmountTests(_PaperCase):
    """Item 5: a letter in the payslip slot shows its amount, but nobody signed or stamped it."""

    def _unapproved(self, seen='declaration', **extra):
        name, nric = EARNERS['father']
        self._father(seen=seen, status='suspect', name=name, nric=nric, issuer_header='', **dict(
            {'gross_income': 'RM 900.00', 'period': '01/2020'}, **extra), **self.UNAPPROVED)
        return self._note()

    def test_it_is_an_income_support_document_with_no_date(self):
        note = self._unapproved()
        self.assertEqual([(i['doc'], i['chip'], i['reason']) for i in note['found']],
                         [('income_support_doc', 'type', 'unapproved')])
        self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father')])

    def test_also_when_its_amount_was_refused(self):
        note = self._unapproved(net_income='RM 9,000.00')
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertEqual(self._needs(note), [('income_support_doc', 'check', 'father')])
        self.assertNotIn('salary_slip', [i['doc'] for i in note['found']])

    def test_an_informal_payslip_stays_a_payslip(self):
        note = self._unapproved(seen='informal')
        self.assertEqual({i['doc'] for i in note['found']}, {'salary_slip'})
        self.assertIn('date', [i['chip'] for i in note['found']])


class UnapprovedLetterBesideAScoredPaperTests(_PaperCase):
    """The unapproved letter sits in the payslip slot and the card scores the father's OTHER paper: the sum still
    waits for the letter, so the note asks for its approval, as it does when the letter is the only paper."""

    ASK = ('income_support_doc', 'check', 'father')

    def _both(self, second=None, **slip):
        name, nric = EARNERS['father']
        self._father(seen='declaration', status='suspect', name=name, nric=nric, issuer_header='', **dict(
            {'gross_income': 'RM 900.00', 'period': '01/2020'}, **slip), **self.UNAPPROVED)
        self._add('income_support_doc', **(second or dict(
            seen='letter', name=name, nric=nric, issuer='KEDAI CONTOH', issuer_header='KEDAI CONTOH',
            **self.APPROVED)))

    def _recently_out_of_work(self):
        self.app.father_name, self.app.father_occupation = EARNERS['father'][0], 'unemployed_recent'
        self.app.mother_name, self.app.mother_occupation = EARNERS['mother'][0], 'homemaker'
        self.app.save()

    def _scored_on_the_other_paper(self):
        from apps.scholarship.card_points_income import income_route
        entries = income_route(self._served()['routes'])['entries']
        self.assertEqual([e['doc'] for e in entries if e['track'] in ('income_proof', 'support_doc')],
                         ['income_support_doc'])
        self.assertEqual(entries[-1]['unread'], [{'doc': 'salary_slip', 'member': 'father'}])

    def _asks_for_the_approval(self, *also):
        self._scored_on_the_other_paper()
        note = self._note()
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertCountEqual(self._needs(note), [self.ASK, *also])
        self.assertNotIn('salary_slip', [i['doc'] for i in note['found']])

    def test_an_old_letter_of_someone_who_lost_the_job(self):
        self._both()
        self._recently_out_of_work()
        self._asks_for_the_approval()

    def test_a_letter_whose_amount_was_refused(self):
        self._both(net_income='RM 9,000.00')
        self._asks_for_the_approval()

    def test_the_same_after_submit(self):
        self._both(net_income='RM 9,000.00')
        self.app.profile_completed_at = timezone.now()
        self.app.save()
        self._asks_for_the_approval()

    def test_beside_a_bank_statement(self):
        name, nric = EARNERS['father']
        self._both(dict(seen='letter', kind='bank_statement', issuer='MAYBANK', issuer_header='MAYBANK', name=name,
                        nric=nric), net_income='RM 9,000.00')
        self._asks_for_the_approval()

    def test_beside_a_letter_nobody_could_read_both_are_asked_for(self):
        self._both({'verdict': 'unreadable'}, net_income='RM 9,000.00')
        self._asks_for_the_approval(('income_support_doc', 'clearer', 'father'))

    def test_an_approved_letter_whose_amount_was_refused_is_still_unreadable(self):
        name, nric = EARNERS['father']
        self._father(seen='declaration', status='suspect', name=name, nric=nric, issuer_header='KEDAI CONTOH',
                     gross_income='RM 900.00', net_income='RM 9,000.00', **self.APPROVED)
        note = self._note()
        self.assertEqual(self._sum_lines(note), [('unreadable', '')])
        self.assertNotIn('income_support_doc', [n[0] for n in self._needs(note)])


class EpfFigureTests(_PaperCase):
    """An EPF statement whose figure was read and is too small to be a wage was read: a clearer copy is no help."""

    REFUSED = {'employer_contribution_total': 'RM 60.00', 'employee_contribution_total': 'RM 50.00',
               'months_counted': '12'}

    def _epf(self, verdict='ok', **figures):
        name, nric = EARNERS['father']
        self._father('epf', verdict=verdict, name=name, nric=nric, employer='SYARIKAT CONTOH',
                     statement_date=timezone.localdate().strftime('%m/%Y'), **figures)
        return self._note()

    def test_a_refused_figure_needs_a_paper_that_shows_the_income(self):
        note = self._epf(**self.REFUSED)
        self.assertEqual(self._sum_lines(note), [('', '')])
        self.assertEqual(self._needs(note), [('epf', 'show_amount', 'father')])

    def test_a_figure_that_was_not_read_still_needs_a_clearer_copy(self):
        for verdict, figures in (('ok', {}), ('unreadable', {}), ('unreadable', self.REFUSED)):
            with self.subTest(verdict=verdict, figures=figures):
                note = self._epf(verdict, **figures)
                self.assertEqual(self._sum_lines(note), [('unreadable', '')])
                self.assertEqual(self._needs(note), [('epf', 'clearer', 'father')])

    def test_the_documents_panel_reads_an_epf_statement_as_before(self):
        from apps.scholarship.income_paper_words import income_paper_words, read_but_no_payslip
        self._epf(**self.REFUSED)
        self.assertEqual(income_paper_words(self.app, 'father', 'epf'), (False, False))
        self.assertFalse(read_but_no_payslip(self.app, 'father', 'epf'))


class OddInputTests(_PaperCase):
    """A crash in the note takes the officer's whole case page down, so odd cases must still give a note."""

    def _submit(self, **changes):
        for key, value in dict(changes, profile_completed_at=timezone.now()).items():
            setattr(self.app, key, value)
        self.app.save()

    def _serves_a_note(self):
        note = self._note()
        self.assertEqual(note['card'], 'income')
        self.assertTrue(note['needed'])
        for line in note['needed']:
            self.assertTrue(line['doc'] and line['action'])
            self.assertTrue(line.get('member', 'x'), 'a line with no earner leaves the key out')
        return note

    def test_the_note_never_crashes(self):
        name, nric = EARNERS['father']
        unsigned = dict(seen='declaration', status='suspect', name=name, nric=nric, gross_income='RM 900.00',
                        net_income='RM 9,000.00', issuer_header='', **self.UNAPPROVED)

        def str_with_no_earner():
            self._father(**unsigned)
            self._doc('str', '', vision_fields={'fields': {'status': 'Ditolak', 'year': '2020'}, 'warnings': [],
                                                'student_verdict': 'ok', 'error': ''})
            self._submit(income_earner='')

        def earner_with_no_paper():
            self._father(**unsigned)
            self._submit(income_working_members=['father', 'mother'])

        def nobody_has_a_paper():
            self._father(**unsigned)
            self.app.documents.all().delete()
            self._submit(income_working_members=['father', 'mother'])

        def two_earners_one_declaration(member):
            def build():
                self._father(**unsigned)
                self.app.documents.filter(doc_type='salary_slip').update(household_member=member)
                self._submit(income_working_members=['father', 'mother'])
            return build

        def untagged_on_a_blank_route():
            two_earners_one_declaration('')()
            self._submit(income_route='', income_earner='')

        for label, build in (
                ('STR, no earner', str_with_no_earner), ('earner with no paper', earner_with_no_paper),
                ('nobody has a paper', nobody_has_a_paper),
                ('two earners, his declaration', two_earners_one_declaration('father')),
                ('two earners, an untagged declaration', two_earners_one_declaration('')),
                ('blank route, an untagged declaration', untagged_on_a_blank_route)):
            with self.subTest(label):
                build()
                self._serves_a_note()
        with self.subTest('papers with an empty stored read'):
            self._father(**unsigned)
            self._doc('epf', 'father', vision_fields={})
            self._doc('income_support_doc', 'father', vision_fields={'fields': None})
            self.assertTrue(self._served()['score']['waiting'])     # still being read: nothing is asked for yet
