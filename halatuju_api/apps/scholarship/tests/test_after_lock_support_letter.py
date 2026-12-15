"""A support letter sent after the interview lock is judged before it goes live (audit fix 2.1a, design B).

Before the lock a support letter (``income_support_doc``) skips the judging: the upload door files it live at once
and the reviewer reads it (``_BYPASS_JUDGE_TYPES``). After the lock it is staged like every other paper we asked
for, so the after-lock rule (``refile_lock._fit_support_letter``) decides whether it takes its place and settles
its ask. Reads are mocked; the people and numbers are made up.
"""
from unittest.mock import patch

from apps.scholarship import refile_lock
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.refile_lock import AFTER_LOCK, stamped
from apps.scholarship.services import querying_locked
from apps.scholarship.tests.test_ask_open_no_refiling import FATHER, FATHER_NRIC, NoRefilingBase
from apps.scholarship.tests.test_before_lock_matrix import BEFORE, BLURRY, STRANGER, STRANGER_NRIC, support

HIS, THE_STRANGERS = support(FATHER, FATHER_NRIC), support(STRANGER, STRANGER_NRIC)


class SupportLetterBase(NoRefilingBase):
    def _letter(self, stage, vf, *, on_file=None):
        """Ask for the father's support letter, maybe with one of his on file, and send ``vf`` for it. Returns
        ``(doc, answer, ask, old, live_while_read)``: ``live_while_read`` is whether the new row was live while
        its read was still under way, before anything judged it."""
        app, client = self._household(stage)
        self.assertEqual(querying_locked(app), stage != BEFORE)
        ask = self._ask(app, 'income_support_doc', 'father')
        old = self._live(app, 'income_support_doc', 'father', on_file, request_code='officer_9') if on_file else None
        seen = []

        def _while_read():
            row = ApplicantDocument.objects.filter(application=app, doc_type='income_support_doc').latest('id')
            seen.append(row.superseded_at is None)

        fit = patch.dict(refile_lock._FIT, income_support_doc=_Spy(refile_lock._FIT['income_support_doc']))
        with fit:
            doc, answer = self._send(app, client, 'income_support_doc', 'father', 'officer_1', vf, during=_while_read)
            self.calls = refile_lock._FIT['income_support_doc'].calls
        ask.refresh_from_db()
        return doc, answer, ask, old, seen[0]

    def assertStamped(self, doc, live, verdict):
        answer = stamped(doc)
        self.assertIsNotNone(answer)
        self.assertEqual((answer['live'], answer['verdict']), (live, verdict))


class _Spy:
    """Wraps the support letter's fit so a test sees it was the one that judged the paper."""
    def __init__(self, check):
        self.check, self.calls = check, 0

    def __call__(self, doc):
        self.calls += 1
        return self.check(doc)


class TestAfterTheLock(SupportLetterBase):
    def test_his_letter_is_staged_then_judged_live_and_settles_the_ask(self):
        doc, answer, ask, _old, live_while_read = self._letter('awaiting_qc', HIS)
        self.assertFalse(live_while_read)              # staged: not live before it was judged
        self.assertGreaterEqual(self.calls, 1)         # judged by _fit_support_letter
        self.assertStamped(doc, True, 'ok')
        self.assertIsNone(doc.superseded_at)
        self.assertEqual(answer['match_verdict'], 'ok')
        self.assertEqual(ask.status, 'resolved')

    def test_his_letter_replaces_his_letter_on_file(self):
        doc, _answer, ask, old, _ = self._letter('awaiting_qc', HIS, on_file=HIS)
        self.assertStamped(doc, True, 'ok')
        self.assertIsNone(doc.superseded_at)
        self.assertIsNotNone(ApplicantDocument.objects.get(pk=old.pk).superseded_at)
        self.assertEqual(ask.status, 'resolved')

    def test_a_strangers_letter_is_held_and_the_ask_stays_open(self):
        doc, answer, ask, old, live_while_read = self._letter('awaiting_qc', THE_STRANGERS, on_file=HIS)
        self.assertFalse(live_while_read)
        self.assertGreaterEqual(self.calls, 1)
        self.assertStamped(doc, False, 'mismatch')
        self.assertIsNotNone(doc.superseded_at)
        self.assertIsNone(ApplicantDocument.objects.get(pk=old.pk).superseded_at)   # his letter stays
        self.assertEqual(answer['match_verdict'], 'mismatch')
        self.assertEqual(ask.status, 'open')

    def test_a_blurry_letter_is_held_as_unreadable(self):
        doc, answer, ask, _old, _ = self._letter('awaiting_qc', BLURRY)
        self.assertStamped(doc, False, 'unreadable')
        self.assertIsNotNone(doc.superseded_at)
        self.assertEqual(ask.status, 'open')


class TestBeforeTheLock(SupportLetterBase):
    def _no_stamp(self, doc):
        self.assertNotIn(AFTER_LOCK, doc.read_plan if isinstance(doc.read_plan, dict) else {})

    def test_his_letter_goes_live_at_once_and_settles_the_ask(self):
        doc, answer, ask, _old, live_while_read = self._letter(BEFORE, HIS)
        self.assertTrue(live_while_read)               # live before it was read, as on base
        self.assertEqual(self.calls, 0)
        self._no_stamp(doc)
        self.assertIsNone(doc.superseded_at)
        self.assertEqual(answer['match_verdict'], 'ok')
        self.assertEqual(ask.status, 'resolved')

    def test_a_strangers_letter_still_goes_live_at_once(self):
        doc, _answer, ask, _old, live_while_read = self._letter(BEFORE, THE_STRANGERS, on_file=HIS)
        self.assertTrue(live_while_read)
        self._no_stamp(doc)
        self.assertIsNone(doc.superseded_at)
        self.assertEqual(ask.status, 'resolved')
