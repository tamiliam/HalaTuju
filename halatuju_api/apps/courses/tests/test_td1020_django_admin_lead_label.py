"""TD-1020: the Django admin screen never leaves an `org_admin` label without its membership.

Since S6c the lead tier reads the OPEN Organisation admin membership (TD-632), never the label. Before this fix
`PartnerAdminAdmin` (`apps/courses/admin.py`) could write the `org_admin` label on a create, an un-archive or a
role switch of somebody who is not a member, and join nothing, so the row read as an organisation admin on the
label and was not one to the lead tier (`docs/plans/s6c-deploy-order.md`, probe (d)). Each of those saves is now
REFUSED by the form (nothing is granted here: an organisation admin is made through the console, by invite or
re-invite). A member's switch to `org_admin` still joins it (`switch_label`), and a first-seen stamp that would
leave the label without the membership is refused whole by `save_model`.

Every row here is made `unjoined()`: the suite's seed hook would otherwise join it and hide the gap.
"""
from datetime import datetime

from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.forms.models import model_to_dict
from django.test import RequestFactory, TestCase
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.admin import PartnerAdminAdmin
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import make_admin, make_org, unjoined


def _form_data(values):
    data = {}
    for k, v in values.items():
        if isinstance(v, datetime):
            data[f'{k}_0'], data[f'{k}_1'] = v.strftime('%Y-%m-%d'), v.strftime('%H:%M:%S')
        else:
            data[k] = '' if v is None else v
    return data


def _site_save(row, change, **fields):
    """Post ``row`` with ``fields`` changed through the Django admin form and ``save_model``. Returns
    ``(form, saved)``: ``saved`` is the row re-read, or None when the form refused the save."""
    model = get_user_model()
    request = RequestFactory().post('/django-admin/')
    request.user = model.objects.filter(username='site-admin').first() or \
        model.objects.create_superuser('site-admin', 'site-admin@example.test', 'x')
    model_admin = PartnerAdminAdmin(PartnerAdmin, django_admin.site)
    form_class = model_admin.get_form(request, row if change else None, change=change)
    data = _form_data({**model_to_dict(row, fields=form_class.base_fields), **fields})
    form = form_class(data=data, instance=row if change else None)
    if not form.is_valid():
        return form, None
    obj = form.save(commit=False)
    model_admin.save_model(request, obj, form, change=change)
    return form, PartnerAdmin.objects.get(pk=obj.pk)


def _label_without_membership():
    """Probe (d) of `s6c-deploy-order.md`, as a count: must stay 0."""
    return sum(1 for pa in PartnerAdmin.objects.filter(role='org_admin', archived_at__isnull=True,
                                                         first_seen_at__isnull=False)
               if sm.ORG_ADMIN not in sm.open_roles(pa))


class TheScreenRefusesToMakeAnOrgAdminTest(TestCase):
    def setUp(self):
        self.org = make_org()

    def assertRefused(self, form, saved):
        self.assertIsNone(saved, 'the save went through')
        self.assertIn('organisation admin', ' '.join(form.non_field_errors()))

    def test_an_un_archive_of_an_org_admin_is_refused(self):
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now(),
                             archived_at=timezone.now(), is_active=False)
        sm.close_all(row, None)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=None, is_active=True)
        self.assertRefused(form, saved)
        self.assertIsNotNone(PartnerAdmin.objects.get(pk=row.pk).archived_at)
        self.assertEqual(_label_without_membership(), 0)

    def test_an_un_archive_never_signed_in_is_refused_too(self):
        """Not counted by probe (d) today, but at its sign-in it would join nothing (no invitation)."""
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=None,
                             archived_at=timezone.now(), is_active=False)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=None, is_active=True)
        self.assertRefused(form, saved)

    def test_an_un_archive_back_to_a_bare_account_is_allowed(self):
        """The way out on this screen: un-archived without the label (the console re-invites them)."""
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now(),
                             archived_at=timezone.now(), is_active=False)
        sm.close_all(row, None)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=None, is_active=True,
                              role=PartnerAdmin.MEMBER_ROLE)
        self.assertEqual((saved.role, saved.archived_at, sm.open_roles(saved)), ('member', None, set()))

    def test_a_create_of_an_org_admin_is_refused_signed_in_or_not(self):
        for n, seen in enumerate((timezone.now(), None)):
            with self.subTest(first_seen=seen), unjoined():
                template = PartnerAdmin(name=f'ZZ Lead {n}', email=f'zz.lead{n}@example.test', role='org_admin',
                                        owning_organisation=self.org, is_active=True, first_seen_at=seen)
                form, saved = _site_save(template, False)
                self.assertRefused(form, saved)
                self.assertFalse(PartnerAdmin.objects.filter(email=f'zz.lead{n}@example.test').exists())

    def test_a_switch_to_org_admin_before_sign_in_is_refused(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='org_admin')
        self.assertRefused(form, saved)
        self.assertEqual(PartnerAdmin.objects.get(pk=row.pk).role, 'reviewer')

    def test_a_switch_to_org_admin_with_a_stamp_in_the_same_save_is_refused(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='org_admin',
                                 first_seen_at=timezone.now())
        self.assertRefused(form, saved)
        self.assertIsNone(PartnerAdmin.objects.get(pk=row.pk).first_seen_at)

    def test_a_switch_to_org_admin_with_an_un_archive_is_refused(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now(),
                             archived_at=timezone.now(), is_active=False)
        sm.close_all(row, None)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='org_admin',
                                 archived_at=None, is_active=True)
        self.assertRefused(form, saved)

    def test_a_cleared_stamp_that_keeps_the_org_admin_label_is_refused(self):
        """Round 2 (Medium): the clear closes every row, and the next sign-in joins nothing (the invitation is
        already accepted), so the label would be left alone. The error says to move the role to member."""
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.ORG_ADMIN)
        form, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, first_seen_at=None)
        self.assertRefused(form, saved)
        self.assertIn('Change the role to member in the same save', ' '.join(form.non_field_errors()))
        after = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((after.first_seen_at is not None, sm.open_roles(after)), (True, {sm.ORG_ADMIN}))

    def test_a_cleared_stamp_with_the_role_moved_to_member_saves(self):
        """The way out the error names: the same save moves the role to member (a bare account, no rows)."""
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.ORG_ADMIN)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, first_seen_at=None,
                              role=PartnerAdmin.MEMBER_ROLE)
        self.assertEqual((saved.role, saved.first_seen_at, sm.open_roles(saved)), ('member', None, set()))


