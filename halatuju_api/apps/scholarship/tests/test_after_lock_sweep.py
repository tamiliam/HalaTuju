"""Audit fix 2.1a, step 3 (part D2a): the hourly sweep reads again a paper held after the interview lock because our
read service failed on it, also when its slot is empty. Read well, it is judged by the after-lock rule (it goes live
and settles its ask, or it stays held); still failing, nothing changes and its stamp stays 'pending'. It is never read
past its window, on an unlocked or decided case, or in place of a paper an earlier part of the sweep picked.
All reads are mocked; the people and numbers are made up."""
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from apps.scholarship.refile_lock import MOVED, READ_AS, stamped
from apps.scholarship.services import reprocess_unread_ic_documents
from apps.scholarship.services.read_retry import service_error_documents
from apps.scholarship.tests import test_after_lock_ic as ic
from apps.scholarship.tests import test_ic_busy_end_to_end as walk
from apps.scholarship.tests.test_after_lock_order import DOWN, RIGHT, SOURCES, WRONG, Base, _fresh
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MATCH, MOTHER, MOTHER_NRIC, OCR, _epf)
from apps.scholarship.tests.test_reslot_income_doc import _EPF_TEXT
from apps.scholarship.upload_read import judge_reread_copy


def _verdict(doc):
    """The stamp's verdict while it still belongs to the row, else None."""
    return (stamped(_fresh(doc)) or {}).get('verdict')


