"""TD-NEW-grant-button-closed-case (owner freeze exception, 12 Dec 2026): "Allow more uploads" for the reviewer
on the cases assigned to them, and the row only where a grant is possible.

The owner's words: "Add reviewer, park it under the permission" and "no use showing them only to deny later".
So `manage_gates.may_call_grant_uploads` (the door's 403) adds a holder of "Review assigned students"
(`review`) on an OPEN case ASSIGNED to them in their own organisation; `may_grant_uploads` (the served
`can_grant_uploads`) is that AND a case not closed; the door's GET serves each slot's `grant_open` and
`can_grant`. The POST keeps every refusal (`case_closed`, `documents_locked`, `grant_cap_reached`) in the same order.
"""
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import document_replace
from apps.scholarship.document_replace import GRANT_MAX_TOTAL
from apps.scholarship.models import (
    ApplicantDocument, DocumentSlotGrant, DocumentSlotReplaces, InterviewSession, ResolutionItem,
    ScholarshipApplication,
)
from apps.scholarship.results_review import SLIP_REQUEST_CODE
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)
from apps.scholarship.views_admin.base import served_write_flags
from apps.scholarship.views_admin.manage_gates import may_call_grant_uploads, may_grant_uploads

APPS = '/api/v1/admin/scholarship/applications/'
REASON = 'The payslip is cut off at the bottom.'
SLIP = {'doc_type': 'salary_slip', 'household_member': 'father', 'request_code': ''}


def _url(app):
    return f'{APPS}{app.id}/documents/allow-more/'


def _stored(app, doc_type='salary_slip', member='father'):
    """A stored copy, so the case has the slot (`SlotBook.slot_keys`)."""
    ApplicantDocument.objects.create(application=app, doc_type=doc_type, household_member=member,
                                     storage_path='first')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = make_org()
        cls.org = org
        cls.cohort = make_cohort(owning_organisation=org)
        cls.reviewer = make_admin('reviewer', owning_org=org)
        cls.other_reviewer = make_admin('reviewer', owning_org=org)
        cls.manager = make_admin('org_admin', owning_org=org)
        cls.super = make_admin('admin', super_admin=True)

    def case(self, stage='interviewing', reviewer=None, **kw):
        return make_application(stage, cohort=self.cohort, reviewer=reviewer or self.reviewer, **kw)

    def grant(self, app, who, extra=1):
        return authed_client(who).post(_url(app), {**SLIP, 'extra': extra, 'reason': REASON}, format='json')

    def flag(self, app, who):
        resp = authed_client(who).get(f'{APPS}{app.id}/')
        self.assertEqual(resp.status_code, 200, resp.content[:200])
        return resp.json()['can_grant_uploads']


