"""Chip Sprint 4 Phase A (owner 2026-11-29): the STR chips, PRESENTING only (the engine word is
``str_check.current_status``; nothing here decides). Both screens: Name, IC No (only when a number was
read), Status and Year, the field name only. A wrong type (``not_str``) adds a red Type chip and caps
Name, IC No and Status red; the Year keeps its own colour. A real MySTR page with no approval (ladder
``wrong_type``, page genuine) gets NO Type chip. The dry run runs on the TEST database only. All values
are invented."""
import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_chips as O, doc_chips_student as S
from apps.scholarship.eval import chip_dry_run
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application

LOCALES = Path(__file__).resolve().parents[4] / 'halatuju-web' / 'src' / 'messages'
WORDS = ('current', 'unconfirmed', 'stale', 'future', 'rejected', 'not_approved', 'wrong_type', 'unreadable', 'unknown')
# engine word -> (Status, Year), the owner's table
TABLE = {
    'current': ('green', 'green'), 'unconfirmed': ('green', 'amber'),
    'stale': ('grey', 'amber'), 'future': ('grey', 'amber'),
    'rejected': ('red', 'grey'), 'not_approved': ('red', 'grey'), 'wrong_type': ('red', 'grey'),
    'unreadable': ('amber', 'amber'), 'unknown': ('grey', 'grey'),
}


def strdoc(cur='current', auth=None, **c):
    check = {'name': 'SAMPLE EARNER', 'nric': '030303140235', 'status': 'Lulus', 'year': '2099',
             'member': 'father', 'name_status': 'match', 'nric_status': 'match', 'current_status': cur,
             'ic_present': True, **c}
    return {'doc_type': 'str', 'str_check': check,
            'authenticity': {'status': auth, 'reason': ''} if auth else None}


def officer(doc):
    return {c['key']: c['state'] for c in O.chips_for(doc)}


def student(doc):
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc)}


class StrPerStateTests(SimpleTestCase):
    def test_every_engine_word_on_both_screens(self):
        for word, (status, year) in TABLE.items():
            with self.subTest(word):
                o, s = officer(strdoc(word)), student(strdoc(word))
                self.assertEqual(list(o), ['recipient', 'ic_no', 'status', 'current'])
                self.assertEqual((o['status'], o['current']), (status, year))
                self.assertEqual(list(s), ['recipient', 'icNo', 'status', 'year'])
                self.assertEqual((s['status'][0], s['year'][0]), (status, year))

    def test_stale_is_never_red(self):
        for word in ('stale', 'future'):
            self.assertNotIn('red', officer(strdoc(word)).values())

    def test_the_wrong_type_cap(self):
        o = officer(strdoc('current', auth='not_str'))
        self.assertEqual(o, {'type': 'red', 'recipient': 'red', 'ic_no': 'red', 'status': 'red', 'current': 'green'})
        self.assertEqual(officer(strdoc('unconfirmed', auth='not_str'))['current'], 'amber')   # Year keeps its colour
        s = student(strdoc('current', auth='not_str'))
        self.assertEqual(s, {'type': ('red', 'reupload'), 'recipient': ('red', 'reupload'), 'icNo': ('red', 'reupload'),
                             'status': ('red', 'reupload'), 'year': ('green', 'none')})
        capped = [c for c in O.chips_for(strdoc('current', auth='not_str')) if c['key'] != 'current']
        self.assertEqual({c['reason'] for c in capped}, {'not_str'})

    def test_a_real_page_with_no_approval_gets_no_type_chip(self):
        for auth in (None, 'genuine', 'likely_genuine'):
            with self.subTest(auth):
                o = officer(strdoc('wrong_type', auth=auth))
                self.assertNotIn('type', o)
                self.assertEqual((o['recipient'], o['ic_no'], o['status']), ('green', 'green', 'red'))
                self.assertNotIn('type', student(strdoc('wrong_type', auth=auth)))

    def test_a_suspect_page_is_an_amber_type_chip_and_caps_nothing(self):
        o = officer(strdoc('current', auth='suspect'))
        self.assertEqual(o['type'], 'amber')
        self.assertEqual([v for k, v in o.items() if k != 'type'], ['green'] * 4)
        self.assertEqual(student(strdoc('current', auth='suspect'))['type'], ('amber', 'reupload'))

    def test_no_number_read_no_ic_chip(self):
        for nric in ('', '  ', None):
            with self.subTest(repr(nric)):
                self.assertNotIn('ic_no', officer(strdoc(nric=nric)))
                self.assertNotIn('icNo', student(strdoc(nric=nric)))
                self.assertNotIn('ic_no', officer(strdoc(nric=nric, auth='not_str')))

    def test_the_pill(self):
        pill = lambda doc: O.pill_for(O.chips_for(doc))   # noqa: E731
        self.assertEqual(pill(strdoc('current')), 'verified')
        self.assertEqual(pill(strdoc('unconfirmed')), 'check')         # approved, no date: Year amber
        self.assertEqual(pill(strdoc('stale')), 'check')
        self.assertEqual(pill(strdoc('not_approved')), 'problem')
        self.assertEqual(pill(strdoc('current', auth='not_str')), 'problem')


