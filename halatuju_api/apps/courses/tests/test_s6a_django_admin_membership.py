"""S6a review F4: the Django admin screen for staff rows (`apps/courses/admin.py` `PartnerAdminAdmin`) keeps the
stored role membership in step on EVERY save (a create too), writes a promoted organisation admin's keys as an
explicit list, and a delete there is refused by the membership's PROTECT with Django's own "protected objects"
page, never a 500. The erase path is the Team page (`staff_membership.erase_history`), never this screen."""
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
from apps.scholarship.tests.factories import make_admin, make_org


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


class EverySaveSyncsTest(TestCase):
    def setUp(self):
        self.org = make_org()

    def test_an_edit_that_keeps_the_role_still_syncs(self):
        t = make_admin('reviewer', owning_org=self.org)
        self.assertEqual(sm.open_roles(t), set())
        after = _site_save(PartnerAdmin.objects.get(pk=t.pk), True, first_seen_at=timezone.now())
        self.assertIsNotNone(after.first_seen_at)
        self.assertEqual(sm.open_roles(after), {sm.REVIEWER})

    def test_a_create_syncs(self):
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
