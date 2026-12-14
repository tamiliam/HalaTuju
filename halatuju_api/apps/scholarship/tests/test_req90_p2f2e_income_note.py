"""Request #90 P2f2e: the Income card note and the served v1.2 income chips (key document v1.2, "Income" and
"The note under the cards"). Synthetic data only."""
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips, card_chips_income, card_notes
from apps.scholarship.card_points_income import income_card_score
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_student

G, A, R, X = 'verified', 'partial', 'not', 'unknown'


def entry(track, doc, member='father', **rows):
    return {'track': track, 'doc': doc, 'member': member, 'missing': False, 'waiting': False,
            'rows': [(k,) + (v if isinstance(v, tuple) else (v, 'ok')) + (False,) for k, v in rows.items()]}


def missing(track, doc, member='father'):
    return {'track': track, 'doc': doc, 'member': member, 'missing': True, 'waiting': False, 'rows': []}


IC = entry('parent_ic', 'parent_ic', type=G, name=G, ic_no=G)
BC = entry('relationship', 'birth_certificate', type=G, relationship=G)


def str_route(**rows):
    return {'kind': 'str', 'entries': [entry('str', 'str', **{'type': G, 'status': G, 'current': G, **rows}), IC, BC]}


def salary(proof, limit, over=False, unread=()):
    lim = dict(entry('within_limit', 'within_limit', member='', withinLimit=limit), unread=list(unread))
    return {'kind': 'salary', 'entries': [proof, IC, BC, lim], 'over_limit': over}


def note(*routes, submitted=False):
    return card_notes.income_note(income_card_score(routes), routes, submitted=submitted)


class IncomeNoteTests(SimpleTestCase):
    def test_certain_has_no_row(self):
        self.assertIsNone(note(str_route()))

    def test_mock_case_2_old_str_year(self):
        n = note(str_route(current=(R, 'stale')))
        self.assertEqual((n['band'], n['points'], n['kind'], n['blocks'], n['blockCode']),
                         ('probable', 3, 'toCertain', False, None))
        self.assertEqual(n['found'], [{'doc': 'str', 'track': 'str', 'chip': 'current', 'state': 'red',
                                       'reason': 'stale', 'points': 3, 'member': 'father'}])
        self.assertEqual(n['needed'], [{'doc': 'str', 'action': 'check', 'member': 'father'}])

    def test_an_str_with_no_earner_named_still_gets_its_line(self):
        # An untagged STR on a salary case: the line has no 'member' key, and looking it up by '' found nothing,
        # so the officer's whole case page failed (StopIteration; the full suite of 2026-12-14).
        for member in ('', None):
            with self.subTest(member=member):
                r = {'kind': 'str', 'entries': [entry('str', 'str', member=member, type=G, status=(R, 'rejected'),
                                                      current=(R, 'stale')), IC, BC]}
                self.assertEqual(note(r)['needed'], [{'doc': 'str', 'action': 'check'}])

    def test_old_year_and_unsure_type_biggest_first(self):
        n = note(str_route(current=(R, 'stale'), type=(A, 'suspect')))
        self.assertEqual([(i['chip'], i['points']) for i in n['found']], [('current', 3), ('type', 2)])
        self.assertFalse(n['blocks'])

    def test_missing_birth_certificate_blocks_before_submit_only(self):
        r = {'kind': 'str', 'entries': [str_route()['entries'][0], IC, missing('relationship', 'birth_certificate')]}
        n = note(r)
        self.assertEqual((n['kind'], n['blockCode']), ('needed', 'income_unverifiable'))
        self.assertEqual(n['needed'], [{'doc': 'birth_certificate', 'action': 'upload', 'member': 'father'}])
        self.assertEqual((note(r, submitted=True)['kind'], note(r, submitted=True)['blocks']), ('toCertain', False))

    def test_over_the_line_names_the_rule_and_the_document(self):
        proof = entry('income_proof', 'salary_slip', type=G, date=G)
        n = note(salary({'any_of': [proof]}, (R, 'over_limit'), over=True))
        self.assertEqual((n['band'], n['rules'], n['blockCode']),
                         ('ruleNotMet', ['income_over_limit'], 'income_rule_not_met'))
        self.assertEqual(n['needed'], [{'doc': 'salary_slip', 'action': 'check', 'member': 'father'}])

    def test_a_good_str_wins_over_a_salary_over_the_line(self):
        proof = entry('income_proof', 'salary_slip', type=G, date=G)
        self.assertEqual(note(salary(proof, (R, 'over_limit'), over=True), str_route(current=(R, 'stale')))['route'],
                         'str')

    def test_an_unread_amount_names_the_earners_document(self):
        proof = entry('income_proof', 'salary_slip', type=G, date=G)
        n = note(salary(proof, (R, 'unreadable'), unread=[{'doc': 'salary_slip', 'member': 'father'}]))
        self.assertEqual(n['needed'], [{'doc': 'salary_slip', 'action': 'clearer', 'member': 'father'}])
        self.assertEqual((n['found'][0]['chip'], n['found'][0]['points'], n['rules']), ('withinLimit', 6, []))

    def test_a_payslip_that_is_too_old_is_named_with_its_earner(self):
        """No verdict code says it, so the web reads it off the chip: the Date item, its earner, the need."""
        proof = entry('income_proof', 'salary_slip', type=G, date=(R, 'stale'))
        n = note(salary(proof, G))
        self.assertEqual([(i['doc'], i['chip'], i['state'], i['member']) for i in n['found']],
                         [('salary_slip', 'date', 'red', 'father')])
        self.assertEqual(n['needed'], [{'doc': 'salary_slip', 'action': 'check', 'member': 'father'}])

    def _no_route(self, *answer):
        score = {'points': 5, 'band': 'unverifiable', 'waiting': False}
        return card_notes.income_note(score, [], submitted=False, answer=answer)

    def test_the_income_question_not_answered_has_no_route_and_no_item(self):
        for answer in (('', ''), ('salary', ''), ('str', '')):
            n = self._no_route(*answer)
            self.assertEqual((n['route'], n['found'], n['needed'], n['blocks']), ('', [], [], True))

    def test_an_str_household_with_no_str_owes_the_str_not_the_question(self):
        n = self._no_route('str', 'mother')
        self.assertEqual((n['route'], n['found'][0]['state']), ('str', 'missing'))
        self.assertEqual(n['needed'], [{'doc': 'str', 'action': 'upload', 'member': 'mother'}])

    def test_no_row_until_the_verdict_scores_income_by_points(self):
        self.assertIsNone(card_notes.income_score_of([{'fact': 'income', 'band': 'probable'}]))
        self.assertEqual(card_notes.income_score_of([{'fact': 'income', 'band': 'probable', 'points': 3}]),
                         {'points': 3, 'band': 'probable', 'waiting': False})


