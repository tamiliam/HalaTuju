"""The cool-off rule: only optional uploads skip the wait (owner's ruling, 15 Dec 2026).

Owner: "If we are going to make a distinction, it should be based on a principle and not ad hoc.
One option would be all optional uploads need not wait." Then, choosing option A: "a".

* an optional upload (a Check 2 document ask the approved tier table marks Useful) never makes a
  submitted case wait before it is ready for a reviewer;
* every question waits; every upload a reviewer asks for waits, even a bill; every other upload the
  student is asked for waits (Important Check 2 asks and the system document requests she sees);
* system tickets she never sees (``*_not_genuine``, ``*_name_mismatch``, confirms) and staff-only
  'human' items do not hold (lead's ruling 1);
* a system ticket flagged ``needs_officer_eye`` (failed K times; only our team can act) does not hold;
  officer and Check 2 items still hold when flagged (lead's ruling, 15 Dec 2026, after review round 1);
* the 5-day floor stays for every case;
* an assigned case is not affected (lead's ruling 2);
* the per-row form and the queryset form agree on every case.
Made-up data only.
"""
import datetime

from django.test import TestCase
from django.utils import timezone

from apps.scholarship.check2_specs import DOC_TIERS
from apps.scholarship.models import ResolutionItem, ScholarshipApplication
from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES
from apps.scholarship.services import AssignmentError, assign_reviewer
from apps.scholarship.services import queries_sla
from apps.scholarship.services.queries_sla import (
    assignable_now, is_ready_for_assignment, ready_to_assign, with_open_student_tasks,
)
from apps.scholarship.tests.factories import make_admin, make_application

#: The 12 Useful codes of the approved tier table (docs/plans/income/income_s2_tier_table.md).
USEFUL_CODES = {
    'income_doc_stale', 'father_epf_missing', 'mother_epf_missing', 'guardian_epf_missing',
    'brother_epf_missing', 'sister_epf_missing', 'unemployment_epf_missing', 'epf_statement_missing',
    'school_leaving_cert_missing', 'water_bill_recheck', 'electricity_bill_recheck', 'utility_bill_missing',
}

# (label, source, code, kind, doc_type, holds)
CASES = [
    ('useful check2 EPF ask', 'check2', 'father_epf_missing', 'doc', 'epf', False),
    ('useful check2 bill ask', 'check2', 'electricity_bill_recheck', 'doc', 'electricity_bill', False),
    ('useful check2 utility ask', 'check2', 'utility_bill_missing', 'doc', 'electricity_bill', False),
    ('important check2 doc ask', 'check2', 'father_income_proof_missing', 'doc', 'payslip', True),
    ('recent letter ask', 'check2', 'recent_letter_needed', 'doc', 'offer_letter', True),
    ('check2 question', 'check2', 'utility_address_mismatch', 'clarify', '', True),
    ('check2 confirm', 'check2', 'pathway_confirm', 'confirm', '', True),
    ('check2 human item', 'check2', 'father_income_proof_missing', 'human', '', False),
    ("reviewer's EPF request", 'officer', 'officer_doc_1', 'doc', 'epf', True),
    ("reviewer's bill request", 'officer', 'electricity_bill_recheck', 'doc', 'electricity_bill', True),
    ("reviewer's question", 'officer', 'officer_1', 'clarify', '', True),
    ('system birth_cert_missing', 'system', 'birth_cert_missing', 'doc', 'birth_certificate', True),
    ('system str_not_current', 'system', 'str_not_current', 'doc', 'str', True),
    ('system birth_cert_not_genuine', 'system', 'birth_cert_not_genuine', 'doc', 'birth_certificate', False),
    ('system offer_name_mismatch', 'system', 'offer_name_mismatch', 'doc', 'offer_letter', False),
    ('system nric_mismatch confirm', 'system', 'nric_mismatch', 'confirm', '', False),
]


def _submitted(hours_ago=1, **kw):
    app = make_application('profile_complete', **kw)
    ScholarshipApplication.objects.filter(pk=app.pk).update(
        profile_completed_at=timezone.now() - datetime.timedelta(hours=hours_ago))
    app.refresh_from_db()
    return app


def _item(app, source, code, kind='doc', doc_type='', status='open'):
    return ResolutionItem.objects.create(application=app, source=source, code=code, kind=kind,
                                         doc_type=doc_type, fact='other', status=status, params={})


def _both(app, now=None):
    """(per-row answer, list-annotated per-row answer, queryset answer) for one case."""
    qs = ScholarshipApplication.objects.filter(pk=app.pk)
    annotated = with_open_student_tasks(qs).get()
    return (is_ready_for_assignment(app, now), is_ready_for_assignment(annotated, now),
            ready_to_assign(qs, now).exists())


