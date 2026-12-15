"""ACCESS-BY-SWITCHES S6b review B5: every PRODUCTION writer of a labelled row joins what it should.

The suite's autouse hook (`conftest._s6b_fixture_rows_are_joined`, `factories.seed_joined`) joins every labelled
`PartnerAdmin` a test creates, so a production writer that forgot to join could pass elsewhere. Here the hook is
OFF (`factories.unjoined()`) around every row a writer creates, and each writer is driven for what it joins:
an invitee joins nothing, a signed-in member joins exactly their role, and a Restore gives back what was held.
A NEW writer of a role label needs a case here: `test_s6b_writer_scan.py` (TD-1016) walks `apps/` and
fails when a writer is not listed there, naming a test in this file for each one it drives.
"""
from unittest.mock import patch

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory, override_settings
from django.utils import timezone

from apps.courses import staff_archive, staff_membership, staff_reinvite, staff_tables
from apps.courses.admin import PartnerAdminAdmin
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import TeamRoleMembership
from apps.courses.tests.test_m1a_archive_restore import SUPABASE, _Base
from apps.scholarship import staff_lifecycle
from apps.scholarship.tests.factories import authed_client, make_admin, unjoined


def _open(admin):
    return set(TeamRoleMembership.objects.filter(partner_admin=admin, left_at__isnull=True)
               .values_list('role', flat=True))


def _site_save(extra=None, **fields):
    """A create on the Django admin screen, through its own form and `save_model`."""
    user = get_user_model().objects.filter(username='site-admin').first() or \
        get_user_model().objects.create_superuser('site-admin', 'site-admin@example.test', 'x')
    request = RequestFactory().post('/django-admin/')
    request.user = user
    model_admin = PartnerAdminAdmin(PartnerAdmin, django_admin.site)
    names = [*fields, *(['first_seen_at'] if extra else [])]
    form_class = model_admin.get_form(request, None, change=False, fields=names)
    form = form_class(data={**fields, **(extra or {})})
    assert form.is_valid(), form.errors.as_json()
    model_admin.save_model(request, form.save(commit=False), form, change=False)
    return PartnerAdmin.objects.get(email=fields['email'])


@override_settings(**SUPABASE)
class WritersJoinTest(_Base):

    def test_the_invite_joins_nothing_and_the_first_sign_in_joins_exactly_the_role(self):
        with unjoined():
            for role, held in (('reviewer', {'reviewer'}), ('admin', {'admin'})):
                r = self.invite(self.lead, f'{role}-guard@example.com', role=role, name='Guard Invitee',
                                new_login=(f'uid-guard-{role}', False, None))
                self.assertIn(r.status_code, (200, 201), r.content[:300])
                acct = PartnerAdmin.objects.get(email=f'{role}-guard@example.com')
                self.assertEqual((acct.role, _open(acct)), ('member', set()), role)
                authed_client(acct).get('/api/v1/admin/role/')
                self.assertEqual(_open(acct), held, role)

    def test_a_django_admin_create_joins_nothing(self):
        with unjoined():
            bare = _site_save(email='site-bare@example.com', name='Site Bare', role='reviewer')
            stamped = _site_save(email='site-seen@example.com', name='Site Seen', role='admin',
                                 extra={'first_seen_at_0': timezone.now().date().isoformat(),
                                        'first_seen_at_1': '08:00:00'})
        self.assertEqual(_open(bare), set())
        self.assertEqual(_open(stamped), set())   # a stamp with no open invitation joins nothing (A3)

    def test_a_django_admin_role_change_by_a_member_joins_exactly_the_new_role(self):
        from apps.scholarship.tests.factories import admin_site_role_change
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org)
        staff_membership.join(row, staff_membership.REVIEWER)
        admin_site_role_change(row, 'admin')
        self.assertEqual(_open(row), {'admin'})

    def test_change_role_by_a_member_moves_to_exactly_the_new_role(self):
        with unjoined():
            row = make_admin('finance', owning_org=self.org)
        staff_membership.join(row, staff_membership.ADMIN)
        staff_lifecycle.change_role(row.pk, 'admin')        # finance -> admin: one role, nothing moves
        self.assertEqual(_open(row), {'admin'})

    def test_bring_back_writes_a_bare_account_and_joins_nothing(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org, first_seen_at=None, is_active=False)
        PartnerAdmin.objects.filter(pk=row.pk).update(supabase_user_id=None)   # a Google row, no login yet
        row.refresh_from_db()
        back, _, err = staff_reinvite.bring_back(row, name='Back', role='admin', org=None,
                                                 owning_org=self.org)
        self.assertIsNone(err)
        back.refresh_from_db()
        self.assertEqual((back.role, back.permissions, _open(back)), ('member', [], set()))

    def test_restore_writes_a_bare_account_and_joins_nothing_until_sign_in(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org)
        staff_membership.join(row, staff_membership.REVIEWER)
        staff_membership.close_all(row, None)
        PartnerAdmin.objects.filter(pk=row.pk).update(archived_at=timezone.now(), is_active=False,
                                                      supabase_user_id=None)
        row.refresh_from_db()
        back, _, err = staff_archive.restore(row, name='Back', role='reviewer', org=None,
                                             owning_org=self.org)
        self.assertIsNone(err)
        back.refresh_from_db()
        self.assertEqual((back.role, back.permissions, back.first_seen_at, _open(back)),
                         ('member', [], None, set()))

    def test_revoke_then_restore_gives_back_what_was_held(self):
        with unjoined():
            row = make_admin('admin', owning_org=self.org)
        staff_membership.join(row, staff_membership.ADMIN)
        url = f'/api/v1/admin/admins/{row.pk}/revoke/'
        with patch('apps.courses.supabase_admin.read_auth_user', return_value=None):
            for action in ('revoke', 'restore'):
                r = authed_client(self.lead).patch(url, {'action': action}, format='json')
                self.assertEqual(r.status_code, 200, r.content[:300])
                self.assertEqual(_open(row), {'admin'}, action)   # revoke never ends membership (R3)

    def test_the_team_add_joins_exactly_that_table_for_a_member_and_refuses_an_invitee(self):
        with unjoined():
            member = make_admin('member', owning_org=self.org, permissions=[])
            invitee = make_admin('member', owning_org=self.org, permissions=[], first_seen_at=None)
        post = authed_client(self.lead).post
        r = post('/api/v1/admin/team/reviewers/', {'admin_id': member.pk, 'action': 'add'}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_open(member), {'reviewer'})
        r = post('/api/v1/admin/team/reviewers/', {'admin_id': invitee.pk, 'action': 'add'}, format='json')
        self.assertEqual((r.status_code, r.json().get('code')), (400, 'not_arrived'))
        self.assertEqual(_open(invitee), set())
        self.assertEqual(staff_tables.tables(invitee), ())
