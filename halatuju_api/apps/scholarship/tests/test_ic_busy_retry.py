"""Audit fix sprint 1, part 1.1b step 2: an IC our PDF renderer was too busy to draw is read again, and the wait ends.

The hourly sweep reads it again for 72 hours from its upload; after that the row becomes the file fault
``pdf_gate_refused``. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.scholarship import card_chips
from apps.scholarship.fact_bands import UNVERIFIABLE
from apps.scholarship.ic_busy_questions import after_busy_read
from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.resolution import doc_match_verdict, resolve_doc_items_for_upload
from apps.scholarship.services import ic_identity_blockers, read_retry, reprocess_unread_ic_documents
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import CARD_TEXT, FAKE_NRIC, _Base, _vision
from apps.scholarship.views import _note_unresolved_attempts, _stage_attempts_exhausted

KINDS = ('ic', 'parent_ic')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class _Busy(_Base):
    def busy(self, doc_type='ic', hours=1, **kw):
        kw.setdefault('vision_error', PDF_RENDER_BUSY)
        kw.setdefault('vision_run_at', timezone.now() - timedelta(minutes=30))
        kw.setdefault('content_type', 'application/pdf')
        doc = self.doc(doc_type, **kw)
        ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=timezone.now() - timedelta(hours=hours))
        doc.refresh_from_db()
        return doc

    def sweep(self, code=None, page=None, error=None, **kw):
        """One hourly run: the page seam gives ``page``, or no picture and ``code``. → the result, Google's calls."""
        drawn = mock.patch(V + '_pdf_first_page_png', return_value=page) if page else _render(code)
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), drawn, \
                _vision(text='' if error else CARD_TEXT, error=error) as google, \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            return reprocess_unread_ic_documents(**kw), google.call_count

    def error(self, doc):
        doc.refresh_from_db()
        return doc.vision_error


class ReadAgainInsideTheWindow(_Busy):
    def test_busy_then_good(self):
        for kind in KINDS:
            with self.subTest(kind):
                doc = self.busy(kind)
                self.assertEqual(self.sweep(page=b'PNG'), ({'scanned': 1, 'processed': 1, 'errored': 0}, 1))
                self.assertEqual((self.error(doc), doc.vision_nric), ('', FAKE_NRIC))
                self.assertEqual(self.sweep(page=b'PNG')[0]['scanned'], 0)          # a good read is done

    def test_another_answer_is_stored(self):
        for kind in KINDS:
            for how, stored in (({'code': PDF_PASSWORD}, PDF_PASSWORD), ({'code': PDF_GATE_REFUSED}, PDF_GATE_REFUSED),
                                ({'code': None}, 'Bad image data.'), ({'page': b'PNG', 'error': GOOGLE}, GOOGLE)):
                with self.subTest(kind=kind, stored=stored):
                    doc = self.busy(kind)
                    self.assertEqual(self.sweep(**how)[0]['scanned'], 1)
                    self.assertEqual(self.error(doc), stored)
                    doc.delete()

    def test_busy_again_stays_busy_and_is_read_by_the_next_run(self):
        doc = self.busy(hours=71)
        for _run in range(2):
            self.assertEqual(self.sweep(PDF_RENDER_BUSY), ({'scanned': 1, 'processed': 0, 'errored': 1}, 0))
            self.assertEqual(self.error(doc), PDF_RENDER_BUSY)

    def test_a_busy_one_does_not_hold_up_the_rest_and_a_google_failure_still_does(self):
        for kind in KINDS:
            self.busy(kind)
        self.assertEqual(self.sweep(PDF_RENDER_BUSY)[0]['scanned'], 2)
        self.assertEqual(self.sweep(page=b'PNG', error=GOOGLE), ({'scanned': 1, 'processed': 0, 'errored': 1}, 1))


