"""Chip Sprint 5 review round 2 (Academic), PRESENTING only (no engine word changes; meanings read in
``vision.field_extraction._build_read_result``, ``read_errors.deferred_by_us``,
``academic_engine.semester_check`` / ``student_school_leaving_check`` / ``student_slip_check`` and
``higher_results.student_higher_check`` / ``academic_fact``):

1. a read our AI service deferred ('review_manually', no fields) is NOT READ on both screens: today's
   not-read path, never an amber "upload again" (review r4 keeps its Type chip: test_doc_chips_academic_r4);
2. higher results Kind '' after a read, a kind held and none detected: amber 'kind_unknown', we_check;
3. 'final_owed' on the results slip / higher results: an amber Type, add_doc (other types unchanged);
4. higher Results 'pending' with no unrecognised / uncertain / unchecked row: reupload;
5. school-leaving Behaviour 'unknown' on a READ rating: amber 'unclassified', we_check.

All values are invented."""
from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_academic as A, doc_chips_student as S

G = {'status': 'genuine', 'reason': '', 'doc_seen': ''}
NM, NR = 'TEST STUDENT ONE', '000000-00-0001'
DEFERRED = {'student_verdict': 'review_manually', 'fields': {}, 'error': 'rate_limited', 'service_error': True}


def auth(s, seen=''):
    return {'status': s, 'reason': '', 'doc_seen': seen}


def slip(a=G, **c):
    check = {'name': 'match', 'subjects': 'match', 'results': 'match', 'slip_count': 6, 'exam': 'SPM',
             'exam_year': '2025', 'exam_year_status': 'current', **c}
    return {'doc_type': 'results_slip', 'academic_check': check, 'authenticity': a}


def higher(a=G, **c):
    check = {'name': 'match', 'kind_held': 'stpm', 'kind_detected': 'stpm', 'kind_status': 'match',
             'cgpa_status': 'match', 'grades_status': 'match', 'readable': True, 'cgpa_slip': 3.5,
             'cgpa_entered': 3.5, 'unrecognised': [], 'uncertain': [], 'unchecked': [], 'exam_year': '2025',
             'exam_year_status': 'current', **c}
    return {'doc_type': 'higher_results', 'higher_check': check, 'authenticity': a}


def sem(**c):
    check = {'name': NM, 'nric': NR, 'cgpa': '3.50', 'name_status': 'match', 'nric_status': 'match', **c}
    return {'doc_type': 'semester_result', 'semester_check': check}


def lv(a=G, **c):
    check = {'school': 'SMK CONTOH', 'school_status': 'match', 'name': NM, 'name_status': 'match', 'nric': NR,
             'nric_status': 'match', 'kelakuan': 'BAIK', 'kelakuan_status': 'good', 'activities': '', **c}
    return {'doc_type': 'school_leaving_cert', 'school_leaving_check': check, 'authenticity': a}


def officer(doc):
    return {c['key']: c['state'] for c in O.chips_for(doc) if c['kind'] == 'fact'}


def student(doc):
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact'}


def reason(doc, key):
    return next(c['reason'] for c in O.chips_for(doc) if c['key'] == key)


def deferred(doc, vf=None):
    return dict(doc, vision_fields=dict(DEFERRED) if vf is None else vf)


# The checks the engines serve when the stored read holds no fields (every value blank).
def blank_docs(a=None):
    return {
        'semester_result': sem(name='', nric='', cgpa='', name_status='no_ref', nric_status='no_ref'),
        'school_leaving_cert': lv(a, school='', school_status='no_ref', name='', name_status='no_ref', nric='',
                                  nric_status='no_ref', kelakuan='', kelakuan_status='unknown'),
        'results_slip': slip(a, name='pending', subjects='pending', results='pending', slip_count=0, exam='',
                             exam_year='', exam_year_status=''),
        'higher_results': higher(a, name='pending', readable=None, cgpa_slip=None, kind_detected='',
                                 kind_status='', cgpa_status='pending', grades_status='', exam_year='',
                                 exam_year_status=''),
    }


