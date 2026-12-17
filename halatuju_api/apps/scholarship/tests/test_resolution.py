"""Tests for the resolution-ticket engine (Sprint 3).

Real-ORM fixtures (lesson #55). Covers generation, the mapping exclusions (the
three codes deliberately NOT ticketed), idempotency, auto-resolve on gap-clear,
the no-re-nag rule, student resolve, and officer-raised items.
"""
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.scholarship.models import ApplicantDocument, ResolutionItem
from apps.scholarship.resolution import (
    add_officer_item, resolve_item, sync_resolution_items,
    doc_match_verdict, resolve_doc_items_for_upload,
)
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET as _TEST_JWT_SECRET, auth_token as _token, make_application,
    make_cohort, make_student,
)


class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.profile = make_student(
            supabase_user_id=f'res-{self.id()}', name='ANJALI MALAR DEVI A/P S.PRAKASH',
            nric='030303-05-0132', preferred_state='Melaka',
            household_income=1800, household_size=4, receives_str=False, receives_jkm=False,
        )
        # Check-2 gate: queries only exist AFTER the student submits their /application
        # (consent). These generation tests assume a submitted Step-4, which is the stage.
        self.app = make_application(
            'profile_complete', cohort=self.cohort, student=self.profile,
            chosen_pathway='Matriculation',
        )

    def _codes(self, items):
        return sorted(i.code for i in items)


def _add_ic(app, *, nric='', name='', address='', error='', run=True):
    return ApplicantDocument.objects.create(
        application=app, doc_type='ic', storage_path=f'{app.id}/ic/x',
        vision_nric=nric, vision_name=name, vision_address=address,
        vision_run_at=timezone.now() if run else None, vision_error=error,
    )


def _add_doc(app, doc_type, *, student_verdict='', fields=None, name_match=''):
    vf = {}
    if student_verdict or fields is not None:
        vf = {'fields': fields or {}, 'warnings': [], 'student_verdict': student_verdict, 'error': ''}
    return ApplicantDocument.objects.create(
        application=app, doc_type=doc_type, storage_path=f'{app.id}/{doc_type}/x',
        vision_fields=vf, vision_name_match=name_match, vision_run_at=timezone.now(),
    )


class TestGeneration(_Base):
    def test_bare_application_generates_doc_tickets(self):
        # No documents → ic + results + offer gaps (doc); the income wizard isn't walked
        # → income_earner_undeclared (confirm). The offer letter is now compulsory, so a
        # bare app also raises offer_letter_missing.
        items = sync_resolution_items(self.app)
        self.assertEqual(self._codes(items),
                         ['ic_missing', 'income_earner_undeclared', 'offer_letter_missing',
                          'results_slip_missing'])
        self.assertTrue(all(i.source == 'system' for i in items))

    def test_no_queries_before_consent(self):
        # Check-2 gate: a shortlisted-but-not-yet-submitted /application (no
        # profile_completed_at) has the SAME gaps, but produces NO student queries —
        # they appear only after consent. (Apply → Shortlist → Consent → Check 2 → Query.)
        self.app.status = 'shortlisted'
        self.app.profile_completed_at = None
        self.app.save(update_fields=['status', 'profile_completed_at'])
        self.assertEqual(list(sync_resolution_items(self.app)), [])
        # …and nothing was written to the table prematurely.
        self.assertEqual(self.app.resolution_items.count(), 0)

    def test_doc_ticket_carries_doc_type(self):
        items = {i.code: i for i in sync_resolution_items(self.app)}
        self.assertEqual(items['ic_missing'].doc_type, 'ic')
        self.assertEqual(items['results_slip_missing'].doc_type, 'results_slip')

    def test_address_state_divergence_makes_no_caveat_ticket(self):
        # A different-STATE IC address is NOT an identity caveat — it's a pre-interview
        # flag ("ask which is current"), so it must generate no resolution ticket.
        _add_ic(self.app, nric=self.profile.nric, name=self.profile.name,
                address='NO 1 JALAN X, 08000 SUNGAI PETANI, KEDAH')
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')
        _add_doc(self.app, 'str', name_match='found')  # income verified
        codes = {i.code: i for i in sync_resolution_items(self.app)}
        self.assertNotIn('address_state_mismatch', codes)


class TestMappingExclusions(_Base):
    def test_nonticketable_codes_make_no_tickets(self):
        # ic_service_down + grades_unverified + str_present_unverified are the
        # three deliberately-excluded codes. Walk the income wizard (str/father +
        # earner IC) so income produces str_present_unverified, not the ticketable
        # income_earner_undeclared.
        self.profile.name = 'THENMOZHI A/P KUMARAN'
        self.profile.save()
        self.app.income_route = 'str'
        self.app.income_earner = 'father'
        self.app.save()
        ApplicantDocument.objects.create(
            application=self.app, doc_type='parent_ic',
            storage_path=f'{self.app.id}/parent_ic/x', vision_name='KUMARAN A/L KANNIAH',
            vision_run_at=timezone.now())
        _add_ic(self.app, error='Vision API down')                       # ic_service_down
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')  # grades_unverified
        # An APPROVED + current STR (so it's NOT str_not_current) whose recipient we couldn't
        # read → the non-ticketable 'str_present_unverified'. A bare STR with no status now
        # correctly yields the ticketable 'str_not_current', so give it Lulus + year here.
        _add_doc(self.app, 'str', name_match='not_found',
                 fields={'status': 'diluluskan', 'year': '2026'})        # str_present_unverified
        # The three excluded codes raise NO tickets (the compulsory-offer gap is its own
        # separate, ticketable matter — assert the exclusions specifically, not emptiness).
        codes = self._codes(sync_resolution_items(self.app))
        for excluded in ('ic_service_down', 'grades_unverified', 'str_present_unverified'):
            self.assertNotIn(excluded, codes)


