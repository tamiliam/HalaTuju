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
from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.resolution import doc_match_verdict, resolve_doc_items_for_upload
from apps.scholarship.services import ic_identity_blockers, read_retry, reprocess_unread_ic_documents
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import CARD_TEXT, FAKE_NRIC, _Base, _vision

KINDS = ('ic', 'parent_ic')


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class _Busy(_Base):
    def busy(self, doc_type='ic', hours=1, **kw):
        kw.setdefault('vision_error', PDF_RENDER_BUSY)
        kw.setdefault('vision_run_at', timezone.now() - timedelta(minutes=30))
        doc = self.doc(doc_type, content_type='application/pdf', **kw)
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

    def test_it_settles_with_no_time_left_and_while_gemini_is_down(self):
        doc = self.busy(hours=73)
        with mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=True):
            reprocess_unread_ic_documents(time_budget=0)
        self.assertEqual(self.error(doc), PDF_GATE_REFUSED)

    def test_what_it_leaves_alone(self):
        now = timezone.now()
        for name, kw in (
                ('a Google outage', {'vision_error': GOOGLE}), ('a crash', {'vision_error': 'reprocess_failed'}),
                ('a read in flight', {'vision_error': 'reprocess_attempted'}),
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


class AnOpenQuestion(_Busy):
    """A re-uploaded IC our side could not read is accepted, so a student is not trapped behind our own broken
    scanner (the rule since 2026-06-12): a busy renderer is the same. Once settled, the file is unreadable."""

    def _after(self, kind, error):
        app = make_application(student=make_student(name='MADE UP STUDENT'))      # one case, one question, one upload
        item = ResolutionItem.objects.create(application=app, code='officer_1', kind='doc', source='officer',
                                             prompt='Made up', doc_type=kind)
        doc = create_document(application=app, doc_type=kind, vision_error=error, vision_run_at=timezone.now())
        answer = resolve_doc_items_for_upload(app, doc)
        item.refresh_from_db()
        return doc_match_verdict(doc), answer, item.status

    def test_a_busy_ic_acts_exactly_as_a_google_outage_does(self):
        for kind in KINDS:
            with self.subTest(kind):
                self.assertEqual(self._after(kind, GOOGLE), ('ok', 'ok', 'resolved'))
                self.assertEqual(self._after(kind, PDF_RENDER_BUSY), ('ok', 'ok', 'resolved'))
                self.assertEqual(self._after(kind, PDF_GATE_REFUSED), ('unreadable', 'unreadable', 'open'))