class TheWaitEnds(_Busy):
    def test_busy_for_72_hours_then_refused_and_the_card_turns_red(self):
        doc = self.busy()
        self.sweep(PDF_RENDER_BUSY)
        self.assertEqual(ic_identity_blockers(self._app()), ['ic_service_down'])
        ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=timezone.now() - timedelta(hours=73))
        for _run in range(2):                                                        # two runs: the same end, no read
            self.assertEqual(self.sweep(PDF_RENDER_BUSY), ({'scanned': 0, 'processed': 0, 'errored': 0}, 0))
            self.assertEqual(self.error(doc), PDF_GATE_REFUSED)
        app = self._app()
        self.assertEqual(ic_identity_blockers(app), ['ic_unreadable'])
        self.assertEqual(card_chips.card_scores(app)['identity']['band'], UNVERIFIABLE)

    def _app(self):
        return ScholarshipApplication.objects.get(pk=self.app.pk)

    def test_a_parents_card_settles_too_and_only_once(self):
        doc = self.busy('parent_ic', hours=73)
        self.assertEqual([read_retry.settle_busy_ics() for _run in range(2)], [1, 0])
        self.assertEqual(self.error(doc), PDF_GATE_REFUSED)

    def test_a_pdf_stored_under_another_type_settles_too(self):
        """The read knows a PDF by its bytes as well as by its stored type (``vision.ocr._is_pdf``)."""
        for kind in KINDS:
            for stored in ('image/jpeg', 'application/octet-stream', ''):
                with self.subTest(kind=kind, stored=stored):
                    doc = self.busy(kind, content_type=stored, vision_error=GOOGLE)
                    self.assertEqual(self.sweep(PDF_RENDER_BUSY)[0]['scanned'], 1)
                    self.assertEqual(self.error(doc), PDF_RENDER_BUSY)              # the read itself says busy
                    self.assertEqual(read_retry.settle_busy_ics(), 0)
                    ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=timezone.now() - timedelta(hours=73))
                    self.assertEqual(read_retry.settle_busy_ics(), 1)
                    self.assertEqual(self.error(doc), PDF_GATE_REFUSED)
                    doc.delete()

    def test_it_settles_with_no_time_left_and_while_gemini_is_down(self):
        doc = self.busy(hours=73)
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=True):
            reprocess_unread_ic_documents(time_budget=0)
        self.assertEqual(self.error(doc), PDF_GATE_REFUSED)

    def test_what_it_leaves_alone(self):
        now = timezone.now()
        for name, kw in (
                ('a Google outage', {'vision_error': GOOGLE}), ('a crash, not known busy', {'vision_error': 'reprocess_failed'}),
                ('a killed read, not known busy', {'vision_error': 'reprocess_attempted',
                                                   'vision_run_at': now - timedelta(hours=9)}),
                ('a locked file', {'vision_error': PDF_PASSWORD}),
                ('a good read', {'vision_error': '', 'vision_nric': FAKE_NRIC, 'vision_name': 'MADE UP'}),
                ('a number kept beside the code', {'vision_nric': FAKE_NRIC}),
                ('a name kept beside the code', {'vision_name': 'MADE UP'}),
                ('inside the window', {'hours': 71}), ('a replaced copy', {'superseded_at': now}),
                ('a queued read', {'read_state': 'pending'}), ('another paper', {'doc_type': 'birth_certificate'})):
            with self.subTest(name):
                doc = self.busy(**{'hours': 73, **kw})
                before = ApplicantDocument.objects.filter(pk=doc.pk).values().get()
                self.assertEqual(read_retry.settle_busy_ics(), 0)
                self.assertEqual(ApplicantDocument.objects.filter(pk=doc.pk).values().get(), before)

    def test_a_closed_case_and_a_dry_run_change_nothing(self):
        doc = self.busy(hours=73)
        reprocess_unread_ic_documents(dry_run=True)
        self.assertEqual(self.error(doc), PDF_RENDER_BUSY)
        ScholarshipApplication.objects.filter(pk=self.app.pk).update(status='rejected')
        self.assertEqual(read_retry.settle_busy_ics(), 0)
        self.assertEqual(self.error(doc), PDF_RENDER_BUSY)

    def test_a_read_or_a_new_upload_that_lands_after_the_look_wins(self):
        for change in ({'vision_error': '', 'vision_nric': FAKE_NRIC}, {'vision_error': GOOGLE},
                       {'vision_error': 'reprocess_attempted'}, {'superseded_at': timezone.now()}):
            with self.subTest(change=sorted(change)):
                doc = self.busy(hours=73)
                real = ApplicantDocument.objects.none().__class__.update

                def late(qs, **kw):
                    real(ApplicantDocument.objects.filter(pk=doc.pk), **change)      # between the look and the write
                    return real(qs, **kw)
                with mock.patch('django.db.models.query.QuerySet.update', late):
                    self.assertEqual(read_retry.settle_busy_ics(), 0)
                self.assertNotEqual(self.error(doc), PDF_GATE_REFUSED)

    def test_a_failure_to_settle_never_stops_the_sweep(self):
        with mock.patch.object(read_retry, 'SERVICE_RETRY_WINDOW', None), self.assertLogs('apps.scholarship.services'):
            self.assertEqual(read_retry.settle_busy_ics(), 0)


