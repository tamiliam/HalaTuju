"""Probe round 3c: the order of events around an open document ask after the interview lock. Made-up people only."""
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.resolution import doc_match_verdict, sync_resolution_items
from apps.scholarship.services import reprocess_unread_ic_documents
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_ask_open_after_lock import DOCS
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MATCH, MOTHER, MOTHER_NRIC, OCR, VIEW_FIELDS, ProofAskBase, _epf, _slip)
from apps.scholarship.tests.test_ask_open_wrong_paper import STRANGER, STRANGER_NRIC, _last_months_slip
from apps.scholarship.tests.test_reslot_income_doc import _EPF_TEXT
from apps.scholarship.upload_read import run_pending

APPS = '/api/v1/admin/scholarship/applications/'
ITEMS = '/api/v1/scholarship/resolution-items/'
RIGHT, WRONG = _slip(FATHER, FATHER_NRIC), _slip(STRANGER, STRANGER_NRIC)
HERS = _slip(MOTHER, MOTHER_NRIC)
BLURRY = {'fields': {}, 'student_verdict': 'unreadable', 'error': ''}
DOWN = {'fields': {}, 'warnings': [], 'student_verdict': 'review_manually', 'service_error': True,
        'error': 'All AI models failed: gemini-2.5-flash: 503 UNAVAILABLE'}
SOURCES = (('officer', 'officer_1', 'officer_1'), ('check2', 'father_income_proof_missing', ''))


def _fresh(doc):
    return ApplicantDocument.objects.get(pk=doc.pk)


@override_settings(GEMINI_API_KEY='test-key', DOC_GENUINENESS_CHECK_ENABLED=False)
class Base(ProofAskBase):
    def _sync(self, app):
        for sync in (sync_resolution_items, sync_check2_queries):
            sync(ScholarshipApplication.objects.get(pk=app.pk))

    def _status(self, ask):
        ask.refresh_from_db()
        return ask.status

    def _attempts(self, ask):
        ask.refresh_from_db()
        return (ask.params or {}).get('attempts', 0)

    def _live_ids(self, app, doc_type='salary_slip', member='father'):
        return list(ApplicantDocument.objects.filter(application=app, doc_type=doc_type, household_member=member,
                                                     superseded_at__isnull=True).values_list('pk', flat=True))

    def _hourly(self, reads):
        """The hourly sweep; ``reads`` maps a document id to what it now reads as. Returns the ids it read."""
        ApplicantDocument.objects.filter(vision_fields_run_at__isnull=False).update(
            vision_fields_run_at=timezone.now() - timedelta(hours=3))

        def _fields(d, *a, **k):
            d.vision_fields = reads.get(d.pk, d.vision_fields)
            d.vision_fields_run_at = timezone.now()
            d.save(update_fields=['vision_fields', 'vision_fields_run_at'])

        with patch(OCR, return_value={'text': 'Gaji Pokok', 'error': None}), patch(MATCH, return_value={}), \
                patch('apps.scholarship.vision.run_field_extraction_for_document', side_effect=_fields) as read:
            reprocess_unread_ic_documents()
        return [c.args[0].pk for c in read.call_args_list]

    def _staff_rerun(self, app, doc, vf):
        staff = make_admin('reviewer', owning_org=app.owning_organisation)
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=staff)

        def _read(d):
            d.vision_fields = vf
            d.save(update_fields=['vision_fields'])
            return True
        with patch('apps.scholarship.reextract.reextract_document', side_effect=_read) as read:
            answer = authed_client(staff).post(f'{APPS}{app.id}/documents/{doc.id}/re-run-vision/', {}, format='json')
        return answer, read.call_count

    def _queue(self, app, client, member, code, name, doc_type='salary_slip'):
        sent = self._record(client, app, doc_type, member, code, name)
        self.assertEqual(sent.status_code, 201, sent.content)
        return ApplicantDocument.objects.get(pk=sent.json()['id'])

    def _read(self, client, reads, doc=None):
        """Read one queued paper (the web's call), or the whole queue (the cron)."""
        def _fields(_app, d, *a, **k):
            d.vision_fields = reads[d.pk]
            d.vision_fields_run_at = timezone.now()
            d.save(update_fields=['vision_fields', 'vision_fields_run_at'])
        with patch(OCR, return_value={'text': '', 'error': None}), patch(MATCH, return_value={}), \
                patch(VIEW_FIELDS, side_effect=_fields):
            if doc is None:
                return run_pending()
            answer = client.post(f'{DOCS}{doc.id}/read/')
        self.assertEqual(answer.status_code, 200, answer.content)
        return answer.json()


