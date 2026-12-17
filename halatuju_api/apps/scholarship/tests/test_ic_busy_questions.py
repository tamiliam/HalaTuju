"""Audit fix sprint 1, part 1.1b: the open question about an IC we were too busy to open, when its read lands.

The read gives the file the chance an upload has: the same questions close, with the same fields, and a bad file
leaves them open. Each person waits for her own card only. Made-up files and people only.
"""
from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from apps.scholarship import optional_asks
from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.document_replace import ASKED_AGAIN_AT
from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.pdf_render_reason import PDF_GATE_REFUSED, PDF_PASSWORD, PDF_RENDER_BUSY
from apps.scholarship.read_errors import ic_busy_read_owed
from apps.scholarship.resolution import after_document_deleted, resolve_doc_items_for_upload, sync_resolution_items
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_ic_busy_income import KINDS, UNREADABLE, BusyUpload
from apps.scholarship.tests.test_ic_render_codes import GOOGLE, V
from apps.scholarship.tests.test_income_whose_str_vouches import WhoseStrBase
from apps.scholarship.tests.test_ocr15_parent_ic_text import _vision
from apps.scholarship.tests.test_req90_p2f2c3_income_waiting import FATHER, FATHER_NRIC
from apps.scholarship.vision import run_vision_for_document

HELPER = 'apps.scholarship.ic_busy_questions.after_busy_read'


def _card(name, nric):
    return f'KAD PENGENALAN\nMyKad\n{nric}\n{name}\nNO 1 JALAN MADE UP\n'


CARDS = {'ic': _card('ANIS A/P RAMAN', '030303-14-0211'), 'parent_ic': _card(FATHER, FATHER_NRIC)}
OPEN = ('open', '', None, False)


class _Questions(BusyUpload):
    def _good(self, kind):
        return {'page': b'PNG', 'text': CARDS[kind]}

    def _google(self):
        return {'page': b'PNG', 'text': '', 'error': GOOGLE}

    def _state(self, app, doc):
        """{code: (status, who closed it, is it by this file, has it a time)} of every question about an IC."""
        return {i.code: (i.status, i.resolved_by, (i.resolution_doc_id == doc.pk) if i.resolution_doc_id else None,
                         i.resolved_at is not None)
                for i in app.resolution_items.filter(kind='doc', doc_type=doc.doc_type)}

    def _read(self, doc, text, error=None):
        with mock.patch(V + '_fetch_image_bytes', return_value=b'%PDF-1.7'), \
                mock.patch(V + '_pdf_first_page_png', return_value=b'PNG'), _vision(text=text, error=error):
            run_vision_for_document(doc)
        doc.refresh_from_db()

    def _as_an_upload(self, kind, text, error=None):
        """The twin: the same question, the same page, and a renderer that was not busy (``upload_read.judge``)."""
        app, busy = self._busy_upload(kind, system=True, officer=True)
        ApplicantDocument.objects.filter(pk=busy.pk).delete()
        doc = self._doc(app, kind, '')
        self._read(doc, text, error)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        resolve_doc_items_for_upload(app, doc)
        return self._state(app, doc)


