"""After the interview lock a paper we asked for stays where it was sent (audit fix 2.1a): the reader
does not file it under another person or another document type, so it can never replace a good paper
nobody asked about. It is marked, reads as a mismatch, and the ask stays open. One exception: an EPF
sent for an income proof ask, which offers "a payslip or an EPF". Before the lock it is moved as before.
All reads are mocked; the people and numbers are made up.
"""
from unittest.mock import patch

from django.utils import timezone

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.resolution import doc_match_verdict, sync_resolution_items
from apps.scholarship.tests.factories import authed_client, create_document, make_application, make_student
from apps.scholarship.tests.test_ask_open_after_lock import DOCS, AskOpenAfterLockBase
from apps.scholarship.tests.test_reslot_income_doc import _EPF_TEXT

FATHER, FATHER_NRIC = 'Ravindran A/L Kannappan', '030303-10-5111'
MOTHER, MOTHER_NRIC = 'Malathi A/P Rajendran', '000101-10-5222'
VIEW_FIELDS = 'apps.scholarship.views.DocumentListCreateView._maybe_extract_fields'


def _slip(name, nric='', net='2500'):
    month = timezone.now().strftime('%m/%Y')
    return {'fields': {'name': name, 'nric': nric, 'net_income': net, 'gross_income': net, 'month': month,
                       'period': month}, 'student_verdict': 'ok', 'error': ''}


def _epf(name, nric='', *, share='3300', verdict='ok'):
    """An EPF statement's read: ``share`` is the year's employee total, '' when no figure could be read."""
    return {'fields': {'name': name, 'nric': nric, 'employee_contribution_total': share, 'months_counted': '12'},
            'student_verdict': verdict, 'error': ''}


def _lock_now(app):
    return lambda: ScholarshipApplication.objects.filter(pk=app.pk).update(status='interviewed')


class NoRefilingBase(AskOpenAfterLockBase):
    def _household(self, stage='awaiting_qc', **kw):
        if stage == 'awaiting_qc':
            kw.setdefault('outcome', 'recommend')
        student = make_student(name='Kavinesh A/L Ravindran')
        app = make_application(
            stage, cohort=self.cohort, student=student, income_route='salary', income_earner='',
            father_name=FATHER, father_occupation='private', mother_name=MOTHER, mother_occupation='private',
            other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0, **kw)
        for member, name, nric in (('father', FATHER, FATHER_NRIC), ('mother', MOTHER, MOTHER_NRIC)):
            create_document(app, 'parent_ic', household_member=member, storage_path=f'test/ic/{member}',
                            content_type='image/jpeg', vision_fields={}, vision_name=name, vision_nric=nric,
                            vision_run_at=timezone.now())
        return app, authed_client(student.supabase_user_id)

    def _live(self, app, doc_type, member, vf, **kw):
        return create_document(app, doc_type, household_member=member, storage_path=f'test/{doc_type}/{member}',
                               content_type='image/jpeg', vision_fields=vf, vision_run_at=timezone.now(), **kw)

    def _send(self, app, client, doc_type, member, code, vf, *, text='', during=None, name='x'):
        """Upload through the door, then read. ``during`` runs while the read is under way."""
        sent = self._record(client, app, doc_type, member, code, name)
        self.assertEqual(sent.status_code, 201, sent.content)

        def _fields(_app, doc, *a, **k):
            if during:
                during()
            doc.vision_fields = vf
            doc.vision_fields_run_at = timezone.now()
            doc.save(update_fields=['vision_fields', 'vision_fields_run_at'])

        with patch('apps.scholarship.vision.ocr_document_full', return_value={'text': text, 'error': None}), \
                patch('apps.scholarship.vision.run_vision_match_for_document', return_value={}), \
                patch(VIEW_FIELDS, side_effect=_fields):
            answer = client.post(f"{DOCS}{sent.json()['id']}/read/")
        self.assertEqual(answer.status_code, 200, answer.content)
        return ApplicantDocument.objects.get(pk=sent.json()['id']), answer.json()

    def assertLive(self, doc):
        self.assertIsNone(ApplicantDocument.objects.get(pk=doc.pk).superseded_at)

    def assertKeptOut(self, doc, answer, ask, doc_type, member):
        self.assertEqual((doc.doc_type, doc.household_member), (doc_type, member))
        self.assertIsNotNone(doc.superseded_at)
        self.assertEqual(answer['match_verdict'], 'mismatch')
        self.assertEqual(doc_match_verdict(doc), 'mismatch')
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'open')


