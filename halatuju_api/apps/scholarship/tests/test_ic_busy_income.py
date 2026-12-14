"""Audit fix sprint 1, part 1.1b step 3: a parent's IC our PDF renderer was too busy to open.

It is "not yet read" on both income routes, never "unreadable, send another"; it proves nothing and holds the sign
and submit steps as a card waiting for its second opinion does. An open question waits for it, and is still open when
it settles as a fault of the file. A busy re-run never wipes a good read. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ResolutionItem
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.read_errors import (IC_SECOND_OPINION_ERROR, IC_SECOND_OPINION_UNTIL, ic_render_busy)
from apps.scholarship.resolution import resolve_doc_items_for_upload, sync_resolution_items
from apps.scholarship.services import read_retry, reprocess_unread_ic_documents
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.tests.factories import create_document, make_application, make_student
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V, _render
from apps.scholarship.tests.test_ocr15_parent_ic_text import CARD_TEXT, _Base as _ReadBase, _vision
from apps.scholarship.tests.test_req90_p2f2c3_income_waiting import FATHER, FATHER_NRIC, ROUTES, _Base
from apps.scholarship.verdict_engine import build_verdict

UNREADABLE, NOT_YET = 'earner_ic_unreadable', 'ic_service_down'
KINDS = ('ic', 'parent_ic')


def _deferred():
    return {IC_SECOND_OPINION_ERROR: GOOGLE,
            IC_SECOND_OPINION_UNTIL: int((timezone.now() + timedelta(hours=5)).timestamp())}


class TheHelper(SimpleTestCase):
    def test_only_the_busy_code(self):
        for error, busy in ((PDF_RENDER_BUSY, True), (PDF_PASSWORD, False), (PDF_GATE_REFUSED, False), (GOOGLE, False),
                            ('Bad image data.', False), ('', False), (None, False)):
            with self.subTest(error=error):
                self.assertIs(ic_render_busy(mock.Mock(vision_error=error)), busy)
        self.assertIs(ic_render_busy(None), False)


class TheIncomeVerdict(_Base):
    def _with(self, route, error='', fields=None, proof='read', **kw):
        app = self._case(route, proof, ic='missing', **kw)
        self._ic(app, 'blank', error)
        if fields:
            ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(vision_fields=fields)
        return app

    def _builder(self, app):
        """The route builder's own fact, before the card points place the band."""
        from apps.scholarship.document_snapshot import latest_doc
        from apps.scholarship.verdict_income_salary import verdict_income_salary
        from apps.scholarship.verdict_income_str import str_route_income_fact
        present = set(app.documents.values_list('doc_type', flat=True))
        if app.income_route == 'str':
            return str_route_income_fact(app, 'father', latest_doc(app, 'str'), 'ANIS A/P RAMAN', present, [], None)
        return verdict_income_salary(app, 'ANIS A/P RAMAN', present)

    def _codes(self, fact):
        return {i['code'] for i in fact['unresolved']} & {UNREADABLE, NOT_YET}

    def test_what_each_stored_answer_says_on_every_route(self):
        for route in ROUTES:
            for error, fields, code in ((PDF_RENDER_BUSY, None, NOT_YET), ('', _deferred(), NOT_YET),
                                        (PDF_PASSWORD, None, UNREADABLE), (PDF_GATE_REFUSED, None, UNREADABLE),
                                        ('Bad image data.', None, UNREADABLE), (GOOGLE, None, UNREADABLE)):
                with self.subTest(route=route, error=error, deferred=bool(fields)):
                    app = self._with(route, error, fields)
                    for fact in (self._builder(app), self._fact(app)):
                        self.assertEqual(self._codes(fact), {code})
                        self.assertNotEqual(fact['status'], 'verified')

    def test_a_busy_card_proves_nothing_and_is_never_green(self):
        for route in ROUTES:
            with self.subTest(route):
                fact = self._fact(self._with(route, PDF_RENDER_BUSY))
                self.assertNotIn(fact['status'], ('verified',))
                said = {i['code'] for i in fact['evidence']}
                self.assertFalse(said & {'earner_ic_present', 'relationship_confirmed'}, said)

    def test_a_clash_read_off_another_paper_still_shows(self):
        """Only the words for the unread card change: a certificate that names another child is read, and is red."""
        seen = []
        for error in (PDF_RENDER_BUSY, PDF_GATE_REFUSED):
            for route in ('STR', 'payslip'):
                app = self._with(route, error)
                with mock.patch('apps.scholarship.income_engine.chain_verified_earner', return_value=True), \
                        mock.patch('apps.scholarship.income_engine.chain_link_status', return_value='mismatch'):
                    codes = {i['code'] for i in self._builder(app)['unresolved']}
                self.assertIn('father_patronymic_mismatch', codes)
                seen.append(codes & {UNREADABLE, NOT_YET})
        self.assertEqual(seen, [{NOT_YET}, {NOT_YET}, {UNREADABLE}, {UNREADABLE}])

    def test_sign_and_submit_wait_as_for_a_second_opinion(self):
        """``document_codes`` is the one document gate of both steps (consent blockers and ``documents_done``)."""
        def held(**kw):
            app = self._with(**kw)
            return [c for c in document_codes(app) if c.startswith('income') or c == NOT_YET], app
        for route in ROUTES:
            for proof in ('read', 'unreadable', 'missing'):
                with self.subTest(route=route, proof=proof):
                    busy, app = held(route=route, error=PDF_RENDER_BUSY, proof=proof)
                    self.assertEqual(busy, held(route=route, fields=_deferred(), proof=proof)[0])
                    self.assertTrue(busy)
                    if proof == 'read':
                        self.assertEqual(busy, [NOT_YET])
                        self.assertIn(NOT_YET, self._sign(app))
                        self.assertFalse(self._submit(app))
            for code in (PDF_PASSWORD, PDF_GATE_REFUSED):
                self.assertEqual(held(route=route, error=code)[0], ['income_unverifiable'])

    def _sign(self, app):
        from apps.scholarship.services.consent_blockers import consent_blockers
        return consent_blockers(app)

    def _submit(self, app):
        from apps.scholarship.services.completeness import application_completeness
        return application_completeness(app)['documents_done']

    def test_the_sign_and_submit_steps_open_once_the_card_is_read(self):
        """The control: with her own papers right, the parent's busy IC is the one thing that held her."""
        app = self._with('payslip', PDF_RENDER_BUSY)
        before = document_codes(app)
        ApplicantDocument.objects.filter(application=app, doc_type='parent_ic').update(
            vision_error='', vision_name=FATHER, vision_nric=FATHER_NRIC)
        self.assertEqual(set(before) - set(document_codes(app)), {NOT_YET})


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class BusyUpload(_Base):
    """One student with an open question about an IC, who then sends a file our renderer is too busy to open."""
    SYSTEM = {'ic': 'ic_unreadable', 'parent_ic': UNREADABLE}

    def _busy_upload(self, kind, *, system, officer, status='profile_complete'):
        app = self._case('payslip', ic='missing')
        type(app).objects.filter(pk=app.pk).update(status=status, profile_completed_at=timezone.now())
        app.refresh_from_db()
        bad = self._doc(app, kind, 'Bad image data.')
        if system:
            sync_resolution_items(app)
        if officer:
            ResolutionItem.objects.create(application=app, code='officer_1', kind='doc', source='officer',
                                          prompt='Made up', doc_type=kind)
        ApplicantDocument.objects.filter(pk=bad.pk).update(superseded_at=timezone.now())
        type(app).objects.filter(pk=app.pk).update(query_raised_notified_at=timezone.now())     # she has been emailed
        doc = self._doc(app, kind, PDF_RENDER_BUSY)
        app = type(app).objects.get(pk=app.pk)
        sync_resolution_items(app)
        resolve_doc_items_for_upload(app, doc)
        return app, doc

    def _doc(self, app, kind, error):
        return create_document(application=app, doc_type=kind, household_member='father' if kind == 'parent_ic' else '',
                               content_type='application/pdf', vision_error=error, vision_run_at=timezone.now())

    def _open(self, app, kind):
        return set(app.resolution_items.filter(status='open', kind='doc', doc_type=kind).values_list('code', flat=True))

    def _settle(self, doc):
        ApplicantDocument.objects.filter(pk=doc.pk).update(uploaded_at=timezone.now() - timedelta(hours=73))
        self.assertEqual(read_retry.settle_busy_ics(), 1)

    def _sweep(self, code=None, page=None, **vision):
        drawn = mock.patch(V + '_pdf_first_page_png', return_value=page) if page else _render(code)
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), drawn, _vision(**vision), \
                mock.patch('apps.scholarship.services.outage.gemini_reads_down', return_value=False):
            reprocess_unread_ic_documents()


