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
from apps.scholarship.refile_lock import MOVED, MOVED_BEFORE_LOCK, READ_AS, stamped
from apps.scholarship.resolution import doc_match_verdict
from apps.scholarship.services import reprocess_unread_ic_documents
from apps.scholarship.services.read_retry import service_error_documents
from apps.scholarship.tests import test_after_lock_ic as ic
from apps.scholarship.tests import test_ic_busy_end_to_end as walk
from apps.scholarship.tests.test_after_lock_order import DOWN, RIGHT, SOURCES, WRONG, Base, _fresh
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MATCH, MOTHER, MOTHER_NRIC, OCR, _epf, _lock_now)
from apps.scholarship.tests.test_reslot_income_doc import _EPF_TEXT
from apps.scholarship.upload_read import judge_reread_copy, run_pending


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

    def test_an_epf_moved_before_the_lock_stays_an_epf_when_read_after_it(self):
        """Review round 2 (F1), lead ruling: a move decided before the lock stands. An EPF sent in his payslip slot
        before the lock is filed as his EPF and held on our outage (his older EPF keeps the place). The sweep reads it
        after the lock, when no ask is open for it (none was, or the proof ask closed since): it stays an EPF, is not
        marked as read as another type, and is judged as his EPF, so it goes live. Before, it went back to the payslip
        slot and was held as a wrong paper."""
        for label, with_ask in (('no ask', False), ('the proof ask closed since', True)):
            with self.subTest(label):
                app, held, slip, old = self._moved_before_the_lock(with_ask, old_epf=True)
                self.assertIn(held.pk, self._hourly({held.pk: _epf(FATHER, FATHER_NRIC)}))
                self._sync(app)
                doc = _fresh(held)
                self.assertEqual((doc.doc_type, READ_AS in doc.read_plan), ('epf', False))
                self.assertEqual(self._live_ids(app, 'epf'), [held.pk])
                self.assertEqual((_fresh(old).superseded_by_id, self._live_ids(app)), (held.pk, [slip.pk]))

    def _moved_before_the_lock(self, with_ask=False, old_epf=False):
        """Before the lock: an EPF sent in his payslip slot (for his proof ask, or for none) is filed as his EPF, and
        its read, which our outage deferred, settles there: it is kept out by his live payslip, 'pending'. ``old_epf``:
        his older EPF is live under another request. Then the lock falls, and the proof ask, if any, has closed.
        Returns ``(app, held, his payslip, his older EPF or None)``."""
        app, client = self._household('interviewing')
        ask = self._proof_ask(app) if with_ask else None
        slip = self._live(app, 'salary_slip', 'father', RIGHT)
        old = self._live(app, 'epf', 'father', _epf(FATHER, FATHER_NRIC), request_code='officer_3') if old_epf else None
        held, _ = self._send(app, client, 'salary_slip', 'father', '', DOWN, text=_EPF_TEXT)
        doc = _fresh(held)
        self.assertEqual((doc.doc_type, doc.superseded_by_id, doc_match_verdict(doc)), ('epf', slip.pk, 'pending'))
        self.assertIsNotNone(doc.superseded_at)
        if ask is not None:
            type(ask).objects.filter(pk=ask.pk).update(status='resolved')
        _lock_now(app)()
        return app, held, slip, old

    def _failed_reads_change_nothing(self, app, held, slip):
        for hour in (1, 2, 3):
            self.assertIn(held.pk, self._hourly({held.pk: DOWN}), f'hour {hour}')
            doc = _fresh(held)
            self.assertEqual((doc.doc_type, READ_AS in doc.read_plan, doc_match_verdict(doc)),
                             ('epf', False, 'pending'), f'hour {hour}')
            self.assertIsNotNone(doc.superseded_at)
        self.assertEqual((self._live_ids(app, 'epf'), self._live_ids(app)), ([], [slip.pk]))

    def test_a_failed_read_never_sends_a_moved_epf_back(self):
        """Review round 2 (F2): an EPF moved before the lock, its read settled there on our outage, is read by the sweep
        after the lock and our side fails again, with no result. A read that comes back with nothing decides nothing:
        the move is not undone, the paper is not marked as read as another type, it stays 'pending' and the next
        hour's sweep picks it again. Before, the sweep sent it back to the payslip slot, held as read as an EPF."""
        app, held, slip, _ = self._moved_before_the_lock()
        self._failed_reads_change_nothing(app, held, slip)

    def test_a_failed_read_never_sends_back_a_move_recorded_before_the_mark(self):
        """Review round 2 (F2): the same for a move recorded before the before-lock mark existed: its ``read_plan``
        holds only the upload's plan and ``MOVED``, so only the failed read's own rule keeps it an EPF."""
        app, held, slip, _ = self._moved_before_the_lock()
        plan = _fresh(held).read_plan
        ApplicantDocument.objects.filter(pk=held.pk).update(read_plan={
            k: v for k, v in plan.items() if k in ('staged', 'stale_ids', 'existing_live', MOVED)})
        self._failed_reads_change_nothing(app, held, slip)

    def test_a_move_the_sweep_made_before_the_lock_on_a_failed_read_stands(self):
        """Review round 3 (M1), lead ruling F1/F2: before the lock the sweep reads again a payslip-slot copy kept out on
        our outage. The text reader is back, so the copy is filed as his EPF; the field reader is still down, so the read
        is deferred. The move was decided before the lock, so it is marked so and stands: the lock falls, the next sweep
        reads it well, and it stays his EPF and goes live. Before, it went back to the payslip slot, held as a wrong
        paper."""
        app, client = self._household('interviewing')
        slip = self._live(app, 'salary_slip', 'father', RIGHT)
        held, _ = self._send(app, client, 'salary_slip', 'father', '', DOWN)       # no text read: not moved
        doc = _fresh(held)
        self.assertEqual((doc.doc_type, doc.superseded_by_id), ('salary_slip', slip.pk))
        ApplicantDocument.objects.filter(pk=held.pk).update(vision_fields_run_at=timezone.now() - timedelta(hours=3))

        def _down(d, *a, **k):
            d.vision_fields, d.vision_fields_run_at = DOWN, timezone.now()
            d.save(update_fields=['vision_fields', 'vision_fields_run_at'])
        with patch(OCR, return_value={'text': _EPF_TEXT, 'error': None}), patch(MATCH, return_value={}), \
                patch('apps.scholarship.vision.run_field_extraction_for_document', side_effect=_down) as read:
            reprocess_unread_ic_documents()
        self.assertIn(held.pk, [c.args[0].pk for c in read.call_args_list])
        doc = _fresh(held)
        self.assertEqual((doc.doc_type, doc.read_plan.get(MOVED_BEFORE_LOCK), doc_match_verdict(doc)),
                         ('epf', True, 'pending'))
        _lock_now(app)()
        self.assertIn(held.pk, self._hourly({held.pk: _epf(FATHER, FATHER_NRIC)}))
        self._sync(app)
        doc = _fresh(held)
        self.assertEqual((doc.doc_type, READ_AS in doc.read_plan), ('epf', False))
        self.assertEqual((self._live_ids(app, 'epf'), self._live_ids(app)), ([held.pk], [slip.pk]))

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


