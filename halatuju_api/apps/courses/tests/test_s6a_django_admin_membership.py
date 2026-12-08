"""S6a review F4, ruled again for S6b: the Django admin screen for staff rows (`apps/courses/admin.py`
`PartnerAdminAdmin`) keeps the stored role membership in step on every save (a create too), writes a promoted
organisation admin's keys as an explicit list, and a delete there is refused by the membership's PROTECT with
Django's own "protected objects" page, never a 500. The erase path is the Team page
(`staff_membership.erase_history`), never this screen.

S6b (owner, 6 Dec: Invite > Sign-in > Membership > Role): S6a's "sync on every save" becomes explicit join /
leave: a first-seen stamp written here is a first sign-in (owner Q3, `invitations.arrive`); an archive or a
cleared stamp closes every row (as `staff_archive`); an un-archive joins nothing (as Restore); a role change
moves a MEMBER's row (`switch_label`) and nobody else's."""
from datetime import datetime

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.forms.models import model_to_dict
from django.test import RequestFactory, TestCase
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.admin import PartnerAdminAdmin
from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.courses.models_staff import TeamRoleMembership
from apps.scholarship.tests.factories import make_admin, make_org, unjoined


def _superuser():
    model = get_user_model()
    return model.objects.filter(username='site-admin').first() or \
        model.objects.create_superuser('site-admin', 'site-admin@example.test', 'x')


def _form_data(values):
    """Form data as the admin screen posts it: a date and time go in as the split widget's two boxes."""
    data = {}
    for k, v in values.items():
        if isinstance(v, datetime):
            data[f'{k}_0'], data[f'{k}_1'] = v.strftime('%Y-%m-%d'), v.strftime('%H:%M:%S')
        else:
            data[k] = '' if v is None else v
    return data


def _site_save(row, change, **fields):
    """Save ``row`` through the Django admin form and ``save_model`` with ``fields`` changed."""
    request = RequestFactory().post('/django-admin/')
    request.user = _superuser()
    model_admin = PartnerAdminAdmin(PartnerAdmin, django_admin.site)
    form_class = model_admin.get_form(request, row if change else None, change=change)
    data = _form_data({**model_to_dict(row, fields=form_class.base_fields), **fields})
    form = form_class(data=data, instance=row if change else None)
    assert form.is_valid(), form.errors.as_json()
    obj = form.save(commit=False)
    model_admin.save_model(request, obj, form, change=change)
    return PartnerAdmin.objects.get(pk=obj.pk)