class AReReadThatNeverFinished(_Busy):
    """A re-read stamps the row before it reads. If the process dies there, or the read crashes, the row no longer
    says "busy": it must still settle when the 72 hours are over, and no other row may."""

    def reread(self, doc, ends):
        """One hourly run whose read of the card ends in ``ends``. SystemExit passes every handler: a killed process."""
        with mock.patch(V + 'run_vision_for_document', side_effect=ends) as read, \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            try:
                reprocess_unread_ic_documents()
            except SystemExit:
                pass
        doc.refresh_from_db()
        return read.call_count

    def age(self, doc, hours, tried=2):
        now = timezone.now()
        ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=now - timedelta(hours=hours),
                                                           vision_run_at=now - timedelta(hours=tried))

    def test_killed_or_crashed_it_settles_after_the_window_and_is_not_read_again(self):
        for kind in KINDS:
            for ends, marker in ((SystemExit, 'reprocess_attempted'), (RuntimeError, 'reprocess_failed')):
                with self.subTest(kind=kind, marker=marker):
                    doc = self.busy(kind)
                    self.assertEqual(self.reread(doc, ends), 1)
                    self.assertEqual(doc.vision_error, marker)
                    self.age(doc, 71)
                    self.assertEqual(read_retry.settle_busy_ics(), 0)             # the window is still open
                    self.age(doc, 73)
                    self.assertEqual(self.reread(doc, SystemExit), 0)             # settled by the run, never read
                    self.assertEqual(doc.vision_error, PDF_GATE_REFUSED)
                    doc.delete()

    def test_a_killed_read_is_never_tried_again_inside_the_window(self):
        doc = self.busy()
        self.reread(doc, SystemExit)
        self.assertEqual(self.reread(doc, SystemExit), 0)
        self.assertEqual(doc.vision_error, 'reprocess_attempted')

    def test_a_read_that_crashed_twice_still_settles(self):
        doc = self.busy()
        for _run in range(2):
            self.assertEqual(self.reread(doc, RuntimeError), 1)
        self.age(doc, 73)
        self.assertEqual(read_retry.settle_busy_ics(), 1)

    def test_a_read_in_progress_is_left_to_finish(self):
        doc = self.busy()
        self.reread(doc, SystemExit)                                              # stamped a moment ago
        ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=timezone.now() - timedelta(hours=73))
        self.assertEqual(read_retry.settle_busy_ics(), 0)
        self.age(doc, 73, tried=0.9)
        self.assertEqual(read_retry.settle_busy_ics(), 0)
        self.age(doc, 73, tried=1.1)
        self.assertEqual(read_retry.settle_busy_ics(), 1)

    def test_a_read_that_starts_after_the_look_wins(self):
        doc = self.busy()
        self.reread(doc, SystemExit)
        self.age(doc, 73)
        real = ApplicantDocument.objects.none().__class__.update

        def late(qs, **kw):
            real(ApplicantDocument.objects.filter(pk=doc.pk), vision_run_at=timezone.now())
            return real(qs, **kw)
        with mock.patch('django.db.models.query.QuerySet.update', late):
            self.assertEqual(read_retry.settle_busy_ics(), 0)
        self.assertEqual(self.error(doc), 'reprocess_attempted')

    def test_a_row_that_began_as_a_google_error_never_settles(self):
        for ends in (SystemExit, RuntimeError):
            for first in (GOOGLE, PDF_RENDER_BUSY):             # the second was busy once, then Google failed on it
                with self.subTest(ends=ends.__name__, first=first):
                    doc = self.busy(vision_error=first)
                    if first == PDF_RENDER_BUSY:
                        self.sweep(page=b'PNG', error=GOOGLE)
                        self.assertEqual(self.error(doc), GOOGLE)
                    self.assertEqual(self.reread(doc, ends), 1)
                    self.age(doc, 73)
                    self.assertEqual(read_retry.settle_busy_ics(), 0)
                    self.assertNotEqual(self.error(doc), PDF_GATE_REFUSED)
                    doc.delete()

    def test_a_photo_is_never_refused_as_a_pdf(self):
        """Only a PDF goes to the renderer, so a photo is never busy and never carries the mark: Google fails on it, or
        its re-read crashes or is killed, and it is left as it is."""
        for kind in KINDS:
            for ends, stored in ((None, GOOGLE), (RuntimeError, 'reprocess_failed'), (SystemExit, 'reprocess_attempted')):
                with self.subTest(kind=kind, stored=stored):
                    doc = self.busy(kind, content_type='image/jpeg', vision_error=GOOGLE)
                    if ends:
                        self.assertEqual(self.reread(doc, ends), 1)
                    else:
                        with mock.patch(V + '_fetch_image_bytes', return_value=b'\xff\xd8\xff\xe0 made up'), \
                                _render(PDF_RENDER_BUSY), _vision(text='', error=GOOGLE), \
                                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
                            self.assertEqual(reprocess_unread_ic_documents()['scanned'], 1)
                    self.age(doc, 73)
                    self.assertEqual(read_retry.settle_busy_ics(), 0)
                    self.assertEqual(self.error(doc), stored)
                    self.assertNotIn(read_retry.BEGAN_BUSY, doc.vision_fields or {})
                    doc.delete()

    def test_a_question_waits_through_a_crash_and_a_bad_file_leaves_it_open(self):
        """A good read after the crash closes it: ``test_ic_busy_questions``."""
        for kind in KINDS:
            with self.subTest(kind):
                doc = self.busy(kind)
                item = ResolutionItem.objects.create(application=self.app, code='officer_1', kind='doc',
                                                     source='officer', prompt='Made up', doc_type=kind)
                self.assertEqual(self.reread(doc, RuntimeError), 1)
                with mock.patch('apps.scholarship.ic_busy_questions.after_busy_read', wraps=after_busy_read) as asked:
                    self.sweep(PDF_PASSWORD)
                self.assertEqual((self.error(doc), asked.call_count), (PDF_PASSWORD, 1))
                item.refresh_from_db()
                self.assertEqual((item.status, item.resolution_doc), ('open', None))
                item.delete()
                doc.delete()

    def test_what_the_row_already_held_is_kept(self):
        doc = self.busy(vision_fields={'authenticity': {'made': 'up'}})
        self.reread(doc, SystemExit)
        self.assertEqual(doc.vision_fields['authenticity'], {'made': 'up'})

    def test_the_stamp_writes_only_its_own_columns_and_a_removed_file_is_not_read(self):
        """The stamp before the read: a column it has nothing to say about keeps what landed after the sweep's look."""
        good = self.busy(vision_error='', vision_name='ANIS A/P RAMAN')         # read before: only its time is stamped
        ApplicantDocument.objects.filter(pk=good.pk).update(vision_error='landed since', vision_fields={'landed': 1})
        seen = []

        def look(_doc):
            row = ApplicantDocument.objects.get(pk=good.pk)
            seen.append((row.vision_error, row.vision_fields, row.vision_run_at > timezone.now() - timedelta(minutes=5)))
            return {}
        with mock.patch('apps.scholarship.vision.run_vision_for_document', side_effect=look) as read:
            read_retry._reread(good)
            self.assertEqual(seen, [('landed since', {'landed': 1}, True)])
            for kw in ({'doc_type': 'ic'}, {'doc_type': 'parent_ic'}):
                gone = self.busy(**kw)
                ApplicantDocument.objects.filter(pk=gone.pk).delete()
                self.assertIsNone(read_retry._reread(gone))
            self.assertEqual(read.call_count, 1)
        slip = create_document(self.app, 'salary_slip', vision_fields={'error': 'x'})
        ApplicantDocument.objects.filter(pk=slip.pk).delete()
        with mock.patch('apps.scholarship.reextract.reextract_document') as read:
            self.assertIsNone(read_retry._reread(slip))
        read.assert_not_called()