class TestTheAssignedReviewer(_Base):
    def test_the_reviewer_grants_on_their_assigned_open_case_and_is_served_the_flag(self):
        app = self.case()
        self.assertIs(self.flag(app, self.reviewer), True)
        resp = self.grant(app, self.reviewer, 2)
        self.assertEqual((resp.status_code, resp.json()['granted']), (200, 2), resp.content)
        row = DocumentSlotGrant.objects.get(application=app)
        self.assertEqual((row.granted_by_id, row.extra), (self.reviewer.id, 2))
        self.assertEqual(authed_client(self.reviewer).get(_url(app)).status_code, 200)

    def test_a_case_assigned_to_someone_else_is_refused_and_not_served(self):
        app = self.case(reviewer=self.other_reviewer)
        self.assertEqual(self.grant(app, self.reviewer).status_code, 403)
        self.assertEqual(authed_client(self.reviewer).get(_url(app)).status_code, 403)
        self.assertFalse(may_grant_uploads(self.reviewer, app))
        self.assertIs(self.flag(app, self.other_reviewer), True)

    def test_a_reassigned_case_drops_the_old_reviewer_at_once(self):
        app = self.case()
        self.assertEqual(self.grant(app, self.reviewer).status_code, 200)
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=self.other_reviewer)
        self.assertIn(self.grant(app, self.reviewer).status_code, (403, 404))
        app.refresh_from_db()
        self.assertFalse(served_write_flags(self.reviewer, app)['can_grant_uploads'])
        self.assertEqual(self.grant(app, self.other_reviewer).status_code, 200)

    def test_a_reassigned_case_drops_an_old_reviewer_who_can_still_read_it(self):
        # Review round 1: with `see_all` the old reviewer still READS the case after the move, so the fence
        # (`_scoped_application`) lets them in; only the assignment check (`may_call_grant_uploads`) refuses.
        reader = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all'])
        app = self.case(reviewer=reader)
        self.assertEqual(self.grant(app, reader).status_code, 200)
        self.assertTrue(self.flag(app, reader))
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=self.other_reviewer)
        self.assertEqual(self.grant(app, reader).status_code, 403)
        self.assertIs(self.flag(app, reader), False)

    def test_the_key_is_what_counts_not_the_role_label(self):
        # an assigned reviewer whose "Review assigned students" is switched off grants nothing
        no_key = make_admin('reviewer', owning_org=self.org, permissions=['see_all'])
        app = self.case(reviewer=no_key)
        self.assertFalse(may_call_grant_uploads(no_key, app))
        self.assertEqual(self.grant(app, no_key).status_code, 403)

    def test_past_the_award_the_reviewers_link_is_severed(self):
        app = self.case('active')
        self.assertFalse(may_call_grant_uploads(self.reviewer, app))
        self.assertEqual(self.grant(app, self.reviewer).status_code, 403)

    def test_another_organisations_case_is_hidden_even_when_assigned(self):
        other_cohort = make_cohort(owning_organisation=make_org())
        app = make_application('interviewing', cohort=other_cohort, reviewer=self.reviewer)
        self.assertEqual(self.grant(app, self.reviewer).status_code, 404)
        self.assertEqual(authed_client(self.reviewer).get(_url(app)).status_code, 404)
        self.assertFalse(may_grant_uploads(self.reviewer, app))


class TestNobodyElseGainsIt(_Base):
    def test_qc_without_review_or_manage_is_refused(self):
        qc = make_admin('admin', owning_org=self.org, permissions=['see_all', 'qc'])
        for app in (self.case(), self.case(reviewer=self.reviewer)):
            ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=qc)   # even assigned
            app.refresh_from_db()
            self.assertFalse(may_call_grant_uploads(qc, app))
            self.assertEqual(self.grant(app, qc).status_code, 403)
            self.assertIs(self.flag(app, qc), False)

    def test_a_qc_holder_with_review_on_an_unassigned_case_is_refused(self):
        qc_reviewer = make_admin('reviewer', owning_org=self.org, permissions=['review', 'qc'])
        app = self.case()
        self.assertEqual(self.grant(app, qc_reviewer).status_code, 403)
        self.assertIs(self.flag(app, qc_reviewer), False)

    def test_a_mentor_gets_nothing(self):
        mentor = make_admin(PartnerAdmin.MENTOR_ROLE, owning_org=self.org)
        app = self.case()
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=mentor)
        app.refresh_from_db()
        self.assertFalse(may_grant_uploads(mentor, app))
        self.assertIn(self.grant(app, mentor).status_code, (403, 404))