class ServedNoteTests(TestCase):
    def test_the_officer_detail_serves_the_income_row_and_the_consent_notes_do_not(self):
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN'),
                               income_route='', income_earner='')
        rows = {n['card']: n for n in AdminApplicationDetailSerializer().get_ai_card_notes(app)}
        self.assertEqual((rows['income']['route'], rows['income']['band'], rows['income']['needed']),
                         ('', 'unverifiable', []))
        self.assertNotIn('income', [n['card'] for n in card_notes.card_notes(app)])


def _has_points(value):
    if isinstance(value, dict):
        return 'points' in value or any(_has_points(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(_has_points(v) for v in value)
    return False


class PointsAreNotServedTests(TestCase):
    """Owner ruling (request #90): the point system is internal; neither serving door sends a points key."""

    def test_the_helper_strips_points_at_any_depth_and_keeps_the_rest(self):
        notes = [{'card': 'income', 'points': 5, 'found': [{'chip': 'x', 'points': 2, 'deep': [{'points': 1, 'k': 'v'}]}]}]
        out = card_notes.without_points(notes)
        self.assertFalse(_has_points(out))
        self.assertEqual(out, [{'card': 'income', 'found': [{'chip': 'x', 'deep': [{'k': 'v'}]}]}])
        self.assertIn('points', notes[0])    # the input is untouched

    def test_the_officer_detail_notes_hold_no_points_key(self):
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN'),
                               income_route='', income_earner='')
        internal = card_notes.card_notes(app, with_income=True)
        self.assertTrue(_has_points(internal))    # the server still has them for itself
        self.assertFalse(_has_points(AdminApplicationDetailSerializer().get_ai_card_notes(app)))

    def test_the_student_notes_hold_no_points_key(self):
        app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN'),
                               income_route='', income_earner='')
        self.assertFalse(_has_points(card_notes.student_notes(card_notes.card_notes(app, with_income=True))))