class WhatStillWorksTest(TestCase):
    def setUp(self):
        self.org = make_org()

    def test_a_members_switch_to_org_admin_joins_it(self):
        with unjoined():
            row = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.REVIEWER)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, role='org_admin')
        self.assertEqual((saved.role, sm.open_roles(saved)), ('org_admin', {sm.ORG_ADMIN}))
        self.assertEqual(_label_without_membership(), 0)

    def test_a_plain_edit_of_an_org_admin_saves(self):
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.ORG_ADMIN)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, name='ZZ Renamed Lead')
        self.assertEqual((saved.name, sm.open_roles(saved)), ('ZZ Renamed Lead', {sm.ORG_ADMIN}))

    def test_a_plain_edit_of_a_never_signed_in_org_admin_saves(self):
        """A pre-S6b invitee keeps its label; it joins at its sign-in (`sync`)."""
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=None)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, name='ZZ Pending Lead')
        self.assertEqual(saved.name, 'ZZ Pending Lead')

    def test_an_archive_of_an_org_admin_saves_and_closes_the_row(self):
        with unjoined():
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        sm.join(row, sm.ORG_ADMIN)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, archived_at=timezone.now(),
                              is_active=False)
        self.assertEqual(sm.open_roles(saved), set())

    def test_a_stamp_with_an_open_invitation_joins_org_admin(self):
        """Q3: a stamp here is a first sign-in; a pre-S6b labelled invitee joins by D1's rule (`sync`)."""
        from apps.scholarship import invitations
        with unjoined():
            inviter = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
            row = make_admin('org_admin', owning_org=self.org, first_seen_at=None)
        invitations.create_or_refresh(audience='staff', email=row.email, name=row.name, role='org_admin',
                                      organisation=self.org, invited_by=inviter, partner_admin=row,
                                      credential_issued=True)
        _, saved = _site_save(PartnerAdmin.objects.get(pk=row.pk), True, first_seen_at=timezone.now())
        self.assertIn(sm.ORG_ADMIN, sm.open_roles(saved))


class AStampThatWouldJoinNothingIsRefusedTest(TestCase):
    def test_a_stamp_on_an_org_admin_with_no_open_invitation_is_refused_whole(self):
        """`arrive` joins nothing with no open invitation (fix A3), so the label would stand alone:
        `save_model` refuses and the whole save rolls back (no stamp, no membership)."""
        org = make_org()
        with unjoined():
            row = make_admin('org_admin', owning_org=org, first_seen_at=None)
        with self.assertRaises(PermissionDenied):
            _site_save(PartnerAdmin.objects.get(pk=row.pk), True, first_seen_at=timezone.now())
        after = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((after.first_seen_at, sm.open_roles(after)), (None, set()))
        self.assertEqual(_label_without_membership(), 0)


class TheLockedRowIsCheckedAgainTest(TestCase):
    def test_a_stale_tab_cannot_un_archive_an_org_admin_archived_since(self):
        """Round 2 (Low 1): the form passes (a plain edit of a never-signed-in org admin), then another tab
        archives the row before `save_model` runs. The stale form still holds archived_at=None, so the save
        would be an un-archive. Only the locked-row re-check sees it (the result is no member, so the
        after-save guard does not): `PermissionDenied`, and nothing of this save is written."""
        org = make_org()
        with unjoined():
            row = make_admin('org_admin', owning_org=org, first_seen_at=None)
        model = get_user_model()
        request = RequestFactory().post('/django-admin/')
        request.user = model.objects.create_superuser('site-admin', 'site-admin@example.test', 'x')
        model_admin = PartnerAdminAdmin(PartnerAdmin, django_admin.site)
        stale = PartnerAdmin.objects.get(pk=row.pk)
        form_class = model_admin.get_form(request, stale, change=True)
        data = _form_data({**model_to_dict(stale, fields=form_class.base_fields), 'name': 'ZZ Stale Tab'})
        form = form_class(data=data, instance=stale)
        self.assertTrue(form.is_valid(), form.errors)   # `clean` passed against the row as it was
        archived = timezone.now()
        PartnerAdmin.objects.filter(pk=row.pk).update(archived_at=archived, is_active=False)   # the other tab
        with self.assertRaises(PermissionDenied):
            model_admin.save_model(request, form.save(commit=False), form, change=True)
        after = PartnerAdmin.objects.get(pk=row.pk)
        self.assertEqual((after.archived_at, after.name), (archived, row.name))
