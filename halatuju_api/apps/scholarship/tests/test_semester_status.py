"""Semester method Phase 2a: the statuses of a semester-reader read (``semester_status``, through
``academic_engine.semester_check``) and the chips drawn from them (``doc_chips_academic``). Study 3.3 to 3.5.

Pure: no database, no AI. Every stored read is built the way the reader stores it (``guard_fields`` of an
invented answer). Every value is invented."""
import json
from itertools import product
from pathlib import Path
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_academic as A, doc_chips_student as S
from apps.scholarship.academic_engine import semester_check
from apps.scholarship.semester_status import STAMP, semester_statuses
from apps.scholarship.tests.test_semester_read import FAKE_IC, full
from apps.scholarship.vision.schemas import (SEMESTER_INSTITUTION_STATES, SEMESTER_RIGHT_KINDS, SEMESTER_STATES,
                                             SEMESTER_WRONG_KINDS)
from apps.scholarship.vision.semester_read import SEMESTER_READER_VERSION, guard_fields

NAME = 'TEST STUDENT ONE'
UMPSA = 'UNIVERSITI MALAYSIA PAHANG AL SULTAN ABDULLAH'
OLD_KEYS = {'name', 'nric', 'cgpa', 'name_status', 'nric_status'}
NEW_KEYS = OLD_KEYS | {'institution', 'institution_status', 'kind_status', 'cgpa_status', 'cgpa_term'}
#: What the student door serves on a new read (review r4: unchanged by the CGPA's term and 'check_latest').
STUDENT_KEYS = NEW_KEYS - {'institution', 'institution_status', 'cgpa_term'}


def stored(**over):
    """The fields the semester reader stores for an invented answer."""
    return guard_fields(full(**over))


def new_vf(fields, verdict='ok'):
    return {'student_verdict': verdict, 'error': '', 'fields': fields, 'capture': 'ai',
            'semester_reader_version': SEMESTER_READER_VERSION}


def multi_page_vf(fields, pages_in_file, cgpa_from='page_1', verdict='ok'):
    """A new read with the reader's stamp: the file's page count and where the CGPA came from."""
    vf = new_vf(fields, verdict)
    vf['semester_reader_inputs'] = {'pages': min(pages_in_file, 4), 'pages_in_file': pages_in_file,
                                    'text_layer_chars': 0, 'media_resolution': 'MEDIA_RESOLUTION_HIGH',
                                    'calls': [], 'cgpa_from': cgpa_from}
    return vf


def doc_of(vf, name=NAME, nric=FAKE_IC):
    profile = SimpleNamespace(name=name, nric=nric)
    return SimpleNamespace(vision_fields=vf, application=SimpleNamespace(profile=profile))


def check(vf, **profile):
    return semester_check(doc_of(vf, **profile))


def payload(vf, **profile):
    """What the serializer serves to both chip builders."""
    return {'doc_type': 'semester_result', 'vision_fields': vf, 'semester_check': check(vf, **profile)}


def facts(chips):
    return [(c['key'], c['state'], c['reason']) for c in chips if c['kind'] == 'fact']


def student_facts(doc):
    return [(c['key'], c['state'], c['reason'], c['student_action']) for c in S.chips_for(doc)
            if c['kind'] == 'fact']


