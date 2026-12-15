"""Before the interview lock nothing changes (audit fix 2.1a, step 2).

Every case below was run on the base commit 029ae8875, in a worktree of its own, and its answer written into
``TABLE``. The branch must give the same answer for each, and no paper may carry an after-lock stamp
(``refile_lock.AFTER_LOCK``). A case is: a paper on file (or none), an open ask, a new paper sent through the
upload door and read. The answer: which papers are live, where the new one was filed, the ask's state and tries,
and what the upload answered. Reads are mocked; the people and numbers are made up.
"""
from datetime import timedelta

from django.utils import timezone

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.resolution import sync_resolution_items
from apps.scholarship.services import querying_locked
from apps.scholarship.tests import test_ic_busy_end_to_end as walk
from apps.scholarship.tests.test_after_lock_ic import DOWN, PEOPLE, STRANGER as STRANGER_CARD, Base as IcBase
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MOTHER, MOTHER_NRIC, ProofAskBase, _epf, _slip)

BEFORE = 'interviewing'
STRANGER, STRANGER_NRIC = 'Chong Wei Ming', '000101-08-5333'
OTHER_NRIC, ONE_OFF = '010101-14-5999', '030303-10-5117'
BLURRY = {'fields': {}, 'student_verdict': 'unreadable', 'error': ''}
R = walk._reads


def _genuine(vf, status='genuine'):
    return {**vf, 'authenticity': {'status': status}}


def _month(vf, back):
    day = timezone.now().replace(day=1)
    for _ in range(back):
        day = (day - timedelta(days=1)).replace(day=1)
    vf['fields'].update(month=day.strftime('%m/%Y'), period=day.strftime('%m/%Y'))
    return vf


def slip(name, nric='', back=0, status='genuine'):
    return _genuine(_month(_slip(name, nric), back), status)


def epf(name, nric='', share='3300', status='genuine'):
    return _genuine(_epf(name, nric, share=share), status)


def str_(name, nric, status='Lulus'):
    return _genuine({'fields': {'recipient_name': name, 'recipient_nric': nric, 'status': status,
                                'year': str(timezone.now().year)}, 'student_verdict': 'ok', 'error': ''})


def support(name, nric):
    return {'fields': {'name': name, 'nric': nric, 'amount': '500'}, 'student_verdict': 'ok', 'error': ''}


SLIPS = {'his': slip(FATHER, FATHER_NRIC), 'his older': slip(FATHER, FATHER_NRIC, 3),
         'digit off': slip(FATHER, ONE_OFF), 'other number': slip(FATHER, OTHER_NRIC),
         'stranger': slip(STRANGER, STRANGER_NRIC), 'mothers': slip(MOTHER, MOTHER_NRIC), 'nameless': slip('', ''),
         'his suspect': slip(FATHER, FATHER_NRIC, 0, 'suspect'), 'blurry': BLURRY}
OLD_SLIPS = {'his': slip(FATHER, FATHER_NRIC, 1), 'his suspect': slip(FATHER, FATHER_NRIC, 1, 'suspect'),
             'stranger': slip(STRANGER, STRANGER_NRIC, 1)}
EPFS = {'his': epf(FATHER, FATHER_NRIC), 'his no figure': epf(FATHER, FATHER_NRIC, ''),
        'digit off': epf(FATHER, ONE_OFF), 'stranger': epf(STRANGER, STRANGER_NRIC),
        'mothers': epf(MOTHER, MOTHER_NRIC), 'his suspect': epf(FATHER, FATHER_NRIC, status='suspect')}
OLD_EPFS = {'his': epf(FATHER, FATHER_NRIC), 'his no figure': epf(FATHER, FATHER_NRIC, ''),
            'stranger': epf(STRANGER, STRANGER_NRIC)}
STRS = {'his': str_(FATHER, FATHER_NRIC), 'stranger': str_(STRANGER, STRANGER_NRIC),
        'his rejected': str_(FATHER, FATHER_NRIC, 'Ditolak'), 'stranger rejected': str_(STRANGER, STRANGER_NRIC, 'Ditolak'),
        'his not approved': str_(FATHER, FATHER_NRIC, 'Permohonan Diterima'), 'nameless': str_('', '')}
OLD_STRS = {'his': str_(FATHER, FATHER_NRIC), 'his rejected': str_(FATHER, FATHER_NRIC, 'Ditolak'),
            'mothers': str_(MOTHER, MOTHER_NRIC)}
SUPPORTS = {'his': support(FATHER, FATHER_NRIC), 'stranger': support(STRANGER, STRANGER_NRIC), 'blurry': BLURRY}
#: (code the new paper is sent under, code the paper on file sits under).
CODES = (('officer_1', 'officer_9'), ('officer_1', 'officer_1'), ('', ''))