class TheReadThatLands(_Questions):
    def test_a_good_read_closes_them_with_the_fields_an_upload_sets(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=True, officer=True)
                self.assertEqual(self._state(app, doc), {self.SYSTEM[kind]: OPEN, 'officer_1': OPEN})
                self._sweep(**self._good(kind))
                doc.refresh_from_db()
                self.assertEqual(doc.vision_error, '')
                self.assertTrue(doc.vision_name)
                after = self._state(app, doc)
                self.assertEqual(after, {self.SYSTEM[kind]: ('resolved', 'system', None, True),
                                         'officer_1': ('resolved', 'student', True, True)})
                self.assertEqual(after, self._as_an_upload(kind, CARDS[kind]))
                ApplicantDocument.objects.all().delete()           # the sweep stops at a Google failure

    def test_a_google_failure_does_what_it_does_on_an_upload(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=True, officer=True)
                self._sweep(**self._google())
                doc.refresh_from_db()
                self.assertEqual(doc.vision_error, GOOGLE)
                after = self._state(app, doc)
                self.assertEqual(after['officer_1'], ('resolved', 'student', True, True))
                self.assertEqual(after, self._as_an_upload(kind, '', GOOGLE))
                ApplicantDocument.objects.all().delete()           # the sweep stops at a Google failure

    def test_a_google_failure_on_the_str_earners_untagged_card_does_too(self):
        """An old STR case stores the one earner's card with no member: it is still the card the question names."""
        app, doc = self._busy_upload('parent_ic', system=True, officer=False)
        ScholarshipApplication.objects.filter(pk=app.pk).update(income_route='str')
        ApplicantDocument.objects.filter(pk=doc.pk).update(household_member='')
        self._sweep(**self._google())
        self.assertEqual(self._state(app, doc), {UNREADABLE: ('resolved', 'student', True, True)})

    def test_a_bad_read_leaves_them_open(self):
        for kind in KINDS:
            for how in ({'code': PDF_PASSWORD}, {'code': PDF_GATE_REFUSED}, {'page': b'PNG', 'text': ''}):
                with self.subTest(kind=kind, how=sorted(how)):
                    app, doc = self._busy_upload(kind, system=True, officer=True)
                    self._sweep(**how)
                    doc.refresh_from_db()
                    self.assertNotEqual(doc.vision_error, PDF_RENDER_BUSY)
                    self.assertEqual(self._state(app, doc), {self.SYSTEM[kind]: OPEN, 'officer_1': OPEN})
                    ApplicantDocument.objects.all().delete()           # the sweep stops at a Google failure

    def test_settled_it_is_open_or_asked_and_her_next_good_card_closes_it(self):
        for kind in KINDS:
            for asked in (True, False):
                with self.subTest(kind=kind, asked=asked):
                    app, doc = self._busy_upload(kind, system=asked, officer=False)
                    self.assertEqual(self._state(app, doc), {self.SYSTEM[kind]: OPEN} if asked else {})
                    self._settle(doc)
                    self.assertEqual(self._state(app, doc), {self.SYSTEM[kind]: OPEN})
                    ApplicantDocument.objects.filter(pk=doc.pk).update(superseded_at=timezone.now())
                    self._read(self._doc(app, kind, ''), CARDS[kind])
                    sync_resolution_items(ScholarshipApplication.objects.get(pk=app.pk))
                    self.assertEqual(self._state(app, doc)[self.SYSTEM[kind]][0], 'resolved')

    def test_a_good_read_after_a_crash_closes_them(self):
        app, doc = self._busy_upload('parent_ic', system=True, officer=True)
        with mock.patch(V + 'run_vision_for_document', side_effect=RuntimeError):
            self._sweep(PDF_RENDER_BUSY)
        doc.refresh_from_db()
        self.assertEqual(doc.vision_error, 'reprocess_failed')
        sync_resolution_items(ScholarshipApplication.objects.get(pk=app.pk))        # she opens her page meanwhile
        self.assertEqual(self._state(app, doc), {UNREADABLE: OPEN, 'officer_1': OPEN})
        self._sweep(**self._good('parent_ic'))
        self.assertEqual({s[0] for s in self._state(app, doc).values()}, {'resolved'})