class AnOpenQuestion(_Busy):
    """A question waits for a busy IC; until 2026-12-14 the upload closed it at once, as a Google outage still does
    (the rule since 2026-06-12). A busy read is ours, short, and ends by itself, so nothing is gained by closing a
    question on a card nobody has read, and the wait is not a failed try. Once settled, the file is unreadable."""
    BEGAN = {read_retry.BEGAN_BUSY: True}

    def _ask(self, kind, error, fields=None, **kw):
        app = make_application(student=make_student(name='MADE UP STUDENT'))      # one case, one question, one upload
        item = ResolutionItem.objects.create(application=app, code='officer_1', kind='doc', source='officer',
                                             prompt='Made up', doc_type=kind)
        return item, create_document(application=app, doc_type=kind, vision_error=error, vision_fields=fields or {},
                                     vision_run_at=timezone.now(), **kw)

    def _after(self, *args, **kw):
        item, doc = self._ask(*args, **kw)
        answer = resolve_doc_items_for_upload(item.application, doc)
        item.refresh_from_db()
        return doc_match_verdict(doc), answer, item.status

    def test_a_busy_ic_leaves_the_question_open_and_a_google_outage_closes_it(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.assertEqual(self._after(kind, PDF_RENDER_BUSY), ('pending', 'pending', 'open'))
                self.assertEqual(self._after(kind, GOOGLE), ('ok', 'ok', 'resolved'))
                self.assertEqual(self._after(kind, PDF_GATE_REFUSED), ('unreadable', 'unreadable', 'open'))

    def test_so_does_one_whose_reread_was_killed_or_crashed(self):
        for kind in KINDS:
            for marker in ('reprocess_attempted', 'reprocess_failed'):
                with self.subTest(kind=kind, marker=marker):
                    self.assertEqual(self._after(kind, marker, self.BEGAN), ('pending', 'pending', 'open'))
                    self.assertEqual(self._after(kind, marker), ('ok', 'ok', 'resolved'))     # no mark: as before

    def test_the_mark_means_nothing_beside_another_answer(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.assertEqual(self._after(kind, GOOGLE, self.BEGAN), ('ok', 'ok', 'resolved'))
                self.assertEqual(self._after(kind, PDF_GATE_REFUSED, self.BEGAN)[0], 'unreadable')
                for error in ('', 'reprocess_failed'):                            # a good read is judged on what it says
                    read = self._after(kind, error, self.BEGAN, vision_name='MADE UP STUDENT', vision_nric=FAKE_NRIC)
                    self.assertNotEqual(read[0], 'pending')

    def test_a_busy_upload_is_not_a_failed_try(self):
        for kind in KINDS:
            for error, fields, counted in ((PDF_RENDER_BUSY, {}, False), ('reprocess_attempted', self.BEGAN, False),
                                           ('reprocess_failed', self.BEGAN, False), (PDF_GATE_REFUSED, {}, True),
                                           ('reprocess_failed', {}, True), (GOOGLE, {}, True)):
                with self.subTest(kind=kind, error=error, fields=fields):
                    item, doc = self._ask(kind, error, fields)
                    app = item.application
                    with mock.patch('apps.scholarship.views.document_attempts._open_doc_request_items',
                                    return_value=[item]), \
                            mock.patch('apps.courses.org_config.value', return_value=1):       # the first try is the last
                        self.assertIs(_stage_attempts_exhausted(app, doc, None), counted)
                        _note_unresolved_attempts(app, doc, [], False)
                    item.refresh_from_db()
                    self.assertEqual((item.params or {}).get('attempts', 0), int(counted))