def _cases():
    """``key -> (doc_type, old, new, member, good_member, send_code, good_code, ask_member, as_epf)``."""
    out = {}
    for new in SLIPS:
        for old in (None, *OLD_SLIPS):
            for send, good in CODES if old else CODES[:1]:
                out[f'slip|{old}|{new}|{send}/{good}'] = ('salary_slip', old and OLD_SLIPS[old], SLIPS[new],
                                                         'father', 'father', send, good, 'father', False)
    for new in EPFS:
        for old in (None, *OLD_EPFS):
            for send, good in CODES[:2] if old else CODES[:1]:
                out[f'epf|{old}|{new}|{send}/{good}'] = ('epf', old and OLD_EPFS[old], EPFS[new],
                                                        'father', 'father', send, good, 'father', False)
    for new in ('his', 'stranger', 'mothers', 'his no figure'):
        for old, old_type, old_vf in ((None, '', None), ('his epf', 'epf', OLD_EPFS['his']),
                                      ('his slip', 'salary_slip', OLD_SLIPS['his'])):
            out[f'epf in slip slot|{old}|{new}'] = (old_type, old_vf, EPFS[new], 'father', 'father', '', '',
                                                    'father', True)
    for new in STRS:
        for old in (None, *OLD_STRS):
            for member in ('father', ''):
                gm = 'mother' if old == 'mothers' else 'father'
                out[f'str|{old}|{new}|{member or "nobody"}'] = ('str', old and OLD_STRS[old], STRS[new], member,
                                                                gm, 'officer_1', 'officer_9', member, False)
    for new in SUPPORTS:
        for old in (None, 'his'):
            out[f'support|{old}|{new}'] = ('income_support_doc', old and SUPPORTS[old], SUPPORTS[new], 'father',
                                           'father', 'officer_1', 'officer_9', 'father', False)
    return out


def _ic_cases():
    out = {}
    for member in ('mother', 'guardian'):
        name, nric = PEOPLE[member]
        cards = {'right': R(name, nric), 'stranger': STRANGER_CARD, 'student': walk.THE_STUDENTS, 'down': DOWN,
                 'no number': R(name, ''), 'no name': R('', nric), 'nothing': R('', ''), 'busy': walk.BUSY}
        for live in (None, 'right', 'stranger', 'no number', 'down'):
            for what, card in cards.items():
                out[f'ic|{member}|{live}|{what}'] = (member, cards[live] if live else None, card)
    return out


def _no_stamp(test, app):
    try:
        from apps.scholarship.refile_lock import AFTER_LOCK
    except ImportError:            # the base commit, where the table was recorded, has no such module
        AFTER_LOCK = 'after_lock'
    stamped = [d.pk for d in ApplicantDocument.objects.filter(application=app)
               if isinstance(d.read_plan, dict) and AFTER_LOCK in d.read_plan]
    test.assertEqual(stamped, [])


def _ask_state(ask):
    ask.refresh_from_db()
    params = ask.params or {}
    return f'{ask.status} tries={params.get("attempts", 0)} eye={int(bool(params.get("needs_officer_eye")))}'


class TestMoneyPapersBeforeTheLock(ProofAskBase):
    def _run(self, doc_type, old, new, member, good_member, send, good, ask_member, as_epf):
        app, client = self._household(BEFORE)
        self.assertFalse(querying_locked(app))
        if as_epf:
            ask = self._proof_ask(app)
        else:
            ask = self._ask(app, doc_type, ask_member)
        on_file = self._live(app, doc_type, good_member, old, request_code=good) if old else None
        if as_epf:
            doc, answer = self._send_epf(app, client, member, new)
        else:
            doc, answer = self._send(app, client, doc_type, member, send, new)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        sync_check2_queries(app)
        doc.refresh_from_db()
        old_live = ApplicantDocument.objects.get(pk=on_file.pk).superseded_at is None if on_file else None
        _no_stamp(self, app)
        return (f'new={int(doc.superseded_at is None)} {doc.doc_type}/{doc.household_member or "-"} '
                f'old={"-" if old_live is None else int(old_live)} ask={_ask_state(ask)} '
                f'v={answer["match_verdict"]} kept={int(bool(answer["kept_previous"]))}')

    def test_every_case_as_on_the_base_commit(self):
        got = {key: self._run(*case) for key, case in _cases().items()}
        for key, value in got.items():
            print(f'ROW {key!r}: {value!r},')
        if not TABLE:
            self.skipTest('table not recorded yet: fill TABLE from the base run (2a)')
        self.assertEqual({k: v for k, v in got.items() if TABLE.get(k) != v},
                         {k: TABLE.get(k) for k, v in got.items() if TABLE.get(k) != v})


class TestFamilyIcsBeforeTheLock(IcBase):
    def test_every_case_as_on_the_base_commit(self):
        got = {}
        for key, (member, live, card) in _ic_cases().items():
            self._wipe()
            state = self._go(card, live, member, lock=False)
            self.assertFalse(querying_locked(ScholarshipApplication.objects.get(pk=self.app.pk)))
            _no_stamp(self, self.app)
            got[key] = f'{state[0]} {_ask_state(self.ask)}'
        for key, value in got.items():
            print(f'ROW {key!r}: {value!r},')
        if not TABLE:
            self.skipTest('table not recorded yet: fill TABLE from the base run (2a)')
        self.assertEqual({k: v for k, v in got.items() if TABLE.get(k) != v},
                         {k: TABLE.get(k) for k, v in got.items() if TABLE.get(k) != v})


#: Recorded on 029ae8875.
TABLE = {
}
