"""Audit fix sprint 1, part 1.1b: a second IC for the same person, when our PDF renderer is too busy to open one.

A card we have not read never replaces one we have. It is kept out, and the hourly sweep reads it again and judges it
with the upload's own rule. Every upload here goes through the read queue's door. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from apps.scholarship import upload_read
from apps.scholarship.models import ApplicantDocument, ResolutionItem
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from apps.scholarship.read_errors import ic_second_opinion_deferred
from apps.scholarship.tests.test_ic_busy_income import KINDS, BusyUpload, _deferred
from apps.scholarship.tests.test_ic_busy_questions import CARDS
from apps.scholarship.tests.test_ic_render_codes import V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import _vision

BUSY = {'code': PDF_RENDER_BUSY}


class _Slot(BusyUpload):
    def _app(self):
        app = self._case('payslip', ic='missing')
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


class TheUpload(_Slot):
    def test_a_busy_copy_never_replaces_a_card_we_have_read(self):
        for kind in KINDS:
            for half in (False, True):              # half: its second opinion is still owed by us
                with self.subTest(kind=kind, half=half):
                    app = self._app()
                    good = self._upload(app, kind, **self._good(kind))
                    self.assertEqual(self._live(app, kind), [good.pk])
                    if half:
                        ApplicantDocument.objects.filter(pk=good.pk).update(vision_fields=_deferred())
                        good.refresh_from_db()
                        self.assertTrue(ic_second_opinion_deferred(good))
                    new = self._upload(app, kind, **BUSY)
                    self.assertEqual(new.vision_error, PDF_RENDER_BUSY)
                    self.assertEqual(self._live(app, kind), [good.pk])
                    self.assertEqual(new.superseded_by_id, good.pk)

    def test_a_busy_copy_still_replaces_one_that_was_not_read(self):
        for kind in KINDS:
            for old in ({'page': b'PNG', 'text': ''}, {'code': PDF_GATE_REFUSED}, BUSY):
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
