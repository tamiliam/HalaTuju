"""A paper WE asked for can still be uploaded after the interview lock (TD-1075, TD-650; owner
2026-12-14), until QC decides. Only that document type and only that person; Remove stays locked.

The sign request carries only the type, so it is checked by type; the record request carries the
person too, and that check is the one that holds. `lock.open_asks` serves the same rows.
"""
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ResolutionItem, ScholarshipApplication
from apps.scholarship.tests.doc_keys import issued_key as _key
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_application, make_cohort, make_student,
)

DOCS = '/api/v1/scholarship/documents/'
SIGN = DOCS + 'sign-upload/'


def open_asks(app):
    # Imported here so the door tests still run, and fail one by one, on code without the module.
    from apps.scholarship.open_asks import open_asks as rows
    return rows(app)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class AskOpenAfterLockBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='ao', name='AskOpen', year=2026)

    def setUp(self):
        for target, value in (('create_signed_upload_url', 'https://signed.example/u'), ('object_exists', True)):
            p = patch(f'apps.scholarship.storage.{target}', return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def _case(self, stage='awaiting_qc', **kw):
        if stage == 'awaiting_qc':
            kw.setdefault('outcome', 'recommend')
        student = make_student()
        app = make_application(stage, cohort=self.cohort, student=student, **kw)
        return app, authed_client(student.supabase_user_id)

    def _ask(self, app, doc_type, member='', *, source='officer', code='officer_1', **kw):
        kw.setdefault('params', {'household_member': member} if member else {})
        return ResolutionItem.objects.create(application=app, source=source, code=code, kind='doc',
                                             doc_type=doc_type, **kw)

    def _sign(self, client, doc_type):
        return client.post(SIGN, {'doc_type': doc_type}, format='json')

    def _record(self, client, app, doc_type, member='', code='', name='x'):
        return client.post(DOCS, {
            'doc_type': doc_type, 'storage_path': _key(app, doc_type, name), 'household_member': member,
            'request_code': code, 'original_filename': 'a.pdf', 'size': 1000,
        }, format='json')

    def _lock(self, client):
        return client.get(DOCS).json()['lock']

    def assertLocked(self, resp):
        self.assertEqual(resp.status_code, 409, resp.content)
        self.assertEqual(resp.json()['code'], 'documents_locked')


class TestAskedPaperOpens(AskOpenAfterLockBase):
    def test_officer_ask_opens_that_type_and_person_at_both_doors(self):
        app, client = self._case()
        self._ask(app, 'salary_slip', 'father')
        self.assertEqual(self._sign(client, 'salary_slip').status_code, 200)
        self.assertEqual(self._record(client, app, 'salary_slip', 'father', 'officer_1').status_code, 201)
        doc = ApplicantDocument.objects.get(application=app)
        self.assertEqual((doc.household_member, doc.request_code), ('father', 'officer_1'))

    def test_decline_road_is_open_too_until_qc_accepts(self):
        app, client = self._case(outcome='decline')
        self._ask(app, 'offer_letter')
        self.assertEqual(self._record(client, app, 'offer_letter', '', 'officer_1').status_code, 201)

    def test_open_from_the_moment_the_interview_is_submitted(self):
        app, client = self._case('interviewing')
        app.interview_sessions.create(status='submitted', submitted_at=timezone.now())
        self._ask(app, 'offer_letter')
        self.assertLocked(self._sign(client, 'ic'))
        self.assertEqual(self._sign(client, 'offer_letter').status_code, 200)
        self.assertEqual(self._record(client, app, 'offer_letter', '', 'officer_1').status_code, 201)

    def test_system_and_check2_asks_open_the_door(self):
        for source, code, doc_type, member in (
                ('system', 'offer_letter_missing', 'offer_letter', ''),
                ('check2', 'mother_income_proof_missing', 'salary_slip', 'mother')):
            with self.subTest(code=code):
                app, client = self._case()
                self._ask(app, doc_type, member, source=source, code=code)
                self.assertEqual(self._sign(client, doc_type).status_code, 200)
                self.assertEqual(self._record(client, app, doc_type, member).status_code, 201)

    def test_the_asked_paper_can_be_replaced_but_not_removed(self):
        app, client = self._case()
        self._ask(app, 'salary_slip', 'father')
        old = ApplicantDocument.objects.create(application=app, doc_type='salary_slip', storage_path='old',
                                               household_member='father', request_code='officer_1')
        self.assertLocked(client.delete(f'{DOCS}{old.id}/'))
        self.assertTrue(ApplicantDocument.objects.filter(id=old.id).exists())
        self.assertEqual(self._record(client, app, 'salary_slip', 'father', 'officer_1').status_code, 201)

    def test_list_serves_the_open_asks_and_not_the_types(self):
        app, client = self._case()
        before = self._lock(client)
        self.assertEqual(before['open_asks'], [])
        self._ask(app, 'salary_slip', 'father')
        after = self._lock(client)
        self.assertEqual(after['open_asks'],
                         [{'doc_type': 'salary_slip', 'household_member': 'father', 'code': 'officer_1'}])
        self.assertEqual(after['open_doc_types'], before['open_doc_types'])


class TestEverythingElseStaysLocked(AskOpenAfterLockBase):
    def test_another_person_is_refused_and_leaves_no_document(self):
        app, client = self._case()
        self._ask(app, 'salary_slip', 'father')
        for member in ('mother', ''):
            with self.subTest(member=member):
                self.assertLocked(self._record(client, app, 'salary_slip', member))
        self.assertLocked(self._record(client, app, 'salary_slip', 'mother', 'officer_1'))
        self.assertFalse(ApplicantDocument.objects.filter(application=app).exists())

    def test_another_type_is_refused(self):
        app, client = self._case()
        self._ask(app, 'salary_slip', 'father')
        self.assertLocked(self._sign(client, 'epf'))
        self.assertLocked(self._record(client, app, 'epf', 'father'))

    def test_a_settled_ask_opens_nothing(self):
        for kw in ({'status': 'resolved', 'resolved_by': 'student'}, {'status': 'waived'},
                   {'status': 'resolved', 'params': {'household_member': 'father', 'declined_reason': 'none'}}):
            with self.subTest(**kw):
                app, client = self._case()
                self._ask(app, 'salary_slip', 'father', **kw)
                self.assertLocked(self._sign(client, 'salary_slip'))
                self.assertLocked(self._record(client, app, 'salary_slip', 'father', 'officer_1'))
                self.assertEqual(self._lock(client)['open_asks'], [])

    def test_a_settled_request_slot_stays_shut_beside_an_open_ask(self):
        app, client = self._case()
        self._ask(app, 'salary_slip', 'father', status='resolved')
        self._ask(app, 'salary_slip', 'father', code='officer_2')
        self.assertLocked(self._record(client, app, 'salary_slip', 'father', 'officer_1'))
        self.assertEqual(self._record(client, app, 'salary_slip', 'father', 'officer_2').status_code, 201)

    def test_an_ask_she_cannot_see_opens_nothing(self):
        app, client = self._case()
        self._ask(app, 'offer_letter', source='system', code='offer_name_mismatch')   # reviewer only
        self.assertLocked(self._sign(client, 'offer_letter'))
        with override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False):
            self._ask(app, 'salary_slip', 'father', source='check2', code='father_income_proof_missing')
            self.assertLocked(self._sign(client, 'salary_slip'))
            self.assertEqual(self._lock(client)['open_asks'], [])

    def test_a_question_is_not_a_document_ask(self):
        app, client = self._case()
        ResolutionItem.objects.create(application=app, source='officer', code='officer_1', kind='explanation',
                                      doc_type='offer_letter')
        self.assertLocked(self._sign(client, 'offer_letter'))

    def test_after_qc_or_the_award_as_today(self):
        for stage in ('awarded', 'maintenance'):
            with self.subTest(stage=stage):
                app, client = self._case(stage)
                self._ask(app, 'salary_slip', 'father')
                self.assertLocked(self._sign(client, 'salary_slip'))
                self.assertLocked(self._record(client, app, 'salary_slip', 'father', 'officer_1'))
                self.assertEqual(self._lock(client)['open_asks'], [])
        for stage in ('recommended', 'rejected'):
            with self.subTest(stage=stage):
                app, client = self._case(stage)
                ScholarshipApplication.objects.filter(pk=app.pk).update(pending_rejection_category='')
                app.refresh_from_db()
                self._ask(app, 'salary_slip', 'father')
                self.assertEqual(open_asks(app), [])
                self.assertEqual(self._sign(client, 'salary_slip').status_code, 403)   # no live case, as today

    def test_before_the_lock_as_today(self):
        app, client = self._case('interviewing')
        self._ask(app, 'salary_slip', 'father')
        self.assertEqual(self._lock(client), {'locked': False, 'open_doc_types': [], 'open_asks': []})
        self.assertEqual(self._sign(client, 'ic').status_code, 200)
        self.assertEqual(self._record(client, app, 'epf', 'mother').status_code, 201)