class ServedIncomeChipTests(TestCase):
    def setUp(self):
        self.app = make_application('shortlisted', student=make_student(name='ANIS A/P RAMAN'),
                                    income_route='salary', income_earner='father')

    def _doc(self, doc_type, **kw):
        return ApplicantDocument.objects.create(application=self.app, doc_type=doc_type, household_member='father',
                                                storage_path=f'{self.app.id}/{doc_type}/x', **kw)

    def _chips(self, doc):
        return card_chips.served_card_chips(doc, card_chips_income._officer_serializer())

    def test_an_unreadable_support_letter_is_red(self):
        doc = self._doc('income_support_doc', vision_run_at=timezone.now(), vision_fields={
            'fields': {}, 'warnings': [], 'student_verdict': 'unreadable', 'error': ''})
        out = self._chips(doc)
        self.assertEqual(out['track'], 'support_doc')
        self.assertEqual({(r['key'], r['status'], r['reason']) for r in out['rows']},
                         {(k, 'not', 'unreadable') for k in ('type', 'name', 'ic_no')})

    def test_a_document_not_read_yet_waits(self):
        out = self._chips(self._doc('income_support_doc'))
        self.assertTrue(out['waiting'])
        self.assertEqual({r['status'] for r in out['rows']}, {'unknown'})

    def test_the_same_rows_the_card_scores(self):
        ic = self._doc('parent_ic', vision_run_at=timezone.now(), vision_name='RAMAN A/L SIVA',
                       vision_nric='000101-14-1111')
        route = card_chips_income.income_card_input(self.app)[0]
        scored = next(e for e in route['entries'] if e['track'] == 'parent_ic')
        self.assertEqual([(r['key'], r['status'], r['reason']) for r in self._chips(ic)['rows']
                          if r['key'] != 'relationship'], [tuple(r[:3]) for r in scored['rows']])

    def _ic(self, name='RAMAN A/L SIVA', **kw):
        return self._doc('parent_ic', vision_run_at=timezone.now(), vision_name=name,
                         vision_nric='000101-14-1111', **kw)

    def _relationship(self, doc):
        return [(r['status'], r['reason']) for r in self._chips(doc)['rows'] if r['key'] == 'relationship']

    def test_a_father_linked_by_name_only_shows_relationship_on_his_ic_scored_once(self):
        """Key document line 484: for a father linked by name only, the chip shows on his IC."""
        ic = self._ic()
        self.assertEqual(self._relationship(ic), [('verified', 'match')])
        entries = card_chips_income.income_card_input(self.app)[0]['entries']
        self.assertNotIn('relationship', [r[0] for e in entries if e['track'] == 'parent_ic' for r in e['rows']])
        self.assertEqual([e['doc'] for e in entries if e['track'] in ('name_link', 'relationship')], ['parent_ic'])

    def test_a_father_with_no_name_link_is_red_on_his_ic(self):
        self.assertEqual(self._relationship(self._ic(name='KUMAR A/L SIVA')), [('not', 'mismatch')])

    def test_a_name_link_nobody_can_judge_looks_on_screen_as_in_the_score(self):
        """No birth certificate, and the student's own name carries no father's name: no proof at all. Grey
        before submit (owner ruling W1, 2026-12-13), red after it; the chip on the father's IC and the score
        always say the same."""
        self.app.profile.name = 'ANIS'
        self.app.profile.save()
        ic = self._ic()
        for submitted_at, chip in ((None, ('unknown', 'unknown')), (timezone.now(), ('not', 'mismatch'))):
            with self.subTest(submitted=bool(submitted_at)):
                self.app.profile_completed_at = submitted_at
                self.app.save()
                self.assertEqual(self._relationship(ic), [chip])
                scored = next(e for e in card_chips_income.income_card_input(self.app)[0]['entries']
                              if e['track'] == 'name_link')
                self.assertEqual([tuple(r[1:3]) for r in scored['rows'] if r[0] == 'relationship'], [chip])

    def test_the_chip_sits_on_the_paper_the_card_scores(self):
        ic = self._ic()
        bc = self._doc('birth_certificate', vision_run_at=timezone.now(), vision_fields={
            'fields': {'child_name': 'ANIS A/P RAMAN', 'father_name': 'RAMAN A/L SIVA'}, 'error': ''})
        tracks = [e['track'] for e in card_chips_income.income_card_input(self.app)[0]['entries']]
        self.assertEqual(bool(self._relationship(ic)), 'name_link' in tracks)
        self.assertEqual(len(self._relationship(bc)), 1)

    def test_a_father_who_is_not_the_earner_has_no_relationship_chip(self):
        self.app.income_earner = 'mother'
        self.app.income_working_members = ['mother']
        self.app.save()
        self.assertEqual(self._relationship(self._ic()), [])

    def test_a_genuine_document_shows_a_green_type(self):
        from unittest import mock
        ic = self._doc('parent_ic', vision_run_at=timezone.now(), vision_name='', vision_nric='')
        for status, note in (('genuine', False), ('likely_genuine', True), ('', None)):
            with mock.patch.object(type(card_chips_income._officer_serializer()), 'get_authenticity',
                                   return_value={'status': status}):
                out = self._chips(ic)
            found = [(r['status'], r['note']) for r in out['rows'] if r['key'] == 'type']
            self.assertEqual(found, [] if note is None else [('verified', note)])

    def test_a_payslip_the_score_marks_down_never_shows_a_green_type(self):
        from unittest import mock
        slip = self._doc('salary_slip', vision_run_at=timezone.now(), vision_fields={
            'fields': {'name': 'RAMAN A/L SIVA', 'issuer_header': '', 'approver_name': '', 'approver_title': '',
                       'has_stamp_or_signature': 'no'},
            'authenticity': {'status': 'genuine', 'doc_seen': 'declaration'}, 'error': ''})
        with mock.patch.object(type(card_chips_income._officer_serializer()), 'get_authenticity',
                               return_value={'status': 'genuine'}):
            self.assertNotIn(('type', 'verified'), [(r['key'], r['status']) for r in self._chips(slip)['rows']])

    def test_the_pill_follows_the_card_chips_and_ignores_a_genuine_type(self):
        from apps.scholarship.serializers.documents import _card_pill
        row = lambda key, status, reason='': {'key': key, 'status': status, 'reason': reason}  # noqa: E731
        self.assertEqual(_card_pill([row('type', G, 'genuine'), row('name', 'unknown', 'no_ref')]), 'unread')
        self.assertEqual(_card_pill([row('type', G, 'genuine'), row('name', G, 'match')]), 'verified')
        self.assertEqual(_card_pill([row('name', 'partial', 'close'), row('ic_no', G, 'match')]), 'check')
        self.assertEqual(_card_pill([row('current', R, 'stale'), row('status', G, 'read')]), 'problem')

    def test_a_birth_certificate_serves_the_earners_relationship(self):
        doc = self._doc('birth_certificate', vision_run_at=timezone.now(), vision_fields={
            'fields': {'child_name': 'ANIS A/P RAMAN', 'father_name': 'RAMAN A/L SIVA'}, 'error': ''})
        rows = [r for r in self._chips(doc)['rows'] if r['key'] == 'relationship']
        self.assertEqual([r['earner'] for r in rows], ['father'])

    def test_the_sum_waits_while_the_only_unread_proof_is_being_read(self):
        self._doc('salary_slip')
        limit = card_chips_income.income_card_input(self.app)[0]['entries'][-1]
        self.assertEqual(limit['track'], 'within_limit')
        self.assertIn(limit['rows'][0][1:3], {('unknown', 'pending')})