class EngineStatusTests(SimpleTestCase):
    def test_a_good_read(self):
        c = check(new_vf(stored()))
        self.assertEqual(set(c), NEW_KEYS)
        self.assertEqual((c['name_status'], c['nric_status']), ('match', 'match'))
        self.assertEqual((c['institution'], c['institution_status']), ('TEST UNIVERSITY', 'shown'))
        self.assertEqual((c['kind_status'], c['cgpa_status'], c['cgpa']), ('match', 'read', '3.50'))

    def test_ic_not_printed_by_a_listed_issuer_is_not_printed(self):
        for issuer in (UMPSA, 'Universiti Malaysia Terengganu', 'UMT', 'UMP'):
            with self.subTest(issuer):
                c = check(new_vf(stored(nric='', semester_nric_state='not_printed', institution=issuer)))
                self.assertEqual(c['nric_status'], 'not_printed')
                self.assertEqual(c['institution_status'], 'shown')

    def test_ic_not_printed_by_any_other_issuer_is_not_on_page(self):
        for issuer in ('TEST UNIVERSITY', 'UMPTEST COLLEGE', 'KOLEJ UMTX'):   # whole words only
            with self.subTest(issuer):
                c = check(new_vf(stored(nric='', semester_nric_state='not_printed', institution=issuer)))
                self.assertEqual(c['nric_status'], 'not_on_page')

    def test_a_name_not_printed_is_never_grey(self):
        c = check(new_vf(stored(name='', semester_name_state='not_printed', institution=UMPSA)))
        self.assertEqual(c['name_status'], 'not_on_page')

    def test_not_legible(self):
        c = check(new_vf(stored(name='', semester_name_state='not_legible', nric='1234')))   # a half IC
        self.assertEqual((c['name_status'], c['nric_status']), ('not_legible', 'not_legible'))

    def test_a_value_read_beside_a_blank_profile_stays_no_ref(self):
        c = check(new_vf(stored()), name='', nric='')
        self.assertEqual((c['name_status'], c['nric_status']), ('no_ref', 'no_ref'))

    def test_the_engine_words_on_a_read_value_do_not_move(self):
        c = check(new_vf(stored(name='ANOTHER PERSON ENTIRELY', nric='030303-11-1111')))
        self.assertEqual((c['name_status'], c['nric_status']), ('mismatch', 'mismatch'))

    def test_rule_1_institution_not_shown_name_and_ic_read(self):
        c = check(new_vf(stored(institution='', semester_institution_state='not_printed')))
        self.assertEqual((c['institution'], c['institution_status']), ('', 'not_shown'))

    def test_rule_1_untied_when_the_name_or_ic_is_not_on_the_page(self):
        for over in ({'nric': '', 'semester_nric_state': 'not_printed'},
                     {'name': '', 'semester_name_state': 'not_printed'}):
            with self.subTest(over):
                c = check(new_vf(stored(institution='', semester_institution_state='not_printed', **over)))
                self.assertEqual(c['institution_status'], 'untied')

    def test_rule_1_with_a_blurred_name_is_still_not_shown(self):   # the literal rule (flagged to the lead)
        c = check(new_vf(stored(institution='', semester_institution_state='not_printed', name='',
                                semester_name_state='not_legible')))
        self.assertEqual(c['institution_status'], 'not_shown')

    def test_institution_from_a_logo_or_blurred(self):
        self.assertEqual(check(new_vf(stored(semester_institution_state='logo_only')))['institution_status'],
                         'shown')
        c = check(new_vf(stored(institution='', semester_institution_state='not_legible')))
        self.assertEqual(c['institution_status'], 'not_legible')

    def test_rule_2_wrong_kind_and_no_cgpa(self):
        for kind in SEMESTER_WRONG_KINDS:
            with self.subTest(kind):
                c = check(new_vf(stored(semester_doc_kind=kind, cgpa='', semester_cgpa_state='not_printed'),
                                 verdict='wrong_doc'))
                self.assertEqual(c['kind_status'], 'not_semester_result')

    def test_rule_2_needs_no_cgpa(self):
        c = check(new_vf(stored(semester_doc_kind='registration_slip', cgpa='3.10')))
        self.assertEqual(c['kind_status'], '')

    def test_every_right_kind_matches(self):
        for kind in SEMESTER_RIGHT_KINDS:
            with self.subTest(kind):
                self.assertEqual(check(new_vf(stored(semester_doc_kind=kind)))['kind_status'], 'match')

    def test_cgpa_states(self):
        self.assertEqual(check(new_vf(stored(cgpa='', semester_cgpa_state='not_printed')))['cgpa_status'],
                         'not_printed')
        self.assertEqual(check(new_vf(stored(cgpa='', semester_cgpa_state='not_legible')))['cgpa_status'],
                         'not_legible')
        self.assertEqual(check(new_vf(stored(cgpa='N/A')))['cgpa_status'], 'not_legible')   # guarded junk

    def test_a_cgpa_printed_over_the_scale_reads_on_a_right_kind_and_is_not_a_wrong_doc(self):
        c = check(new_vf(stored(cgpa='3.50/4.00')))
        self.assertEqual((c['cgpa'], c['cgpa_status'], c['kind_status']), ('3.50', 'read', 'match'))
        c = check(new_vf(stored(cgpa='3.50/4.00', semester_doc_kind='exam_slip'), verdict='ok'))
        self.assertEqual((c['cgpa'], c['cgpa_status'], c['kind_status']), ('3.50', 'read', ''))
        self.assertEqual(check(new_vf(stored(cgpa='3.50/5.00')))['cgpa_status'], 'not_legible')

    def test_a_failed_new_read_keeps_todays_words(self):
        c = check(new_vf({}, verdict='unreadable'))
        self.assertEqual({k: c[k] for k in OLD_KEYS},
                         {'name': '', 'nric': '', 'cgpa': '', 'name_status': 'no_ref', 'nric_status': 'no_ref'})
        self.assertEqual((c['institution_status'], c['kind_status'], c['cgpa_status']), ('', '', ''))


