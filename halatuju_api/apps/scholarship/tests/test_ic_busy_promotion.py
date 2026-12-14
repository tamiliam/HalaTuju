"""Audit fix sprint 1, part 1.1b: a second IC for the same person, when our PDF renderer is too busy to open one.

A card we have not read never replaces one we have. It is kept out, and the hourly sweep reads it again and judges it
with the upload's own rule. Every upload here goes through the read queue's door. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.db.models import Q
from django.utils import timezone

from apps.scholarship import upload_read
from apps.scholarship.models import ApplicantDocument, ResolutionItem
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from apps.scholarship.read_errors import ic_second_opinion_deferred
from apps.scholarship.services.read_retry import run_service_retries, service_error_documents, settle_busy_ics
from apps.scholarship.tests.test_ic_busy_income import KINDS, UNREADABLE, BusyUpload, _deferred
from apps.scholarship.tests.test_ic_busy_questions import CARDS, _card
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import _vision
from apps.scholarship.tests.test_req90_p2f2c3_income_waiting import FATHER

BUSY = {'code': PDF_RENDER_BUSY}
BLANK = {'page': b'PNG', 'text': ''}
MOTHER, MOTHER_NRIC = 'KAMALA A/P SUPPIAH', '000101-14-5002'
MOTHERS_CARD = {'page': b'PNG', 'text': _card(MOTHER, MOTHER_NRIC)}


class _Slot(BusyUpload):
    def _app(self, route='payslip'):
        app = self._case(route, ic='missing', father_name=FATHER, mother_name=MOTHER)
        type(app).objects.filter(pk=app.pk).update(status='profile_complete', profile_completed_at=timezone.now())
        app.refresh_from_db()
        return app

    def _good(self, kind):
        return {'page': b'PNG', 'text': CARDS[kind]}

    def _upload(self, app, kind, code=None, page=None, request_code='', member='father', **vision):
        """What the upload door writes (staged and queued), then the queue's read with the page it is given."""
        member = member if kind == 'parent_ic' else ''
        live = list(ApplicantDocument.objects.filter(
            application=app, doc_type=kind, household_member=member, request_code__in={'', request_code},
            superseded_at__isnull=True).order_by('-id'))
        doc = ApplicantDocument.objects.create(
            application=app, doc_type=kind, household_member=member, request_code=request_code, storage_path='x/new',
            content_type='application/pdf', superseded_at=timezone.now(), superseded_by=live[0] if live else None,
            **upload_read.queue_plan(True, [d.pk for d in live], live[0] if live else None))
        drawn = mock.patch(V + '_pdf_first_page_png', return_value=page) if page else _render(code)
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), drawn, _vision(**vision):
            self.assertEqual(upload_read.run_read(doc.pk)[0], 'done')
        doc.refresh_from_db()
        return doc

    def _live(self, app, kind='parent_ic', member='father'):
        return list(ApplicantDocument.objects.filter(
            application=app, doc_type=kind, household_member=member if kind == 'parent_ic' else '',
            superseded_at__isnull=True).values_list('pk', flat=True))

    def _kept_out(self, kind='parent_ic', app=None, asked=False, **kw):
        """A good live card and the busy copy it kept out. ``asked``: an officer asked for a new card in between, and
        the busy copy answers that request."""
        app = app or self._app()
        good = self._upload(app, kind, **self._good(kind))
        if asked:
            self._ask(app, kind)
            kw['request_code'] = 'officer_1'
        busy = self._upload(app, kind, **BUSY, **kw)
        self.assertEqual((self._live(app, kind), busy.superseded_by_id), ([good.pk], good.pk))
        return app, good, busy

    def _questions(self, app):
        return sorted(app.resolution_items.values_list('code', 'status', 'params'), key=lambda row: row[0])

    def _ask(self, app, kind, code='officer_1', **kw):
        return ResolutionItem.objects.create(application=app, code=code, kind='doc', doc_type=kind,
                                             **{'source': 'officer', 'prompt': 'Made up', **kw})

    def _reread(self, doc, code=None, page=None, **vision):
        """The sweep's read of this one document, as it was picked."""
        drawn = mock.patch(V + '_pdf_first_page_png', return_value=page) if page else _render(code)
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), drawn, _vision(**vision), \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            run_service_retries([doc])

    def _picked(self):
        return [d.pk for d in service_error_documents(50)]

    def _age(self, *docs):
        ApplicantDocument.objects.filter(pk__in=[d.pk for d in docs]).update(
            uploaded_at=timezone.now() - timedelta(hours=73))

    def _half_read(self, doc):
        """The second opinion on this card is still owed by us."""
        doc.refresh_from_db()
        doc.vision_fields = {**doc.vision_fields, **_deferred()}
        doc.save(update_fields=['vision_fields'])
        self.assertTrue(ic_second_opinion_deferred(doc))