class TestIdempotencyAndLifecycle(_Base):
    def test_sync_is_idempotent(self):
        sync_resolution_items(self.app)
        sync_resolution_items(self.app)
        # ic_missing + results_slip_missing + offer_letter_missing + income_earner_undeclared.
        self.assertEqual(self.app.resolution_items.filter(source='system').count(), 4)

    def test_auto_resolve_when_gap_clears(self):
        # Walk the income wizard (str/father + earner IC) → an income_proof_missing
        # gap appears until the STR is uploaded.
        self.profile.name = 'THENMOZHI A/P KUMARAN'
        self.profile.save()
        self.app.income_route = 'str'
        self.app.income_earner = 'father'
        self.app.save()
        ApplicantDocument.objects.create(
            application=self.app, doc_type='parent_ic',
            storage_path=f'{self.app.id}/parent_ic/x', vision_name='KUMARAN A/L KANNIAH',
            vision_run_at=timezone.now())
        codes = self._codes(sync_resolution_items(self.app))
        self.assertIn('income_proof_missing', codes)
        # Upload a verified STR doc → the income gap clears.
        _add_doc(self.app, 'str', name_match='found')
        sync_resolution_items(self.app)
        t = self.app.resolution_items.get(code='income_proof_missing')
        self.assertEqual(t.status, 'resolved')
        self.assertEqual(t.resolved_by, 'system')

    def test_no_renag_after_resolved_confirm(self):
        # A 'confirm' ticket whose underlying condition PERSISTS (here an NRIC mismatch —
        # the IC's number differs from the typed one) must not be re-created once the
        # student resolves it: confirm = acknowledge/explain, not fix-the-data.
        _add_ic(self.app, nric='000101-02-5709', name=self.profile.name)  # != profile.nric
        _add_doc(self.app, 'results_slip', student_verdict='ok', name_match='found')
        _add_doc(self.app, 'str', name_match='found')
        sync_resolution_items(self.app)
        t = self.app.resolution_items.get(code='nric_mismatch')
        resolve_item(t, text='The IC photo had glare; the number is correct', by='student')
        # The verdict still flags the mismatch, but sync must NOT re-create.
        sync_resolution_items(self.app)
        self.assertEqual(self.app.resolution_items.filter(code='nric_mismatch').count(), 1)
        self.assertEqual(self.app.resolution_items.get(code='nric_mismatch').status, 'resolved')


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestReNotifyOnNewSystemItem(_Base):
    """A new student-visible doc-request (a *_missing code in STUDENT_DOC_REQUEST_CODES) raised
    after the one-time notify must re-announce (clear query_raised_notified_at)."""
    def test_new_doc_request_clears_the_notify_stamp(self):
        self.app.query_raised_notified_at = timezone.now()
        self.app.save(update_fields=['query_raised_notified_at'])
        sync_resolution_items(self.app)      # creates ic_missing / results_slip_missing / … (doc)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.query_raised_notified_at)

    def test_no_new_item_leaves_the_stamp(self):
        sync_resolution_items(self.app)      # first pass creates the doc-requests
        self.app.query_raised_notified_at = timezone.now()
        self.app.save(update_fields=['query_raised_notified_at'])
        sync_resolution_items(self.app)      # nothing new created
        self.app.refresh_from_db()
        self.assertIsNotNone(self.app.query_raised_notified_at)


class TestAssignmentReadiness(_Base):
    def test_open_student_task_blocks_assign_until_lapse(self):
        # #3: assignment is blocked until ALL student tasks are done OR the 5-day SLA
        # from submit lapses — whichever comes first. Now covers doc-requests/officer
        # items, not just clarify queries.
        from datetime import timedelta
        from apps.scholarship.services import is_ready_for_assignment
        self.assertTrue(is_ready_for_assignment(self.app))  # no open tasks → ready
        add_officer_item(self.app, kind='doc', prompt='Upload current-sem results',
                         admin_email='a@e.com', doc_type='other')
        self.assertFalse(is_ready_for_assignment(self.app))  # open officer doc-request blocks
        self.app.profile_completed_at = timezone.now() - timedelta(days=6)
        self.app.save(update_fields=['profile_completed_at'])
        self.assertTrue(is_ready_for_assignment(self.app))  # 5-day SLA lapsed → ready anyway