class OldReadTests(SimpleTestCase):
    """An old read (no reader stamp) is served exactly as before Phase 2a: the same five keys, same words."""

    def test_an_old_read_is_unchanged(self):
        vf = {'student_verdict': 'ok', 'error': '', 'fields': {'name': NAME, 'nric': FAKE_IC, 'cgpa': ' 3.20 '}}
        self.assertEqual(check(vf), {'name': NAME, 'nric': FAKE_IC, 'cgpa': '3.20', 'name_status': 'match',
                                     'nric_status': 'match'})
        vf['fields'] = {'name': '', 'nric': '', 'cgpa': ''}
        self.assertEqual(check(vf), {'name': '', 'nric': '', 'cgpa': '', 'name_status': 'no_ref',
                                     'nric_status': 'no_ref'})

    def test_state_keys_without_the_stamp_are_ignored(self):
        fields = stored(nric='', semester_nric_state='not_printed', institution=UMPSA)
        c = check({'student_verdict': 'ok', 'fields': fields})
        self.assertEqual(set(c), OLD_KEYS)
        self.assertEqual(c['nric_status'], 'no_ref')

    def test_the_old_check_object_is_returned_as_is(self):
        before = {'name': '', 'nric': '', 'cgpa': '', 'name_status': 'no_ref', 'nric_status': 'no_ref'}
        self.assertIs(semester_statuses({'student_verdict': 'ok'}, {}, before), before)
        self.assertIs(semester_statuses(None, None, before), before)

    def test_an_unread_slip_is_still_none(self):
        self.assertIsNone(check({}))
        self.assertIsNone(check({'fields': {'name': NAME}, 'semester_reader_version': SEMESTER_READER_VERSION}))

    def test_old_read_chips_are_todays(self):
        vf = {'student_verdict': 'ok', 'error': '', 'fields': {'name': NAME, 'nric': FAKE_IC, 'cgpa': '3.20'}}
        doc = payload(vf)
        self.assertEqual([(c['key'], c['state'], c['kind']) for c in O.chips_for(doc)],
                         [('name', 'green', 'fact'), ('ic_no', 'green', 'fact'), ('cgpa', 'grey', 'plain')])
        vf['fields'] = {'name': '', 'nric': '', 'cgpa': ''}
        self.assertEqual(facts(O.chips_for(payload(vf))),
                         [('name', 'amber', 'unreadable'), ('ic_no', 'amber', 'unreadable')])


