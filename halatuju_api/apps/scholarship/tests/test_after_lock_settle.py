"""Audit fix 2.1a step 2b part 2, commit 2: after the interview lock only a LIVE paper that fits settles its ask.

A paper the after-lock stamp judged closes an open ask (``resolve_item``) and supersedes a decline
(``supersede_on_upload``) only when its verdict is 'ok' AND it is live. A held 'ok' paper, a mismatch, a pending read,
and an 'ok' paper beaten by a newer live copy all leave the ask open. Lead ruling (15 Dec): the answer such a paper
gives keeps match_verdict 'ok'; no verdict output changes. Before the lock (no stamp) nothing changes.
"""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.scholarship import refile_lock
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.refile_lock import stamped
from apps.scholarship.resolution import doc_match_verdict, resolve_doc_items_for_upload
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_after_lock_money import AFTER, Base, slip
from apps.scholarship.tests.test_ask_open_no_refiling import FATHER, FATHER_NRIC

SUPERSEDE = 'apps.scholarship.optional_asks.supersede_on_upload'


class SettleOnlyWhenLive(Base):
    def _staged(self, app, verdict, live, vf=None):
        """A staged payslip of the father's, read, with a hand-written after-lock stamp."""
        doc = create_document(app, 'salary_slip', household_member='father', storage_path='test/staged/settle',
                              content_type='image/jpeg', vision_fields=vf or slip(FATHER, FATHER_NRIC),
                              vision_run_at=timezone.now(), vision_fields_run_at=timezone.now(),
                              request_code='officer_1', superseded_at=timezone.now())
        doc.read_plan = {refile_lock.AFTER_LOCK: {'live': live, 'verdict': verdict, 'type': doc.doc_type,
                                                  'read_at': refile_lock.read_at(doc)}}
        doc.save(update_fields=['read_plan'])
        self.assertIsNotNone(stamped(doc))
        return doc

    def _settle(self, verdict, live):
        app, _client = self._household(AFTER)
        ask = self._ask(app, 'salary_slip', 'father')
        doc = self._staged(app, verdict, live)
        with patch(SUPERSEDE) as superseded:
            answer = resolve_doc_items_for_upload(app, doc)
        ask.refresh_from_db()
        return answer, ask.status, superseded.called

    def test_a_held_ok_stamp_leaves_the_ask_open(self):
        self.assertEqual(self._settle('ok', False), ('ok', 'open', False))

    def test_a_mismatch_stamp_leaves_the_ask_open(self):
        self.assertEqual(self._settle('mismatch', False), ('mismatch', 'open', False))

    def test_a_pending_stamp_leaves_the_ask_open(self):
        self.assertEqual(self._settle('pending', False), ('pending', 'open', False))

    def test_an_ok_paper_beaten_by_a_newer_live_copy_leaves_the_ask_open(self):
        app, client = self._household(AFTER)
        ask = self._ask(app, 'salary_slip', 'father')
        newer = self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC), request_code='officer_9')
        ApplicantDocument.objects.filter(pk=newer.pk).update(uploaded_at=timezone.now() + timedelta(hours=1))
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip(FATHER, FATHER_NRIC))
        self.assertEqual((stamped(doc)['live'], stamped(doc)['verdict']), (True, 'ok'))
        self.assertIsNotNone(doc.superseded_at)
        ask.refresh_from_db()
        self.assertEqual((answer['match_verdict'], ask.status), ('ok', 'open'))

    def test_a_stamp_acts_only_while_the_case_is_locked(self):
        """Lead ruling (15 Dec, Q1): a stamp acts only while the case is locked. Once the case is unlocked (a
        reopened decision) every reader falls back to the base rules, for the same stamped held paper."""
        from apps.scholarship import promotion
        from apps.scholarship.models import ScholarshipApplication
        from apps.scholarship.upload_read import _newer_upload_decided, answer_for
        from apps.scholarship.views.document_attempts import _our_side_failed
        app, _client = self._household(AFTER)
        ask = self._ask(app, 'salary_slip', 'father')
        older = create_document(app, 'salary_slip', household_member='father', storage_path='test/staged/older',
                                content_type='image/jpeg', vision_fields=slip(FATHER, FATHER_NRIC),
                                vision_run_at=timezone.now(), vision_fields_run_at=timezone.now(),
                                request_code='officer_1', superseded_at=timezone.now())
        doc = self._staged(app, 'pending', False)                    # a newer held paper, our side owes its read

        def readers():
            doc.refresh_from_db()
            return {'stamped': stamped(doc) is not None, 'held': refile_lock.held(doc),
                    'verdict': doc_match_verdict(doc), 'promote': promotion.should_promote(doc, None, usable=True),
                    'newer_decided': _newer_upload_decided(older), 'ours': _our_side_failed(doc),
                    'kept_previous': answer_for(doc)['kept_previous']}

        self.assertEqual(readers(), {'stamped': True, 'held': True, 'verdict': 'pending', 'promote': False,
                                     'newer_decided': False, 'ours': True, 'kept_previous': False})
        ScholarshipApplication.objects.filter(pk=app.pk).update(decision_reopened_at=timezone.now())
        self.assertFalse(refile_lock.closed(doc))
        self.assertEqual(readers(), {'stamped': False, 'held': False, 'verdict': 'ok', 'promote': True,
                                     'newer_decided': True, 'ours': False, 'kept_previous': True})
        with patch(SUPERSEDE):
            self.assertEqual(resolve_doc_items_for_upload(ScholarshipApplication.objects.get(pk=app.pk), doc), 'ok')
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'resolved')                    # base: an 'ok' paper settles its ask

    def test_a_live_ok_paper_settles_the_ask(self):
        app, client = self._household(AFTER)
        ask = self._ask(app, 'salary_slip', 'father')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', slip(FATHER, FATHER_NRIC))
        self.assertEqual((stamped(doc)['live'], stamped(doc)['verdict']), (True, 'ok'))
        self.assertIsNone(doc.superseded_at)
        ask.refresh_from_db()
        self.assertEqual((answer['match_verdict'], ask.status, ask.resolution_doc_id), ('ok', 'resolved', doc.id))