class TestResolveAndOfficer(_Base):
    def test_resolve_item_records_response(self):
        items = sync_resolution_items(self.app)
        ic = next(i for i in items if i.code == 'ic_missing')
        resolve_item(ic, text='done', by='student')
        ic.refresh_from_db()
        self.assertEqual(ic.status, 'resolved')
        self.assertEqual(ic.resolution_text, 'done')
        self.assertEqual(ic.resolved_by, 'student')

    def test_add_officer_item(self):
        t = add_officer_item(self.app, kind='explanation',
                             prompt='Please explain the gap in your income.',
                             admin_email='reviewer@x.org')
        self.assertEqual(t.source, 'officer')
        self.assertEqual(t.code, 'officer_1')
        self.assertEqual(t.created_by, 'reviewer@x.org')
        # Officer items are returned in the open queue alongside system items.
        self.assertIn('officer_1', self._codes(sync_resolution_items(self.app)))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestStudentQueueViewGate(TestCase):
    """The STUDENT /scholarship/resolution-items endpoint must show NOTHING until the
    /application is submitted (consent) — even for tickets already in the DB. This is
    the regression test for the Deploy-3 miss (the engine was gated but the VIEW queried
    items directly). Either/or: form before submit, queries after."""
    URL = '/api/v1/scholarship/resolution-items/'

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(supabase_user_id='res-view-stu', nric='030303-14-1234',
                                    name='Stu')
        self.app = make_application('shortlisted', cohort=self.cohort, student=self.profile)
        # Two tickets already in the DB (as if generated prematurely under old behaviour).
        for code, fact in (('ic_missing', 'identity'), ('results_slip_missing', 'academic')):
            ResolutionItem.objects.create(application=self.app, source='system', code=code,
                                          fact=fact, kind='doc', status='open')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("res-view-stu")}')

    def test_no_queries_before_submission_even_with_existing_tickets(self):
        # profile_completed_at is None → the queue is hidden (form-only state).
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['open'], [])
        self.assertEqual(r.json()['resolved'], [])

    def test_system_verdict_items_not_shown_to_student(self):
        # The student's queue shows ONLY deliberately-raised items (officer/AI) —
        # never the system's own verdict gaps (those live on the officer cockpit, so a
        # mismatched upload can't spawn a duplicate system ticket beside the reviewer
        # task + Gopal's coach).
        self.app.profile_completed_at = timezone.now()
        self.app.status = 'profile_complete'
        self.app.save(update_fields=['profile_completed_at', 'status'])
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        codes = [i['code'] for i in r.json()['open']]
        self.assertNotIn('ic_missing', codes)
        self.assertNotIn('results_slip_missing', codes)
        # …but an officer-raised request DOES show.
        add_officer_item(self.app, kind='doc', prompt='Upload your IC',
                         admin_email='o@x', doc_type='ic')
        codes2 = [i['code'] for i in self.client.get(self.URL).json()['open']]
        self.assertIn('officer_1', codes2)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=_TEST_JWT_SECRET,
                   CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestCheck2QueriesInStudentQueue(TestCase):
    """Check 2 STEP 2: AI clarify queries surface in the student Action Centre;
    reviewer-only 'human' items never do; the student can answer a clarify by text."""
    URL = '/api/v1/scholarship/resolution-items/'

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(
            supabase_user_id='c2-stu', nric='030303-14-1234', name='Stu',
            household_income=1200, household_size=5)
        self.app = make_application(
            'profile_complete', cohort=self.cohort, student=self.profile,
            aspirations='I want to teach.', field_of_study='Education',
            siblings_in_tertiary=0,
            chosen_pathway='stpm', pathway_certainty='sure',  # STPM → transport asked
            # Household-income complete (S1) so the parent-income clarifies don't displace
            # the device/transport ones these tests assert on.
            father_occupation='gov', mother_occupation='homemaker')
        ApplicantDocument.objects.create(
            application=self.app, doc_type='salary_slip', household_member='father',
            storage_path='x/slip')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("c2-stu")}')

    def test_clarify_query_shows_but_human_hidden(self):
        ResolutionItem.objects.create(
            application=self.app, source='check2', code='human_award_sizing',
            fact='income', kind='human', status='open')
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        codes = {i['code'] for i in r.json()['open']}
        # device + transport clarify queries are generated; the human item is hidden.
        self.assertIn('transport_cost_unknown', codes)
        self.assertNotIn('human_award_sizing', codes)

    def test_student_can_answer_a_clarify(self):
        self.client.get(self.URL)  # generates the clarify queries
        item = self.app.resolution_items.get(code='transport_cost_unknown')
        r = self.client.post(f'{self.URL}{item.id}/resolve/', {'text': 'Bus, ~RM80/month.'},
                             format='json')
        self.assertEqual(r.status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        self.assertEqual(item.resolution_text, 'Bus, ~RM80/month.')
        self.assertEqual(item.resolved_by, 'student')

    def test_clarify_requires_text(self):
        self.client.get(self.URL)
        item = self.app.resolution_items.get(code='transport_cost_unknown')
        r = self.client.post(f'{self.URL}{item.id}/resolve/', {'text': ''}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_student_resolve_blocked_after_interview_concluded(self):
        """TD audit 2026-06-14 — the STUDENT-side querying lock (views.py). Once an interview
        is submitted the student can no longer answer/change a query (mirrors the officer-side
        lock, which had the only coverage). A regression dropping/inverting this guard would let
        a student keep editing answers after the officer concluded the interview."""
        from apps.scholarship.models import InterviewSession
        self.client.get(self.URL)  # generate the clarify queries
        item = self.app.resolution_items.get(code='transport_cost_unknown')
        InterviewSession.objects.create(application=self.app, status='submitted')
        r = self.client.post(f'{self.URL}{item.id}/resolve/', {'text': 'Bus, ~RM80/month.'},
                             format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('error'), 'querying_closed')
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')  # the answer was not recorded

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_clarify_hidden_from_student_when_flag_off(self):
        # Held: no clarify queries shown to the student, and none are even created.
        r = self.client.get(self.URL)
        self.assertEqual(r.status_code, 200)
        codes = {i['code'] for i in r.json()['open']}
        self.assertNotIn('transport_cost_unknown', codes)
        self.assertNotIn('sibling_level_unknown', codes)
        self.assertFalse(
            self.app.resolution_items.filter(source='check2', kind='clarify').exists())

    def test_missing_compulsory_doc_request_shows(self):
        # The app has no offer letter → the verdict raises offer_letter_missing; with Check 2
        # on, the "review assistant" surfaces it to the student as an Upload task.
        codes = {i['code'] for i in self.client.get(self.URL).json()['open']}
        self.assertIn('offer_letter_missing', codes)

    def test_unreadable_system_ticket_shows_for_reupload(self):
        # An unreadable doc the system genuinely couldn't read IS surfaced — the form-locked
        # student's only way to fix it is an Action Centre Upload task (with inline Gopal on
        # re-upload). Supersedes the old "stays hidden" rule. (Patch verdict-sync so the
        # manually-created ticket isn't reconciled away — we're testing the visibility filter.)
        from unittest.mock import patch
        ResolutionItem.objects.create(
            application=self.app, source='system', code='offer_unreadable',
            fact='pathway', kind='doc', doc_type='offer_letter', status='open')
        with patch('apps.scholarship.resolution.sync_resolution_items'):
            codes = {i['code'] for i in self.client.get(self.URL).json()['open']}
        self.assertIn('offer_unreadable', codes)

    def test_name_mismatch_system_ticket_stays_hidden(self):
        # The NAME-mismatch class is a verification judgement (often a romanisation false
        # positive) — reviewer-mediated, NOT an automatic student to-do.
        from unittest.mock import patch
        ResolutionItem.objects.create(
            application=self.app, source='system', code='offer_name_mismatch',
            fact='pathway', kind='doc', doc_type='offer_letter', status='open')
        with patch('apps.scholarship.resolution.sync_resolution_items'):
            codes = {i['code'] for i in self.client.get(self.URL).json()['open']}
        self.assertNotIn('offer_name_mismatch', codes)

    @override_settings(CHECK2_STUDENT_QUERIES_ENABLED=False)
    def test_doc_request_hidden_when_flag_off(self):
        codes = {i['code'] for i in self.client.get(self.URL).json()['open']}
        self.assertNotIn('offer_letter_missing', codes)


class TestStudentDocRequestCodes(TestCase):
    """The set the "review assistant" asks the student to upload = MISSING-compulsory docs
    AND the re-uploadable un-usable ones (unreadable / no-identity / stale STR). The
    NAME-MISMATCH doc class stays reviewer-mediated (a verification judgement, not a to-do)."""

    def test_missing_and_unreadable_in_stale_in(self):
        from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES
        for c in (  # missing
                  'birth_cert_missing', 'offer_letter_missing', 'earner_ic_missing',
                  'results_slip_missing', 'guardianship_letter_missing', 'ic_missing',
                  # un-usable but re-uploadable
                  'ic_unreadable', 'results_slip_unreadable', 'earner_ic_unreadable',
                  'offer_unreadable', 'offer_no_identity', 'str_not_current'):
            self.assertIn(c, STUDENT_DOC_REQUEST_CODES)
        # The name/recipient-mismatch class stays reviewer-mediated.
        for c in ('results_slip_name_mismatch', 'offer_name_mismatch'):
            self.assertNotIn(c, STUDENT_DOC_REQUEST_CODES)


class TestDocMatchVerdict(_Base):
    """The Action Centre's per-document accept/keep-open verdict (Phase 1). A CONFIRMED
    mismatch or an UNREADABLE scan keeps a task open; uncertain / soft are accepted (D1).
    Race fix (2026-06-12): a NOT-YET-SCANNED document returns 'pending' (hold the task),
    not 'ok' — so an unread upload can't greenlight a task before its scan finishes.
    Engines are patched — the reduction logic is what's tested."""

    def _doc(self, doc_type, **kw):
        return ApplicantDocument.objects.create(
            application=self.app, doc_type=doc_type, storage_path=f'{self.app.id}/{doc_type}/x', **kw)

    def test_results_slip_name_mismatch(self):
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'mismatch'}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_results_slip_grades_mismatch(self):
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'match', 'subjects': 'match', 'results': 'mismatch'}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_results_slip_unreadable(self):
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'unreadable'}):
            self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_results_slip_clean_ok(self):
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'match', 'subjects': 'match', 'results': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_results_slip_uncertain_is_accepted(self):
        # An uncertain grade goes to the reviewer — we accept the upload (D1).
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'match', 'subjects': 'match', 'results': 'uncertain'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_results_slip_subjects_unreadable(self):
        # A slip whose NAME reads but whose SUBJECT TABLE can't be read is still a
        # re-upload — previously this slipped through as 'ok' (only name was checked).
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'match', 'subjects': 'unreadable', 'results': 'unreadable'}):
            self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_results_slip_not_scanned_is_pending(self):
        # Extraction hasn't run yet → hold the task (don't greenlight an unread slip).
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'pending', 'subjects': 'pending', 'results': 'pending'}):
            self.assertEqual(doc_match_verdict(doc), 'pending')

    # V1 (#1) — guardianship_letter now field-extracts, so an unread/blank file is HELD,
    # not silently accepted (before wiring, ANY file resolved the officer's request).
    def test_guardianship_selfie_held_unreadable(self):
        doc = self._doc('guardianship_letter',
                        vision_fields={'fields': {}, 'student_verdict': 'wrong_doc'})
        self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_guardianship_not_scanned_is_pending(self):
        doc = self._doc('guardianship_letter',
                        vision_fields={'fields': {}, 'student_verdict': ''})
        self.assertEqual(doc_match_verdict(doc), 'pending')

    def test_guardianship_read_ok(self):
        # A read guardianship letter with no confirmed name-clash (no member IC on file to clash
        # against; ward left blank) accepts. A genuine wrong-person clash is covered by the
        # student_guardianship_check red branch above.
        doc = self._doc('guardianship_letter',
                        vision_fields={'fields': {'guardian_name': 'RAJ',
                                                  'doc_kind': 'authorisation_letter'},
                                       'student_verdict': 'ok'})
        self.assertEqual(doc_match_verdict(doc), 'ok')

    # V1 (#2) — income_support_doc: a blank/wrong image is HELD; a real read accepts.
    def test_income_support_doc_blank_held(self):
        doc = self._doc('income_support_doc',
                        vision_fields={'fields': {}, 'student_verdict': 'wrong_doc'})
        self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_income_support_doc_read_ok(self):
        doc = self._doc('income_support_doc',
                        vision_fields={'fields': {'name': 'ABU', 'amount': 'RM1,200'},
                                       'student_verdict': 'ok'})
        self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_results_slip_no_grades_to_compare_still_ok(self):
        # results=='pending' because the profile has NO grades to compare against — the
        # slip itself read fine (name+subjects), so we still accept (not a 'pending' hold).
        doc = self._doc('results_slip')
        with patch('apps.scholarship.academic_engine.student_slip_check',
                   return_value={'name': 'match', 'subjects': 'match', 'results': 'pending'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_str_rejected_is_mismatch(self):
        doc = self._doc('str')
        with patch('apps.scholarship.income_engine.student_str_check',
                   return_value={'name_status': 'match', 'nric_status': 'match', 'current_status': 'rejected'}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_str_current_ok(self):
        doc = self._doc('str')
        with patch('apps.scholarship.income_engine.student_str_check',
                   return_value={'name_status': 'match', 'nric_status': 'match', 'current_status': 'current'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_birth_certificate_mother_mismatch(self):
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.income_engine.student_bc_check',
                   return_value={'child_status': 'match', 'mother_status': 'mismatch', 'father_status': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_birth_certificate_clean_ok(self):
        # A READ BC (student_verdict='ok') whose rows all match → accept. V2 (#4): a BC that
        # didn't read (blank/errored) now holds instead — see the two tests below.
        doc = self._doc('birth_certificate', vision_fields={'fields': {'bc_child_name': 'X'}, 'student_verdict': 'ok'})
        with patch('apps.scholarship.income_engine.student_bc_check',
                   return_value={'child_status': 'match', 'mother_status': 'match', 'father_status': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_birth_certificate_errored_read_holds(self):
        # V2 (#4): a Gemini error → blank fields → must NOT fall through to 'ok' and resolve the
        # request unverified; it holds for re-upload.
        doc = self._doc('birth_certificate', vision_fields={'fields': {}, 'student_verdict': 'wrong_doc'})
        with patch('apps.scholarship.income_engine.student_bc_check',
                   return_value={'child_status': 'unreadable', 'mother_status': 'unreadable', 'father_status': 'unreadable'}):
            self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_birth_certificate_not_scanned_is_pending(self):
        doc = self._doc('birth_certificate', vision_fields={'fields': {}, 'student_verdict': ''})
        with patch('apps.scholarship.income_engine.student_bc_check',
                   return_value={'child_status': 'unknown', 'mother_status': 'unknown', 'father_status': 'unknown'}):
            self.assertEqual(doc_match_verdict(doc), 'pending')

    # V2 (#4): salary_slip / epf now HOLD an unread/errored read instead of resolving unverified.
    def test_salary_slip_errored_read_holds(self):
        doc = self._doc('salary_slip', vision_fields={'fields': {}, 'student_verdict': 'wrong_doc'})
        with patch('apps.scholarship.income_engine.student_income_proof_check',
                   return_value={'name_status': 'no_ref', 'nric_status': 'no_ref'}):
            self.assertEqual(doc_match_verdict(doc), 'unreadable')

    def test_salary_slip_not_scanned_is_pending(self):
        doc = self._doc('salary_slip', vision_fields={'fields': {}, 'student_verdict': ''})
        with patch('apps.scholarship.income_engine.student_income_proof_check',
                   return_value={'name_status': 'no_ref', 'nric_status': 'no_ref'}):
            self.assertEqual(doc_match_verdict(doc), 'pending')

    def test_salary_slip_read_ok(self):
        doc = self._doc('salary_slip', vision_fields={'fields': {'name': 'X'}, 'student_verdict': 'ok'})
        # The real check always returns the read name and IC; with neither the task holds (TD-1457).
        with patch('apps.scholarship.income_engine.student_income_proof_check',
                   return_value={'name': 'X', 'nric': '', 'name_status': 'match', 'nric_status': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    # V2 (#3): a NON-OFFICIAL offer must not resolve an official-offer request; 'unknown' defers.
    def test_offer_non_official_holds_mismatch(self):
        doc = self._doc('offer_letter',
                        vision_fields={'fields': {}, 'student_verdict': 'ok', 'authenticity': {'status': 'suspect'}})
        with patch('apps.scholarship.pathway_engine.student_offer_check',
                   return_value={'name': 'match', 'ic': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_offer_genuine_ok(self):
        doc = self._doc('offer_letter',
                        vision_fields={'fields': {}, 'student_verdict': 'ok', 'authenticity': {'status': 'genuine'}})
        with patch('apps.scholarship.pathway_engine.student_offer_check',
                   return_value={'name': 'match', 'ic': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_offer_unknown_genuineness_not_gated(self):
        # genuineness not scored yet (no authenticity) → defer to the reviewer, don't gate.
        doc = self._doc('offer_letter', vision_fields={'fields': {}, 'student_verdict': 'ok'})
        with patch('apps.scholarship.pathway_engine.student_offer_check',
                   return_value={'name': 'match', 'ic': 'match'}):
            self.assertEqual(doc_match_verdict(doc), 'ok')

    def test_parent_ic_name_mismatch(self):
        doc = self._doc('parent_ic', vision_run_at=timezone.now())
        with patch('apps.scholarship.income_engine.student_income_ic_check',
                   return_value={'name_status': 'mismatch', 'readable': True}):
            self.assertEqual(doc_match_verdict(doc), 'mismatch')

    def test_parent_ic_not_scanned_is_pending(self):
        # No vision_run_at → Cloud Vision hasn't read the IC yet → hold the task.
        doc = self._doc('parent_ic')   # vision_run_at unset
        with patch('apps.scholarship.income_engine.student_income_ic_check',
                   return_value={'name_status': 'pending', 'readable': False}):
            self.assertEqual(doc_match_verdict(doc), 'pending')

    def test_ic_not_scanned_is_pending(self):
        doc = self._doc('ic')   # vision_run_at unset
        self.assertEqual(doc_match_verdict(doc), 'pending')

    def test_utility_always_ok(self):
        self.assertEqual(doc_match_verdict(self._doc('water_bill')), 'ok')

    def test_unknown_doc_type_ok(self):
        self.assertEqual(doc_match_verdict(self._doc('photo')), 'ok')


class TestResolveDocItemsForUpload(_Base):
    """A clean upload resolves the matching OPEN doc task (the officer-doc bug fix);
    a mismatch leaves it open; it never touches other doc types or non-doc items."""

    def _doc(self, doc_type):
        return ApplicantDocument.objects.create(
            application=self.app, doc_type=doc_type, storage_path=f'{self.app.id}/{doc_type}/x')

    def test_clean_upload_resolves_officer_doc_item(self):
        item = add_officer_item(self.app, kind='doc', prompt='Upload your BC',
                                admin_email='o@x', doc_type='birth_certificate')
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'):
            self.assertEqual(resolve_doc_items_for_upload(self.app, doc), 'ok')
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        self.assertEqual(item.resolution_doc_id, doc.id)

    def test_mismatch_keeps_officer_doc_item_open(self):
        item = add_officer_item(self.app, kind='doc', prompt='Upload your BC',
                                admin_email='o@x', doc_type='birth_certificate')
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='mismatch'):
            self.assertEqual(resolve_doc_items_for_upload(self.app, doc), 'mismatch')
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')

    def test_pending_keeps_officer_doc_item_open(self):
        # The race fix: a not-yet-scanned upload must NOT close the task.
        item = add_officer_item(self.app, kind='doc', prompt='Upload your BC',
                                admin_email='o@x', doc_type='birth_certificate')
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='pending'):
            self.assertEqual(resolve_doc_items_for_upload(self.app, doc), 'pending')
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')

    def test_only_matching_doc_type_resolves(self):
        bc = add_officer_item(self.app, kind='doc', prompt='BC', admin_email='o@x',
                              doc_type='birth_certificate')
        slip = add_officer_item(self.app, kind='doc', prompt='Slip', admin_email='o@x',
                                doc_type='salary_slip')
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'):
            resolve_doc_items_for_upload(self.app, doc)
        bc.refresh_from_db(); slip.refresh_from_db()
        self.assertEqual(bc.status, 'resolved')
        self.assertEqual(slip.status, 'open')

    def test_does_not_touch_explanation_items(self):
        q = add_officer_item(self.app, kind='explanation', prompt='How do you travel?',
                             admin_email='o@x')
        doc = self._doc('birth_certificate')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'):
            resolve_doc_items_for_upload(self.app, doc)
        q.refresh_from_db()
        self.assertEqual(q.status, 'open')

    def test_member_aware_resolve_only_matching_member(self):
        # V2 (#4): a member-tagged request clears ONLY on an upload for THAT member — a mother's
        # payslip no longer resolves the father's request.
        father = add_officer_item(self.app, kind='doc', prompt='Father slip', admin_email='o@x',
                                  doc_type='salary_slip', household_member='father')
        mother = add_officer_item(self.app, kind='doc', prompt='Mother slip', admin_email='o@x',
                                  doc_type='salary_slip', household_member='mother')
        doc = ApplicantDocument.objects.create(application=self.app, doc_type='salary_slip',
                                               household_member='mother', storage_path='x/m')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'):
            resolve_doc_items_for_upload(self.app, doc)
        father.refresh_from_db(); mother.refresh_from_db()
        self.assertEqual(mother.status, 'resolved')
        self.assertEqual(father.status, 'open')

    def test_income_doc_stale_not_cleared_by_still_stale_slip(self):
        # V2 (#4): a re-uploaded but STILL-stale salary slip keeps income_doc_stale open.
        item = ResolutionItem.objects.create(application=self.app, source='check2',
                                             code='income_doc_stale', fact='income', kind='doc',
                                             doc_type='salary_slip')
        doc = ApplicantDocument.objects.create(application=self.app, doc_type='salary_slip',
                                               storage_path='x/s1')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'), \
             patch('apps.scholarship.income_engine.stale_income_proof', return_value=True):
            resolve_doc_items_for_upload(self.app, doc)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')

    def test_income_doc_stale_cleared_by_current_slip(self):
        item = ResolutionItem.objects.create(application=self.app, source='check2',
                                             code='income_doc_stale', fact='income', kind='doc',
                                             doc_type='salary_slip')
        doc = ApplicantDocument.objects.create(application=self.app, doc_type='salary_slip',
                                               storage_path='x/s2')
        with patch('apps.scholarship.resolution.doc_match_verdict', return_value='ok'), \
             patch('apps.scholarship.income_engine.stale_income_proof', return_value=False):
            resolve_doc_items_for_upload(self.app, doc)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')


class TestJudgeAnswerRelevance(TestCase):
    """Phase 2 engine: nudge only when totally off-topic; default to ACCEPT on any error."""

    def _judge(self, q, a):
        from apps.scholarship.help_engine import judge_answer_relevance
        return judge_answer_relevance(q, a)

    @patch('apps.scholarship.vision._call_gemini_json',
           return_value={'on_topic': False, 'nudge': 'The question is about travel.'})
    def test_off_topic(self, _m):
        v = self._judge('How do you travel to college?', 'I like nasi lemak')
        self.assertFalse(v['on_topic'])
        self.assertTrue(v['nudge'])

    @patch('apps.scholarship.vision._call_gemini_json', return_value={'on_topic': True})
    def test_on_topic(self, _m):
        self.assertTrue(self._judge('q', 'by bus, ~RM50')['on_topic'])

    @patch('apps.scholarship.vision._call_gemini_json', return_value={'_error': 'AI down'})
    def test_ai_error_defaults_to_accept(self, _m):
        self.assertTrue(self._judge('q', 'a')['on_topic'])

    @patch('apps.scholarship.vision._call_gemini_json')
    def test_blank_answer_accepts_without_calling_ai(self, m):
        self.assertTrue(self._judge('q', '   ')['on_topic'])
        m.assert_not_called()


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestAnswerRelevanceNudgeView(TestCase):
    """Phase 2 view: a typed answer is nudged (task kept open) ONLY when the relevance
    judge says off-topic AND the flag is on. Flag off → resolve, no AI call."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(
            supabase_user_id='rel-stu', nric='030303-14-1234', name='Stu')
        self.app = make_application('profile_complete', cohort=self.cohort,
                                    student=self.profile)
        self.item = add_officer_item(self.app, kind='explanation',
                                     prompt='How do you travel to college?', admin_email='o@x')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("rel-stu")}')

    def _post(self, text='whatever'):
        return self.client.post(
            f'/api/v1/scholarship/resolution-items/{self.item.id}/resolve/',
            {'text': text, 'question': 'How do you travel?'}, format='json')

    @override_settings(CHECK2_ANSWER_RELEVANCE_ENABLED=True)
    @patch('apps.scholarship.help_engine.judge_answer_relevance',
           return_value={'on_topic': False, 'nudge': 'The question is about your travel.'})
    def test_off_topic_kept_open_with_nudge(self, _m):
        r = self._post('I like cats')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['resolved'])
        self.assertIn('travel', r.json()['nudge'])
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'open')

    @override_settings(CHECK2_ANSWER_RELEVANCE_ENABLED=True)
    @patch('apps.scholarship.help_engine.judge_answer_relevance',
           return_value={'on_topic': True, 'nudge': ''})
    def test_on_topic_resolves(self, _m):
        self._post('by bus, about RM50 a month')
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'resolved')

    @override_settings(CHECK2_ANSWER_RELEVANCE_ENABLED=False)
    @patch('apps.scholarship.help_engine.judge_answer_relevance')
    def test_flag_off_resolves_without_ai(self, m):
        self._post('anything at all')
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'resolved')
        m.assert_not_called()


class TestStrNotCurrentReupload(_Base):
    """Action-Centre strictness (Cikgu Guna): the 'confirm your STR is approved AND being paid' ask
    is criterion-aware. A re-uploaded but STILL not-current STR (dateless 'unconfirmed') scans 'ok'
    (fine for SUBMISSION — the gate stays lenient) but must NOT resolve the request — it stays open
    and the upload returns 'insufficient' so the coach fires. A CURRENT (dated/paid) STR resolves it."""

    def _str_route(self):
        self.app.income_route, self.app.income_earner = 'str', 'father'
        self.app.save(update_fields=['income_route', 'income_earner'])

    def _str_doc(self, *, status='Lulus', year='', amount=''):
        return ApplicantDocument.objects.create(
            application=self.app, doc_type='str', household_member='father',
            storage_path=f'{self.app.id}/str/x',
            vision_fields={'fields': {'recipient_name': 'RAJAKUMARI', 'status': status,
                                      'year': year, 'amount': amount},
                           'authenticity': {'status': 'genuine'}},
            vision_run_at=timezone.now())

    def _open_task(self):
        return ResolutionItem.objects.create(
            application=self.app, source='system', code='str_not_current',
            fact='income', kind='doc', doc_type='str', status='open')

    def test_dateless_reupload_keeps_task_open_and_coaches(self):
        self._str_route()
        task = self._open_task()
        doc = self._str_doc(status='Lulus', year='')          # approved, NO payment date → unconfirmed
        verdict = resolve_doc_items_for_upload(self.app, doc)
        task.refresh_from_db()
        self.assertEqual(task.status, 'open')                 # not silenced
        self.assertEqual(verdict, 'insufficient')             # → the FE surfaces the coach's detail advice

    def test_current_str_resolves_the_task(self):
        self._str_route()
        task = self._open_task()
        ApplicantDocument.objects.create(   # TD-409: only an STR a household card matched closes a request
            application=self.app, doc_type='parent_ic', household_member='father',
            storage_path=f'{self.app.id}/parent_ic/x', vision_name='RAJAKUMARI', vision_run_at=timezone.now())
        doc = self._str_doc(status='Lulus', year='2026', amount='RM650')   # dated/paid → current
        verdict = resolve_doc_items_for_upload(self.app, doc)
        task.refresh_from_db()
        self.assertEqual(task.status, 'resolved')
        self.assertEqual(verdict, 'ok')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestOneTapPathwayConfirmFromAStalePage(TestCase):
    """Item 7: the pathway one-tap confirms send the details their page SHOWED; an open ask follows
    the live verdict, so details that moved since the page loaded are refused (409 params_changed)
    and nothing changes. No `shown` (an old cached bundle) is accepted as before."""

    SWITCH = {'programme': 'Program Ijazah Sarjana Muda Perguruan', 'institution': 'IPG Kampus Contoh',
              'declared_pathway': 'stpm', 'offer_pathway': 'pismp', 'bidang': 'BAHASA TAMIL',
              'course_id': 'PISMP-T01', 'course_name': 'Bahasa Tamil Pendidikan Rendah (SJKT)',
              'aliran': 'sjkt'}

    def setUp(self):
        self.student = make_student(supabase_user_id='stale-page-stu')
        self.app = make_application('profile_complete', student=self.student)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("stale-page-stu")}')

    def _item(self, code, params):
        return ResolutionItem.objects.create(application=self.app, source='check2', code=code,
                                             fact='pathway', kind='confirm', params=params)

    def _post(self, item, **body):
        return self.client.post(f'/api/v1/scholarship/resolution-items/{item.id}/resolve/',
                                {'text': 'confirmed', **body}, format='json')

    def test_a_type_switch_whose_course_moved_is_refused(self):
        item = self._item('pathway_type_switch', self.SWITCH)
        stale = {**self.SWITCH, 'course_name': 'Pendidikan Awal Kanak-kanak'}
        r = self._post(item, shown=stale)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json(), {'error': 'params_changed', 'code': 'params_changed',
                                    'params': self.SWITCH})
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('open', ''))
        self.app.refresh_from_db()
        self.assertIsNone(self.app.pathway_confirmed_at)

    def test_a_type_switch_the_page_showed_resolves(self):
        item = self._item('pathway_type_switch', {**self.SWITCH, 'aliran_hint': 'sjkt'})
        self.assertEqual(self._post(item, shown=dict(self.SWITCH)).status_code, 200)
        item.refresh_from_db()
        self.assertEqual((item.status, item.resolved_by), ('resolved', 'student'))

    def test_a_pathway_confirm_whose_offer_moved_is_refused(self):
        params = {'programme': 'Diploma Kejuruteraan', 'institution': 'Politeknik Contoh',
                  'declared_programme': 'Asasi Sains', 'declared_institution': 'Kolej Contoh'}
        item = self._item('pathway_confirm', params)
        r = self._post(item, shown={**params, 'institution': 'Politeknik Lama'})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['params'], params)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')

    def test_a_missing_key_on_both_sides_is_the_same(self):
        params = {'programme': 'Diploma Kejuruteraan', 'institution': 'Politeknik Contoh',
                  'declared_programme': '', 'declared_institution': ''}
        item = self._item('pathway_confirm', params)
        shown = {'programme': 'Diploma Kejuruteraan', 'institution': 'Politeknik Contoh'}
        self.assertEqual(self._post(item, shown=shown).status_code, 200)

    def test_no_shown_is_accepted_as_before(self):
        item = self._item('pathway_type_switch', self.SWITCH)
        self.assertEqual(self._post(item).status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')


class TestShownParamsCompare(TestCase):
    """The compare behind item 7: only the keys a one-tap card is built from, normalised alike."""

    def _changed(self, code, params, shown):
        from apps.scholarship.check2_confirms import shown_params_changed
        return shown_params_changed(ResolutionItem(code=code, params=params), shown)

    def test_numbers_and_text_compare_alike(self):
        for shown in ({'described': 5, 'size': 2}, {'described': '5', 'size': '2'},
                      {'described': 5.0, 'size': ' 2'}):
            with self.subTest(shown=shown):
                self.assertFalse(self._changed('household_size_confirm',
                                               {'described': 5, 'size': 2}, shown))
        self.assertTrue(self._changed('household_size_confirm', {'described': 5, 'size': 2},
                                      {'described': 6, 'size': 2}))

    def test_another_code_never_counts_as_changed(self):
        for code in ('pathway_undeclared', 'transport_cost_unknown'):
            with self.subTest(code=code):
                self.assertFalse(self._changed(code, {'programme': 'A'}, {'programme': 'B'}))

    def test_a_shown_that_is_not_an_object_reads_as_empty(self):
        self.assertTrue(self._changed('household_size_confirm', {'described': 5, 'size': 2}, 'x'))


class TestNumbersChangedOnAStudentHouseholdAnswer(TestCase):
    """Item 9: the officer's answered list keeps a student's household-size answer; the item says
    (numbers_changed) when the numbers she confirmed are no longer today's, so the panel shows a
    grey note and no tick. Every other item, and an open or officer-closed one, says False."""

    def setUp(self):
        from apps.scholarship.check2_queries import _sync_household_size_confirm
        student = make_student(household_income=2000, household_size=2, receives_str=False,
                               receives_jkm=False)
        self.app = make_application('profile_complete', student=student, father_occupation='driver',
                                    mother_occupation='homemaker', siblings_in_school=2,
                                    siblings_in_tertiary=0, other_family_members=[])  # 5 > 2
        self.sync = lambda may_ask=False: _sync_household_size_confirm(
            self.app, {r.code: r for r in self.app.resolution_items.filter(source='check2')},
            timezone.now(), may_ask=may_ask)
        self.sync(may_ask=True)                             # raise the ask
        self.item = self.app.resolution_items.get(code='household_size_confirm')

    def _flag(self):
        from apps.scholarship.serializers import ResolutionItemSerializer
        self.item.refresh_from_db()
        return ResolutionItemSerializer(self.item).data['numbers_changed']

    def _grow(self):
        self.app.siblings_in_school = 3                     # described 6, size 2
        self.app.save(update_fields=['siblings_in_school'])

    def test_an_open_ask_is_not_flagged(self):
        self.assertFalse(self._flag())

    def test_a_student_answer_on_todays_numbers_is_not_flagged(self):
        resolve_item(self.item, text='confirmed', by='student')
        self.assertFalse(self._flag())

    def test_a_student_answer_on_old_numbers_is_flagged(self):
        resolve_item(self.item, text='confirmed', by='student')
        self._grow()
        self.sync()                                         # past asking: the answer stays as it is
        self.assertEqual((self.item.status, self.item.resolved_by), ('resolved', 'student'))
        self.assertTrue(self._flag())

    def test_an_officer_closed_ask_is_not_flagged(self):
        self.item.status, self.item.resolved_by = 'resolved', 'officer@example.org'
        self.item.save(update_fields=['status', 'resolved_by'])
        self._grow()
        self.assertFalse(self._flag())

    def test_another_code_is_not_flagged(self):
        other = ResolutionItem.objects.create(application=self.app, source='check2', code='pathway_confirm',
                                              fact='pathway', kind='confirm', status='resolved',
                                              resolved_by='student', params={})
        from apps.scholarship.serializers import ResolutionItemSerializer
        self.assertFalse(ResolutionItemSerializer(other).data['numbers_changed'])

    def test_the_officer_detail_serves_the_flag(self):
        from apps.scholarship.serializers_admin.detail_blocks import ServesTheDetailBlocks
        from apps.scholarship.models import ScholarshipApplication
        resolve_item(self.item, text='confirmed', by='student')
        self._grow()
        # Past the Completed stage: the cockpit's own sync may not re-ask, so the answer stays.
        # (At the Completed stage it re-opens the ask on the new numbers instead: no flag needed.)
        self.app.status = 'interviewed'
        self.app.save(update_fields=['status'])
        app = ScholarshipApplication.objects.get(pk=self.app.pk)
        items = ServesTheDetailBlocks().get_resolution_items(app)
        self.assertEqual([(i['code'], i['numbers_changed']) for i in items
                          if i['code'] == 'household_size_confirm'], [('household_size_confirm', True)])