class EverySaveKeepsMembershipInStepTest(TestCase):
    def setUp(self):
        self.org = make_org()

    def test_a_first_seen_stamp_here_is_a_first_sign_in(self):
        """Q3: a stamp here is a first sign-in (`arrive`). S6b fix A3: with NO open invitation a pre-S6b
        labelled row joins nothing (an absent invitation joins nothing, bare or labelled); an Add seats it."""
        with unjoined():
            t = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        self.assertEqual(sm.open_roles(t), set())
        after = _site_save(PartnerAdmin.objects.get(pk=t.pk), True, first_seen_at=timezone.now())
        self.assertIsNotNone(after.first_seen_at)
        self.assertEqual(sm.open_roles(after), set())

    def test_a_create_already_signed_in_joins_its_role(self):
        template = PartnerAdmin(name='ZZ New Person', email='zz.new@example.test', role='reviewer',
                                owning_organisation=self.org, is_active=True, first_seen_at=timezone.now())
        made = _site_save(template, False)
        self.assertEqual(sm.open_roles(made), {sm.REVIEWER})

    def test_a_create_stores_the_preset_never_null(self):
        """S6a re-review: `permissions` is read-only on this screen, so a create stores the role's preset."""
        from apps.courses import staff_permissions as sp
        template = PartnerAdmin(name='ZZ Other Person', email='zz.other@example.test', role='reviewer',
                                owning_organisation=self.org, is_active=True)
        made = _site_save(template, False)
        self.assertEqual(made.permissions, list(sp.preset_for('reviewer')))

    def test_a_promotion_stores_the_full_set_never_null(self):
        from apps.courses import staff_permissions_v2 as v2
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        after = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='org_admin')
        self.assertEqual(after.permissions, list(v2.ORG_ADMIN_FULL))
        self.assertEqual(sm.open_roles(after), {sm.ORG_ADMIN})


    def test_a_stamp_here_accepts_the_invitation_and_joins_the_intended_role(self):
        """Q3: a bare invitee stamped here arrives exactly as at the sign-in screen (`arrive`)."""
        from apps.scholarship import invitations
        lead = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        t = make_admin(PartnerAdmin.MEMBER_ROLE, owning_org=self.org, permissions=[], first_seen_at=None)
        inv = invitations.create_or_refresh(audience='staff', email=t.email, name=t.name, role='reviewer',
                                            organisation=self.org, invited_by=lead, partner_admin=t,
                                            credential_issued=True)
        after = _site_save(PartnerAdmin.objects.get(pk=t.pk), True, first_seen_at=timezone.now())
        self.assertEqual((after.role, sm.open_roles(after)), ('reviewer', {sm.REVIEWER}))
        inv.refresh_from_db()
        self.assertIsNotNone(inv.accepted_at)

    def test_a_create_of_a_bare_account_stores_no_key(self):
        template = PartnerAdmin(name='ZZ Bare Person', email='zz.bare@example.test', role=PartnerAdmin.MEMBER_ROLE,
                                owning_organisation=self.org, is_active=True)
        made = _site_save(template, False)
        self.assertEqual((made.permissions, sm.open_roles(made)), ([], set()))

    def test_an_archive_here_closes_every_row_as_staff_archive_does(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.REVIEWER)
        after = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=timezone.now(), is_active=False)
        self.assertEqual(sm.open_roles(after), set())
        self.assertTrue(TeamRoleMembership.objects.filter(partner_admin=row, left_at__isnull=False).exists())

    def test_a_cleared_stamp_here_closes_every_row(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.REVIEWER)
        after = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, first_seen_at=None)
        self.assertEqual(sm.open_roles(after), set())

    def test_an_un_archive_here_joins_nothing_as_restore(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(),
                         archived_at=timezone.now(), is_active=False)
        sm.close_all(row, None)
        after = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=None, is_active=True)
        self.assertEqual(sm.open_roles(after), set())

    def test_a_role_change_before_sign_in_joins_nothing(self):
        """S6b: only a member is in a role; a not-yet-signed-in row joins at its first sign-in."""
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        sm.close_all(row, None)
        after = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='admin')
        self.assertEqual((after.role, sm.open_roles(after)), ('admin', set()))

    def test_a_plain_edit_moves_no_row(self):
        row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.REVIEWER)
        before = list(TeamRoleMembership.objects.filter(partner_admin=row).values_list('pk', 'left_at'))
        _site_save(PartnerAdmin.objects.get(pk=row.pk), True, name='ZZ Renamed')
        self.assertEqual(list(TeamRoleMembership.objects.filter(partner_admin=row).values_list('pk', 'left_at')),
                         before)


class DeleteIsRefusedCleanlyTest(TestCase):
    """PROTECT on the membership: Django admin shows its protected-objects page (200), and nothing is deleted."""

    def setUp(self):
        self.org = make_org()
        self.client.force_login(_superuser())
        self.member = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        sm.sync(self.member)
        self.assertTrue(TeamRoleMembership.objects.filter(partner_admin=self.member).exists())

    def test_deleting_the_staff_row_shows_the_protected_page(self):
        url = f'/admin/courses/partneradmin/{self.member.pk}/delete/'
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {'post': 'yes'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'protected')
        self.assertTrue(PartnerAdmin.objects.filter(pk=self.member.pk).exists())

    def test_deleting_an_organisation_that_cascades_to_it_shows_the_protected_page(self):
        referral = PartnerOrganisation.objects.create(code='ZZREF', name='ZZ Referral Org')
        PartnerAdmin.objects.filter(pk=self.member.pk).update(org=referral)
        url = f'/admin/courses/partnerorganisation/{referral.pk}/delete/'
        r = self.client.post(url, {'post': 'yes'})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'protected')
        self.assertTrue(PartnerOrganisation.objects.filter(pk=referral.pk).exists())
        self.assertTrue(PartnerAdmin.objects.filter(pk=self.member.pk).exists())