class _Cards(ic.Base):
    def _tries(self):
        self.ask.refresh_from_db()
        return (self.ask.params or {}).get('attempts', 0)


class CardHeldWithAKeeper(_Cards):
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

    def test_a_rerun_that_finds_the_renderer_busy_never_lets_the_try_count_again(self):
        """Review round 2 (F3): the try is marked as counted on the paper, not read from its old verdict. A staff
        Re-run that finds our renderer busy keeps the stored read (audit fix 1.1b), so its stamp stays 'mismatch'; one
        that meets an outage at Google replaces the read and stamps the card 'pending' again, and the next sweep reads
        the stranger again and counts no second try. Only the outage subtest proves the once-only rule (review round 3):
        a card that holds a name is never owed a busy read, so the busy subtest passed on the old guard too and stays
        as a guard."""
        for what, how, after in (('renderer busy', walk.BUSY, 'mismatch'), ('outage', ic.DOWN, 'pending')):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
                self._sweep(ic.STRANGER)
                self.assertEqual(self._tries(), 1)
                self._rerun(self.new, how)
                self.assertEqual(_verdict(self.new), after)
                self._sweep(ic.STRANGER)
                self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
                self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))

    def test_a_late_card_that_counts_no_try(self):
        """Lead ruling S3: still busy (pending) and her own card read late count no try."""
        for what, late in (('still busy', walk.BUSY), ('her own card', walk.HERS)):
            with self.subTest(what):
                self._wipe()
                self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
                self._sweep(late)
                self.assertEqual(self._tries(), 0)


class AnUnreadableLateCard(_Cards):
    """Review round 2 (F4), lead ruling: the two late-card paths differ on purpose. With a keeper (a good card on
    file) an unreadable late copy harms nothing: no try. In an empty place it leaves the ask unmet: one try, as an
    upload would count."""

    def test_with_a_keeper_no_try_in_an_empty_place_one_try(self):
        for what, good, tries in (('a good card on file', walk.HERS, 0), ('an empty place', None, 1)):
            with self.subTest(what):
                self._wipe()
                self._go(walk.BUSY, good)
                self.assertEqual(self._tries(), 0)
                self._sweep(ic.R('', ''))
                self.assertEqual((_verdict(self.new), self._tries()), ('unreadable', tries))
                self.assertEqual(self._state({'good': self.good, 'new': self.new})[1], 'open')


