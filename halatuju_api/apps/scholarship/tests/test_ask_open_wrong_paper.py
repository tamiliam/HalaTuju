"""A stranger's paper sent for an open ask never pushes out the good paper on file (audit fix 2.1a).

STR, after the interview lock only: one that names a stranger is held, approved or rejected; the family's own
rejected STR still replaces the old one. Payslip and EPF, after the lock: a stranger's copy cannot push out a good
copy filed under another request (before the lock it still can: a known old gap, logged as a TD). All reads are
mocked; people and numbers are made up.
"""
from datetime import timedelta

from django.utils import timezone

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.test_ask_open_no_refiling import FATHER, FATHER_NRIC, ProofAskBase, _epf, _slip

STRANGER, STRANGER_NRIC = 'Chong Wei Ming', '000101-08-5333'
BEFORE, AFTER = 'interviewing', 'awaiting_qc'


def _str(name, nric, status='Lulus'):
    return {'fields': {'recipient_name': name, 'recipient_nric': nric, 'status': status,
                       'year': str(timezone.now().year)}, 'student_verdict': 'ok', 'error': ''}


def _last_months_slip(name, nric):
    month = (timezone.now().replace(day=1) - timedelta(days=1)).strftime('%m/%Y')
    vf = _slip(name, nric)
    vf['fields'].update(month=month, period=month)
    return vf


class WrongPaperBase(ProofAskBase):
    def _sent_over_a_good_one(self, stage, doc_type, good_vf, new_vf, good_code='officer_1'):
        app, client = self._household(stage)
        ask = self._ask(app, doc_type, 'father')
        good = self._live(app, doc_type, 'father', good_vf, request_code=good_code)
        doc, _ = self._send(app, client, doc_type, 'father', 'officer_1', new_vf)
        ask.refresh_from_db()
        return good, doc, ask

    def assertHeld(self, good, doc, ask):
        self.assertLive(good)
        self.assertIsNotNone(doc.superseded_at)
        self.assertEqual(ask.status, 'open')

    def assertReplaced(self, good, doc, ask, status):
        self.assertIsNotNone(ApplicantDocument.objects.get(pk=good.pk).superseded_at)
        self.assertLive(doc)
        self.assertEqual(ask.status, status)


class TestStr(WrongPaperBase):
    def _send_str(self, stage, *read, **kw):
        return self._sent_over_a_good_one(stage, 'str', _str(FATHER, FATHER_NRIC), _str(*read), **kw)

    def test_a_strangers_approved_str_is_held(self):
        for code in ('officer_1', '', 'officer_9'):
            with self.subTest(code):
                self.assertHeld(*self._send_str(AFTER, STRANGER, STRANGER_NRIC, good_code=code))

    def test_a_strangers_rejected_str_is_held(self):
        for code in ('officer_1', '', 'officer_9'):
            with self.subTest(code):
                self.assertHeld(*self._send_str(AFTER, STRANGER, STRANGER_NRIC, 'Ditolak', good_code=code))

    def test_the_familys_own_rejected_str_replaces(self):
        self.assertReplaced(*self._send_str(AFTER, FATHER, FATHER_NRIC, 'Ditolak'), 'open')

    def test_a_right_new_str_replaces_and_closes(self):
        self.assertReplaced(*self._send_str(AFTER, FATHER, FATHER_NRIC), 'resolved')

    def test_before_the_lock_nothing_changes(self):
        self.assertHeld(*self._send_str(BEFORE, STRANGER, STRANGER_NRIC))
        self.assertReplaced(*self._send_str(BEFORE, STRANGER, STRANGER_NRIC, 'Ditolak'), 'open')


class TestPayslipAndEpfUnderAnotherRequest(WrongPaperBase):
    GOOD = {'salary_slip': _last_months_slip, 'epf': _epf}
    NEWER = {'salary_slip': _slip, 'epf': _epf}

    def _send_newer(self, stage, doc_type, *person):
        return self._sent_over_a_good_one(stage, doc_type, self.GOOD[doc_type](FATHER, FATHER_NRIC),
                                          self.NEWER[doc_type](*person), good_code='officer_9')

    def test_a_strangers_newer_copy_does_not_push_out_the_fathers(self):
        # After the lock only. Before the lock a stranger's newer copy under another request DOES push out the
        # father's good copy: a known old gap (already so at 029ae8875), logged as a TD. Lead ruling (2.1 review
        # round 2): nothing changes before the lock, so that stage is left out here, not marked as a failure.
        for doc_type in self.GOOD:
            with self.subTest(stage=AFTER, doc_type=doc_type):
                self.assertHeld(*self._send_newer(AFTER, doc_type, STRANGER, STRANGER_NRIC))

    def test_the_fathers_own_newer_copy_still_does(self):
        for stage in (BEFORE, AFTER):
            for doc_type in self.GOOD:
                with self.subTest(stage=stage, doc_type=doc_type):
                    self.assertReplaced(*self._send_newer(stage, doc_type, FATHER, FATHER_NRIC), 'resolved')