class StrYearNoteTests(SimpleTestCase):
    """Mock v2: the note names the year read off an out-of-date STR; never an invented one."""

    def _found(self, **extra):
        route = str_route(current=(R, 'stale'))
        route['entries'][0].update(extra)
        return note(route)['found']

    def test_year_present_rides_on_the_year_chip_only(self):
        found = self._found(year='2025')
        self.assertEqual(found, [{'doc': 'str', 'track': 'str', 'chip': 'current', 'state': 'red',
                                  'reason': 'stale', 'points': 3, 'member': 'father', 'year': '2025'}])

    def test_year_absent_or_old_payload_sends_none_and_changes_no_points(self):
        self.assertNotIn('year', self._found()[0])
        self.assertEqual(self._found(year='2025')[0]['points'], self._found()[0]['points'])

    def test_other_chips_never_carry_the_year(self):
        route = str_route(current=(R, 'stale'), type=(A, 'suspect'))
        route['entries'][0]['year'] = '2025'
        found = {i['chip']: i for i in note(route)['found']}
        self.assertNotIn('year', found['type'])
        self.assertEqual(found['current']['year'], '2025')

    def test_the_year_is_read_from_the_str_check_and_never_invented(self):
        from types import SimpleNamespace
        from unittest import mock
        for read, want in (({'year': '2025'}, {'year': '2025'}), ({'year': 'Tahun 2024 Fasa 1'}, {'year': '2024'}),
                           ({'year': ''}, {}), ({'year': 'last year'}, {}), ({}, {}), (None, {})):
            with mock.patch('apps.scholarship.income_engine.student_str_check', return_value=read):
                self.assertEqual(card_chips_income._str_year(SimpleNamespace()), want, read)