class TestEmbargoedDecline(AskOpenAfterLockBase):
    def test_the_answers_do_not_move_when_qc_accepts_the_decline(self):
        """She is still shown the stage she was declined from, so an asked paper must answer the same before
        and after QC accepts the decline; a door that shut on that day would tell her."""
        app, client = self._case(outcome='decline')
        self._ask(app, 'salary_slip', 'father')

        def answers():
            return (self._lock(client)['open_asks'], self._sign(client, 'salary_slip').status_code,
                    self._sign(client, 'ic').json(), self._record(client, app, 'salary_slip', 'mother').json())
        before = answers()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='rejected', pre_decline_status='interviewed', pending_rejection_category='interview')
        self.assertEqual(answers(), before)
        self.assertEqual(self._record(client, app, 'salary_slip', 'father', 'officer_1').status_code, 201)

    def test_a_decline_before_the_interview_keeps_the_asked_paper_open(self):
        """TD-1055 (case 1047): declined at Awaiting review, she is shown Awaiting review until the email goes.
        Her open ask must keep a working upload for that paper and that person, as before the decline; the
        rest stays shut and Remove stays shut, so nothing she does can touch the decided case."""
        app, client = self._case('profile_complete')
        self._ask(app, 'salary_slip', 'father')
        old = ApplicantDocument.objects.create(application=app, doc_type='salary_slip', storage_path='old',
                                               household_member='father', request_code='officer_1')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='rejected', pre_decline_status='profile_complete', pending_rejection_category='pre_interview')
        app.refresh_from_db()
        self.assertEqual(self._lock(client)['open_asks'],
                         [{'doc_type': 'salary_slip', 'household_member': 'father', 'code': 'officer_1'}])
        self.assertEqual(self._sign(client, 'salary_slip').status_code, 200)
        self.assertLocked(self._sign(client, 'ic'))
        self.assertLocked(self._record(client, app, 'salary_slip', 'mother'))
        self.assertLocked(client.delete(f'{DOCS}{old.id}/'))
        self.assertEqual(self._record(client, app, 'salary_slip', 'father', 'officer_1').status_code, 201)
        self.assertEqual(len(mail.outbox), 0)
        app.refresh_from_db()
        self.assertEqual((app.status, app.pending_rejection_category), ('rejected', 'pre_interview'))

    def test_a_held_decline_from_shortlisted_opens_nothing(self):
        """No ask is shown before Submit, so a decline held from shortlisted opens no paper
        (`open_asks.HELD_DECLINE_FROM` leaves shortlisted out)."""
        app, client = self._case('shortlisted')
        self._ask(app, 'salary_slip', 'father')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='rejected', pre_decline_status='shortlisted', pending_rejection_category='pre_interview')
        app.refresh_from_db()
        self.assertEqual(open_asks(app), [])

    def test_once_the_decline_email_has_gone_the_ask_opens_nothing(self):
        app, client = self._case('profile_complete')
        self._ask(app, 'salary_slip', 'father')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='rejected', pre_decline_status='profile_complete', pending_rejection_category='')
        app.refresh_from_db()
        self.assertEqual(open_asks(app), [])

    def test_a_decline_from_after_qc_stays_shut(self):
        app, client = self._case(outcome='recommend')
        self._ask(app, 'salary_slip', 'father')
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            status='rejected', pre_decline_status='recommended', pending_rejection_category='interview')
        self.assertLocked(self._sign(client, 'salary_slip'))