class TheUpload(_Slot):
    def test_a_busy_copy_never_replaces_a_card_we_have_read(self):
        for kind in KINDS:
            for half in (False, True):              # half: its second opinion is still owed by us
                with self.subTest(kind=kind, half=half):
                    app = self._app()
                    good = self._upload(app, kind, **self._good(kind))
                    self.assertEqual(self._live(app, kind), [good.pk])
                    if half:
                        self._half_read(good)
                    new = self._upload(app, kind, **BUSY)
                    self.assertEqual(new.vision_error, PDF_RENDER_BUSY)
                    self.assertEqual(self._live(app, kind), [good.pk])
                    self.assertEqual(new.superseded_by_id, good.pk)

    def test_a_busy_copy_still_replaces_one_that_was_not_read(self):
        for kind in KINDS:
            for old in (BLANK, {'code': PDF_GATE_REFUSED}, BUSY):
                with self.subTest(kind=kind, old=sorted(old.items(), key=str)):
                    app = self._app()
                    bad = self._upload(app, kind, **old)
                    self.assertEqual(self._live(app, kind), [bad.pk])
                    new = self._upload(app, kind, **BUSY)
                    self.assertEqual(self._live(app, kind), [new.pk])

    def test_a_good_copy_replaces_a_busy_one(self):
        for kind in KINDS:
            with self.subTest(kind):
                app = self._app()
                self._upload(app, kind, **BUSY)
                new = self._upload(app, kind, **self._good(kind))
                self.assertEqual(self._live(app, kind), [new.pk])


