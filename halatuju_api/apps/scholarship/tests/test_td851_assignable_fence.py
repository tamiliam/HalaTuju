"""TD-851 (2026-12-02, lead ruling): the PLAIN `assignable-admins/` reply is fenced by the assign key.

The plain reply (no `for`, or an empty `for=`) is the per-case assign picker's list: staff names and
emails. It used to answer every signed-in staff row; it now asks the assign door first
(`surface_gates.may_assign`, the `students.edit` key) and refuses without it (`_deny_role`, 403). Access
follows the PERMISSION, not the role label: a super, an organisation admin and a team member GIVEN the
key keep the same body field for field; the admin preset, reviewer, qc, finance and partner are
refused, and so is an organisation admin whose assign key was taken off. `?for=filter` is unchanged
(its own fence, `_case_list_fence`). Synthetic "ZZ" names and example.test only.
"""
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import surface_gates
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
    make_working_admin,
)

ASSIGNABLE = '/api/v1/admin/scholarship/assignable-admins/'
ROLE_REFUSAL = {'error': 'Your admin role cannot perform this action.'}


def _email(name):
    return f'{name.lower().replace(" ", ".")}@example.test'


def _grant(person, *keys):
    """Store ``keys`` on top of ``person``'s list, as the team editor would, and return the row re-read."""
    PartnerAdmin.objects.filter(pk=person.pk).update(permissions=[*person.permissions, *keys])
    return PartnerAdmin.objects.get(pk=person.pk)