class TestAClosedCaseServesNothing(_Base):
    def test_a_rejected_or_ended_case_serves_the_flag_to_nobody_and_the_post_is_still_case_closed(self):
        for stage, kw in (('rejected', {}), ('closed', {}), ('expired', {}), ('shortlisted', {'status': 'withdrawn'})):
            with self.subTest(stage=stage, **kw):
                app = self.case(stage, **kw)
                _stored(app)
                for who in (self.super, self.manager, self.reviewer):
                    self.assertIs(served_write_flags(who, app)['can_grant_uploads'], False, who.role)
                self.assertIs(self.flag(app, self.super), False)
                for who in (self.super, self.manager):
                    resp = self.grant(app, who)
                    self.assertEqual((resp.status_code, resp.json()['code']), (409, 'case_closed'))
                # the reviewer's link ended with the case (PRE_AWARD_END): the caller rule refuses first
                self.assertEqual(self.grant(app, self.reviewer).status_code, 403)
                slots = authed_client(self.super).get(_url(app)).json()['slots']
                self.assertTrue(slots)
                self.assertTrue(all(s['grant_open'] is False and s['can_grant'] is False for s in slots), slots)

    def test_a_reopened_rejected_case_is_open_again_for_its_reviewer(self):
        app = self.case('rejected', decision_reopened_at=timezone.now())
        self.assertIs(self.flag(app, self.reviewer), True)
        self.assertEqual(self.grant(app, self.reviewer).status_code, 200)


class TestEachSlotSaysWhetherAGrantIsPossible(_Base):
    def slots(self, app, who=None):
        return {s['doc_type']: s for s in authed_client(who or self.reviewer).get(_url(app)).json()['slots']}

    def test_an_open_case_serves_its_slots_as_grantable(self):
        app = self.case()
        self.assertEqual(self.grant(app, self.manager).status_code, 200)   # the slot now exists
        self.assertIs(self.slots(app)['salary_slip']['can_grant'], True)

    def test_awaiting_qc_serves_the_slot_as_not_grantable_and_the_post_is_still_documents_locked(self):
        app = self.case('awaiting_qc', outcome='recommend')
        _stored(app)
        self.assertEqual(self.grant(app, self.manager).json()['code'], 'documents_locked')
        self.assertEqual(self.grant(app, self.reviewer).json()['code'], 'documents_locked')
        slots = self.slots(app, self.manager)
        self.assertTrue(slots, 'the case has slots to show')
        self.assertTrue(all(s['grant_open'] is False and s['can_grant'] is False for s in slots.values()), slots)

    def test_a_submitted_interview_locks_but_a_type_the_case_still_asks_for_stays_grantable(self):
        app = self.case('interviewing')
        self.grant(app, self.manager)
        InterviewSession.objects.create(application=app, status='submitted')
        self.assertIs(self.slots(app)['salary_slip']['can_grant'], False)
        funded = self.case('active')
        _stored(funded)
        self.assertEqual(self.grant(funded, self.manager, 1).status_code, 409)   # salary slip: locked
        resp = authed_client(self.manager).post(_url(funded), {'doc_type': 'bank_statement', 'household_member': '',
                                                               'request_code': '', 'extra': 1, 'reason': REASON},
                                                format='json')
        self.assertEqual(resp.status_code, 200, resp.content)
        got = self.slots(funded, self.manager)
        self.assertIs(got['bank_statement']['can_grant'], True)
        self.assertIs(got['salary_slip']['can_grant'], False)

    def test_show_it_where_it_works_higher_results_at_awaiting_qc_stays_grantable(self):
        # Owner ruling (12 Dec 2026, review round 1 finding 1): "show it where it works". At Awaiting QC (status
        # `interviewed`) the higher-results asks stay open (`higher_owed.LATE_ASK_STATUSES`), so that slot serves
        # `grant_open` True while the other slots serve False.
        app = self.case('awaiting_qc', outcome='recommend')
        self.assertEqual(app.status, 'interviewed')
        _stored(app)
        _stored(app, 'higher_results', '')
        slots = self.slots(app, self.manager)
        self.assertIs(slots['higher_results']['grant_open'], True)
        self.assertIs(slots['salary_slip']['grant_open'], False)