class ChipTests(SimpleTestCase):
    def test_a_good_read(self):
        doc = payload(new_vf(stored()))
        chips = O.chips_for(doc)
        self.assertEqual(facts(chips), [('name', 'green', 'match'), ('ic_no', 'green', 'match')])
        plain = {c['key']: c['value'] for c in chips if c['kind'] == 'plain'}
        self.assertEqual(plain, {'cgpa': '3.50', 'institution': 'TEST UNIVERSITY'})
        self.assertEqual(O.pill_for(chips), 'verified')
        self.assertNotIn('institution', [c['key'] for c in S.chips_for(doc)])
        self.assertIn('cgpa', [c['key'] for c in S.chips_for(doc) if c['kind'] == 'plain'])

    def test_ic_not_printed_listed_issuer_is_grey_and_asks_nothing(self):
        doc = payload(new_vf(stored(nric='', semester_nric_state='not_printed', institution='UMT')))
        self.assertIn(('ic_no', 'grey', 'not_printed'), facts(O.chips_for(doc)))
        self.assertIn(('icNo', 'grey', 'not_printed', 'none'), student_facts(doc))
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'verified')

    def test_not_on_the_page_is_amber_and_asks_for_the_full_slip(self):
        doc = payload(new_vf(stored(name='', semester_name_state='not_printed', nric='',
                                    semester_nric_state='not_printed')))
        self.assertEqual(facts(O.chips_for(doc)), [('name', 'amber', 'not_on_page'), ('ic_no', 'amber', 'not_on_page')])
        self.assertEqual(student_facts(doc), [('name', 'amber', 'not_on_page', 'reupload'),
                                              ('icNo', 'amber', 'not_on_page', 'reupload')])

    def test_not_legible_is_amber_unreadable(self):
        doc = payload(new_vf(stored(name='', semester_name_state='not_legible', nric='',
                                    semester_nric_state='not_legible')))
        self.assertEqual(facts(O.chips_for(doc)), [('name', 'amber', 'unreadable'), ('ic_no', 'amber', 'unreadable')])
        self.assertEqual([c[3] for c in student_facts(doc)], ['reupload', 'reupload'])

    def test_rule_1_not_shown_is_an_officer_note_only(self):
        doc = payload(new_vf(stored(institution='', semester_institution_state='not_printed')))
        self.assertIn(('institution', 'amber', 'not_shown'), facts(O.chips_for(doc)))
        self.assertEqual(student_facts(doc), [('name', 'green', 'match', 'none'), ('icNo', 'green', 'match', 'none')])

    def test_rule_1_untied_asks_the_student_for_the_full_slip(self):
        doc = payload(new_vf(stored(institution='', semester_institution_state='not_printed', nric='',
                                    semester_nric_state='not_printed')))
        self.assertEqual(facts(O.chips_for(doc)), [('name', 'green', 'match'), ('ic_no', 'amber', 'not_on_page'),
                                                   ('institution', 'amber', 'untied')])
        self.assertEqual(student_facts(doc), [('name', 'green', 'match', 'none'),
                                              ('icNo', 'amber', 'not_on_page', 'reupload')])

    def test_a_blurred_institution_is_grey_for_the_officer(self):
        doc = payload(new_vf(stored(institution='', semester_institution_state='not_legible')))
        self.assertIn(('institution', 'grey', 'unreadable'), facts(O.chips_for(doc)))
        self.assertNotIn('institution', [c['key'] for c in S.chips_for(doc)])

    def test_rule_2_red_type_caps_name_and_ic(self):
        fields = stored(semester_doc_kind='exam_slip', cgpa='', semester_cgpa_state='not_printed')
        doc = payload(new_vf(fields, verdict='wrong_doc'))
        chips = O.chips_for(doc)
        self.assertEqual(facts(chips), [('type', 'red', 'not_semester_result'), ('name', 'red', 'not_semester_result'),
                                        ('ic_no', 'red', 'not_semester_result')])
        self.assertEqual(O.pill_for(chips), 'problem')
        # One ask, decided here (study 3.5): the red Type row asks again; the capped Name and IC No ask nothing.
        self.assertEqual(student_facts(doc), [('type', 'red', 'not_semester_result', 'reupload'),
                                              ('name', 'red', 'not_semester_result', 'none'),
                                              ('icNo', 'red', 'not_semester_result', 'none')])
        self.assertEqual(A.type_rows(doc), [('type', 'not', 'not_semester_result', False)])

    def test_rule_2_shows_no_cgpa_or_institution_read_off_the_wrong_document(self):   # review r3
        fields = stored(semester_doc_kind='exam_slip', cgpa='', semester_cgpa_state='not_printed')
        fields['cgpa'] = '9.87'   # stored with no CGPA's shape (a read stored before today's guard): still Rule 2
        doc = payload(new_vf(fields, verdict='wrong_doc'))
        c = doc['semester_check']
        self.assertEqual((c['kind_status'], c['cgpa'], c['institution']),
                         ('not_semester_result', '9.87', 'TEST UNIVERSITY'))
        self.assertEqual(A._plain_rows(doc, c), [])
        for chips in (O.chips_for(doc), S.chips_for(doc)):   # the drawer and the student card alike
            self.assertEqual([x for x in chips if x['kind'] == 'plain'], [])
            self.assertNotIn('9.87', json.dumps(chips))
            self.assertNotIn('TEST UNIVERSITY', json.dumps(chips))
        # The red Type row and its one ask are unchanged.
        wrong = 'not_semester_result'
        self.assertEqual(facts(O.chips_for(doc)), [('type', 'red', wrong), ('name', 'red', wrong), ('ic_no', 'red', wrong)])
        self.assertEqual(student_facts(doc), [('type', 'red', wrong, 'reupload'), ('name', 'red', wrong, 'none'),
                                              ('icNo', 'red', wrong, 'none')])
        # Control: the right document keeps both plain values for the officer, and the CGPA for the student.
        right = payload(new_vf(stored()))
        self.assertEqual({x['key']: x['value'] for x in O.chips_for(right) if x['kind'] == 'plain'},
                         {'cgpa': '3.50', 'institution': 'TEST UNIVERSITY'})
        self.assertEqual([x['value'] for x in S.chips_for(right) if x['kind'] == 'plain'], ['3.50'])

    def test_a_right_kind_with_a_name_problem_keeps_its_ask(self):   # control for the one-ask rule above
        for kind in ('semester_result', 'registration_slip'):   # the second: a wrong kind WITH a CGPA (no Rule 2)
            with self.subTest(kind):
                doc = payload(new_vf(stored(semester_doc_kind=kind, name='', semester_name_state='not_printed')))
                self.assertNotIn('type', [c['key'] for c in S.chips_for(doc)])
                self.assertEqual(student_facts(doc)[0], ('name', 'amber', 'not_on_page', 'reupload'))

    def test_student_action_on_a_wrong_semester_document(self):
        self.assertEqual(A.student_action('type', 'red', A.SEMESTER_WRONG, False), 'reupload')
        for field in A.SEMESTER_CAPPED:
            self.assertEqual(A.student_action(field, 'red', A.SEMESTER_WRONG, True), 'none')
        self.assertEqual(A.student_action('name', 'red', 'not_school_leaving_cert', True), 'reupload')   # unchanged

    def test_a_wrong_kind_with_a_cgpa_has_no_type_row(self):
        doc = payload(new_vf(stored(semester_doc_kind='registration_slip')))
        self.assertEqual(A.type_rows(doc), [])
        self.assertNotIn('type', [c['key'] for c in O.chips_for(doc)])

    def test_cgpa_not_printed_is_grey_on_both_screens(self):
        doc = payload(new_vf(stored(cgpa='', semester_cgpa_state='not_printed',
                                    semester_doc_kind='stage_or_year_result')))
        self.assertIn(('cgpa', 'grey', 'not_printed'), facts(O.chips_for(doc)))
        self.assertIn(('cgpa', 'grey', 'not_printed', 'none'), student_facts(doc))
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'verified')

    def test_cgpa_printed_not_read_is_an_officer_grey_only(self):
        doc = payload(new_vf(stored(cgpa='', semester_cgpa_state='not_legible')))
        self.assertIn(('cgpa', 'grey', 'unreadable'), facts(O.chips_for(doc)))
        self.assertNotIn('cgpa', [c['key'] for c in S.chips_for(doc)])

    def test_the_officer_only_rule_is_the_semester_results_alone(self):   # regression: higher CGPA kept
        self.assertTrue(A._officer_only({'doc_type': 'semester_result'}, 'cgpa', 'unreadable'))
        self.assertTrue(A._officer_only({'doc_type': 'semester_result'}, 'institution', 'not_shown'))
        self.assertFalse(A._officer_only({'doc_type': 'higher_results'}, 'cgpa', 'unreadable'))

    def test_a_deferred_new_read_has_no_chips(self):
        doc = payload(new_vf({}, verdict='review_manually'))
        self.assertEqual(O.chips_for(doc), [])
        self.assertFalse(A.serves_chips(doc))

    def test_student_action_not_on_page(self):
        self.assertEqual(A.student_action('name', 'amber', 'not_on_page', False), 'reupload')
        self.assertEqual(A.student_action('name', 'amber', 'partial', False), 'we_check')   # unchanged