class ACardCountedOnceInAnEmptyPlace(_Cards):
    def test_a_card_counted_at_its_upload_never_counts_again_at_the_sweep(self):
        """Review round 2 (F3): a stranger's card read at once counts its one try at the upload (``judge``) and is
        marked. A staff Re-run that meets an outage stamps it 'pending' again, so the sweep reads it again and judges
        it (``judge``, after_lock_only): no second try. (With a keeper on file the sweep never reads such a card again:
        it re-reads only a card our renderer was once too busy to open.)"""
        self.assertEqual(self._go(ic.STRANGER, None), ([], 'open'))
        self.assertEqual(self._tries(), 1)
        self._rerun(self.new, ic.DOWN)
        self.assertEqual(_verdict(self.new), 'pending')
        self._sweep(ic.STRANGER)
        self.assertEqual(self._state({'new': self.new}), ([], 'open'))
        self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))

    def test_counted_at_the_sweeps_judging_then_a_rerun_in_an_outage_then_a_sweep_still_one_try(self):
        """Review round 2 (F3): a card read late in an empty place counts its one try at the sweep's judging
        (``judge``, after_lock_only) and is marked. A staff Re-run that meets an outage (stamped 'pending' again), then
        a sweep that reads the stranger again, count no second try."""
        self.assertEqual(self._go(walk.BUSY, None), ([], 'open'))
        self.assertEqual(self._tries(), 0)
        self._sweep(ic.STRANGER)
        self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))
        self._rerun(self.new, ic.DOWN)
        self.assertEqual(_verdict(self.new), 'pending')
        self._sweep(ic.STRANGER)
        self.assertEqual(self._state({'new': self.new}), ([], 'open'))
        self.assertEqual((_verdict(self.new), self._tries()), ('mismatch', 1))


class ATryCountedOnceWhenTheReadStops(_Cards):
    def test_a_read_that_stops_before_the_counting_counts_its_try_once_on_the_retry(self):
        """Review round 3 (S1): a stranger's card is marked as counted only when its try is noted, so a read that stops
        before it (here the promotion's own test raises, once) leaves no mark, and the queue's retry counts the try,
        once. Before, the mark was taken first and the retry counted none."""
        self.good = self._send(walk.HERS)
        self.ask = self._ask_for('mother')
        self._lock()
        with patch('apps.scholarship.promotion.should_promote', side_effect=RuntimeError('the read stopped')) as stop:
            self.new = self._send(ic.STRANGER, request_code=self.ask.code)
        self.assertEqual((stop.call_count, self._tries()), (1, 0))
        with self._outside(**ic.STRANGER):
            self.assertEqual(run_pending()['done'], 1)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
        self.assertEqual(self._tries(), 1)
        judge_reread_copy(_fresh(self.new))             # judged again: no second try
        self.assertEqual(self._tries(), 1)

    def test_a_read_that_stops_after_the_first_counting_step_counts_its_try_once_on_the_retry(self):
        """Review round 3 (S1, the gap its builder found): the attempts are checked, then a later step raises (here the
        resolution sync, then the route that follows the papers), once, before the try is noted. The mark is written
        only with the note, so the queue's retry still counts the try, once. Before, the mark was written at the check
        and the retry counted none."""
        for step in ('apps.scholarship.resolution.sync_resolution_items',
                     'apps.scholarship.income_route_follow.follow_documents'):
            with self.subTest(step):
                self._wipe()
                self.good = self._send(walk.HERS)
                self.ask = self._ask_for('mother')
                self._lock()
                with patch(step, side_effect=RuntimeError('the read stopped')) as stop:
                    self.new = self._send(ic.STRANGER, request_code=self.ask.code)
                self.assertEqual((stop.call_count, self._tries()), (1, 0))
                with self._outside(**ic.STRANGER):
                    self.assertEqual(run_pending()['done'], 1)
                self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
                self.assertEqual(self._tries(), 1)
                judge_reread_copy(_fresh(self.new))     # judged again: no second try
                self.assertEqual(self._tries(), 1)

    def test_a_database_error_in_the_notes_own_check_after_the_mark_is_kept_inside_the_note(self):
        """TD-1150: ``_note_unresolved_attempts`` asks whether the read failed on our side (``_our_side_failed``, which
        reads the lock from the database) inside its guard. A database error there, once ``count_try_once`` has marked
        the card, is logged by the note and the read finishes, just as for the same error in the ask lookup, which was
        always inside the guard. Before, it escaped the note and the whole read failed back to the queue."""
        from django.db import DatabaseError
        from apps.scholarship import refile_lock
        from apps.scholarship.views import document_attempts
        real_count = refile_lock.count_try_once
        outcomes = {}
        for where, target in (('the our-side check', '_our_side_failed'), ('the ask lookup', '_asks_for')):
            with self.subTest(where):
                self._wipe()
                self.good = self._send(walk.HERS)
                self.ask = self._ask_for('mother')
                self._lock()
                marked, raised, real = [], [], getattr(document_attempts, target)

                def count(doc, marked=marked):
                    marked.append(real_count(doc))
                    return marked[-1]

                def once_after_the_mark(*args, marked=marked, raised=raised, real=real):
                    if any(marked) and not raised:
                        raised.append(True)
                        raise DatabaseError('the database went away')
                    return real(*args)

                with patch('apps.scholarship.refile_lock.count_try_once', side_effect=count), \
                        patch(f'apps.scholarship.views.document_attempts.{target}', side_effect=once_after_the_mark), \
                        self.assertLogs('apps.scholarship.views.document_attempts', 'WARNING') as logs:
                    self.new = self._send(ic.STRANGER, request_code=self.ask.code)
                outcomes[where] = (
                    len(raised), [r.getMessage().startswith('attempt-stamping failed') for r in logs.records],
                    _fresh(self.new).read_state, _verdict(self.new),
                    self._state({'good': self.good, 'new': self.new}))
        self.assertEqual(outcomes['the our-side check'], outcomes['the ask lookup'])
        self.assertEqual(outcomes['the ask lookup'], (1, [True], '', 'mismatch', ic.HELD))