class PayslipHeldOnOurOutage(Base):
    def _held(self, source='officer', ask_code='officer_1', code='officer_1'):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father', source=source, code=ask_code)
        held, _ = self._send(app, client, 'salary_slip', 'father', code, DOWN)
        self.assertIsNotNone(_fresh(held).superseded_at)
        self.assertEqual((_verdict(held), self._live_ids(app), self._status(ask)), ('pending', [], 'open'))
        return app, ask, held

    def test_read_well_later_it_goes_live_and_settles_the_ask(self):
        for source, ask_code, code in SOURCES:
            with self.subTest(source):
                app, ask, held = self._held(source, ask_code, code)
                self.assertIn(held.pk, self._hourly({held.pk: RIGHT}))
                self._sync(app)
                self.assertEqual((self._live_ids(app), self._status(ask)), ([held.pk], 'resolved'))

    def test_read_later_as_another_persons_paper_it_stays_held(self):
        app, ask, held = self._held()
        self.assertIn(held.pk, self._hourly({held.pk: WRONG}))
        self._sync(app)
        self.assertEqual((self._live_ids(app), self._status(ask), _verdict(held)), ([], 'open', 'mismatch'))

    def test_a_late_wrong_read_counts_one_try_once(self):
        """Lead ruling: the swept paper that reads as another person's counts as one try (its 'pending' stamp did
        not); reading the same paper again, by the sweep or by staff Re-run, never counts it again."""
        app, ask, held = self._held()
        self._sync(app)
        self.assertEqual(self._attempts(ask), 0)
        self._hourly({held.pk: WRONG})
        self._sync(app)
        self.assertEqual(self._attempts(ask), 1)
        self._hourly({held.pk: WRONG})
        self._sync(app)
        self.assertEqual(self._attempts(ask), 1)
        self._staff_rerun(app, _fresh(held), WRONG)
        self._sync(app)
        self.assertEqual((self._attempts(ask), self._live_ids(app)), (1, []))

    def test_still_down_nothing_changes_and_the_stamp_stays_pending(self):
        app, ask, held = self._held()
        self.assertIn(held.pk, self._hourly({held.pk: DOWN}))
        self._sync(app)
        self.assertIsNotNone(_fresh(held).superseded_at)
        self.assertEqual((self._live_ids(app), self._status(ask), self._attempts(ask)), ([], 'open', 0))
        self.assertEqual(_verdict(held), 'pending')          # valid: its read time is the new read's
        self.assertIn(held.pk, self._hourly({held.pk: RIGHT}))   # and the next hour reads it again
        self._sync(app)
        self.assertEqual((self._live_ids(app), self._status(ask)), ([held.pk], 'resolved'))

    def test_past_its_window_it_is_not_read(self):
        app, ask, held = self._held()
        vf = {**_fresh(held).vision_fields, 'service_retry_until': int(timezone.now().timestamp()) - 60}
        ApplicantDocument.objects.filter(pk=held.pk).update(vision_fields=vf)
        self.assertNotIn(held.pk, self._hourly({held.pk: RIGHT}))
        self.assertEqual((self._live_ids(app), self._status(ask)), ([], 'open'))

    def test_an_unlocked_or_decided_case_is_not_read(self):
        for label, change in (('reopened', {'decision_reopened_at': timezone.now()}),
                              ('decided', {'status': 'recommended'})):
            with self.subTest(label):
                app, ask, held = self._held()
                ScholarshipApplication.objects.filter(pk=app.pk).update(**change)
                self.assertNotIn(held.pk, self._hourly({held.pk: RIGHT}))
                self.assertEqual(self._live_ids(app), [])

    def _epf_swept(self, vf, also=None):
        """An EPF sent in the payslip slot for the father's proof ask, held on our outage, read by the sweep as ``vf``.
        ``also(app)`` runs before the sweep."""
        app, ask, held = self._held('check2', 'father_income_proof_missing', '')
        if also:
            also(app)
        ApplicantDocument.objects.filter(pk=held.pk).update(vision_fields_run_at=timezone.now() - timedelta(hours=3))

        def _fields(d, *a, **k):
            d.vision_fields, d.vision_fields_run_at = vf, timezone.now()
            d.save(update_fields=['vision_fields', 'vision_fields_run_at'])
        with patch(OCR, return_value={'text': _EPF_TEXT, 'error': None}), patch(MATCH, return_value={}), \
                patch('apps.scholarship.vision.run_field_extraction_for_document', side_effect=_fields) as read:
            reprocess_unread_ic_documents()
        self.assertIn(held.pk, [c.args[0].pk for c in read.call_args_list])
        self._sync(app)
        return app, ask, held

    def test_an_epf_sent_for_the_proof_ask_moves_after_the_lock(self):
        """D2b (the EPF gap D2a found): the sweep's re-read asks, as the upload does, whether an EPF was asked for. An
        EPF sent in the payslip slot for the father's proof ask, held on our outage, moves to his EPF slot when read
        later, goes live and settles the ask. Before, the re-read refused the move and held it as a mismatch."""
        app, ask, held = self._epf_swept(_epf(FATHER, FATHER_NRIC))
        self.assertEqual((_fresh(held).doc_type, self._live_ids(app, 'epf'), self._status(ask)),
                         ('epf', [held.pk], 'resolved'))

    def test_a_moved_epf_of_another_person_goes_back_and_is_held(self):
        """Lead ruling S2 (a): as the upload's read does, a moved EPF the after-lock rule finds is not that person's goes
        back to the payslip slot it was sent in and is held as a mismatch; the mother's live EPF stays, the ask open."""
        for label, vf in (('the mother', _epf(MOTHER, MOTHER_NRIC)),
                          ('a stranger', _epf('Suresh A/L Manickam', '000101-08-5333'))):
            with self.subTest(label):
                hers = []
                app, ask, held = self._epf_swept(
                    vf, also=lambda a: hers.append(self._live(a, 'epf', 'mother', _epf(MOTHER, MOTHER_NRIC))))
                hers = hers[0]
                doc = _fresh(held)
                self.assertEqual((doc.doc_type, doc.read_plan.get(READ_AS), _verdict(held)),
                                 ('salary_slip', 'epf', 'mismatch'))
                self.assertEqual((self._live_ids(app, 'epf'), self._live_ids(app, 'epf', 'mother'), self._status(ask)),
                                 ([], [hers.pk], 'open'))

    def test_a_moved_epf_held_for_no_figure_counts_a_try_at_the_proof_ask(self):
        """Lead ruling S2 (b): the sweep records the move (``MOVED``) as the upload's read does, so a moved EPF held
        after the lock (no figure read: 'unreadable') counts its try on the payslip-slot ask it was sent for."""
        app, ask, held = self._epf_swept(_epf(FATHER, FATHER_NRIC, share=''))
        doc = _fresh(held)
        self.assertEqual((doc.doc_type, doc.read_plan.get(MOVED), _verdict(held)), ('epf', True, 'unreadable'))
        self.assertEqual((self._live_ids(app, 'epf'), self._status(ask), self._attempts(ask)), ([], 'open', 1))

    def test_it_never_takes_the_place_of_an_earlier_pick(self):
        app, ask, held = self._held()
        live = self._live(app, 'salary_slip', 'mother', DOWN)       # a live paper our outage left unread
        ApplicantDocument.objects.filter(pk=held.pk).update(vision_fields_run_at=timezone.now() - timedelta(days=1))
        self.assertEqual([d.pk for d in service_error_documents(1)], [live.pk])
        self.assertEqual([d.pk for d in service_error_documents(2)], [live.pk, held.pk])


