"""Permission slice P1 (owner rulings, 12 Dec 2026): a page's writes answer to that page's OWN Change key.

- TD-967: the Witness card on an application (`GET` + `PATCH admin/scholarship/applications/<pk>/witness/`)
  answers to the Applications page's `students.edit`, no longer Sources Change. The same-organisation fence
  stays, and the witness is chosen only from the application's own organisation's sources. The card's
  choices come from the witness route's own `GET`, so a holder of `students.edit` needs no `sources.view`.
- TD-964 (ii): the Sources page's Remove of a source user (`POST admin/source-users/<pk>/revoke/`) answers
  to Sources Change (`sources.edit`) plus the same-organisation fence. Resend stays on the Invitations page
  and keeps Invitations Change (`invitations.edit`).

Every door both ways: the right key in the same organisation passes; the old key alone is refused; another
organisation is refused (404, the fence); no key is refused. Each seat holds EXACTLY the keys it names.

P1 fix round 1: the witness door also asks the Applications page's own case-write scope (`_require_app_write`,
as the sibling `students.edit` writes do), so `students.edit` passes only on a case the seat may write: on an
open case, assigned to it (or a `qc` holder, or a super).
"""
from django.test import TestCase, override_settings

from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
    make_source,
)


def exact(org, keys, label='admin'):
    """A `label` member of `org` (None: organisation-less) holding exactly `keys` (the label's preset taken
    away)."""
    person = make_admin(label, owning_org=org) if org is not None else make_admin(label)
    PartnerAdmin.objects.filter(pk=person.pk).update(permissions=list(keys))
    person.refresh_from_db()
    return person


def witness_url(app):
    return f'/api/v1/admin/scholarship/applications/{app.pk}/witness/'


def revoke_url(person):
    return f'/api/v1/admin/source-users/{person.pk}/revoke/'


def resend_url(person):
    return f'/api/v1/admin/source-users/{person.pk}/resend/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, PARTNER_COMMS_ENABLED=False)