class TheSweep(_Slot):
    def test_a_good_read_takes_the_slot_and_answers_the_question(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, good, busy = self._kept_out(kind, asked=True)
                ask = app.resolution_items.get(code='officer_1')
                self.assertEqual(ask.status, 'open')                        # a busy copy answers nothing
                self._sweep(**self._good(kind))
                for row in (good, busy, ask):
                    row.refresh_from_db()
                self.assertIsNone(busy.superseded_at)
                self.assertEqual(good.superseded_by_id, busy.pk)
                self.assertEqual((ask.status, ask.resolved_by, ask.resolution_doc_id), ('resolved', 'student', busy.pk))
                self.assertEqual(self._picked(), [])

    def test_a_bad_read_leaves_the_live_card_and_asks_nothing_new(self):
        for kind in KINDS:
            for how in (BLANK, {'code': PDF_GATE_REFUSED}):
                with self.subTest(kind=kind, how=sorted(how)):
                    app, good, busy = self._kept_out(kind, asked=True)
                    before = self._questions(app)
                    self._sweep(**how)
                    busy.refresh_from_db()
                    self.assertNotEqual(busy.vision_error, PDF_RENDER_BUSY)     # it was read
                    self.assertEqual(self._live(app, kind), [good.pk])
                    self.assertEqual(self._questions(app), before)
                    self.assertIn(('officer_1', 'open'), {(code, status) for code, status, _params in before})
                    self.assertEqual(self._picked(), [])

    def test_a_good_read_that_is_not_better_leaves_the_question(self):
        """It reads well, but the live card ranks higher."""
        for kind in KINDS:
            with self.subTest(kind):
                app, good, busy = self._kept_out(kind, asked=True)
                before = self._questions(app)
                with mock.patch('apps.scholarship.promotion.doc_quality', side_effect=lambda d: int(d.pk == good.pk)):
                    self._sweep(**self._good(kind))
                busy.refresh_from_db()
                self.assertEqual(busy.vision_name, good.vision_name)
                self.assertEqual(self._live(app, kind), [good.pk])
                self.assertEqual(self._questions(app), before)
                self.assertIn(('officer_1', 'open'), {(code, status) for code, status, _params in before})

    def test_after_72_hours_it_is_settled_and_stays_out(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, good, busy = self._kept_out(kind)
                before = set(app.resolution_items.values_list('code', 'status'))
                self.assertEqual(settle_busy_ics(), 0)
                self._age(busy)
                self.assertEqual(self._picked(), [])
                self.assertEqual(settle_busy_ics(), 1)
                busy.refresh_from_db()
                self.assertEqual(busy.vision_error, PDF_GATE_REFUSED)
                self.assertEqual(self._live(app, kind), [good.pk])
                self.assertEqual(set(app.resolution_items.values_list('code', 'status')), before)

    def test_a_newer_upload_stays_when_the_old_busy_read_lands(self):
        for kind in KINDS:
            for half in (False, True):
                with self.subTest(kind=kind, half=half):
                    app, _old, busy = self._kept_out(kind)
                    self.assertEqual(self._picked(), [busy.pk])             # picked, and then she sends another
                    newer = self._upload(app, kind, **self._good(kind))
                    if half:
                        self._half_read(newer)
                    self.assertNotIn(busy.pk, self._picked())
                    self._reread(busy, **self._good(kind))
                    self.assertEqual(self._live(app, kind), [newer.pk])
                    ApplicantDocument.objects.all().delete()

    def test_a_newer_upload_for_another_request_counts_too(self):
        for kind in KINDS:
            with self.subTest(kind):
                app = self._app()
                good = self._upload(app, kind, request_code='officer_1', **self._good(kind))
                busy = self._upload(app, kind, request_code='officer_1', **BUSY)
                self.assertEqual(self._picked(), [busy.pk])
                newer = self._upload(app, kind, **self._good(kind))         # sent without a request: a slot of its own
                self.assertEqual(self._picked(), [])
                self._reread(busy, **self._good(kind))
                self.assertEqual(set(self._live(app, kind)), {good.pk, newer.pk})

    def test_a_case_decided_while_the_sweep_read_is_left_alone(self):
        app, good, busy = self._kept_out()
        type(app).objects.filter(pk=app.pk).update(status='recommended')
        self._reread(busy, **self._good('parent_ic'))
        self.assertEqual(self._live(app), [good.pk])

    def test_an_ordinary_replaced_document_is_not_picked(self):
        for kind in KINDS:
            with self.subTest(kind):
                app = self._app()
                self._upload(app, kind, **BUSY)                             # was live, and was replaced
                self._upload(app, kind, **self._good(kind))                 # was good, and was replaced
                self._upload(app, kind, **self._good(kind))
                self._upload(app, kind, **BLANK)                            # kept out as a bad file
                self.assertEqual(len(self._live(app, kind)), 1)
                self.assertEqual(self._picked(), [])
                self._age(*ApplicantDocument.objects.filter(application=app))
                self.assertEqual(settle_busy_ics(), 0)

    def test_a_decided_case_and_a_sample_are_left_alone(self):
        app, _good, busy = self._kept_out()
        ApplicantDocument.objects.filter(pk=busy.pk).update(vision_fields={'authenticity': {'sample': True}})
        self.assertEqual(self._picked(), [])
        ApplicantDocument.objects.filter(pk=busy.pk).update(vision_fields={})
        self.assertEqual(self._picked(), [busy.pk])
        type(app).objects.filter(pk=app.pk).update(status='recommended')
        self.assertEqual(self._picked(), [])

    def test_a_removed_copy_is_never_touched(self):
        app, good, busy = self._kept_out()
        before = self._questions(app)
        ApplicantDocument.objects.filter(pk=busy.pk).delete()
        with mock.patch(V + 'run_vision_for_document') as read:
            self._reread(busy, **self._good('parent_ic'))
        read.assert_not_called()                                            # and it costs nothing
        self.assertEqual(self._live(app), [good.pk])
        self.assertEqual(self._questions(app), before)
        self.assertFalse(ApplicantDocument.objects.filter(~Q(doc_type='salary_slip'), application=app)
                         .exclude(pk=good.pk).exists())


class SentWithNoTag(_Slot):
    """On the STR route a parent's IC sent with no member is filed under the declared earner, whose good card stays
    live. The upload door saw an empty slot, so the copy had no link to the card that kept it out."""

    def _untagged(self, *, asked=False):
        app = self._app('STR')
        good = self._upload(app, 'parent_ic', **self._good('parent_ic'))
        if asked:
            self._ask(app, 'parent_ic')
        busy = self._upload(app, 'parent_ic', member='', **BUSY)
        self.assertEqual((busy.vision_error, busy.household_member, self._live(app)),
                         (PDF_RENDER_BUSY, 'father', [good.pk]))
        return app, good, busy

    def test_a_good_read_takes_the_slot_and_answers_the_question(self):
        app, good, busy = self._untagged(asked=True)
        self.assertEqual((busy.superseded_by_id, self._picked()), (good.pk, [busy.pk]))
        self._sweep(**self._good('parent_ic'))
        good.refresh_from_db()
        self.assertEqual((self._live(app), good.superseded_by_id), ([busy.pk], busy.pk))
        self.assertEqual(app.resolution_items.get(code='officer_1').status, 'resolved')

    def test_after_72_hours_it_is_settled_and_stays_out(self):
        app, good, busy = self._untagged()
        self._age(busy)
        self.assertEqual(settle_busy_ics(), 1)
        busy.refresh_from_db()
        self.assertEqual((busy.vision_error, self._live(app)), (PDF_GATE_REFUSED, [good.pk]))

    def test_a_copy_kept_out_for_its_own_fault_is_not_linked(self):
        app, good, _busy = self._untagged()
        for how in (BLANK, {'code': PDF_GATE_REFUSED}):
            with self.subTest(how=sorted(how)):
                bad = self._upload(app, 'parent_ic', member='', **how)
                self.assertEqual((bad.superseded_by_id, self._live(app)), (None, [good.pk]))

    def test_one_read_after_a_newer_card_is_not_linked_to_it(self):
        """The newer card was decided first: the older copy is not owed another read."""
        app = self._app('STR')
        older = ApplicantDocument.objects.create(
            application=app, doc_type='parent_ic', storage_path='x/old', content_type='application/pdf',
            superseded_at=timezone.now(), **upload_read.queue_plan(True, [], None))
        newer = self._upload(app, 'parent_ic', **self._good('parent_ic'))
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), _render(PDF_RENDER_BUSY), _vision(text=''):
            self.assertEqual(upload_read.run_read(older.pk)[0], 'done')
        older.refresh_from_db()
        self.assertEqual((older.vision_error, older.household_member, older.superseded_by_id),
                         (PDF_RENDER_BUSY, 'father', None))
        self.assertEqual((self._live(app), self._picked()), ([newer.pk], []))


class OurOwnFailures(_Slot):
    """A read that failed on our side again decides nothing, and the copy is still found by the next run."""

    def test_google_or_a_crash_and_then_a_good_read(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, good, busy = self._kept_out(kind)
                self._sweep(page=b'PNG', text='', error=GOOGLE)
                self.assertEqual((self._live(app, kind), self._picked()), ([good.pk], [busy.pk]))
                with mock.patch(V + 'run_vision_for_document', side_effect=RuntimeError):
                    self._sweep(PDF_RENDER_BUSY)
                self.assertEqual((self._live(app, kind), self._picked()), ([good.pk], [busy.pk]))
                self._sweep(**self._good(kind))
                self.assertEqual(self._live(app, kind), [busy.pk])

    def test_a_failed_read_never_wipes_the_half_it_had(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, good, busy = self._kept_out(kind)
                self._sweep(PDF_RENDER_BUSY)                                # the mark: it began busy
                name = good.vision_name
                ApplicantDocument.objects.filter(pk=busy.pk).update(
                    vision_error='', vision_name=name, vision_nric=good.vision_nric)
                self._half_read(busy)
                for _run in range(2):
                    self.assertEqual(self._picked(), [busy.pk])
                    self._sweep(PDF_RENDER_BUSY)
                    busy.refresh_from_db()
                    self.assertEqual((busy.vision_name, busy.vision_error), (name, ''))
                    self.assertEqual(self._live(app, kind), [good.pk])
                self._sweep(**self._good(kind))
                self.assertEqual(self._live(app, kind), [busy.pk])


class AnotherPerson(_Slot):
    def test_her_card_and_her_question_are_not_touched(self):
        app, _good, busy = self._kept_out()
        hers = self._upload(app, 'parent_ic', member='mother', **BUSY)
        ask = self._ask(app, 'parent_ic', UNREADABLE, source='system', params={'members': ['mother']})
        self._reread(busy, **self._good('parent_ic'))
        ask.refresh_from_db()
        self.assertEqual((self._live(app), self._live(app, member='mother')), ([busy.pk], [hers.pk]))
        self.assertEqual(ask.status, 'open')

    def test_a_copy_that_turns_out_to_be_hers_stays_kept_out(self):
        """Lead ruling: it is not moved to her. It takes nobody's slot and answers nobody's question."""
        for when in ('none', 'older', 'newer'):
            with self.subTest(when):
                app = self._app()
                hers = []
                if when == 'older':
                    hers = [self._upload(app, 'parent_ic', member='mother', **MOTHERS_CARD).pk]
                app, good, busy = self._kept_out(app=app, asked=True)
                self._ask(app, 'parent_ic', UNREADABLE, source='system', params={'members': ['mother']})
                before = self._questions(app)
                if when == 'newer':
                    hers = [self._upload(app, 'parent_ic', member='mother', **MOTHERS_CARD).pk]
                    before = self._questions(app)
                self._reread(busy, **MOTHERS_CARD)
                busy.refresh_from_db()
                self.assertEqual((busy.vision_name, busy.household_member), (MOTHER, 'father'))     # read, not moved
                self.assertEqual((busy.superseded_by_id, self._live(app)), (good.pk, [good.pk]))
                self.assertEqual(self._live(app, member='mother'), hers)
                self.assertEqual(self._questions(app), before)
