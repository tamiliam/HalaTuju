"""TD-1017 (batch 68, 17 Dec 2026): the three `delete_fields` callers judge a never-signed-in bare invitee by the
role it was INVITED to, as the People list does (`staff_fence.manageable_as_invited`, S6b review R1 / S6b-2c).

An S6b invitee is a bare `member` row, so the plain fence (`staff_target_manageable`) let an organisation admin
"manage" a SUPER's org_admin invitee on three screens the Delete door already refused: the Staff list rows
(`staff_list.list_rows`), the Reviewers list and detail (`reviewers._with_footprint`) and the admin person page
(`AdminStaffPermissionsView.get`). Each now reads the bare row's staff invitations (`invitee_invitations`, one
query for a page, none when no such row is on it) and draws no Manage, Revoke or Delete for it. The org admin's
OWN reviewer invitee is unchanged: manageable and deletable.

Query counts: the Staff and Reviewers lists cost the same at 2 and 5 rows, and a bare invitee row on a page adds
exactly ONE lookup (the frozen Reviewers budget is untouched: `test_query_budgets` lists signed-in staff only).
Synthetic names and example.test addresses only.
"""
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.courses import public as courses_public
from apps.courses import staff_membership
from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, staff_list
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_org, make_working_admin,
)
from apps.scholarship.views_admin.reviewers import _with_footprint

PAGE = '/api/v1/admin/admins/{}/permissions/'
STAFF = '/api/v1/admin/staff/'
REVIEWERS = '/api/v1/admin/reviewers/'


def _bare_invitee(org, role, by, email):
    """An S6b invitee: a bare `member` row (no key, no membership) whose open staff invitation intends ``role``."""
    row = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=org, permissions=[], first_seen_at=None,
                     joined=False, email=email, name='ZZ Invitee')
    invitations.create_or_refresh(audience='staff', email=row.email, name=row.name, role=role,
                                  organisation=org, invited_by=by, partner_admin=row, credential_issued=True)
    return row