class DeferredReadTests(SimpleTestCase):
    """Finding 1 (MAJOR): our outage must never tell the student to upload again."""

    def test_the_blank_check_used_to_ask_for_a_reupload(self):
        # The control: the same blank check WITHOUT the deferred mark (a real 'unreadable' read).
        doc = deferred(blank_docs()['semester_result'], {'student_verdict': 'unreadable', 'fields': {}})
        self.assertEqual(student(doc), {'name': ('amber', 'reupload'), 'icNo': ('amber', 'reupload')})
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')

    def test_a_deferred_read_has_no_officer_chips_on_any_academic_type(self):
        for dt, doc in blank_docs().items():
            with self.subTest(dt):
                chips = O.chips_for(deferred(doc))
                self.assertEqual(chips, [])
                self.assertEqual(O.pill_for(chips), 'unread')

    def test_a_deferred_read_keeps_the_old_student_path(self):
        for dt, doc in blank_docs().items():
            with self.subTest(dt):
                got = S.chips_for(deferred(doc))
                self.assertEqual(got, S._listed(deferred(doc)) + S._genuineness_note(deferred(doc)))
                self.assertFalse([c for c in got if c['state'] in ('amber', 'red') and c['kind'] == 'fact'])
                self.assertEqual({c['student_action'] for c in got} - {'none'}, set())
                self.assertEqual(S.pill_for(got), 'unread')

    def test_semester_and_leaving_show_todays_grey_assist_chip(self):
        for dt in ('semester_result', 'school_leaving_cert'):
            with self.subTest(dt):
                got = S.chips_for(deferred(blank_docs()[dt]))
                self.assertEqual([(c['key'], c['state'], c['label']) for c in got],
                                 [('assist', 'grey', 'scholarship.docs.assist.review_manually')])

    def test_slip_and_higher_with_no_genuineness_signal_show_nothing(self):
        # Review r4 (owner Q3 a) changed the suspect half: a deferred suspect slip / higher result now
        # keeps its amber Type chip (we_check) in place of the generic note (test_doc_chips_academic_r4).
        for dt in ('results_slip', 'higher_results'):
            with self.subTest(dt):
                self.assertEqual(S.chips_for(deferred(blank_docs()[dt])), [])
                got = S.chips_for(deferred(blank_docs(auth('suspect'))[dt]))
                self.assertEqual([(c['key'], c['kind'], c['student_action']) for c in got],
                                 [('type', 'fact', 'we_check')])

    def test_no_read_fields_means_missing_null_or_empty(self):
        for fields in ({}, [], None, ''):
            with self.subTest(repr(fields)):
                doc = deferred(blank_docs()['semester_result'], {'student_verdict': 'review_manually',
                                                                 'fields': fields})
                self.assertEqual(O.chips_for(doc), [])
        missing = deferred(blank_docs()['semester_result'], {'student_verdict': 'review_manually'})
        self.assertEqual(O.chips_for(missing), [])
        self.assertIsNone(A.read_check(missing))

    def test_a_read_with_fields_is_judged_whatever_its_verdict(self):
        doc = deferred(sem(), {'student_verdict': 'review_manually', 'fields': {'name': NM}})
        self.assertEqual(officer(doc), {'name': 'green', 'ic_no': 'green'})
        self.assertIsNotNone(A.read_check(doc))

    def test_other_verdicts_and_junk_vision_fields_are_not_deferred(self):
        for vf in ({'student_verdict': 'ok', 'fields': {}}, {'student_verdict': ''}, None, [], 'review_manually',
                   {'student_verdict': ['review_manually'], 'fields': {}}):
            with self.subTest(repr(vf)):
                self.assertEqual(officer(dict(sem(), vision_fields=vf)), {'name': 'green', 'ic_no': 'green'})


class KindUnknownTests(SimpleTestCase):
    """Finding 2: '' after a read, a kind held, none detected = cannot tell (the card is not clean)."""

    def test_cannot_tell_is_amber_we_check_and_the_pill_says_check(self):
        doc = higher(kind_status='', kind_detected='')
        self.assertEqual(officer(doc)['kind'], 'amber')
        self.assertEqual(reason(doc, 'kind'), 'kind_unknown')
        self.assertEqual(student(doc)['kind'], ('amber', 'we_check'))
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')
        self.assertEqual(S.pill_for(S.chips_for(doc)), 'check')

    def test_grey_when_nothing_to_compare(self):
        for name, extra in (('no kind held', {'kind_held': ''}), ('kind held missing', {'kind_held': None}),
                            ('not read', {'kind_detected': '', 'readable': None})):

            with self.subTest(name):
                doc = higher(kind_status='', **extra)
                self.assertEqual(officer(doc)['kind'], 'grey')
                self.assertEqual(student(doc)['kind'], ('grey', 'none'))

    def test_read_nothing_usable_is_amber_unreadable(self):
        # TD-815 (2026-12-01): was grey; now amber 'unreadable' like the other chips on that upload.
        doc = higher(kind_status='', kind_detected='', readable=False)
        self.assertEqual(officer(doc)['kind'], 'amber')
        self.assertEqual(reason(doc, 'kind'), 'unreadable')
        self.assertEqual(student(doc)['kind'], ('amber', 'reupload'))

    def test_the_cap_still_wins(self):
        doc = higher(auth('not_higher_results'), kind_status='', kind_detected='')
        self.assertEqual(student(doc)['kind'], ('red', 'reupload'))