class WhoseQuestion(_Questions):
    def _parents(self, mother, father, item=None):
        """A salary case with both parents' cards stored as given, then synced; ``item`` is already open before."""
        app = self._case('payslip', ic='missing')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            profile_completed_at=timezone.now(), status='profile_complete',
            income_working_members=['father', 'mother'], mother_occupation='clerk')
        docs = {m: create_document(application=app, doc_type='parent_ic', household_member=m, vision_error=error,
                                   content_type='application/pdf', vision_run_at=timezone.now())
                for m, error in (('mother', mother), ('father', father))}
        if item:
            ResolutionItem.objects.create(application=app, code=UNREADABLE, kind='doc', source='system',
                                          fact='income', doc_type='parent_ic', params={'members': item})
        return self._sync(app), docs

    def _sync(self, app):
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        return app

    def _item(self, app):
        item = app.resolution_items.get(code=UNREADABLE)
        return item.status, (item.params or {}).get('members')

    def test_a_busy_father_does_not_hold_the_mothers_question(self):
        app, docs = self._parents(mother='Bad image data.', father=PDF_RENDER_BUSY)
        self.assertEqual(self._item(app), ('open', ['mother']))                 # asked, and only about her
        self._read(docs['mother'], _card('DEVI A/P MANI', '000101-14-2222'))
        self._sync(app)
        self.assertEqual(self._item(app), ('resolved', ['mother']))             # and closed, while his is still busy
        docs['father'].refresh_from_db()
        self.assertTrue(ic_busy_read_owed(docs['father']))

    def test_the_fathers_late_read_answers_nothing_about_the_mother(self):
        # A Google failure leaves his card unreadable too, so the same question now names him as well (TD-1104).
        for how, people in ((self._good('parent_ic'), ['mother']), (self._google(), ['mother', 'father'])):
            with self.subTest(error=how.get('error')):
                app, docs = self._parents(mother='Bad image data.', father=PDF_RENDER_BUSY)
                self._read(docs['father'], how['text'], how.get('error'))
                self.assertEqual(self._item(app), ('open', people))

    def test_a_question_about_both_waits_for_the_busy_one(self):
        app, docs = self._parents(mother='Bad image data.', father=PDF_RENDER_BUSY, item=['father', 'mother'])
        self._read(docs['mother'], _card('DEVI A/P MANI', '000101-14-2222'))
        self._sync(app)
        self.assertEqual(self._item(app)[0], 'open')
        self._read(docs['father'], CARDS['parent_ic'])
        self.assertEqual(self._item(app)[0], 'resolved')


class AskedAfterItWasSent(_Questions):
    """An officer asks for that IC while the file sent before is still busy. That older file never answers her."""

    def _ask(self, app, kind, code='officer_2', **params):
        return ResolutionItem.objects.create(application=app, code=code, kind='doc', source='officer',
                                             prompt='Made up', doc_type=kind, params=params)

    def test_a_new_officer_question_stays_open(self):
        for kind in KINDS:
            for how in (self._good(kind), self._google()):
                with self.subTest(kind=kind, error=how.get('error')):
                    app, doc = self._busy_upload(kind, system=True, officer=True)
                    self._ask(app, kind)
                    self._sweep(**how)
                    doc.refresh_from_db()
                    self.assertNotEqual(doc.vision_error, PDF_RENDER_BUSY)
                    after = self._state(app, doc)
                    self.assertEqual(after['officer_2'], OPEN)
                    self.assertEqual(after['officer_1'], ('resolved', 'student', True, True))      # asked before
                    self.assertEqual(after[self.SYSTEM[kind]][0], 'resolved')
                    ApplicantDocument.objects.all().delete()           # the sweep stops at a Google failure

    def test_a_question_asked_again_stays_open(self):
        """The officer's "Ask again" button opens the old question again: it keeps the day it was first asked."""
        for kind in KINDS:
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=False, officer=True)
                app.resolution_items.filter(code='officer_1').update(
                    params={ASKED_AGAIN_AT: timezone.now().isoformat()})
                self._sweep(**self._good(kind))
                self.assertEqual(self._state(app, doc)['officer_1'], OPEN)
                ApplicantDocument.objects.all().delete()

    def test_asked_again_before_it_was_sent_is_answered(self):
        for stamp in ((timezone.now() - timedelta(days=1)).isoformat(), 'not a time', None):
            with self.subTest(stamp):
                app, doc = self._busy_upload('parent_ic', system=False, officer=True)
                app.resolution_items.filter(code='officer_1').update(params={ASKED_AGAIN_AT: stamp})
                self._sweep(**self._good('parent_ic'))
                self.assertEqual(self._state(app, doc)['officer_1'], ('resolved', 'student', True, True))

    def test_an_ordinary_upload_is_not_changed(self):
        """The read queue may run minutes after the upload: a question asked in between is closed, as it always was."""
        app, busy = self._busy_upload('parent_ic', system=False, officer=False)
        ApplicantDocument.objects.filter(pk=busy.pk).update(superseded_at=timezone.now())
        doc = self._doc(app, 'parent_ic', '')
        ApplicantDocument.objects.filter(pk=doc.pk).update(vision_name=FATHER, vision_nric=FATHER_NRIC)
        self._ask(app, 'parent_ic')
        doc.refresh_from_db()
        self.assertEqual(resolve_doc_items_for_upload(app, doc), 'ok')
        self.assertEqual(self._state(app, doc)['officer_2'], ('resolved', 'student', True, True))

    def test_what_the_machine_asks_at_this_very_read_ends_as_on_an_upload(self):
        """Nothing was open before. A Google failure is not her fault, so it leaves her nothing to do."""
        for kind in KINDS:
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=False, officer=False)
                self._sweep(**self._google())
                self.assertEqual(self._open(app, kind), set())
                ApplicantDocument.objects.all().delete()

    def test_the_str_earners_untagged_card_answers_nothing_about_the_other_parent(self):
        """The officer's question says whose IC it wants; the late card has no member, so it is the earner's own."""
        for wanted, status in (('mother', 'open'), ('father', 'resolved'), ('', 'resolved')):
            for how in (self._good('parent_ic'), self._google()):
                with self.subTest(wanted=wanted, error=how.get('error')):
                    app, doc = self._busy_upload('parent_ic', system=False, officer=True)
                    ScholarshipApplication.objects.filter(pk=app.pk).update(income_route='str', income_earner='father')
                    ApplicantDocument.objects.filter(pk=doc.pk).update(household_member='')
                    app.resolution_items.filter(code='officer_1').update(
                        params={'household_member': wanted} if wanted else {})
                    self._sweep(**how)
                    self.assertEqual(self._state(app, doc)['officer_1'][0], status)
                    ApplicantDocument.objects.all().delete()