def _loaded(*rows):
    """The rows as the lists load them (open roles annotated, mentor and organisation joined)."""
    return list(staff_membership.annotate(PartnerAdmin.objects).select_related('mentor', 'owning_organisation')
                .filter(pk__in=[r.pk for r in rows]).order_by('pk'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.super = make_admin('super', super_admin=True)
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.theirs = _bare_invitee(cls.org, 'org_admin', cls.super, 'td1017.oa@example.test')
        cls.own = _bare_invitee(cls.org, 'reviewer', cls.lead, 'td1017.rev@example.test')

    def assertLocked(self, fields):
        self.assertFalse(fields['deletable'], fields)
        self.assertTrue(fields['delete_never'], fields)
        self.assertFalse(fields['revocable'], fields)

    def assertOpen(self, fields):
        self.assertTrue(fields['deletable'], fields)
        self.assertFalse(fields['delete_never'], fields)
        self.assertTrue(fields['revocable'], fields)


class TestTheStaffListRows(_Base):
    """`list_rows` directly: the endpoint lists signed-in rows only, so it never shows an invitee today."""

    def rows(self):
        return {r['id']: r for r in staff_list.list_rows(self.lead, _loaded(self.theirs, self.own))}

    def test_a_supers_org_admin_invitee_is_not_manageable(self):
        row = self.rows()[self.theirs.pk]
        self.assertFalse(row['manageable'], row)
        self.assertLocked(row)
        self.assertEqual(row['delete_never'], 'not_manageable')
        self.assertIsNone(row['delete_outcome'])

    def test_the_org_admins_own_reviewer_invitee_is_unchanged(self):
        row = self.rows()[self.own.pk]
        self.assertTrue(row['manageable'], row)
        self.assertOpen(row)
        self.assertEqual(row['delete_outcome'], 'erase')

    def test_a_super_still_manages_the_invitee(self):
        row = {r['id']: r for r in staff_list.list_rows(self.super, _loaded(self.theirs))}[self.theirs.pk]
        self.assertTrue(row['manageable'], row)
        self.assertOpen(row)


class TestTheReviewersFootprint(_Base):
    """`_with_footprint`, as the Reviewers list (the page's preload) and the detail (read for one) call it."""

    def as_list(self, row):
        rows = _loaded(row)
        return _with_footprint(self.lead, rows[0], {}, work={}, sole=set(),
                               invites=courses_public.invitee_invitations(rows))

    def as_detail(self, row):
        return _with_footprint(self.lead, _loaded(row)[0], {}, work={})

    def test_a_supers_org_admin_invitee_is_locked_on_the_list_and_the_detail(self):
        for read in (self.as_list, self.as_detail):
            with self.subTest(read=read.__name__):
                fields = read(self.theirs)
                self.assertLocked(fields)
                self.assertEqual(fields['work'], {})

    def test_the_org_admins_own_reviewer_invitee_is_unchanged(self):
        for read in (self.as_list, self.as_detail):
            with self.subTest(read=read.__name__):
                self.assertOpen(read(self.own))


class TestThePersonPage(_Base):
    def page(self, target, caller=None):
        r = authed_client(caller or self.lead).get(PAGE.format(target.pk))
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()

    def test_a_supers_org_admin_invitee_opens_view_only(self):
        body = self.page(self.theirs)
        for key in ('manageable', 'editable', 'revocable', 'deletable'):
            with self.subTest(key=key):
                self.assertIs(body[key], False)
        self.assertTrue(body['delete_never'])

    def test_the_org_admins_own_reviewer_invitee_is_unchanged(self):
        body = self.page(self.own)
        self.assertIs(body['manageable'], True)
        self.assertOpen(body)

    def test_a_super_still_manages_the_invitee(self):
        body = self.page(self.theirs, self.super)
        self.assertIs(body['manageable'], True)
        self.assertOpen(body)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheListsQueryCounts(TestCase):
    """2 rows cost what 5 do; a bare invitee row on the page adds exactly ONE lookup (`invitee_invitations`)."""

    def _staff(self, org, n):
        return [make_working_admin('reviewer', owning_org=org, email=f'td1017.q{org.pk}.{i}@example.test')
                for i in range(n)]

    def _count(self, fn):
        fn()                                   # warm-up: per-process caches are not the page's cost
        with CaptureQueriesContext(connection) as captured:
            fn()
        return len(captured.captured_queries)

    def _rows_cost(self, n, bare=False):
        org = make_org()
        # The caller as `get_admin` loads it (its open roles annotated), so its own reads cost nothing per row.
        lead = _loaded(make_admin('org_admin', owning_org=org))[0]
        rows = self._staff(org, n)
        if bare:
            rows.append(_bare_invitee(org, 'org_admin', make_admin('super', super_admin=True),
                                      f'td1017.bare{org.pk}@example.test'))
        # Loaded afresh each time, as the endpoint's queryset is (its one query is the same at every size).
        return self._count(lambda: staff_list.list_rows(lead, _loaded(*rows)))

    def _endpoint_cost(self, url, n, bare=False):
        org = make_org()
        client = authed_client(make_working_admin('org_admin', owning_org=org))
        self._staff(org, n)
        if bare:   # a never-signed-in row seated at Reviewers: the one kind of bare row that list can hold
            row = _bare_invitee(org, 'reviewer', make_admin('super', super_admin=True),
                                f'td1017.seat{org.pk}@example.test')
            staff_membership.join(row, 'reviewer')
        body = {}

        def read():
            r = client.get(url)
            self.assertEqual(r.status_code, 200, r.content[:200])
            body['rows'] = r.json().get('staff', r.json().get('reviewers'))
        cost = self._count(read)
        return cost, body['rows']

    def test_the_staff_list_costs_the_same_at_2_and_5_rows(self):
        two, rows2 = self._endpoint_cost(STAFF, 2)
        five, rows5 = self._endpoint_cost(STAFF, 5)
        self.assertEqual((len(rows2), len(rows5)), (3, 6))   # the org admin reading it is listed too
        self.assertEqual(two, five)

    def test_the_staff_rows_add_one_lookup_for_a_bare_invitee(self):
        two, five, bare = self._rows_cost(2), self._rows_cost(5), self._rows_cost(5, bare=True)
        self.assertEqual(two, five)
        self.assertEqual(bare, five + 1)

    def test_the_reviewers_list_costs_the_same_at_2_and_5_rows(self):
        two, rows2 = self._endpoint_cost(REVIEWERS, 2)
        five, rows5 = self._endpoint_cost(REVIEWERS, 5)
        self.assertEqual((len(rows2), len(rows5)), (2, 5))
        self.assertEqual(two, five)

    def test_the_reviewers_list_adds_one_lookup_for_a_bare_invitee(self):
        five, rows5 = self._endpoint_cost(REVIEWERS, 5)
        bare, rows = self._endpoint_cost(REVIEWERS, 5, bare=True)
        self.assertEqual(len(rows), len(rows5) + 1)
        self.assertEqual(bare, five + 1)