class TheQuestionWaits(BusyUpload):
    """3a: a busy IC answers nothing, so the question stays open; judged bad later, it is still open. The read that
    answers it is in ``test_ic_busy_questions``."""

    def test_a_settled_ic_leaves_the_questions_open_and_asks_what_was_not_asked(self):
        for kind in KINDS:
            for system, officer in ((True, False), (False, True), (True, True), (False, False)):
                with self.subTest(kind=kind, system=system, officer=officer):
                    app, doc = self._busy_upload(kind, system=system, officer=officer)
                    asked = {'officer_1'} if officer else set()
                    self.assertEqual(self._open(app, kind), asked | ({self.SYSTEM[kind]} if system else set()))
                    self._settle(doc)
                    self.assertEqual(self._open(app, kind), asked | {self.SYSTEM[kind]})
                    app.refresh_from_db()                       # a new ask is emailed; one still open was told before
                    self.assertIs(app.query_raised_notified_at is None, not system)

    def test_a_bad_or_busy_answer_inside_the_window_leaves_them_open(self):
        for kind in KINDS:
            for code in (PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY):
                with self.subTest(kind=kind, code=code):
                    app, doc = self._busy_upload(kind, system=True, officer=True)
                    self._sweep(code)
                    doc.refresh_from_db()
                    self.assertEqual(doc.vision_error, code)
                    self.assertEqual(self._open(app, kind), {self.SYSTEM[kind], 'officer_1'})
                    ApplicantDocument.objects.filter(pk=doc.pk).delete()

    def test_a_human_stage(self):
        """From the interview on the machine asks nothing; the officer's own question was never closed."""
        for status in ('interviewing', 'interviewed'):
            with self.subTest(status):
                app, doc = self._busy_upload('parent_ic', system=False, officer=True, status=status)
                self._settle(doc)
                self.assertEqual(self._open(app, 'parent_ic'), {'officer_1'})

    def test_a_question_an_officer_closed_by_hand_stays_closed(self):
        app, doc = self._busy_upload('parent_ic', system=False, officer=True)
        app.resolution_items.filter(code='officer_1').update(status='resolved', resolved_by='officer@example.test')
        self._settle(doc)
        self.assertEqual(self._open(app, 'parent_ic'), {UNREADABLE})

    def test_a_failure_to_answer_never_stops_the_sweep(self):
        docs = [self._busy_upload(kind, system=True, officer=False)[1] for kind in KINDS]
        ApplicantDocument.objects.filter(pk__in=[d.pk for d in docs]).update(
            uploaded_at=timezone.now() - timedelta(hours=73))
        with mock.patch('apps.scholarship.resolution.sync_resolution_items', side_effect=RuntimeError) as sync, \
                self.assertLogs('apps.scholarship.ic_busy_questions', 'ERROR'):
            self.assertEqual(read_retry.settle_busy_ics(), 2)
        self.assertEqual(sync.call_count, 2)                    # the first failure does not skip the second card
        for doc in docs:
            doc.refresh_from_db()
            self.assertEqual(doc.vision_error, PDF_GATE_REFUSED)


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=False, IC_GEMINI_FALLBACK_ENABLED=False)
class ABusyRerunKeepsAGoodRead(_ReadBase):
    """3b: a staff Re-run at a busy moment says nothing about the card, so the stored read stays."""

    def _rerun(self, kind, code, **kw):
        from apps.scholarship.reextract import reextract_document
        doc = self.doc(kind, content_type='application/pdf', vision_run_at=timezone.now(), **kw)
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), _render(code), _vision(text=CARD_TEXT):
            reextract_document(doc)
        doc.refresh_from_db()
        return doc.vision_name, doc.vision_nric, doc.vision_error

    def test_busy_keeps_it_and_the_others_replace_it_as_before(self):
        good = {'vision_name': FATHER, 'vision_nric': FATHER_NRIC}
        for kind in KINDS:
            with self.subTest(kind):
                self.assertEqual(self._rerun(kind, PDF_RENDER_BUSY, **good), (FATHER, FATHER_NRIC, ''))
                for code in (PDF_PASSWORD, PDF_GATE_REFUSED):
                    self.assertEqual(self._rerun(kind, code, **good), ('', '', code))

    def test_a_card_with_no_good_read_is_still_stored_busy(self):
        for stored in ('', 'Bad image data.', PDF_GATE_REFUSED):
            self.assertEqual(self._rerun('parent_ic', PDF_RENDER_BUSY, vision_error=stored), ('', '', PDF_RENDER_BUSY))