class KindUndeclaredTests(SimpleTestCase):
    """TD-814 (owner 1 Dec, pick a): an undeclared upload (kind held, kind detected, status '') is amber."""

    def test_undeclared_is_amber_we_check_and_the_pill_says_check_for_both(self):
        doc = higher(kind_status='', kind_detected='stpm', cgpa_entered=None, cgpa_status='pending',
                     grades_status='not_compared')
        self.assertEqual(officer(doc)['kind'], 'amber')
        self.assertEqual(reason(doc, 'kind'), 'kind_undeclared')
        self.assertEqual(student(doc)['kind'], ('amber', 'we_check'))
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')
        self.assertEqual(S.pill_for(S.chips_for(doc)), 'check')
        self.assertEqual(A.student_action('kind', 'amber', 'kind_undeclared', False), 'we_check')

    def test_a_declared_upload_is_unchanged(self):
        for name, extra, state in (('match', {'kind_status': 'match', 'kind_detected': 'stpm'}, 'green'),
                                   ('different', {'kind_status': 'different', 'kind_detected': 'matric'}, 'red')):
            with self.subTest(name):
                doc = higher(**extra)
                self.assertEqual(officer(doc)['kind'], state)
                self.assertNotEqual(reason(doc, 'kind'), 'kind_undeclared')

    def test_the_cap_still_wins(self):
        doc = higher(auth('not_higher_results'), kind_status='', kind_detected='stpm')
        self.assertEqual(student(doc)['kind'], ('red', 'reupload'))


class FinalOwedTests(SimpleTestCase):
    """Finding 3: not the final result is an amber Type on the academic types only."""

    def test_amber_type_add_doc_and_a_check_pill(self):
        for doc in (slip(auth('final_owed', 'matric_result_slip')), higher(auth('final_owed'))):
            with self.subTest(doc['doc_type']):
                self.assertEqual(officer(doc)['type'], 'amber')
                self.assertEqual(reason(doc, 'type'), 'final_owed')
                self.assertEqual(student(doc)['type'], ('amber', 'add_doc'))
                self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')
                self.assertEqual(S.pill_for(S.chips_for(doc)), 'check')

    def test_it_caps_nothing(self):
        doc = higher(auth('final_owed'), cgpa_status='mismatch')
        self.assertEqual(officer(doc), {'type': 'amber', 'name': 'green', 'kind': 'green', 'cgpa': 'red',
                                        'results': 'green'})

    def test_the_ask_final_note_stays(self):
        doc = higher(auth('final_owed', 'matric_transcript_not_final'))
        notes = [c['label'] for c in S.chips_for(doc) if c['kind'] == 'note']
        self.assertEqual(notes, ['scholarship.docs.genuineness.askFinal'])

    def test_the_shared_genuineness_chip_is_unchanged_for_other_types(self):
        for dt in ('ic', 'str', 'birth_certificate', 'salary_slip', 'water_bill'):
            with self.subTest(dt):
                gf = O._genuineness_chip({'doc_type': dt, 'authenticity': auth('final_owed')})
                self.assertEqual((gf['key'], gf['state']), ('finalOwed', 'grey'))
        self.assertEqual(A.student_action('type', 'amber', 'suspect', False), 'reupload')


