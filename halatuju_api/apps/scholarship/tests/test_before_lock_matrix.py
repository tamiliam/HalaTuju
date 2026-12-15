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


#: Recorded on 029ae8875 (the base commit, run in a worktree of its own): 198 money cases and 80 family IC
#: cases. Never edit a row to make the branch pass; a row that differs is a change before the lock.
TABLE = {
    'slip|None|his|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|None|his older|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his older|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his older|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'slip|his|his older|/': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'slip|his suspect|his older|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his older|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his older|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his older|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his older|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his older|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|None|digit off|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|digit off|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|digit off|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his|digit off|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|digit off|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his suspect|digit off|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|digit off|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|digit off|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|stranger|digit off|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|digit off|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|None|other number|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|other number|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|other number|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his|other number|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|other number|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his suspect|other number|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|other number|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|other number|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|stranger|other number|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|other number|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|None|stranger|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|stranger|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his|stranger|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his|stranger|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|stranger|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|his suspect|stranger|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|his suspect|stranger|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|stranger|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'slip|stranger|stranger|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|stranger|stranger|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'slip|None|mothers|officer_1/officer_9': 'new=1 salary_slip/mother old=- ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his|mothers|officer_1/officer_9': 'new=1 salary_slip/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his|mothers|officer_1/officer_1': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his|mothers|/': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|mothers|officer_1/officer_9': 'new=1 salary_slip/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|mothers|officer_1/officer_1': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|mothers|/': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|stranger|mothers|officer_1/officer_9': 'new=1 salary_slip/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|stranger|mothers|officer_1/officer_1': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|stranger|mothers|/': 'new=1 salary_slip/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'slip|None|nameless|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|nameless|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|nameless|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|nameless|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|nameless|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|nameless|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|nameless|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|nameless|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|nameless|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|nameless|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|None|his suspect|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his suspect|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his|his suspect|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'slip|his|his suspect|/': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'slip|his suspect|his suspect|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his suspect|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|his suspect|his suspect|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his suspect|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his suspect|officer_1/officer_1': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|stranger|his suspect|/': 'new=1 salary_slip/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'slip|None|blurry|officer_1/officer_9': 'new=1 salary_slip/father old=- ask=open tries=0 eye=0 v=unreadable kept=0',
    'slip|his|blurry|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=0',
    'slip|his|blurry|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'slip|his|blurry|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'slip|his suspect|blurry|officer_1/officer_9': 'new=1 salary_slip/father old=0 ask=open tries=0 eye=0 v=unreadable kept=0',
    'slip|his suspect|blurry|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'slip|his suspect|blurry|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'slip|stranger|blurry|officer_1/officer_9': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=0',
    'slip|stranger|blurry|officer_1/officer_1': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'slip|stranger|blurry|/': 'new=0 salary_slip/father old=1 ask=open tries=0 eye=0 v=unreadable kept=1',
    'epf|None|his|officer_1/officer_9': 'new=1 epf/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|his|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|his|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|stranger|his|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|stranger|his|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|None|his no figure|officer_1/officer_9': 'new=1 epf/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his no figure|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his no figure|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|his no figure|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|his no figure|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|stranger|his no figure|officer_1/officer_9': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|stranger|his no figure|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|None|digit off|officer_1/officer_9': 'new=1 epf/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his|digit off|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his|digit off|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|his no figure|digit off|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his no figure|digit off|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|stranger|digit off|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|stranger|digit off|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|None|stranger|officer_1/officer_9': 'new=1 epf/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his|stranger|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his|stranger|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|his no figure|stranger|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|his no figure|stranger|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|stranger|stranger|officer_1/officer_9': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'epf|stranger|stranger|officer_1/officer_1': 'new=0 epf/father old=1 ask=open tries=0 eye=0 v=mismatch kept=1',
    'epf|None|mothers|officer_1/officer_9': 'new=1 epf/mother old=- ask=open tries=0 eye=0 v=ok kept=0',
    'epf|his|mothers|officer_1/officer_9': 'new=1 epf/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|his|mothers|officer_1/officer_1': 'new=1 epf/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|mothers|officer_1/officer_9': 'new=1 epf/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|mothers|officer_1/officer_1': 'new=1 epf/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|stranger|mothers|officer_1/officer_9': 'new=1 epf/mother old=1 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|stranger|mothers|officer_1/officer_1': 'new=1 epf/mother old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'epf|None|his suspect|officer_1/officer_9': 'new=1 epf/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his suspect|officer_1/officer_9': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his|his suspect|officer_1/officer_1': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'epf|his no figure|his suspect|officer_1/officer_9': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|his no figure|his suspect|officer_1/officer_1': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'epf|stranger|his suspect|officer_1/officer_9': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf|stranger|his suspect|officer_1/officer_1': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|None|his': 'new=1 epf/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his epf|his': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his slip|his': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'epf in slip slot|None|stranger': 'new=1 epf/father old=- ask=resolved tries=0 eye=0 v=mismatch kept=0',
    'epf in slip slot|his epf|stranger': 'new=1 epf/father old=0 ask=resolved tries=0 eye=0 v=mismatch kept=0',
    'epf in slip slot|his slip|stranger': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=mismatch kept=1',
    'epf in slip slot|None|mothers': 'new=1 epf/mother old=- ask=open tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his epf|mothers': 'new=1 epf/mother old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his slip|mothers': 'new=0 epf/mother old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'epf in slip slot|None|his no figure': 'new=1 epf/father old=- ask=open tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his epf|his no figure': 'new=1 epf/father old=0 ask=open tries=0 eye=0 v=ok kept=0',
    'epf in slip slot|his slip|his no figure': 'new=0 epf/father old=1 ask=resolved tries=0 eye=0 v=ok kept=1',
    'str|None|his|father': 'new=1 str/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|None|his|nobody': 'new=1 str/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|his|his|father': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|his|his|nobody': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|his rejected|his|father': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|his rejected|his|nobody': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|mothers|his|father': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|mothers|his|nobody': 'new=1 str/father old=0 ask=resolved tries=0 eye=0 v=ok kept=0',
    'str|None|stranger|father': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|stranger|nobody': 'new=1 str/- old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|stranger|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|stranger|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|stranger|father': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|stranger|nobody': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|stranger|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|stranger|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|his rejected|father': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|his rejected|nobody': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|his rejected|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|his rejected|nobody': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|his rejected|father': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|his rejected|nobody': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|his rejected|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|his rejected|nobody': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|stranger rejected|father': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|stranger rejected|nobody': 'new=1 str/- old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|stranger rejected|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|stranger rejected|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|stranger rejected|father': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|stranger rejected|nobody': 'new=1 str/father old=0 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|stranger rejected|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|stranger rejected|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|his not approved|father': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|his not approved|nobody': 'new=1 str/father old=- ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|his not approved|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his|his not approved|nobody': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|his not approved|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|his rejected|his not approved|nobody': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|his not approved|father': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|mothers|his not approved|nobody': 'new=0 str/father old=1 ask=open tries=0 eye=0 v=mismatch kept=0',
    'str|None|nameless|father': 'new=1 str/father old=- ask=open tries=0 eye=1 v=ok kept=0',
    'str|None|nameless|nobody': 'new=1 str/- old=- ask=open tries=0 eye=1 v=ok kept=0',
    'str|his|nameless|father': 'new=0 str/father old=1 ask=open tries=0 eye=1 v=ok kept=0',
    'str|his|nameless|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=1 v=ok kept=0',
    'str|his rejected|nameless|father': 'new=1 str/father old=0 ask=open tries=0 eye=1 v=ok kept=0',
    'str|his rejected|nameless|nobody': 'new=1 str/father old=0 ask=open tries=0 eye=1 v=ok kept=0',
    'str|mothers|nameless|father': 'new=0 str/father old=1 ask=open tries=0 eye=1 v=ok kept=0',
    'str|mothers|nameless|nobody': 'new=0 str/- old=1 ask=open tries=0 eye=1 v=ok kept=0',
    'support|None|his': 'new=1 income_support_doc/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'support|his|his': 'new=1 income_support_doc/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'support|None|stranger': 'new=1 income_support_doc/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'support|his|stranger': 'new=1 income_support_doc/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'support|None|blurry': 'new=1 income_support_doc/father old=- ask=resolved tries=0 eye=0 v=ok kept=0',
    'support|his|blurry': 'new=1 income_support_doc/father old=1 ask=resolved tries=0 eye=0 v=ok kept=0',
    'ic|mother|None|right': "['new'] resolved tries=0 eye=0",
    'ic|mother|None|stranger': "['new'] resolved tries=0 eye=0",
    'ic|mother|None|student': "['new'] resolved tries=0 eye=0",
    'ic|mother|None|down': "['new'] resolved tries=0 eye=0",
    'ic|mother|None|no number': "['new'] resolved tries=0 eye=0",
    'ic|mother|None|no name': "['new'] open tries=0 eye=0",
    'ic|mother|None|nothing': "['new'] open tries=0 eye=0",
    'ic|mother|None|busy': "['new'] open tries=0 eye=0",
    'ic|mother|right|right': "['new'] resolved tries=0 eye=0",
    'ic|mother|right|stranger': "['new'] resolved tries=0 eye=0",
    'ic|mother|right|student': "['new'] resolved tries=0 eye=0",
    'ic|mother|right|down': "['new'] resolved tries=0 eye=0",
    'ic|mother|right|no number': "['new'] resolved tries=0 eye=0",
    'ic|mother|right|no name': "['good'] open tries=0 eye=0",
    'ic|mother|right|nothing': "['good'] open tries=0 eye=0",
    'ic|mother|right|busy': "['good'] open tries=0 eye=0",
    'ic|mother|stranger|right': "['new'] resolved tries=0 eye=0",
    'ic|mother|stranger|stranger': "['new'] resolved tries=0 eye=0",
    'ic|mother|stranger|student': "['new'] resolved tries=0 eye=0",
    'ic|mother|stranger|down': "['new'] resolved tries=0 eye=0",
    'ic|mother|stranger|no number': "['new'] resolved tries=0 eye=0",
    'ic|mother|stranger|no name': "['good'] open tries=0 eye=0",
    'ic|mother|stranger|nothing': "['good'] open tries=0 eye=0",
    'ic|mother|stranger|busy': "['good'] open tries=0 eye=0",
    'ic|mother|no number|right': "['new'] resolved tries=0 eye=0",
    'ic|mother|no number|stranger': "['new'] resolved tries=0 eye=0",
    'ic|mother|no number|student': "['new'] resolved tries=0 eye=0",
    'ic|mother|no number|down': "['new'] resolved tries=0 eye=0",
    'ic|mother|no number|no number': "['new'] resolved tries=0 eye=0",
    'ic|mother|no number|no name': "['good'] open tries=0 eye=0",
    'ic|mother|no number|nothing': "['good'] open tries=0 eye=0",
    'ic|mother|no number|busy': "['good'] open tries=0 eye=0",
    'ic|mother|down|right': "['new'] resolved tries=0 eye=0",
    'ic|mother|down|stranger': "['new'] resolved tries=0 eye=0",
    'ic|mother|down|student': "['new'] resolved tries=0 eye=0",
    'ic|mother|down|down': "['new'] resolved tries=0 eye=0",
    'ic|mother|down|no number': "['new'] resolved tries=0 eye=0",
    'ic|mother|down|no name': "['good'] open tries=0 eye=0",
    'ic|mother|down|nothing': "['good'] open tries=0 eye=0",
    'ic|mother|down|busy': "['good'] open tries=0 eye=0",
    'ic|guardian|None|right': "['new'] resolved tries=0 eye=0",
    'ic|guardian|None|stranger': "['new'] resolved tries=0 eye=0",
    'ic|guardian|None|student': "['new'] resolved tries=0 eye=0",
    'ic|guardian|None|down': "['new'] resolved tries=0 eye=0",
    'ic|guardian|None|no number': "['new'] resolved tries=0 eye=0",
    'ic|guardian|None|no name': "['new'] open tries=0 eye=0",
    'ic|guardian|None|nothing': "['new'] open tries=0 eye=0",
    'ic|guardian|None|busy': "['new'] open tries=0 eye=0",
    'ic|guardian|right|right': "['new'] resolved tries=0 eye=0",
    'ic|guardian|right|stranger': "['new'] resolved tries=0 eye=0",
    'ic|guardian|right|student': "['new'] resolved tries=0 eye=0",
    'ic|guardian|right|down': "['new'] resolved tries=0 eye=0",
    'ic|guardian|right|no number': "['new'] resolved tries=0 eye=0",
    'ic|guardian|right|no name': "['good'] open tries=0 eye=0",
    'ic|guardian|right|nothing': "['good'] open tries=0 eye=0",
    'ic|guardian|right|busy': "['good'] open tries=0 eye=0",
    'ic|guardian|stranger|right': "['new'] resolved tries=0 eye=0",
    'ic|guardian|stranger|stranger': "['new'] resolved tries=0 eye=0",
    'ic|guardian|stranger|student': "['new'] resolved tries=0 eye=0",
    'ic|guardian|stranger|down': "['new'] resolved tries=0 eye=0",
    'ic|guardian|stranger|no number': "['new'] resolved tries=0 eye=0",
    'ic|guardian|stranger|no name': "['good'] open tries=0 eye=0",
    'ic|guardian|stranger|nothing': "['good'] open tries=0 eye=0",
    'ic|guardian|stranger|busy': "['good'] open tries=0 eye=0",
    'ic|guardian|no number|right': "['new'] resolved tries=0 eye=0",
    'ic|guardian|no number|stranger': "['new'] resolved tries=0 eye=0",
    'ic|guardian|no number|student': "['new'] resolved tries=0 eye=0",
    'ic|guardian|no number|down': "['new'] resolved tries=0 eye=0",
    'ic|guardian|no number|no number': "['new'] resolved tries=0 eye=0",
    'ic|guardian|no number|no name': "['good'] open tries=0 eye=0",
    'ic|guardian|no number|nothing': "['good'] open tries=0 eye=0",
    'ic|guardian|no number|busy': "['good'] open tries=0 eye=0",
    'ic|guardian|down|right': "['new'] resolved tries=0 eye=0",
    'ic|guardian|down|stranger': "['new'] resolved tries=0 eye=0",
    'ic|guardian|down|student': "['new'] resolved tries=0 eye=0",
    'ic|guardian|down|down': "['new'] resolved tries=0 eye=0",
    'ic|guardian|down|no number': "['new'] resolved tries=0 eye=0",
    'ic|guardian|down|no name': "['good'] open tries=0 eye=0",
    'ic|guardian|down|nothing': "['good'] open tries=0 eye=0",
    'ic|guardian|down|busy': "['good'] open tries=0 eye=0",
}