class HeldWithAKeeper(Base):
    """D2b: a payslip held on our outage while his older payslip is live (the keeper), read later."""

    def test_read_later_it_is_judged_by_the_after_lock_rule(self):
        for what, late, want in (('right', RIGHT, 'new'), ('stranger', WRONG, 'good')):
            with self.subTest(what):
                app, client = self._household()
                good = self._live(app, 'salary_slip', 'father', RIGHT)
                ask = self._ask(app, 'salary_slip', 'father', source='officer', code='officer_1')
                held, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', DOWN)
                self.assertEqual((_fresh(held).superseded_by_id, _verdict(held)), (good.pk, 'pending'))
                self.assertIn(held.pk, self._hourly({held.pk: late}))
                self._sync(app)
                live = {good.pk: 'good', held.pk: 'new'}
                self.assertEqual([live[i] for i in self._live_ids(app)], [want])
                self.assertEqual((self._status(ask), _verdict(held)),
                                 ('resolved', 'ok') if what == 'right' else ('open', 'mismatch'))


class CardHeldWithAKeeper(ic.Base):
    def _tries(self):
        self.ask.refresh_from_db()
        return (self.ask.params or {}).get('attempts', 0)

    def test_a_strangers_card_read_late_is_held_and_counts_one_try(self):
        """D2b, lead ruling S3 (review round 1): the card stays out and its stamp now says mismatch. It counts one try,
        as ``judge`` counts a card read as another person's when it is read at once."""
        self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
        self.assertEqual(self._tries(), 0)
        self._sweep(ic.STRANGER)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
        self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))

    def test_the_try_is_counted_once_never_again_by_a_sweep_or_a_rerun(self):
        """Lead ruling S3: a later sweep, a second judging of the same read, or a staff Re-run counts no more tries."""
        self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
        self._sweep(ic.STRANGER)
        self.assertEqual(self._tries(), 1)
        self._sweep(ic.STRANGER)
        self.assertEqual(self._tries(), 1)
        judge_reread_copy(self.new)                     # the same read judged again: its stamp already said mismatch
        self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))
        self._rerun(self.new, ic.STRANGER)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
        self.assertEqual(self._tries(), 1)

    def test_a_late_card_that_counts_no_try(self):
        """Lead ruling S3: still busy (pending) and her own card read late count no try."""
        for what, late in (('still busy', walk.BUSY), ('her own card', walk.HERS)):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
                self._sweep(late)
                self.assertEqual(self._tries(), 0)


class CardHeldInAnEmptyPlace(ic.Base):
    """A card our renderer was too busy to open, sent for an ask about a person with no card on file."""

    def test_read_late_it_is_judged_by_the_after_lock_rule(self):
        for what, late, want in (('right', walk.HERS, (['new'], 'resolved')), ('stranger', ic.STRANGER, ([], 'open')),
                                 ('student', walk.THE_STUDENTS, ([], 'open'))):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(walk.BUSY, None), ([], 'open'))
                self.assertEqual(_verdict(self.new), 'pending')
                self._sweep(walk.BUSY)                             # still busy an hour later: nothing moves
                self.assertEqual(self._state({'new': self.new}), ([], 'open'))
                self.assertEqual(_verdict(self.new), 'pending')
                self._sweep(late)
                self.assertEqual(self._state({'new': self.new}), want)

    def test_never_opened_it_is_settled_after_its_window(self):
        self.assertEqual(self._go(walk.BUSY, None), ([], 'open'))
        self._hours_pass(73)
        self._sweep(walk.BUSY)
        self.new.refresh_from_db()
        self.assertEqual(self.new.vision_error, PDF_GATE_REFUSED)
        self.assertNotEqual(self.new.vision_error, PDF_RENDER_BUSY)
        self.assertEqual(_verdict(self.new), 'unreadable')
        self.assertEqual(self._state({'new': self.new}), ([], 'open'))