class TestWhoAnAskIsFor(AskOpenAfterLockBase):
    def _people(self, doc_type, **kw):
        app, _client = self._case()
        self._ask(app, doc_type, **kw)
        return [r['household_member'] for r in open_asks(app)]

    def test_an_ask_with_no_person_opens_only_the_blank_slot(self):
        app, client = self._case()
        self._ask(app, 'offer_letter')
        self.assertLocked(self._record(client, app, 'offer_letter', 'father'))
        self.assertEqual(self._people('str', source='system', code='str_not_current'), [''])

    def test_the_code_or_its_params_name_the_person(self):
        self.assertEqual(self._people('salary_slip', source='check2', code='father_income_proof_missing'), ['father'])
        self.assertEqual(self._people('parent_ic', source='check2', code='mother_ic_for_str_missing'), ['mother'])
        self.assertEqual(self._people('parent_ic', source='system', code='earner_ic_missing',
                                      params={'members': ['father', 'mother']}), ['father', 'mother'])

    def test_a_family_paper_with_nobody_named_stays_refused(self):
        for source, code, doc_type in (('officer', 'officer_1', 'salary_slip'), ('officer', 'officer_1', 'parent_ic'),
                                       ('check2', 'income_doc_stale', 'salary_slip'),
                                       ('check2', 'declared_income_evidence_missing', 'income_support_doc')):
            with self.subTest(code=code, doc_type=doc_type):
                app, client = self._case()
                self._ask(app, doc_type, source=source, code=code)
                self.assertLocked(self._sign(client, doc_type))
                self.assertLocked(self._record(client, app, doc_type, ''))