class StrStudentActionTests(SimpleTestCase):
    def test_the_owner_action_table(self):
        act = lambda doc, key: student(doc)[key][1]   # noqa: E731
        self.assertEqual(act(strdoc('rejected'), 'status'), 'add_doc')          # the salary route
        self.assertEqual(act(strdoc('not_approved'), 'status'), 'add_doc')
        self.assertEqual(act(strdoc('unreadable'), 'status'), 'reupload')
        self.assertEqual(act(strdoc('unreadable'), 'year'), 'reupload')
        self.assertEqual(act(strdoc('unconfirmed'), 'year'), 'add_doc')
        self.assertEqual(act(strdoc('stale'), 'year'), 'add_doc')
        self.assertEqual(act(strdoc('future'), 'year'), 'add_doc')
        self.assertEqual(act(strdoc(display_name_status='mismatch'), 'recipient'), 'fix_entry')
        self.assertEqual(act(strdoc(display_nric_status='mismatch'), 'icNo'), 'fix_entry')
        self.assertEqual(act(strdoc(display_name_status='close'), 'recipient'), 'we_check')
        self.assertEqual(act(strdoc(display_nric_status='check_near'), 'icNo'), 'we_check')
        self.assertEqual(act(strdoc(auth='not_str'), 'type'), 'reupload')

    def test_green_grey_and_plain_chips_ask_nothing(self):
        for word in WORDS:
            for c in S.chips_for(strdoc(word, display_name_status='not_read')):
                with self.subTest(word, key=c['key']):
                    if c['state'] in ('green', 'grey'):
                        self.assertEqual(c['student_action'], 'none')
                    else:
                        self.assertIn(c['student_action'], ('reupload', 'fix_entry', 'add_doc', 'we_check'))

    def test_labels_are_field_names_and_no_second_note(self):
        chips = S.chips_for(strdoc('current', auth='suspect'))
        self.assertEqual([c['label'] for c in chips],
                         ['scholarship.docs.strCheck.' + k for k in ('type', 'recipient', 'icNo', 'status', 'year')])
        self.assertNotIn('note', {c['kind'] for c in chips})

    def test_the_words_exist_in_every_language(self):
        reasons = ('strNotStr', 'strNameMismatch', 'strIcMismatch', 'strStatusUnreadable', 'strNotApproved',
                   'strWrongType', 'strRejected', 'strYearUnconfirmed', 'strYearStale', 'strYearFuture',
                   'strYearUnreadable')
        for lang in ('en', 'ms', 'ta'):
            words = json.loads((LOCALES / f'{lang}.json').read_text(encoding='utf-8'))
            strc = words['scholarship']['docs']['strCheck']
            drawer = words['admin']['scholarship']['docsDrawer']
            for key in ('type', 'recipient', 'icNo', 'status', 'year'):
                self.assertTrue(strc[key], (lang, key))
            for key in ('reupload', 'uploadStr', 'salary', 'thisYear'):
                self.assertTrue(strc['action'][key], (lang, key))
            for key in reasons:
                with self.subTest(lang, key=key):
                    self.assertTrue(drawer['reason'][key])
                    self.assertNotIn('B40', drawer['reason'][key])
            for retired in ('approved', 'current', 'stale', 'future', 'unconfirmed'):
                self.assertNotIn(retired, strc)