class TestTheOptionalSet(TestCase):
    def test_the_optional_set_is_the_twelve_useful_codes(self):
        self.assertEqual(set(queries_sla._OPTIONAL_UPLOAD_CODES), USEFUL_CODES)
        self.assertEqual({c for c, t in DOC_TIERS.items() if t == 'useful'}, USEFUL_CODES)

    def test_the_system_codes_used_here_are_classed_as_the_test_assumes(self):
        self.assertIn('birth_cert_missing', STUDENT_DOC_REQUEST_CODES)
        self.assertIn('str_not_current', STUDENT_DOC_REQUEST_CODES)
        self.assertNotIn('birth_cert_not_genuine', STUDENT_DOC_REQUEST_CODES)
        self.assertNotIn('offer_name_mismatch', STUDENT_DOC_REQUEST_CODES)
        self.assertNotIn('nric_mismatch', STUDENT_DOC_REQUEST_CODES)


class TestWhatHoldsInsideTheWindow(TestCase):
    """One open item on a case submitted an hour ago (well inside its 5 days)."""

    def test_each_case(self):
        for label, source, code, kind, doc_type, holds in CASES:
            with self.subTest(label):
                app = _submitted()
                _item(app, source, code, kind, doc_type)
                self.assertEqual(_both(app), (not holds,) * 3, label)

    def test_every_useful_check2_ask_alone_leaves_the_case_ready(self):
        for code in sorted(USEFUL_CODES):
            with self.subTest(code):
                app = _submitted()
                _item(app, 'check2', code, 'doc', 'epf')
                self.assertEqual(_both(app), (True, True, True))

    def test_a_useful_ask_beside_a_holding_item_still_holds(self):
        app = _submitted()
        _item(app, 'check2', 'water_bill_recheck', 'doc', 'water_bill')
        _item(app, 'system', 'birth_cert_missing', 'doc', 'birth_certificate')
        self.assertEqual(_both(app), (False, False, False))

    def test_a_closed_item_never_holds(self):
        app = _submitted()
        _item(app, 'officer', 'officer_1', 'clarify', status='resolved')
        _item(app, 'system', 'birth_cert_missing', 'doc', 'birth_certificate', status='resolved')
        self.assertEqual(_both(app), (True, True, True))

    def test_no_item_at_all_is_ready(self):
        self.assertEqual(_both(_submitted()), (True, True, True))


class TestTheFiveDayFloorStays(TestCase):
    def test_past_day_five_every_case_is_ready_whatever_is_open(self):
        for label, source, code, kind, doc_type, _holds in CASES:
            with self.subTest(label):
                app = _submitted(hours_ago=5 * 24 + 1)
                _item(app, source, code, kind, doc_type)
                self.assertEqual(_both(app), (True, True, True), label)

    def test_never_ready_before_submit(self):
        app = make_application('shortlisted')
        self.assertIsNone(app.profile_completed_at)
        _item(app, 'check2', 'father_epf_missing', 'doc', 'epf')
        self.assertEqual(_both(app), (False, False, False))


class TestPerRowEqualsQueryset(TestCase):
    """Every case above, pooled in ONE queryset: the list's set equals the per-row set."""

    def test_pooled(self):
        apps = []
        for _label, source, code, kind, doc_type, _holds in CASES:
            for hours in (1, 5 * 24 + 1):
                app = _submitted(hours_ago=hours)
                _item(app, source, code, kind, doc_type)
                apps.append(app)
        now = timezone.now()
        qs = ScholarshipApplication.objects.filter(pk__in=[a.pk for a in apps])
        per_row = {a.pk for a in apps if is_ready_for_assignment(a, now)}
        annotated = {a.pk for a in with_open_student_tasks(qs) if is_ready_for_assignment(a, now)}
        listed = set(ready_to_assign(qs, now).values_list('pk', flat=True))
        self.assertEqual(per_row, annotated)
        self.assertEqual(per_row, listed)
        self.assertEqual(listed, set(assignable_now(qs, now).values_list('pk', flat=True)))


class TestAssignedCaseNotAffected(TestCase):
    """Lead's ruling (2): only the FIRST assignment reads the hold. A case already held by a reviewer
    keeps its holder, may still be handed over, and is never counted as Unassigned."""

    def test_an_assigned_case_with_a_newly_holding_ticket(self):
        super_admin = make_admin('super', super_admin=True)
        app = _submitted()
        first = make_admin('reviewer', owning_org=app.owning_organisation)
        second = make_admin('reviewer', owning_org=app.owning_organisation)
        ScholarshipApplication.objects.filter(pk=app.pk).update(assigned_to=first, assigned_at=timezone.now())
        app.refresh_from_db()
        # A system document request she sees: under the new rule it holds an unassigned case.
        _item(app, 'system', 'birth_cert_missing', 'doc', 'birth_certificate')
        self.assertFalse(is_ready_for_assignment(app))
        app.refresh_from_db()
        self.assertEqual(app.assigned_to_id, first.pk)          # nothing unassigns it
        qs = ScholarshipApplication.objects.filter(pk=app.pk)
        self.assertFalse(assignable_now(qs).exists())           # never in the Unassigned count
        assign_reviewer(app, reviewer=second, by_admin=super_admin)   # a hand-over is not gated
        app.refresh_from_db()
        self.assertEqual(app.assigned_to_id, second.pk)

    def test_the_same_case_unassigned_is_refused_as_not_ready(self):
        super_admin = make_admin('super', super_admin=True)
        app = _submitted()
        reviewer = make_admin('reviewer', owning_org=app.owning_organisation)
        _item(app, 'system', 'birth_cert_missing', 'doc', 'birth_certificate')
        with self.assertRaises(AssignmentError) as ctx:
            assign_reviewer(app, reviewer=reviewer, by_admin=super_admin)
        self.assertEqual(str(ctx.exception), 'not_ready')