class DeclinedAfterItWasSent(_Questions):
    """She sent a file, then said "I don't have this" while it was still busy. The older file does not undo that."""

    def _declined(self, kind, hours):
        """Her decline, ``hours`` after the file was sent (negative: before it)."""
        app, doc = self._busy_upload(kind, system=False, officer=True)
        item = app.resolution_items.get(code='officer_1')
        self.assertIsNone(optional_asks.decline(item, 'cannot_get_now'))
        app.resolution_items.filter(pk=item.pk).update(resolved_at=doc.uploaded_at + timedelta(hours=hours))
        item.refresh_from_db()
        return app, doc, item

    def test_the_late_read_leaves_a_newer_decline(self):
        for kind in KINDS:
            for how in (self._good(kind), self._google()):
                with self.subTest(kind=kind, error=how.get('error')):
                    _app, doc, item = self._declined(kind, hours=0.5)
                    before = (item.params, item.resolved_at)
                    self._sweep(**how)
                    doc.refresh_from_db()
                    item.refresh_from_db()
                    self.assertNotEqual(doc.vision_error, PDF_RENDER_BUSY)
                    self.assertEqual(((item.params, item.resolved_at), item.resolution_doc), (before, None))
                    ApplicantDocument.objects.all().delete()           # the sweep stops at a Google failure

    def test_a_decline_made_before_it_was_sent_is_still_answered(self):
        for kind in KINDS:
            with self.subTest(kind):
                _app, doc, item = self._declined(kind, hours=-1)
                self._sweep(**self._good(kind))
                item.refresh_from_db()
                self.assertEqual((item.resolution_doc_id, 'declined_reason' in item.params), (doc.pk, False))
                ApplicantDocument.objects.all().delete()

    def test_an_ordinary_upload_is_not_changed(self):
        """The read queue may run minutes after the upload: a decline in between is superseded, as it always was."""
        app, doc, item = self._declined('parent_ic', hours=0.5)
        ApplicantDocument.objects.filter(pk=doc.pk).update(vision_error='', vision_name=FATHER, vision_nric=FATHER_NRIC)
        doc.refresh_from_db()
        self.assertEqual(resolve_doc_items_for_upload(app, doc), 'ok')
        item.refresh_from_db()
        self.assertEqual((item.resolution_doc_id, 'declined_reason' in item.params), (doc.pk, False))