class P0StampFirst(Base):
    """The after-lock answer is written once, by the read, before anything reads it: while the ask is still open,
    and before the promotion asks it (step 2b-2)."""

    def test_the_stamp_is_written_before_the_promotion_and_the_settling(self):
        from apps.scholarship import promotion, refile_lock
        stamp, should_promote = refile_lock.stamp, promotion.should_promote
        for label, vf in (('right', RIGHT), ('wrong', WRONG)):
            with self.subTest(label):
                app, client = self._household()
                ask = self._ask(app, 'salary_slip', 'father')
                seen = []

                def _stamp(doc):
                    seen.append(('stamp', self._status(ask)))
                    return stamp(doc)

                def _promote(new_doc, existing_doc, *, usable):
                    seen.append(('promote', refile_lock.AFTER_LOCK in (new_doc.read_plan or {})))
                    return should_promote(new_doc, existing_doc, usable=usable)

                with patch('apps.scholarship.refile_lock.stamp', side_effect=_stamp), \
                        patch('apps.scholarship.promotion.should_promote', side_effect=_promote):
                    doc, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', vf)
                self.assertEqual(seen, [('stamp', 'open'), ('promote', True)])
                self.assertEqual(refile_lock.stamped(_fresh(doc))['live'], label == 'right')
                self.assertEqual(self._status(ask), 'resolved' if label == 'right' else 'open')