class TestHeldForOurTeam(TestCase):
    """Lead's ruling, 15 Dec 2026: a SYSTEM ticket flagged ``needs_officer_eye`` (the student failed it
    K times, so only our team can act) does not hold the case. A case waits only for what the student
    can still do; holding it would block the very reviewer who must act. Officer and Check 2 items
    still hold when flagged. A missing key, false or null holds as before."""

    def _failed_k_times(self, app):
        """An open ic_unreadable ticket that has failed K times, flagged by the REAL writer."""
        from types import SimpleNamespace

        from apps.courses import org_config
        from apps.scholarship.views.document_attempts import _flag_needs_officer_eye
        k = org_config.value(app.owning_organisation, 'doc_stage_max_attempts')
        item = _item(app, 'system', 'ic_unreadable', 'doc', 'ic')
        ResolutionItem.objects.filter(pk=item.pk).update(params={'attempts': k})
        # The fields of a real upload the writer reads since audit fix 2.1a (the lock, the member, the read plan).
        _flag_needs_officer_eye(app, SimpleNamespace(doc_type='ic', id=0, application_id=app.pk,
                                                     household_member='', read_plan={}))
        item.refresh_from_db()
        self.assertIs(item.params.get('needs_officer_eye'), True)   # the real key, JSON true
        return item

    def test_ic_unreadable_failed_k_times_and_flagged_leaves_the_case_ready(self):
        self.assertIn('ic_unreadable', STUDENT_DOC_REQUEST_CODES)
        app = _submitted()
        self._failed_k_times(app)
        self.assertEqual(_both(app), (True, True, True))
        qs = ScholarshipApplication.objects.filter(pk=app.pk)
        self.assertTrue(assignable_now(qs).exists())        # in the Unassigned list too

    def test_the_same_ticket_without_the_flag_still_holds(self):
        for label, params in (('no key', {'attempts': 2}),
                              ('false', {'attempts': 2, 'needs_officer_eye': False}),
                              ('null', {'attempts': 2, 'needs_officer_eye': None})):
            with self.subTest(label):
                app = _submitted()
                item = _item(app, 'system', 'ic_unreadable', 'doc', 'ic')
                ResolutionItem.objects.filter(pk=item.pk).update(params=params)
                self.assertEqual(_both(app), (False, False, False), label)
                qs = ScholarshipApplication.objects.filter(pk=app.pk)
                self.assertFalse(assignable_now(qs).exists(), label)

    def test_a_flagged_officer_or_check2_item_still_holds(self):
        for label, source, code, kind, doc_type in (
                ("reviewer's request", 'officer', 'officer_doc_1', 'doc', 'ic'),
                ("reviewer's question", 'officer', 'officer_1', 'clarify', ''),
                ('important check2 doc ask', 'check2', 'father_income_proof_missing', 'doc', 'payslip')):
            with self.subTest(label):
                app = _submitted()
                item = _item(app, source, code, kind, doc_type)
                ResolutionItem.objects.filter(pk=item.pk).update(params={'needs_officer_eye': True})
                self.assertEqual(_both(app), (False, False, False), label)

    def test_a_flagged_ticket_beside_one_she_can_still_fix_holds(self):
        app = _submitted()
        self._failed_k_times(app)
        _item(app, 'system', 'birth_cert_missing', 'doc', 'birth_certificate')
        self.assertEqual(_both(app), (False, False, False))

    def test_pooled_per_row_equals_the_list(self):
        apps = []
        for params in ({}, {'needs_officer_eye': False}, {'needs_officer_eye': None},
                       {'needs_officer_eye': True}):
            for source, code in (('system', 'ic_unreadable'), ('officer', 'officer_doc_1')):
                app = _submitted()
                item = _item(app, source, code, 'doc', 'ic')
                ResolutionItem.objects.filter(pk=item.pk).update(params=params)
                apps.append(app)
        now = timezone.now()
        qs = ScholarshipApplication.objects.filter(pk__in=[a.pk for a in apps])
        per_row = {a.pk for a in apps if is_ready_for_assignment(a, now)}
        listed = set(ready_to_assign(qs, now).values_list('pk', flat=True))
        self.assertEqual(per_row, listed)
        self.assertEqual(len(per_row), 1)                    # only the flagged system ticket's case