def _sprint3_officer(payload):
    """The officer STR chips BEFORE Sprint 4 (always an IC No chip; unconfirmed / unreadable Current grey;
    the cap on all four; the genuineness chip last), frozen for the dry run."""
    if payload.get('doc_type') != 'str' or not isinstance(payload.get('str_check'), dict):
        return O.chips_for(payload)
    c = payload['str_check']
    gf = O._genuineness_chip(payload)
    cap = gf is not None and gf['status'] == 'not'
    cur = c.get('current_status')
    status = {'current': 'green', 'unconfirmed': 'green', 'rejected': 'red', 'wrong_type': 'red',
              'not_approved': 'red', 'unreadable': 'amber'}.get(cur, 'grey')
    year = {'current': 'green', 'stale': 'amber', 'future': 'amber'}.get(cur, 'grey')
    ns = c.get('display_name_status') or c.get('name_status')
    nr = c.get('display_nric_status') or c.get('nric_status')
    rows = [('recipient', O.STATES[O.fact_status(ns)]), ('ic_no', O.STATES[O.fact_status(nr)]),
            ('status', status), ('current', year)]
    chips = [{'key': k, 'state': 'red' if cap else st, 'kind': 'fact'} for k, st in rows]
    return chips + ([{'key': gf['key'], 'state': gf['state'], 'kind': 'fact'}] if gf else [])


def _sprint3_student(payload):
    """The student STR rows BEFORE Sprint 4 (no Status row on another year's page; stale Year red;
    unreadable Status red), frozen for the dry run."""
    if payload.get('doc_type') != 'str' or not isinstance(payload.get('str_check'), dict):
        return S.chips_for(payload)
    c = payload['str_check']
    ns = c.get('display_name_status') or c.get('name_status')
    nr = c.get('display_nric_status') or c.get('nric_status')
    vs = {'match': 'green', 'mismatch': 'red', 'check_name': 'amber', 'close': 'amber', 'check_near': 'amber'}
    chips = [{'key': 'recipient', 'state': vs.get(ns, 'grey'), 'kind': 'fact'}]
    if c.get('nric'):
        chips.append({'key': 'icNo', 'state': vs.get(nr, 'grey'), 'kind': 'fact'})
    cur = c.get('current_status')
    if cur in ('current', 'unconfirmed'):
        chips.append({'key': 'status', 'state': 'green', 'kind': 'fact'})
    elif cur == 'unknown':
        chips.append({'key': 'status', 'state': 'grey', 'kind': 'fact'})
    elif cur not in ('future', 'stale'):
        chips.append({'key': 'status', 'state': 'red', 'kind': 'fact'})
    year = {'current': 'green', 'unconfirmed': 'amber', 'stale': 'red', 'future': 'amber'}.get(cur, 'grey')
    return chips + [{'key': 'year', 'state': year, 'kind': 'fact'}]


class StrDryRunTests(TestCase):
    """The TEST database only (``allow_sqlite``); never a live one."""

    def test_no_band_changes_and_the_str_pills_that_move_are_counted(self):
        app = make_application()
        cases = {}
        for word in WORDS:
            cases[create_document(app, 'str', storage_path='s').pk] = (strdoc(word), None)
        cases[create_document(app, 'str', storage_path='s').pk] = (strdoc('current'), 'not_str')
        cases[create_document(app, 'str', storage_path='s').pk] = (strdoc('wrong_type'), 'genuine')
        cases[create_document(app, 'str', storage_path='s').pk] = (strdoc('current', nric=''), None)

        def str_check(_self, obj):
            return cases[obj.pk][0]['str_check']

        def authenticity(_self, obj):
            auth = cases[obj.pk][1]
            return {'status': auth, 'reason': ''} if auth else None

        with (mock.patch.object(ApplicantDocumentSerializer, 'get_str_check', str_check),
              mock.patch.object(ApplicantDocumentSerializer, 'get_authenticity', authenticity)):
            result = chip_dry_run.run_dry(old=_sprint3_officer, student_old=_sprint3_student, allow_sqlite=True)
        self.assertTrue(result['bands_identical'])
        self.assertEqual(result['chip_fallbacks'], 0)
        row = result['per_type']['str']
        self.assertEqual(row['docs'], len(cases))
        # Officer pills that move: unconfirmed (verified -> check, Year amber), unreadable stays check,
        # 'unknown' and the rest keep theirs (the Type chip and the IC No chip never move a pill here).
        self.assertEqual(row['pill_changed'], 1)
        self.assertEqual(row['problem_pills'], 5)
        # check_to_problem counts against the FROZEN pre-Problem rule (Sprint 0): the five clear "no"
        # pages (rejected, not_approved, wrong_type x2, the bank statement) already read Problem today.
        self.assertEqual(row['check_to_problem'], 5)
        # Student pills: unreadable and stale red -> amber (problem -> check), and the bank statement
        # (no cap and no Type chip before; a red Type chip now: problem).
        self.assertEqual(row['student_pill_changed'], 3)