class TestARequestSlotIsServedByThePostsOwnRule(_Base):
    """TD-1315 review H1 + M1: a slot's `grant_open` asks the POST's own request-code rule
    (`document_replace.request_code_ok`), and each request slot serves its own officer words (`prompt`)."""

    def slots(self, app):
        return {(s['doc_type'], s['request_code']): s
                for s in authed_client(self.manager).get(_url(app)).json()['slots']}

    def request(self, app, code, prompt, status='open'):
        ResolutionItem.objects.create(application=app, code=code, doc_type='salary_slip', kind='doc',
                                      source='officer', status=status, prompt=prompt,
                                      resolved_by=self.manager.email if status == 'resolved' else '',
                                      params={'household_member': 'father'})
        ApplicantDocument.objects.create(application=app, doc_type='salary_slip', household_member='father',
                                         request_code=code, storage_path=f'{code}-copy')
        DocumentSlotReplaces.objects.create(application=app, doc_type='salary_slip', household_member='father',
                                            request_code=code, uploads=4, last_upload_at=timezone.now())

    def test_a_funded_students_in_programme_slips_are_never_served_open(self):
        app = self.case('maintenance')
        for _ in range(4):
            ApplicantDocument.objects.create(application=app, doc_type='semester_result',
                                             request_code=SLIP_REQUEST_CODE, storage_path='slip')
        slot = self.slots(app)[('semester_result', SLIP_REQUEST_CODE)]
        self.assertEqual((slot['uploads'], slot['grant_open'], slot['can_grant'], slot['prompt']),
                         (4, False, False, ''))
        resp = authed_client(self.manager).post(_url(app), {'doc_type': 'semester_result', 'household_member': '',
                                                            'request_code': SLIP_REQUEST_CODE, 'extra': 1,
                                                            'reason': REASON}, format='json')
        self.assertEqual((resp.status_code, resp.json()['code']), (400, 'bad_slot'))

    def test_a_grantable_officer_request_slot_still_serves_open_with_its_words(self):
        app = self.case()
        self.request(app, 'officer_1', 'The March payslip, please.')
        slot = self.slots(app)[('salary_slip', 'officer_1')]
        self.assertEqual((slot['allowed_left'], slot['grant_open'], slot['can_grant'], slot['prompt']),
                         (0, True, True, 'The March payslip, please.'))
        resp = authed_client(self.manager).post(_url(app), {**SLIP, 'request_code': 'officer_1', 'extra': 1,
                                                            'reason': REASON}, format='json')
        self.assertEqual(resp.status_code, 200, resp.content)

    def test_two_accepted_requests_of_one_paper_serve_their_own_words_in_a_fixed_query_count(self):
        app = self.case()
        self.request(app, 'officer_1', 'The March payslip, please.', 'resolved')
        self.request(app, 'officer_2', 'The April payslip, please.', 'resolved')
        with CaptureQueriesContext(connection) as two:
            served = document_replace.slot_overview(app)
        self.assertEqual({s['request_code']: (s['prompt'], s['grant_open']) for s in served},
                         {'officer_1': ('The March payslip, please.', True),
                          'officer_2': ('The April payslip, please.', True)})
        self.request(app, 'officer_3', 'The May payslip, please.', 'resolved')
        with CaptureQueriesContext(connection) as three:
            self.assertEqual(len(document_replace.slot_overview(app)), 3)
        # one query reads every officer request: a third request slot adds none
        self.assertEqual(len(three.captured_queries), len(two.captured_queries))


class TestTheCapIsShared(_Base):
    def test_a_manager_four_and_a_reviewer_four_make_eight_then_both_are_refused(self):
        app = self.case()
        self.assertEqual(self.grant(app, self.manager, 4).json()['granted'], 4)
        self.assertEqual(self.grant(app, self.reviewer, 4).json()['granted'], GRANT_MAX_TOTAL)
        for who in (self.manager, self.reviewer):
            resp = self.grant(app, who, 1)
            self.assertEqual((resp.status_code, resp.json()['code'], resp.json()['left']),
                             (409, 'grant_cap_reached', 0))
        slot = authed_client(self.reviewer).get(_url(app)).json()['slots'][0]
        self.assertEqual((slot['granted'], slot['grant_open'], slot['can_grant']), (GRANT_MAX_TOTAL, True, False))
        self.assertEqual(DocumentSlotGrant.objects.filter(application=app).count(), 2)