class WhatClosesNothing(_Questions):
    def test_a_deleted_busy_file_leaves_no_hold(self):
        for kind, missing in (('ic', 'ic_missing'), ('parent_ic', 'earner_ic_missing')):
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=True, officer=True)
                ApplicantDocument.objects.filter(pk=doc.pk).delete()
                app = ScholarshipApplication.objects.get(pk=app.pk)
                after_document_deleted(app, kind)
                self.assertEqual(self._open(app, kind), {'officer_1', missing})     # asked for a card, by its name
                good = self._doc(app, kind, '')
                self._read(good, CARDS[kind])
                app = ScholarshipApplication.objects.get(pk=app.pk)
                sync_resolution_items(app)
                resolve_doc_items_for_upload(app, good)
                self.assertEqual(self._open(app, kind), set())

    def test_a_replaced_busy_copy_read_later(self):
        for kind in KINDS:
            with self.subTest(kind):
                app, doc = self._busy_upload(kind, system=True, officer=True)
                ApplicantDocument.objects.filter(pk=doc.pk).update(superseded_at=timezone.now())
                self._doc(app, kind, 'Bad image data.')
                self._read(doc, CARDS[kind])
                self.assertEqual(doc.vision_error, '')
                self.assertEqual(self._state(app, doc), {self.SYSTEM[kind]: OPEN, 'officer_1': OPEN})

    def test_a_failure_to_answer_keeps_the_read(self):
        for step in ('sync_resolution_items', 'resolve_doc_items_for_upload'):
            with self.subTest(step):
                app, doc = self._busy_upload('parent_ic', system=True, officer=True)
                with mock.patch(f'apps.scholarship.resolution.{step}', side_effect=RuntimeError) as broken, \
                        self.assertLogs('apps.scholarship.ic_busy_questions', 'ERROR'):
                    self._read(doc, CARDS['parent_ic'])
                broken.assert_called_once()
                self.assertEqual((doc.vision_error, doc.vision_nric), ('', FATHER_NRIC))
                self.assertEqual(self._state(app, doc), {UNREADABLE: OPEN, 'officer_1': OPEN})    # all or nothing

    def test_an_ic_that_was_never_busy(self):
        for kind in KINDS:
            for error in ('', 'Bad image data.', GOOGLE, PDF_GATE_REFUSED, 'reprocess_failed'):
                with self.subTest(kind=kind, error=error):
                    app, doc = self._busy_upload(kind, system=False, officer=True)
                    ApplicantDocument.objects.filter(pk=doc.pk).update(vision_error=error)
                    doc.refresh_from_db()
                    with mock.patch(HELPER) as helper:
                        self._read(doc, CARDS[kind])
                    helper.assert_not_called()
                    self.assertEqual(self._state(app, doc), {'officer_1': OPEN})


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class WhoseStrWaitsForHerIc(WhoseStrBase):
    """Check 2 asks for the mother's IC again when it could not be read and the STR may be hers."""
    ASK = 'mother_ic_for_str_unreadable'

    def _her_ic(self, error, asked):
        app = self.build('salary', 'mothers_nric_str_her_ic_read_name', True, 'none', submitted=True)
        if asked:
            sync_check2_queries(app)
        app.documents.filter(doc_type='parent_ic', household_member='mother').update(
            vision_name='', vision_nric='', vision_error=error)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_check2_queries(app)
        return app, list(app.resolution_items.filter(code=self.ASK).values_list('status', flat=True))

    def test_a_busy_card_raises_no_ask_and_an_unreadable_one_does(self):
        self.assertEqual(self._her_ic(PDF_RENDER_BUSY, asked=False)[1], [])
        for error in (PDF_GATE_REFUSED, PDF_PASSWORD, 'Bad image data.'):
            with self.subTest(error):
                self.assertEqual(self._her_ic(error, asked=False)[1], ['open'])

    def test_an_ask_already_open_stays_open_while_it_is_busy(self):
        self.assertEqual(self._her_ic(PDF_RENDER_BUSY, asked=True)[1], ['open'])

    def test_once_settled_she_is_asked(self):
        app, before = self._her_ic(PDF_RENDER_BUSY, asked=False)
        app.documents.filter(doc_type='parent_ic', household_member='mother').update(vision_error=PDF_GATE_REFUSED)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_check2_queries(app)
        self.assertEqual((before, app.resolution_items.get(code=self.ASK).status), ([], 'open'))