class P1HeldThenRight(Base):
    def test_held_then_right(self):
        """The part of the sweep test below that needs no step 3: a wrong paper is held, then the right one settles."""
        for source, ask_code, code in SOURCES:
            for wrong in (WRONG, HERS):
                with self.subTest(source, wrong=wrong['fields']['name']):
                    app, client = self._household()
                    ask = self._ask(app, 'salary_slip', 'father', source=source, code=ask_code)
                    held, _ = self._send(app, client, 'salary_slip', 'father', code, wrong, name='w')
                    self.assertIsNotNone(held.superseded_at)
                    self.assertEqual(self._status(ask), 'open')
                    good, _ = self._send(app, client, 'salary_slip', 'father', code, RIGHT, name='r')
                    self._sync(app)
                    self.assertEqual((self._live_ids(app), self._status(ask)), ([good.pk], 'resolved'))

    def test_sweep_and_rerun_never_bring_the_held_one_back(self):
        for source, ask_code, code in SOURCES:
            for wrong in (WRONG, HERS):
                with self.subTest(source, wrong=wrong['fields']['name']):
                    app, client = self._household()
                    ask = self._ask(app, 'salary_slip', 'father', source=source, code=ask_code)
                    held, _ = self._send(app, client, 'salary_slip', 'father', code, wrong, name='w')
                    self.assertIsNotNone(held.superseded_at)
                    self.assertEqual(self._status(ask), 'open')
                    good, _ = self._send(app, client, 'salary_slip', 'father', code, RIGHT, name='r')
                    self._sync(app)
                    self.assertEqual((self._live_ids(app), self._status(ask)), ([good.pk], 'resolved'))
                    self._hourly({held.pk: wrong, good.pk: RIGHT})
                    self.assertEqual(self._live_ids(app), [good.pk])
                    for reads_as in (wrong, RIGHT):       # also when the re-read now calls it the father's
                        answer, reads = self._staff_rerun(app, held, reads_as)
                        self.assertEqual((answer.status_code, reads), (200, 1), answer.content)
                        self._sync(app)
                        self.assertEqual(self._live_ids(app), [good.pk])
                        self.assertEqual(self._status(ask), 'resolved')

    def test_held_alone_and_a_staff_rerun_leaves_the_ask_open(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        held, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', WRONG)
        self._staff_rerun(app, held, WRONG)
        self._hourly({held.pk: WRONG})
        self._sync(app)
        self.assertEqual((self._live_ids(app), self._status(ask)), ([], 'open'))


class P3RerunAfterTheLock(Base):
    """Audit fix 2.1a, step 3: a payslip held on our outage is judged again by the after-lock rule when staff press
    Re-run. One that now fits goes live, in an empty slot too and over a copy that does not fit, and settles its ask."""

    def test_held_on_our_outage_then_a_rerun_reads_it_well(self):
        for label, on_file in (('empty slot', None), ('over a blurry copy', BLURRY)):
            with self.subTest(label):
                app, client = self._household()
                ask = self._ask(app, 'salary_slip', 'father')
                old = self._live(app, 'salary_slip', 'father', on_file, request_code='officer_9') if on_file else None
                held, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', DOWN)
                self.assertIsNotNone(_fresh(held).superseded_at)
                self.assertEqual((self._status(ask), self._attempts(ask)), ('open', 0))
                answer, reads = self._staff_rerun(app, held, RIGHT)
                self.assertEqual((answer.status_code, reads), (200, 1), answer.content)
                self._sync(app)
                self.assertEqual((self._live_ids(app), self._status(ask)), ([held.pk], 'resolved'))
                if old is not None:
                    self.assertIsNotNone(_fresh(old).superseded_at)

    def test_a_rerun_that_still_reads_our_outage_changes_nothing(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        held, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', DOWN)
        self._staff_rerun(app, held, DOWN)
        self._sync(app)
        self.assertEqual((self._live_ids(app), self._status(ask), self._attempts(ask)), ([], 'open', 0))


class P4WrongReadFirst(Base):
    def test_the_right_one_is_live_at_the_end(self):
        for source, ask_code, code in SOURCES:
            for wrong in (WRONG, HERS, BLURRY):
                for on_file in (False, True):
                    with self.subTest(source, wrong=wrong['fields'].get('name', 'blurry'), on_file=on_file):
                        app, client = self._household()
                        ask = self._ask(app, 'salary_slip', 'father', source=source, code=ask_code)
                        if on_file:
                            self._live(app, 'salary_slip', 'father', BLURRY, request_code=code)
                        right = self._queue(app, client, 'father', code, 'right')
                        later = self._queue(app, client, 'father', code, 'wrong')
                        reads = {right.pk: RIGHT, later.pk: wrong}
                        self._read(client, reads, later)
                        self._read(client, reads, right)
                        self._sync(app)
                        self.assertEqual((self._live_ids(app), self._status(ask)), ([right.pk], 'resolved'))

    def test_b_the_ask_stays_open_and_the_right_one_can_be_sent_again(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        right, later = (self._queue(app, client, 'father', 'officer_1', n) for n in ('right', 'wrong'))
        reads = {right.pk: RIGHT, later.pk: WRONG}
        self._read(client, reads, later)
        self._read(client, reads, right)
        if self._status(ask) == 'open':
            right, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', RIGHT, name='again')
        self.assertEqual((self._live_ids(app), self._status(ask)), ([right.pk], 'resolved'))


class P5QcDecides(Base):
    DECISIONS = {'accept': {'status': 'recommended'},
                 'decline': {'status': 'rejected', 'pre_decline_status': 'interviewed',
                             'pending_rejection_category': 'interview'}}

    def _decide(self, app, how='accept'):
        ScholarshipApplication.objects.filter(pk=app.pk).update(**self.DECISIONS[how])

    def test_signed_but_not_recorded(self):
        app, client = self._household()
        self._ask(app, 'salary_slip', 'father')
        good = self._live(app, 'salary_slip', 'father', _last_months_slip(FATHER, FATHER_NRIC), request_code='officer_1')
        self.assertEqual(self._sign(client, 'salary_slip').status_code, 200)
        self._decide(app)
        sent = self._record(client, app, 'salary_slip', 'father', 'officer_1')
        print(f'\n5 signed, then QC accepts: record answers {sent.status_code} {sent.content[:120]}')
        self.assertIn(sent.status_code, (403, 404, 409))
        self.assertEqual(self._live_ids(app), [good.pk])
        self.assertEqual(ApplicantDocument.objects.filter(application=app, doc_type='salary_slip').count(), 1)

    def test_recorded_but_not_read(self):
        for label, vf in (('right', RIGHT), ('wrong', WRONG), ('blurry', BLURRY)):
            for door in ('web', 'cron'):
                with self.subTest(label, door=door):
                    app, client = self._household()
                    ask = self._ask(app, 'salary_slip', 'father')
                    good = self._live(app, 'salary_slip', 'father', _last_months_slip(FATHER, FATHER_NRIC),
                                      request_code='officer_1')
                    doc = self._queue(app, client, 'father', 'officer_1', 'new')
                    self._decide(app)
                    out = self._read(client, {doc.pk: vf}, doc if door == 'web' else None)
                    app.refresh_from_db()
                    print(f'\n5 {label} {door}: live={"new" if self._live_ids(app) == [doc.pk] else "old"} '
                          f'ask={self._status(ask)} state={_fresh(doc).read_state!r} '
                          f'out={out if door == "cron" else out["match_verdict"]}')
                    self.assertEqual(app.status, 'recommended')
                    self.assertEqual(self._live_ids(app), [good.pk])

    def test_recorded_but_not_read_empty_slot(self):
        for label, vf in (('right', RIGHT), ('wrong', WRONG)):
            with self.subTest(label):
                app, client = self._household()
                ask = self._ask(app, 'salary_slip', 'father')
                doc = self._queue(app, client, 'father', 'officer_1', 'new')
                self._decide(app)
                self._read(client, {doc.pk: vf}, doc)
                app.refresh_from_db()
                print(f'\n5 empty slot {label}: live={bool(self._live_ids(app))} ask={self._status(ask)}')
                self.assertEqual(app.status, 'recommended')
                self.assertEqual(self._live_ids(app), [])


class P6Crossed(Base):
    def test_both_held_then_both_settle(self):
        for source in ('officer', 'check2'):
            with self.subTest(source):
                app, client = self._household()
                asks, codes = {}, {}
                for n, member in enumerate(('father', 'mother'), 1):
                    code = f'officer_{n}' if source == 'officer' else f'{member}_income_proof_missing'
                    asks[member] = self._ask(app, 'salary_slip', member, source=source, code=code)
                    codes[member] = code if source == 'officer' else ''
                own = {'father': RIGHT, 'mother': HERS}
                for member, vf in (('father', HERS), ('mother', RIGHT)):
                    doc, _ = self._send(app, client, 'salary_slip', member, codes[member], vf, name=f'x{member}')
                    self.assertIsNotNone(doc.superseded_at)
                    self.assertEqual(doc.household_member, member)
                self._sync(app)
                self.assertEqual([self._status(a) for a in asks.values()], ['open', 'open'])
                for member, vf in own.items():
                    doc, _ = self._send(app, client, 'salary_slip', member, codes[member], vf, name=f'r{member}')
                    self.assertEqual(self._live_ids(app, member=member), [doc.pk])
                self._sync(app)
                self.assertEqual([self._status(a) for a in asks.values()], ['resolved', 'resolved'])