def _without_assign(person):
    """An organisation admin's full list less the assign key (`students.edit`), re-read."""
    PartnerAdmin.objects.filter(pk=person.pk).update(
        permissions=[k for k in v2.ORG_ADMIN_FULL if k != 'students.edit'])
    return PartnerAdmin.objects.get(pk=person.pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheKeyHoldersKeepTheSameBodyTest(TestCase):
    """Super, organisation admin and a team member granted the key: 200, the body pinned field for field."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org(code='zz-td851-keep')

        def person(role, name, **kw):
            return make_working_admin(role, owning_org=cls.org, name=name, email=_email(name), **kw)

        cls.lead = person('org_admin', 'ZZ Fence Lead')
        cls.member = _grant(person('admin', 'ZZ Fence Member'), 'students.edit')
        cls.rv = person('reviewer', 'ZZ Fence Reviewer')
        cls.gone = person('reviewer', 'ZZ Fence Gone', is_active=False)               # inactive: not listed
        cls.pending = make_admin('reviewer', owning_org=cls.org, name='ZZ Fence Pending',
                                 email=_email('ZZ Fence Pending'), first_seen_at=None)                    # never signed in: not listed
        cls.super = make_working_admin(super_admin=True, name='ZZ Fence Super',     # org-less
                                       email=_email('ZZ Fence Super'))
        cls.case = make_application('assigned', reviewer=cls.rv,
                                    cohort=make_cohort(programme=make_programme(organisation=cls.org)))

    def row(self, who, role, *, assignable):
        return {'id': who.pk, 'name': who.name, 'email': who.email, 'role': role, 'languages': [],
                'other_language': '', 'paused': False, 'assignable': assignable, 'gifts': [],
                'corrections': 0}

    def expected(self, *, with_super=False):
        # By name; only a Reviewers-table row is assignable, and nobody to themselves.
        rows = [self.row(self.lead, 'org_admin', assignable=False),
                self.row(self.member, 'admin', assignable=False),
                self.row(self.rv, 'reviewer', assignable=True)]
        if with_super:                                  # a super's list is every organisation's, itself included
            rows.append(self.row(self.super, 'super', assignable=False))
        return {'admins': rows, 'past_assignees': [{'id': self.rv.pk, 'name': 'ZZ Fence Reviewer'}]}

    def get(self, who, query=''):
        r = authed_client(who).get(ASSIGNABLE + query)
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()

    def test_the_fixtures_hold_the_assign_key(self):
        for who in (self.lead, self.member, self.super):
            self.assertTrue(surface_gates.may_assign(who), who.name)
        self.assertIsNone(self.super.owning_organisation_id)

    def test_an_org_admin_gets_the_same_body(self):
        self.assertEqual(self.get(self.lead), self.expected())

    def test_a_team_member_granted_the_key_gets_the_same_body(self):
        self.assertEqual(self.get(self.member), self.expected())

    def test_an_org_less_super_gets_the_same_body(self):
        self.assertEqual(self.get(self.super), self.expected(with_super=True))

    def test_the_per_case_reply_is_unchanged(self):
        self.assertEqual(self.get(self.lead, f'?application={self.case.pk}'), self.expected())

    def test_an_empty_for_is_the_plain_reply(self):
        self.assertEqual(self.get(self.lead, '?for='), self.expected())

    def test_the_filter_is_unchanged_for_a_key_holder(self):
        body = self.get(self.lead, '?for=filter')
        self.assertEqual(set(body), {'reviewers', 'past_assignees'})
        self.assertEqual(body['reviewers'], [{'id': self.rv.pk, 'name': 'ZZ Fence Reviewer'}])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class EveryoneElseIsRefusedTest(TestCase):
    """Without the assign key the plain reply is 403, whatever the role label."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org(code='zz-td851-shut')

        def person(role, name, **kw):
            return make_working_admin(role, owning_org=cls.org, name=name, email=_email(name), **kw)

        cls.refused = {
            'admin preset': person('admin', 'ZZ Shut Admin'),
            'reviewer': person('reviewer', 'ZZ Shut Reviewer'),
            'qc': person('qc', 'ZZ Shut Quality'),
            'finance': person('finance', 'ZZ Shut Finance'),
            'partner': person('partner', 'ZZ Shut Partner', org=cls.org),
            'org admin, assign key taken off': _without_assign(person('org_admin', 'ZZ Shut Lead')),
        }
        cls.lead = person('org_admin', 'ZZ Shut Full Lead')

    def test_the_fixtures_lack_the_assign_key(self):
        for shape, who in self.refused.items():
            self.assertFalse(surface_gates.may_assign(who), shape)

    def test_each_is_refused_by_role(self):
        for shape, who in self.refused.items():
            with self.subTest(shape):
                r = authed_client(who).get(ASSIGNABLE)
                self.assertEqual(r.status_code, 403, r.content[:300])
                self.assertEqual(r.json(), ROLE_REFUSAL)

    def test_the_per_case_reply_is_refused_too(self):
        case = make_application('submitted', cohort=make_cohort(programme=make_programme(organisation=self.org)))
        r = authed_client(self.refused['reviewer']).get(f'{ASSIGNABLE}?application={case.pk}')
        self.assertEqual((r.status_code, r.json()), (403, ROLE_REFUSAL))

    def test_an_empty_for_is_fenced_like_the_plain_reply(self):
        r = authed_client(self.refused['reviewer']).get(ASSIGNABLE + '?for=')
        self.assertEqual((r.status_code, r.json()), (403, ROLE_REFUSAL))

    def test_the_filter_is_unchanged_for_a_refused_role(self):
        # A qc is refused the plain list but reads the filter, behind the Applications list's own fence.
        r = authed_client(self.refused['qc']).get(ASSIGNABLE + '?for=filter')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(set(r.json()), {'reviewers', 'past_assignees'})
        # ...and a partner is refused the filter by that fence, as before.
        self.assertEqual(authed_client(self.refused['partner']).get(ASSIGNABLE + '?for=filter').status_code, 403)

    def test_an_unknown_for_from_a_partner_is_still_400(self):
        r = authed_client(self.refused['partner']).get(ASSIGNABLE + '?for=xyz')
        self.assertEqual(r.status_code, 400, r.content[:300])
        self.assertEqual(r.json()['code'], 'unknown_purpose')

    def test_no_token_is_refused(self):
        self.assertIn(APIClient().get(ASSIGNABLE).status_code, (401, 403))

    def test_an_inactive_key_holder_is_refused_at_sign_in(self):
        gone = make_working_admin('org_admin', owning_org=self.org, name='ZZ Shut Gone',
                                  email=_email('ZZ Shut Gone'), is_active=False)
        r = authed_client(gone).get(ASSIGNABLE)
        self.assertEqual((r.status_code, r.json()), (403, {'error': 'Admin access required'}))

    def test_a_never_signed_in_person_is_fenced_by_the_key_they_do_not_hold_yet(self):
        # S6b A2 (owner: Invite > Sign-in > Membership > Role): an invitee holds NO key, so an org admin
        # invitee is refused like anyone without the assign key; the same row signed in holds it again.
        pending_rv = make_admin('reviewer', owning_org=self.org, name='ZZ Shut Pending',
                                email=_email('ZZ Shut Pending'), first_seen_at=None)
        self.assertIsNone(pending_rv.first_seen_at)
        r = authed_client(pending_rv).get(ASSIGNABLE)
        self.assertEqual((r.status_code, r.json()), (403, ROLE_REFUSAL))
        pending_lead = make_admin('org_admin', owning_org=self.org, name='ZZ Shut Pending Lead',
                                  email=_email('ZZ Shut Pending Lead'), first_seen_at=None)
        self.assertIsNone(pending_lead.first_seen_at)
        self.assertFalse(surface_gates.may_assign(pending_lead))
        r = authed_client(pending_lead).get(ASSIGNABLE)
        self.assertEqual((r.status_code, r.json()), (403, ROLE_REFUSAL))
        PartnerAdmin.objects.filter(pk=pending_lead.pk).update(first_seen_at=timezone.now())
        self.assertEqual(authed_client(PartnerAdmin.objects.get(pk=pending_lead.pk)).get(ASSIGNABLE).status_code, 200)

    def test_the_full_lead_of_the_same_organisation_still_reads_it(self):
        self.assertEqual(authed_client(self.lead).get(ASSIGNABLE).status_code, 200)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class AnOrgLessNonSuperIsRefusedTest(TestCase):
    """TD-851 review round 1 (lead decision): a NON-super of NO organisation who holds the assign key passes
    `may_assign`, but the plain list's organisation filter would read "no organisation" as a tenant and name
    the other organisation-less staff. So the plain reply refuses them (403), the same rule `may_hand_to`
    asks (TD-627, `surface_gates.org_less_non_super`). On ce9b3ffae these callers got 200: they hold the key
    (pinned below), and that commit's only fence was `may_assign`. `?for=filter` is not touched."""

    @classmethod
    def setUpTestData(cls):
        def person(role, name):                                   # no `owning_org`: organisation-less
            return make_working_admin(role, name=name, email=_email(name))

        cls.callers = {
            'org admin of no organisation': person('org_admin', 'ZZ Orgless Lead'),
            'team member of no organisation, granted the key': _grant(person('admin', 'ZZ Orgless Member'),
                                                                      'students.edit'),
        }
        cls.colleague = person('reviewer', 'ZZ Orgless Reviewer')   # what the old list named to them
        cls.case = make_application('submitted', cohort=make_cohort(programme=make_programme(
            organisation=make_org(code='zz-td851-orgless'))))

    def test_the_fixtures_hold_the_key_and_no_organisation(self):
        for shape, who in self.callers.items():
            with self.subTest(shape):
                self.assertTrue(surface_gates.may_assign(who))              # so ce9b3ffae answered 200
                self.assertFalse(who.is_super)
                self.assertIsNone(who.owning_organisation_id)
                self.assertTrue(surface_gates.org_less_non_super(who))
        self.assertIsNone(self.colleague.owning_organisation_id)

    def test_the_plain_reply_is_refused(self):
        for shape, who in self.callers.items():
            for query in ('', '?for=', f'?application={self.case.pk}', f'?for=&application={self.case.pk}'):
                with self.subTest(shape, query=query):
                    r = authed_client(who).get(ASSIGNABLE + query)
                    self.assertEqual((r.status_code, r.json()), (403, ROLE_REFUSAL))

    def test_the_filter_reply_is_unchanged(self):
        # As before TD-851 round 1: both read the filter (`see_all`, the list's own fence), and an unknown
        # purpose is still 400. Pinned, not changed.
        for shape, who in self.callers.items():
            with self.subTest(shape):
                r = authed_client(who).get(ASSIGNABLE + '?for=filter')
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertEqual(set(r.json()), {'reviewers', 'past_assignees'})
                self.assertEqual(authed_client(who).get(ASSIGNABLE + '?for=xyz').status_code, 400)

    def test_the_rule_is_the_hand_off_rule(self):
        # The same people `may_hand_to` hands nobody (TD-627); an organisation-less SUPER is not one.
        from apps.scholarship.services import assignment
        for shape, who in self.callers.items():
            with self.subTest(shape):
                self.assertFalse(assignment.may_hand_to(who, self.colleague))
        orgless_super = make_working_admin(super_admin=True, name='ZZ Orgless Super',
                                           email=_email('ZZ Orgless Super'))
        self.assertFalse(surface_gates.org_less_non_super(orgless_super))
        self.assertEqual(authed_client(orgless_super).get(ASSIGNABLE).status_code, 200)