class _TwoOrganisations(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_a, cls.org_b = make_org(), make_org()
        cls.src_a = make_source(organisation=cls.org_a, code='p1-own')
        cls.src_a_hidden = make_source(organisation=cls.org_a, code='p1-hidden', show_in_apply=False)
        cls.src_a_off = make_source(organisation=cls.org_a, code='p1-off', is_active=False)
        cls.src_b = make_source(organisation=cls.org_b, code='p1-far')
        # Reads every case of its organisation (`see_all`), writes the ones assigned to it (`may_write_case`).
        cls.students_edit = exact(cls.org_a, ['see_all', 'students.edit'])
        cls.reviewer_edit = exact(cls.org_a, ['review', 'students.edit'], label='reviewer')
        cls.reviewer_sources = exact(cls.org_a, ['review', 'sources.edit'], label='reviewer')
        cls.orgless = exact(None, ['see_all', 'students.edit'])
        cls.sources_edit = exact(cls.org_a, ['sources.edit'])
        cls.invitations_edit = exact(cls.org_a, ['invitations.edit'])
        cls.no_key = exact(cls.org_a, [])
        cls.students_edit_b = exact(cls.org_b, ['students.edit'])
        cls.sources_edit_b = exact(cls.org_b, ['sources.edit'])
        cls.invitations_edit_b = exact(cls.org_b, ['invitations.edit'])
        cls.super = make_admin(super_admin=True)


class TestTheWitnessCardAsksApplicationsChange(_TwoOrganisations):
    def setUp(self):
        self.app = self.case(self.org_a, assignee=self.students_edit)

    @staticmethod
    def case(org, assignee=None):
        cohort = make_cohort(programme=make_programme(org)) if org is not None else make_cohort(programme=None)
        app = make_application('profile_complete', cohort=cohort)
        if assignee is not None:
            app.assigned_to = assignee
            app.save(update_fields=['assigned_to'])
        return app

    def patch(self, who, value, app=None):
        return authed_client(who).patch(witness_url(app or self.app), {'witness_org': value}, format='json')

    def get(self, who, app=None):
        return authed_client(who).get(witness_url(app or self.app))

    def test_applications_change_in_the_same_organisation_sets_the_witness(self):
        r = self.patch(self.students_edit, 'p1-own')
        self.assertEqual(r.status_code, 200, r.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.witness_org_id, self.src_a.pk)

    def test_a_super_sets_the_witness(self):
        r = self.patch(self.super, 'p1-own')
        self.assertEqual(r.status_code, 200, r.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.witness_org_id, self.src_a.pk)

    def test_the_witness_is_still_one_of_the_applications_own_organisations_sources(self):
        r = self.patch(self.students_edit, 'p1-far')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_organisation'))

    def test_sources_change_alone_no_longer_sets_it(self):
        self.assertEqual(self.patch(self.sources_edit, 'p1-own').status_code, 403)
        # Even on a case assigned to it: the write scope is there, the page's key is not.
        theirs = self.case(self.org_a, assignee=self.reviewer_sources)
        for call in (lambda: self.patch(self.reviewer_sources, 'p1-own', theirs),
                     lambda: self.get(self.reviewer_sources, theirs)):
            self.assertEqual(call().status_code, 403)

    def test_no_key_is_refused(self):
        self.assertEqual(self.patch(self.no_key, 'p1-own').status_code, 403)
        self.assertEqual(self.patch(self.invitations_edit, 'p1-own').status_code, 403)

    def test_another_organisations_holder_meets_the_fence(self):
        self.assertEqual(self.patch(self.students_edit_b, 'p1-own').status_code, 404)

    def test_the_case_write_scope_decides_as_for_the_sibling_writes(self):
        """A reviewer-label seat with `students.edit` sets the witness on ITS case and is refused (403) on a
        same-organisation case not assigned to it; so is a `see_all` seat on a case it only reads."""
        mine = self.case(self.org_a, assignee=self.reviewer_edit)
        self.assertEqual(self.get(self.reviewer_edit, mine).status_code, 200)
        r = self.patch(self.reviewer_edit, 'p1-own', mine)
        self.assertEqual(r.status_code, 200, r.content)
        not_mine = self.case(self.org_a)
        for who in (self.reviewer_edit, self.students_edit):
            with self.subTest(label=who.role):
                self.assertEqual(self.get(who, not_mine).status_code, 403)
                self.assertEqual(self.patch(who, 'p1-own', not_mine).status_code, 403)
        not_mine.refresh_from_db()
        self.assertIsNone(not_mine.witness_org_id)

    def test_an_organisation_less_admin(self):
        """Refused (404, the fence) on an organisation's case. On an organisation-less case assigned to it the
        choices are empty (`owned_by(None)` narrows to none) and any source is refused."""
        self.assertEqual(self.get(self.orgless).status_code, 404)
        self.assertEqual(self.patch(self.orgless, 'p1-own').status_code, 404)
        homeless = self.case(None, assignee=self.orgless)
        r = self.get(self.orgless, homeless)
        self.assertEqual((r.status_code, r.json()), (200, {'sources': []}))
        r = self.patch(self.orgless, 'p1-own', homeless)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_organisation'))

    def test_the_choices_are_the_applications_own_switched_on_sources(self):
        for who in (self.students_edit, self.super):
            with self.subTest(who=who.role):
                r = self.get(who)
                self.assertEqual(r.status_code, 200, r.content)
                self.assertEqual(r.json(), {'sources': [
                    {'id': self.src_a.pk, 'code': 'p1-own', 'name': 'P1-OWN'}]})

    def test_a_switched_off_or_hidden_source_is_refused_as_the_card_never_offers_it(self):
        for code in ('p1-off', 'p1-hidden'):
            with self.subTest(code=code):
                r = self.patch(self.students_edit, code)
                self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_organisation'))
        self.app.refresh_from_db()
        self.assertIsNone(self.app.witness_org_id)

    def test_the_witness_already_set_may_be_saved_again_after_it_is_switched_off(self):
        self.app.witness_org = self.src_a_off
        self.app.save(update_fields=['witness_org'])
        self.assertEqual(self.patch(self.students_edit, 'p1-off').status_code, 200)

    def test_another_organisations_source_by_number_is_refused(self):
        r = self.patch(self.students_edit, str(self.src_b.pk))
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_organisation'))
        self.assertEqual(self.patch(self.students_edit, str(self.src_a.pk)).status_code, 200)

    def test_past_the_award_the_scholar_file_key_decides_as_for_every_case_write(self):
        """An awarded case is past the award, where every case write asks Manage scholar files
        (`scholars.approve`) and a read of the case (`may_write_case`): Applications Change alone is
        refused there, and with the scholar-file key added it passes."""
        awarded = make_application('awarded', cohort=self.app.cohort)
        alone = exact(self.org_a, ['see_all', 'students.edit'])
        both = exact(self.org_a, ['see_all', 'students.edit', 'scholars.approve'])
        files_only = exact(self.org_a, ['see_all', 'scholars.approve'])
        self.assertEqual(self.get(alone, awarded).status_code, 403)
        self.assertEqual(self.patch(alone, 'p1-own', awarded).status_code, 403)
        self.assertEqual(self.patch(files_only, 'p1-own', awarded).status_code, 403)
        self.assertEqual(self.get(both, awarded).status_code, 200)
        r = self.patch(both, 'p1-own', awarded)
        self.assertEqual(r.status_code, 200, r.content)
        awarded.refresh_from_db()
        self.assertEqual(awarded.witness_org_id, self.src_a.pk)

    def test_the_choices_ask_the_same_door(self):
        for who, expected in ((self.sources_edit, 403), (self.no_key, 403), (self.students_edit_b, 404)):
            with self.subTest(keys=who.permissions, org=who.owning_organisation_id):
                self.assertEqual(self.get(who).status_code, expected)


class TestTheSourcesPageRemoveAsksSourcesChange(_TwoOrganisations):
    def setUp(self):
        self.person = make_admin(PartnerAdmin.SOURCE_ROLE, owning_org=self.org_a, source=self.src_a)

    def revoke(self, who):
        return authed_client(who).post(revoke_url(self.person), {}, format='json')

    def test_sources_change_in_the_same_organisation_removes(self):
        r = self.revoke(self.sources_edit)
        self.assertEqual(r.status_code, 200, r.content)
        self.person.refresh_from_db()
        self.assertFalse(self.person.is_active)

    def test_invitations_change_alone_no_longer_removes(self):
        self.assertEqual(self.revoke(self.invitations_edit).status_code, 403)
        self.person.refresh_from_db()
        self.assertTrue(self.person.is_active)

    def test_no_key_is_refused(self):
        self.assertEqual(self.revoke(self.no_key).status_code, 403)

    def test_another_organisations_holder_meets_the_fence(self):
        self.assertEqual(self.revoke(self.sources_edit_b).status_code, 404)
        self.person.refresh_from_db()
        self.assertTrue(self.person.is_active)

    def test_the_sources_row_offers_remove_by_sources_change(self):
        from apps.scholarship import source_invite
        self.assertTrue(source_invite.manageable_on_sources(self.sources_edit, self.person))
        self.assertTrue(source_invite.manageable_on_sources(self.super, self.person))
        for who in (self.invitations_edit, self.no_key, self.students_edit, self.sources_edit_b):
            with self.subTest(keys=who.permissions, org=who.owning_organisation_id):
                self.assertFalse(source_invite.manageable_on_sources(who, self.person))
        # A staff member is never a source user to remove.
        self.assertFalse(source_invite.manageable_on_sources(self.sources_edit, self.no_key))


class TestResendStaysOnTheInvitationsPage(_TwoOrganisations):
    """Resend lives on the Invitations page only, so it keeps that page's Change key (ruling: the same
    actions on the Invitations page keep `invitations.edit`)."""

    def setUp(self):
        # Signed in already, so a caller past the door meets `already_joined` (400): nothing is sent.
        self.person = make_admin(PartnerAdmin.SOURCE_ROLE, owning_org=self.org_a, source=self.src_a)

    def resend(self, who):
        return authed_client(who).post(resend_url(self.person), {}, format='json')

    def test_invitations_change_passes_the_door(self):
        r = self.resend(self.invitations_edit)
        self.assertEqual((r.status_code, r.json()['code']), (400, 'already_joined'))

    def test_sources_change_alone_does_not(self):
        self.assertEqual(self.resend(self.sources_edit).status_code, 403)
        self.assertEqual(self.resend(self.no_key).status_code, 403)

    def test_another_organisations_holder_meets_the_fence(self):
        self.assertEqual(self.resend(self.invitations_edit_b).status_code, 404)


class TestMatrixDeclarationIsDerived(_TwoOrganisations):
    """`team_matrix_p1.P1_MOVED` (the matrix shapes the two moves land on) is what the doors say: among the
    stock labels, only the `admin` preset holds Sources Change without Applications Change."""

    def test_the_admin_preset_is_the_one_moved(self):
        from apps.scholarship.tests.team_matrix_p1 import p1_moved_shapes
        people = {label: make_admin(label, owning_org=self.org_a)
                  for label in ('admin', 'org_admin', 'reviewer', 'partner', 'member')}
        self.assertEqual(p1_moved_shapes(people), {'admin'})