class CheckLatestTests(SimpleTestCase):
    """Review r4 (Finding 1) and r5 (Findings 1, 2): a CGPA that may not be the latest semester's is never green."""

    def transcript(self, pages, **over):
        return multi_page_vf(stored(semester_doc_kind='transcript', **over), pages)

    def test_a_multi_page_transcript_is_check_latest_with_its_term(self):
        c = check(self.transcript(3, semester_cgpa_term='TEST TERM ONE'))
        self.assertEqual((c['cgpa'], c['cgpa_status'], c['cgpa_term']), ('3.50', 'check_latest', 'TEST TERM ONE'))

    def test_the_officer_sees_amber_beside_the_value_and_the_student_sees_today(self):
        vf = self.transcript(2)
        doc = payload(vf)
        chips = O.chips_for(doc)
        self.assertEqual(facts(chips), [('name', 'green', 'match'), ('ic_no', 'green', 'match'),
                                        ('cgpa', 'amber', 'check_latest')])
        plain = {c['key']: c['value'] for c in chips if c['kind'] == 'plain'}
        self.assertEqual(plain, {'cgpa': '3.50', 'institution': 'TEST UNIVERSITY'})
        cgpa_kinds = [c['kind'] for c in chips if c['key'] == 'cgpa']
        self.assertEqual(cgpa_kinds, ['fact', 'plain'])        # the web colours the row by the first 'cgpa' chip
        self.assertNotEqual(O.pill_for(chips), 'verified')
        # The student: the same chips as a one-page read (no new ask, no amber CGPA).
        one_page = payload(multi_page_vf(stored(semester_doc_kind='transcript'), 1))
        self.assertEqual(S.chips_for(doc), S.chips_for(one_page))
        self.assertNotIn('check_latest', json.dumps(S.chips_for(doc)))

    def test_one_page_keeps_todays_result_and_many_pages_are_check_latest_for_every_right_kind(self):
        # Review r5, Finding 1 (lead's call, 3 Dec, on Opus r2 finding 1): the kind is the AI's label of page 1
        # alone, so a multi-page transcript is often labelled a semester result. Every right kind of more than
        # one page is amber; a one-page file or a photo stays green. (Was
        # test_a_one_page_transcript_and_other_kinds_keep_todays_result, which locked green for 3 pages.)
        green = [multi_page_vf(stored(semester_doc_kind=kind), 1) for kind in SEMESTER_RIGHT_KINDS]
        green.append(multi_page_vf(stored(semester_doc_kind='transcript'), 3, cgpa_from='later_pages'))   # A4
        green.append(multi_page_vf(stored(semester_doc_kind='semester_result'), 4, cgpa_from='later_pages'))
        green.append(new_vf(stored(semester_doc_kind='transcript')))                # no page count: unchanged
        for vf in green:
            with self.subTest(vf.get('semester_reader_inputs')):
                c = check(vf)
                self.assertEqual(c['cgpa_status'], 'read')
                chips = O.chips_for(payload(vf))
                self.assertEqual(facts(chips), [('name', 'green', 'match'), ('ic_no', 'green', 'match')])
                self.assertEqual(O.pill_for(chips), 'verified')
        for kind in SEMESTER_RIGHT_KINDS:
            vf = multi_page_vf(stored(semester_doc_kind=kind), 3)
            with self.subTest(kind):
                self.assertEqual(check(vf)['cgpa_status'], 'check_latest')
                chips = O.chips_for(payload(vf))
                self.assertEqual(facts(chips), [('name', 'green', 'match'), ('ic_no', 'green', 'match'),
                                                ('cgpa', 'amber', 'check_latest')])
                self.assertNotEqual(O.pill_for(chips), 'verified')

    def test_a_later_pages_cgpa_of_a_file_longer_than_four_pages_is_check_latest(self):   # review r5, Finding 2
        for pages, status in ((4, 'read'), (5, 'check_latest')):
            vf = multi_page_vf(stored(semester_doc_kind='semester_result'), pages, cgpa_from='later_pages')
            with self.subTest(pages):
                self.assertEqual(check(vf)['cgpa_status'], status)
        doc = payload(multi_page_vf(stored(semester_doc_kind='transcript'), 5, cgpa_from='later_pages'))
        self.assertIn(('cgpa', 'amber', 'check_latest'), facts(O.chips_for(doc)))
        self.assertNotIn('check_latest', json.dumps(S.chips_for(doc)))                # officer only

    def test_a_wrong_kind_with_a_cgpa_is_never_check_latest(self):
        for kind in SEMESTER_WRONG_KINDS:
            with self.subTest(kind):
                self.assertEqual(check(multi_page_vf(stored(semester_doc_kind=kind), 3))['cgpa_status'], 'read')

    def test_no_cgpa_on_a_multi_page_transcript_keeps_todays_grey(self):
        c = check(self.transcript(3, cgpa='', semester_cgpa_state='not_legible'))
        self.assertEqual((c['cgpa_status'], c['cgpa_term']), ('not_legible', ''))

    def test_the_term_is_blank_when_none_was_read(self):
        c = check(new_vf(stored(semester_cgpa_term='')))
        self.assertEqual(c['cgpa_term'], '')
        self.assertEqual(check(new_vf(stored(semester_cgpa_term='TEST TERM TWO')))['cgpa_term'], 'TEST TERM TWO')

    def test_a_1_0_0_reads_stored_cgpa_is_served_the_way_1_1_0_stores_it(self):   # review r5, Finding 3
        for raw, served, status in (('3,45', '3.45', 'read'), ('3.50/4.00', '3.50', 'read'), ('3.45', '3.45', 'read'),
                                    ('0', '0', ''), ('0.00', '0.00', '')):
            fields = dict(stored(), cgpa=raw)              # as a 1.0.0 read stored it (no guard of today's rule)
            with self.subTest(raw):
                c = check(new_vf(fields))
                self.assertEqual((c['cgpa'], c['cgpa_status']), (served, status))

    def test_check_latest_is_officer_only(self):
        self.assertTrue(A._officer_only({'doc_type': 'semester_result'}, 'cgpa', 'check_latest'))
        self.assertFalse(A._officer_only({'doc_type': 'higher_results'}, 'cgpa', 'check_latest'))