class TestAnotherPersonsPaper(NoRefilingBase):
    def _mothers_paper_for_the_father(self, vf):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        hers = self._live(app, 'salary_slip', 'mother', _slip(MOTHER, MOTHER_NRIC, '1500'))
        hers_same_ask = self._live(app, 'salary_slip', 'mother', _slip(MOTHER, MOTHER_NRIC, '1400'),
                                   request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', vf)
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        self.assertLive(hers)
        self.assertLive(hers_same_ask)

    def test_a_the_mothers_number_on_the_fathers_paper(self):
        self._mothers_paper_for_the_father(_slip('', MOTHER_NRIC))

    def test_a2_the_mothers_name_on_the_fathers_paper(self):
        self._mothers_paper_for_the_father(_slip(MOTHER))

    def test_b2_the_good_paper_in_the_asked_slot_stays(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        good = self._live(app, 'salary_slip', 'father', _slip(FATHER, FATHER_NRIC), request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', _slip(MOTHER, MOTHER_NRIC))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        self.assertTrue(answer['kept_previous'])
        self.assertLive(good)

    def test_b3_an_empty_asked_slot_stays_empty_and_the_ask_open(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', _slip(MOTHER, MOTHER_NRIC))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        self.assertFalse(answer['kept_previous'])          # there was no earlier copy to keep
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        sync_check2_queries(app)
        again = client.post(f'{DOCS}{doc.id}/read/').json()    # a second call answers the same
        self.assertEqual((again['match_verdict'], again['kept_previous']), ('mismatch', False))
        self.assertKeptOut(ApplicantDocument.objects.get(pk=doc.pk), answer, ask, 'salary_slip', 'father')
        self.assertFalse(ApplicantDocument.objects.filter(
            application=app, doc_type='salary_slip', superseded_at__isnull=True).exists())

    def test_a_rejected_str_of_another_person_does_not_take_the_slot(self):
        # A rejected STR is "news" and takes its slot without being usable; a marked one never does.
        app, client = self._household()
        ask = self._ask(app, 'str', 'father')
        vf = {'fields': {'recipient_name': MOTHER, 'recipient_nric': MOTHER_NRIC, 'status': 'Ditolak',
                         'year': str(timezone.now().year)}, 'student_verdict': 'ok', 'error': ''}
        with patch('apps.scholarship.promotion.doc_quality', return_value=None):
            good = self._live(app, 'str', 'father', {}, request_code='officer_1')
            doc, answer = self._send(app, client, 'str', 'father', 'officer_1', vf)
        self.assertKeptOut(doc, answer, ask, 'str', 'father')
        self.assertLive(good)


class TestAnotherTypeOfPaper(NoRefilingBase):
    def test_b_an_epf_for_a_payslip_ask_leaves_the_live_epf(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'mother')
        epf = self._live(app, 'epf', 'mother', _slip(MOTHER, MOTHER_NRIC))
        epf_same_ask = self._live(app, 'epf', 'mother', _slip(MOTHER, MOTHER_NRIC), request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'mother', 'officer_1', _slip(MOTHER, MOTHER_NRIC),
                                 text=_EPF_TEXT)
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'mother')
        self.assertLive(epf)
        self.assertLive(epf_same_ask)


class TestAnEpfAnswersTheIncomeProofAsk(NoRefilingBase):
    """The income proof ask says "a payslip or an EPF statement": an EPF sent for it goes to that person's
    EPF slot, where the usual promotion guard decides. Every other ask holds it, as above."""

    def _proof_ask(self, app, member='father'):
        return self._ask(app, 'salary_slip', member, source='check2', code=f'{member}_income_proof_missing')

    def _send_epf(self, app, client, member, vf, code='', **kw):
        return self._send(app, client, 'salary_slip', member, code, vf, text=_EPF_TEXT, **kw)

    def assertMovedAndSettled(self, app, doc, answer, ask):
        self.assertEqual((doc.doc_type, doc.household_member), ('epf', 'father'))
        self.assertLive(doc)
        self.assertEqual((answer['match_verdict'], answer['kept_previous']), ('ok', False))
        sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'resolved')

    def test_e1_his_epf_goes_to_his_epf_slot_and_settles_the_ask(self):
        app, client = self._household()
        ask = self._proof_ask(app)
        doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC))
        self.assertMovedAndSettled(app, doc, answer, ask)

    def test_e1b_his_live_payslip_is_not_replaced_by_the_epf(self):
        app, client = self._household()
        ask = self._proof_ask(app)
        slip = self._live(app, 'salary_slip', 'father', _slip(FATHER, FATHER_NRIC))
        doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC))
        self.assertMovedAndSettled(app, doc, answer, ask)
        self.assertLive(slip)

    def test_e2_another_persons_epf_is_held(self):
        for label, vf in (('the mother, by number', _epf('', MOTHER_NRIC)), ('the mother, by name', _epf(MOTHER)),
                          ('a stranger', _epf('Suresh A/L Manickam', '020202-10-5333'))):
            with self.subTest(label):
                app, client = self._household()
                ask = self._proof_ask(app)
                live = [self._live(app, 'epf', 'mother', _epf(MOTHER, MOTHER_NRIC)),
                        self._live(app, 'salary_slip', 'mother', _slip(MOTHER, MOTHER_NRIC)),
                        self._live(app, 'epf', 'father', _epf(FATHER, FATHER_NRIC, share=''))]
                doc, answer = self._send_epf(app, client, 'father', vf)
                self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
                self.assertTrue(doc.read_plan['refile_refused'])
                for paper in live:
                    self.assertLive(paper)
                sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
                ask.refresh_from_db()
                self.assertEqual(ask.status, 'open')

    def test_e2b_a_strangers_epf_is_held_when_his_epf_slot_is_empty(self):
        app, client = self._household()
        ask = self._proof_ask(app)
        doc, answer = self._send_epf(app, client, 'father', _epf('Suresh A/L Manickam', '020202-10-5333'))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')

    def test_e3_an_epf_for_any_other_ask_is_held(self):
        for source, ask_code, sent_code in (('officer', 'officer_1', 'officer_1'), ('check2', 'income_doc_stale', '')):
            with self.subTest(ask_code):
                app, client = self._household()
                ask = self._ask(app, 'salary_slip', 'father', source=source, code=ask_code)
                doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC), sent_code)
                self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')

    def test_e3b_the_proof_ask_of_one_person_does_not_move_anothers_epf(self):
        app, client = self._household()
        self._proof_ask(app, 'father')
        ask = self._ask(app, 'salary_slip', 'mother', source='check2', code='income_doc_stale')
        hers = self._live(app, 'epf', 'mother', _epf(MOTHER, MOTHER_NRIC))
        doc, answer = self._send_epf(app, client, 'mother', _epf(MOTHER, MOTHER_NRIC))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'mother')
        self.assertLive(hers)

    def test_e3c_an_epf_sent_for_the_officers_ask_is_held_beside_an_open_proof_ask(self):
        app, client = self._household()
        self._proof_ask(app)
        ask = self._ask(app, 'salary_slip', 'father')
        doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC), 'officer_1')
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')

    def test_e4_a_good_epf_replaces_his_live_one_without_a_figure(self):
        for request_code in ('', 'officer_3'):
            with self.subTest(request_code=request_code):
                app, client = self._household()
                ask = self._proof_ask(app)
                old = self._live(app, 'epf', 'father', _epf(FATHER, FATHER_NRIC, share=''),
                                 request_code=request_code)
                doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC))
                self.assertMovedAndSettled(app, doc, answer, ask)
                self.assertEqual(ApplicantDocument.objects.get(pk=old.pk).superseded_by_id, doc.id)

    def test_e5_an_unreadable_epf_does_not_replace_his_live_one(self):
        for request_code in ('', 'officer_3'):
            with self.subTest(request_code=request_code):
                app, client = self._household()
                ask = self._proof_ask(app)
                live = self._live(app, 'epf', 'father', _epf(FATHER, FATHER_NRIC, share=''),
                                  request_code=request_code)
                doc, answer = self._send_epf(app, client, 'father', _epf('', verdict='unreadable', share=''))
                self.assertLive(live)
                self.assertIsNotNone(doc.superseded_at)
                self.assertEqual((doc.doc_type, doc.superseded_by_id), ('epf', live.id))
                self.assertEqual((answer['match_verdict'], answer['kept_previous']), ('unreadable', True))
                again = client.post(f'{DOCS}{doc.id}/read/').json()    # a second call answers the same
                self.assertEqual((again['match_verdict'], again['kept_previous']), ('unreadable', True))
                ask.refresh_from_db()
                self.assertEqual(ask.status, 'open')

    def test_e6_the_lock_falls_during_the_read(self):
        app, client = self._household('interviewing')
        ask = self._proof_ask(app)
        slip = self._live(app, 'salary_slip', 'father', _slip(FATHER, FATHER_NRIC))
        doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC), during=_lock_now(app))
        self.assertMovedAndSettled(app, doc, answer, ask)
        self.assertLive(slip)

    def test_e6b_the_ask_closes_during_the_read(self):
        app, client = self._household()
        ask = self._proof_ask(app)

        def _close():
            ask.status = 'resolved'
            ask.save(update_fields=['status'])

        doc, answer = self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC), during=_close)
        self.assertMovedAndSettled(app, doc, answer, ask)