class GradesPendingTests(SimpleTestCase):
    """Finding 4: 'pending' with no unrecognised / uncertain / unchecked row = the results were not read."""

    def test_no_row_named_is_a_reupload(self):
        for lists in ({}, {'unrecognised': [], 'uncertain': [], 'unchecked': []},
                      {'unrecognised': None, 'uncertain': 'SUBJECT X', 'unchecked': {'a': 1}}):
            with self.subTest(repr(lists)):
                doc = higher(grades_status='pending', **lists)
                if not lists:
                    for k in ('unrecognised', 'uncertain', 'unchecked'):
                        doc['higher_check'].pop(k)
                self.assertEqual(officer(doc)['results'], 'amber')
                self.assertEqual(reason(doc, 'results'), 'unreadable')
                self.assertEqual(student(doc)['results'], ('amber', 'reupload'))

    def test_any_row_named_is_we_check(self):
        for key in ('unrecognised', 'uncertain', 'unchecked'):
            with self.subTest(key):
                doc = higher(grades_status='pending', **{key: ['SUBJECT X']})
                self.assertEqual(reason(doc, 'results'), 'pending')
                self.assertEqual(student(doc)['results'], ('amber', 'we_check'))


class BehaviourUnclassifiedTests(SimpleTestCase):
    """Finding 5: a rating read that no rule classifies is amber; a blank one stays grey."""

    def test_a_read_rating_is_amber_we_check(self):
        for value in ('ZZZ', 'A', '7', ' X '):
            with self.subTest(value):
                doc = lv(kelakuan=value, kelakuan_status='unknown')
                self.assertEqual(officer(doc)['behaviour'], 'amber')
                self.assertEqual(reason(doc, 'behaviour'), 'unclassified')
                self.assertEqual(student(doc)['behaviour'], ('amber', 'we_check'))

    def test_a_blank_or_punctuation_rating_stays_grey(self):
        for value in ('', '  ', '-', '.', None, 5):
            with self.subTest(repr(value)):
                self.assertEqual(student(lv(kelakuan=value, kelakuan_status='unknown'))['behaviour'],
                                 ('grey', 'none'))

    def test_the_owner_colours_and_the_cap_are_unchanged(self):
        for word, state in (('good', 'green'), ('concern', 'amber'), ('bad', 'red')):
            with self.subTest(word):
                self.assertEqual(officer(lv(kelakuan='ZZZ', kelakuan_status=word))['behaviour'], state)
        capped = lv(auth('not_school_leaving_cert'), kelakuan='ZZZ', kelakuan_status='unknown')
        self.assertEqual(student(capped)['behaviour'], ('red', 'reupload'))
        self.assertEqual(reason(capped, 'behaviour'), 'not_school_leaving_cert')


class ActionRuleTests(SimpleTestCase):
    def test_the_new_reasons(self):
        self.assertEqual(A.student_action('type', 'amber', 'final_owed', False), 'add_doc')
        self.assertEqual(A.student_action('kind', 'amber', 'kind_unknown', False), 'we_check')
        self.assertEqual(A.student_action('behaviour', 'amber', 'unclassified', False), 'we_check')
        self.assertEqual(A.student_action('results', 'amber', 'unreadable', False), 'reupload')
        self.assertEqual(A.student_action('type', 'grey', 'final_owed', False), 'none')

    def test_every_amber_and_red_student_chip_carries_an_action(self):
        docs = (higher(kind_status='', kind_detected=''), higher(auth('final_owed')), slip(auth('final_owed')),
                higher(grades_status='pending'), lv(kelakuan='ZZZ', kelakuan_status='unknown'))
        for doc in docs:
            for c in S.chips_for(doc):
                with self.subTest(doc['doc_type'], key=c['key']):
                    if c['state'] in ('amber', 'red') and c['kind'] == 'fact':
                        self.assertIn(c['student_action'], ('reupload', 'fix_entry', 'add_doc', 'we_check'))
                    else:
                        self.assertEqual(c['student_action'], 'none')

    def test_junk_never_raises(self):
        for j in ([], {}, 5, None, True, ['x'], 'review_manually'):
            for doc in (deferred(higher(kind_status=j, kind_held=j, kind_detected=j, readable=j),
                                 {'student_verdict': j, 'fields': j}),
                        lv(kelakuan=j, kelakuan_status=j), higher(grades_status=j, unrecognised=j)):
                with self.subTest(repr(j), dt=doc['doc_type']):
                    for c in O.chips_for(doc) + S.chips_for(doc):
                        self.assertEqual(c['state'], O.STATES[c['status']])