# The web's message files: a cross-tree read, so a missing file FAILS (never skips), as test_verdict_item_i18n.
WEB_MESSAGES = Path(__file__).resolve().parents[4] / 'halatuju-web' / 'src' / 'messages'
AUTHS = (None, {'status': 'suspect', 'reason': '', 'doc_seen': ''},
         {'status': 'suspect', 'reason': '', 'doc_seen': 'sample_document'})


def every_read():
    """A stored read for every state the reader can give (its own enumerations) on every kind of document."""
    kinds = SEMESTER_RIGHT_KINDS + SEMESTER_WRONG_KINDS
    for name, nric, inst, cgpa, kind in product(SEMESTER_STATES, SEMESTER_STATES, SEMESTER_INSTITUTION_STATES,
                                                SEMESTER_STATES, kinds):
        blank = {k: '' for k, st in (('name', name), ('nric', nric), ('cgpa', cgpa)) if st != 'read'}
        yield stored(**blank, semester_name_state=name, semester_nric_state=nric, semester_cgpa_state=cgpa,
                     semester_institution_state=inst, semester_doc_kind=kind,
                     institution='UMT' if inst in ('text', 'logo_only') else '')


def served_labels():
    """Every ``label`` the student's semester chips serve: each read above, new and old (no stamp), against
    a profile that matches and a blank one; then the genuineness notes."""
    labels = set()
    for fields in every_read():
        new = new_vf(fields)
        old = {k: v for k, v in new.items() if k != STAMP}
        for vf, profile in product((new, old), ({}, {'name': '', 'nric': ''})):
            labels |= {c['label'] for c in S.chips_for(payload(vf, **profile))}
    for a in AUTHS:
        labels |= {c['label'] for c in S.chips_for(dict(payload(new_vf(stored())), authenticity=a))}
    return labels


def message_at(words, key):
    """The message at a dotted key, or None when any part is missing."""
    for part in key.split('.'):
        words = words.get(part) if isinstance(words, dict) else None
    return words


class ServedWordsTests(SimpleTestCase):
    """Correction (c): the API serves a label KEY that the web shows as it is (no web-side swap). Reasons and
    actions are served as words, which the web maps itself, so the keys to check are the labels."""

    def test_every_served_semester_label_has_words_in_en_ms_ta(self):
        labels = served_labels()
        family = A._LABELS['semester_result']
        # The floor: the walk reached the Type row (a wrong document) and every field, or it asserts nothing.
        self.assertTrue({family + k for k in ('type', 'name', 'icNo', 'cgpa')} <= labels, labels)
        for lang in ('en', 'ms', 'ta'):
            words = json.loads((WEB_MESSAGES / f'{lang}.json').read_text(encoding='utf-8'))
            for key in sorted(labels):
                with self.subTest(lang, key=key):
                    line = message_at(words, key)
                    self.assertIsInstance(line, str)
                    self.assertTrue(line.strip())