class TheMarkAndTheNoteTogether(_Cards):
    """TD-1150 / TD-1175: after the lock a card's try is marked as counted (``refile_lock.count_try_once``) in one
    transaction with its note (``views._count_once_with``). A failure after the mark leaves neither, so the next
    judging still counts the try, once. Before, the mark stayed and no later judging counted anything."""

    def _marked(self):
        from apps.scholarship.refile_lock import try_already_counted
        return try_already_counted(_fresh(self.new))

    def test_a_database_error_after_the_sweeps_mark_leaves_no_mark_and_the_next_judging_counts_the_try(self):
        """TD-1175: on the sweep path the hand-over check (``_stage_attempts_exhausted``) runs after the mark; a
        database error there undoes the mark."""
        from django.db import DatabaseError
        self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
        with patch('apps.scholarship.views._stage_attempts_exhausted',
                   side_effect=DatabaseError('the database went away')) as stop:
            self._sweep(ic.STRANGER)
        self.assertEqual(stop.call_count, 1)
        self.assertEqual((_verdict(self.new), self._tries(), self._marked()), ('mismatch', 0, False))
        judge_reread_copy(_fresh(self.new))             # the next judging counts the try
        self.assertEqual((self._tries(), self._marked()), (1, True))
        judge_reread_copy(_fresh(self.new))             # once only
        self.assertEqual((self._tries(), self._marked()), (1, True))
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)

    def test_a_failed_note_after_the_uploads_mark_leaves_no_mark_and_the_next_judging_counts_the_try(self):
        """TD-1150, the open part: on the upload path the note fails after the mark (a database error in its ask
        lookup, which the note logs); the mark is undone with it."""
        from django.db import DatabaseError
        from apps.scholarship import refile_lock
        from apps.scholarship.views import document_attempts
        self.good = self._send(walk.HERS)
        self.ask = self._ask_for('mother')
        self._lock()
        real_count, real_asks, marked, raised = refile_lock.count_try_once, document_attempts._asks_for, [], []

        def count(doc):
            marked.append(real_count(doc))
            return marked[-1]

        def once_after_the_mark(*args):
            if any(marked) and not raised:
                raised.append(True)
                raise DatabaseError('the database went away')
            return real_asks(*args)

        with patch('apps.scholarship.refile_lock.count_try_once', side_effect=count), \
                patch('apps.scholarship.views.document_attempts._asks_for', side_effect=once_after_the_mark), \
                self.assertLogs('apps.scholarship.views.document_attempts', 'WARNING'):
            self.new = self._send(ic.STRANGER, request_code=self.ask.code)
        self.assertEqual((marked, len(raised)), ([True], 1))
        self.assertEqual((_fresh(self.new).read_state, _verdict(self.new), self._tries(), self._marked()),
                         ('', 'mismatch', 0, False))
        judge_reread_copy(_fresh(self.new))             # the next judging counts the try
        self.assertEqual((self._tries(), self._marked()), (1, True))
        judge_reread_copy(_fresh(self.new))             # once only
        self.assertEqual((self._tries(), self._marked()), (1, True))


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