class TestTheLockFallsDuringTheRead(NoRefilingBase):
    """Sent and started before the lock, judged after it: nothing moves."""

    def test_the_person_stays(self):
        app, client = self._household('interviewing')
        ask = self._ask(app, 'salary_slip', 'father')
        hers = self._live(app, 'salary_slip', 'mother', _slip(MOTHER, MOTHER_NRIC), request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', _slip(MOTHER, MOTHER_NRIC),
                                 during=_lock_now(app))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        self.assertLive(hers)

    def test_the_type_goes_back(self):
        app, client = self._household('interviewing')
        ask = self._ask(app, 'salary_slip', 'mother')
        epf = self._live(app, 'epf', 'mother', _slip(MOTHER, MOTHER_NRIC), request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'mother', 'officer_1', _slip(MOTHER, MOTHER_NRIC),
                                 text=_EPF_TEXT, during=_lock_now(app))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'mother')
        self.assertLive(epf)


class TestAsBefore(NoRefilingBase):
    def test_c_before_the_lock_the_paper_moves_to_its_person(self):
        for vf in (_slip('', MOTHER_NRIC), _slip(MOTHER)):
            with self.subTest(vf=vf['fields']['name'] or 'number only'):
                app, client = self._household('interviewing')
                self._ask(app, 'salary_slip', 'father')
                hers = self._live(app, 'salary_slip', 'mother', _slip(MOTHER, MOTHER_NRIC),
                                  request_code='officer_1')
                doc, _ = self._send(app, client, 'salary_slip', 'father', 'officer_1', vf)
                self.assertEqual(doc.household_member, 'mother')
                self.assertLive(doc)
                self.assertIsNotNone(ApplicantDocument.objects.get(pk=hers.pk).superseded_at)
                self.assertEqual(sorted(doc.read_plan), ['existing_live', 'staged', 'stale_ids'])

    def test_c_before_the_lock_an_epf_moves_to_its_type(self):
        app, client = self._household('interviewing')
        self._ask(app, 'salary_slip', 'mother')
        doc, _ = self._send(app, client, 'salary_slip', 'mother', 'officer_1', _slip(MOTHER, MOTHER_NRIC),
                            text=_EPF_TEXT)
        self.assertEqual(doc.doc_type, 'epf')
        self.assertLive(doc)

    def test_c_a_reopened_case_moves_it_too(self):
        app, client = self._household('interviewing', decision_reopened_at=timezone.now())
        app.interview_sessions.create(status='submitted', submitted_at=timezone.now())
        doc, _ = self._send(app, client, 'salary_slip', 'father', '', _slip(MOTHER, MOTHER_NRIC))
        self.assertEqual(doc.household_member, 'mother')

    def test_d_the_right_paper_after_the_lock_goes_live_and_settles_the_ask(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        old = self._live(app, 'salary_slip', 'father', _slip(FATHER, FATHER_NRIC), request_code='officer_1')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', _slip(FATHER, FATHER_NRIC))
        self.assertEqual((answer['match_verdict'], answer['kept_previous']), ('ok', False))
        self.assertLive(doc)
        self.assertEqual(ApplicantDocument.objects.get(pk=old.pk).superseded_by_id, doc.id)
        ask.refresh_from_db()
        self.assertEqual(ask.status, 'resolved')

    def test_d_a_wrong_paper_stamps_the_reviewers_ask_but_the_right_one_does_not(self):
        app, client = self._household()
        ask = self._ask(app, 'salary_slip', 'father')
        doc, answer = self._send(app, client, 'salary_slip', 'father', 'officer_1', _slip(MOTHER, MOTHER_NRIC))
        self.assertKeptOut(doc, answer, ask, 'salary_slip', 'father')
        self.assertEqual(ask.params.get('attempts'), 1)
        self.assertFalse(ask.params.get('needs_officer_eye'))
        app2, client2 = self._household()
        ask2 = self._ask(app2, 'salary_slip', 'father')
        doc2, answer2 = self._send(app2, client2, 'salary_slip', 'father', 'officer_1', _slip(FATHER, FATHER_NRIC))
        self.assertEqual(answer2['match_verdict'], 'ok')
        ask2.refresh_from_db()
        self.assertEqual(ask2.status, 'resolved')
        self.assertIsNone(ask2.params.get('attempts'))

    def test_d_an_str_ask_that_names_nobody_still_takes_the_recipients_name(self):
        # An STR may be asked for without naming a person. Writing the recipient on it is no move.
        app, client = self._household()
        self._ask(app, 'str')
        vf = {'fields': {'recipient_name': MOTHER, 'recipient_nric': MOTHER_NRIC, 'status': 'Lulus',
                         'year': str(timezone.now().year)}, 'student_verdict': 'ok', 'error': ''}
        doc, answer = self._send(app, client, 'str', '', 'officer_1', vf)
        self.assertEqual(doc.household_member, 'mother')
        self.assertLive(doc)
        self.assertNotEqual(answer['match_verdict'], 'mismatch')
