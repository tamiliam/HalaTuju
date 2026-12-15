"""Audit fix 2.1a, step 3 (part D2a): the hourly sweep reads again a paper held after the interview lock because our
read service failed on it, also when its slot is empty. Read well, it is judged by the after-lock rule (it goes live
and settles its ask, or it stays held); still failing, nothing changes and its stamp stays 'pending'. It is never read
past its window, on an unlocked or decided case, or in place of a paper an earlier part of the sweep picked.
All reads are mocked; the people and numbers are made up."""
from datetime import timedelta

from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from apps.scholarship.refile_lock import stamped
from apps.scholarship.services.read_retry import service_error_documents
from apps.scholarship.tests import test_after_lock_ic as ic
from apps.scholarship.tests import test_ic_busy_end_to_end as walk
from apps.scholarship.tests.test_after_lock_order import DOWN, RIGHT, SOURCES, WRONG, Base, _fresh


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
    def test_a_strangers_card_read_late_is_held_and_counts_no_try(self):
        """D2b: the card stays out, its stamp now says mismatch, and no try is counted (the brief's ruling for a held
        late IC: the student sent nothing new)."""
        self.assertEqual(self._go(walk.BUSY, walk.HERS), ic.HELD)
        self._sweep(ic.STRANGER)
        self.assertEqual(self._state({'good': self.good, 'new': self.new}), ic.HELD)
        self.assertEqual((_verdict(self.new), (self.ask.params or {}).get('attempts', 0)), ('mismatch', 0))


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
