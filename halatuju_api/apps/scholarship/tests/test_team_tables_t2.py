"""Team tables T2 (2026-11-03): Team -> Admins / Reviewers -> Add, and Remove from (`staff_tables_admin`).

Roadmap `docs/plans/2026-11-01-team-tables-roadmap.md`; lead rulings Q1-Q4 (decisions.md "Team tables T2").
Every door the brief lists, driven through the real endpoints:

- ADD gives the table's starting keys (Admins `see_all` + `scholars`, S1 ruling B; Reviewers `review`) on top
  of the MATERIALISED preset — nobody loses anything; role is untouched; no email; the sign-in untouched;
  org-fenced; only a super or an org admin.
- REMOVE takes only that table's keys; refused on the LAST table ("revoke instead"), when only Mentors would
  be left (until T3), while open cases remain (Reviewers), and for the lead at Admins. Role moves only where
  the label would otherwise keep them seated (Q2a / Q2b: Rohini leaving Reviewers becomes an Admin).
- THE ORG ADMIN joins Reviewers by a stored 'review' (Q1); only themselves or a super (Q4). Since M3a (A1,
  A6) the rest of their stored list is read and kept: Add puts 'review' first, Remove takes only 'review'.
  The generic editor still refuses the lead; self-QC still holds.
- Revoked people are never offered or added; a pure mentor login added becomes staff (7d link rules).
- Invitations: Admin and Reviewer only; a new Admin stores exactly ['see_all', 'scholars'] (sprint S1), plus ADMIN_PRESET_V2 since M2b;
  an OLD pending finance / qc
  invitation still accepts onto today's preset, and may still be cancelled.
- Maker / checker / approver unchanged: a finance-only person is an Admin with `payments_approve`.
"""
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, staff_tables_admin as sta
from apps.scholarship.models import Invitation, StaffPermissionChange
from apps.scholarship.tests.factories import (
    ORG_ADMIN_MIGRATED, TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
    make_working_admin,
)

TEAM = '/api/v1/admin/team/{}/'
CANDIDATES = '/api/v1/admin/team/{}/candidates/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        mail.outbox = []
        self.org = make_org()
        self.other = make_org()
        self.lead = make_admin('org_admin', owning_org=self.org, name='Sampel')
        self.cohort = make_cohort(owning_organisation=self.org)

    def act(self, caller, table, target, action, dry_run=False):
        return authed_client(caller).post(f'/api/v1/admin/team/{table}/', {
            'admin_id': target.pk, 'action': action, 'dry_run': dry_run}, format='json')

    def candidates(self, caller, table):
        r = authed_client(caller).get(f'/api/v1/admin/team/{table}/candidates/')
        self.assertEqual(r.status_code, 200, r.content[:300])
        return {c['id'] for c in r.json()['candidates']}

    def fresh(self, a):
        return PartnerAdmin.objects.get(pk=a.pk)

    def lead_signs_in(self):
        """S6b (owner Q1): only a member (signed in) joins a role, the org admin included."""
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(first_seen_at=timezone.now())
        self.lead = self.fresh(self.lead)


class AddToAdmins(_Base):
    def test_a_reviewer_gets_see_all_and_scholars_on_top_of_the_materialised_preset_and_keeps_their_role(self):
        rev = make_working_admin('reviewer', owning_org=self.org)    # S6b Q1: only a member is added
        r = self.act(self.lead, 'admins', rev, 'add')
        self.assertEqual(r.status_code, 200, r.content[:300])
        rev = self.fresh(rev)
        self.assertEqual(rev.role, 'reviewer')                     # option B: role untouched
        # nothing lost (S1 ruling B); M2b D8: Add applies ADMIN_PRESET_V2 with the old starting keys.
        self.assertEqual(rev.permissions, ['review', 'see_all', 'scholars', *v2.ADMIN_PRESET_V2])
        self.assertEqual(st.tables(rev), ('admins', 'reviewers'))
        self.assertTrue(st.may_do_admin_work(rev))                 # M2b D8: the admin preset's pages
        self.assertEqual(mail.outbox, [])                          # no email
        self.assertEqual(rev.supabase_user_id, PartnerAdmin.objects.get(pk=rev.pk).supabase_user_id)
        row = StaffPermissionChange.objects.get(target=rev)
        self.assertEqual((row.before, row.after),
                         (['review'], ['review', 'see_all', 'scholars', *v2.ADMIN_PRESET_V2]))

    def test_a_dry_run_writes_nothing_and_names_the_widened_files(self):
        rev = make_working_admin('reviewer', owning_org=self.org)    # S6b Q1: only a member is added
        r = self.act(self.lead, 'admins', rev, 'add', dry_run=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['added'], ['see_all', 'scholars', *v2.ADMIN_PRESET_V2])
        self.assertIn('files_widened_all', r.json()['consequences'])
        self.assertIsNone(self.fresh(rev).permissions)

    def test_a_qc_holder_is_refused_and_never_offered(self):
        qc = make_working_admin('qc', owning_org=self.org)           # S6b Q1: a member, so the QC rule answers
        r = self.act(self.lead, 'admins', qc, 'add')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'qc_sees_all'))
        self.assertNotIn(qc.pk, self.candidates(self.lead, 'admins'))

    def test_already_there_is_refused_and_never_offered(self):
        adm = make_working_admin('admin', owning_org=self.org)       # S6b Q1: a member, so already_in answers
        self.assertEqual(self.act(self.lead, 'admins', adm, 'add').json()['code'], 'already_in')
        self.assertNotIn(adm.pk, self.candidates(self.lead, 'admins'))
        self.assertNotIn(self.lead.pk, self.candidates(self.lead, 'admins'))

    def test_a_pure_mentor_login_becomes_an_admin_holding_see_all_and_scholars_and_keeps_mentoring(self):
        from django.utils import timezone
        m = make_admin('mentor', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=m.pk).update(first_seen_at=timezone.now())
        self.assertIn(m.pk, self.candidates(self.lead, 'admins'))
        r = self.act(self.lead, 'admins', m, 'add')
        self.assertEqual(r.status_code, 200, r.content[:300])
        m = self.fresh(m)
        self.assertEqual((m.role, m.permissions), ('admin', ['see_all', 'scholars', *v2.ADMIN_PRESET_V2]))
        self.assertTrue(r.json()['opens_admin_pages'])           # role admin: the confirm says so
        self.assertTrue(m.is_staff_mentor and m.mentors_now)       # 7d: the link is kept
        self.assertEqual(st.tables(m), ('admins', 'mentors'))
        self.assertEqual(sp.resolve(m), ('see_all', 'scholars'))

    def test_a_mentor_who_has_not_signed_in_is_not_offered_or_added(self):
        """S6b (owner Q1): anyone never signed in is refused with ``not_arrived`` before any other rule
        (was ``not_eligible``, the mentor-login rule): they are not a member yet."""
        m = make_admin('mentor', owning_org=self.org, first_seen_at=None)   # the factory's mentor has signed in
        self.assertNotIn(m.pk, self.candidates(self.lead, 'reviewers'))
        self.assertEqual(self.act(self.lead, 'reviewers', m, 'add').json()['code'], 'not_arrived')


class AddToReviewers(_Base):
    def test_an_admin_gets_review_and_loses_nothing(self):
        adm = make_working_admin('admin', owning_org=self.org)       # S6b Q1: only a member is added
        r = self.act(self.lead, 'reviewers', adm, 'add')
        self.assertEqual(r.status_code, 200, r.content[:300])
        adm = self.fresh(adm)
        self.assertEqual(adm.role, 'admin')
        # M2b: the v2 part is untouched. S4: courses 0101 gave the admin row Manage scholar files; it stays.
        self.assertEqual(adm.permissions, ['review', 'see_all', 'scholars', 'spending', 'payments_prepare',
                                           *v2.v2_order((*v2.ADMIN_PRESET_V2, 'scholars.approve'))])
        self.assertEqual(st.tables(adm), ('admins', 'reviewers'))

    def test_a_finance_person_gets_review_and_keeps_approving(self):
        fin = make_working_admin('finance', owning_org=self.org)     # S6b Q1: only a member is added
        self.assertEqual(self.act(self.lead, 'reviewers', fin, 'add').status_code, 200)
        fin = self.fresh(fin)
        self.assertEqual(fin.permissions, ['review', 'payments_approve'])
        self.assertTrue(fin.has_perm('payments_approve'))

    def test_a_pure_mentor_login_becomes_a_reviewer_on_the_preset(self):
        from django.utils import timezone
        m = make_admin('mentor', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=m.pk).update(first_seen_at=timezone.now())
        self.assertEqual(self.act(self.lead, 'reviewers', m, 'add').status_code, 200)
        m = self.fresh(m)
        self.assertEqual((m.role, m.permissions), ('reviewer', ['review']))
        self.assertEqual(st.tables(m), ('reviewers', 'mentors'))

    def test_the_add_sheet_offers_members_only_never_a_never_signed_in_invitee(self):
        """S6b (owner Q1, reverses 2 Dec "a pending invitee stays addable"): an invitee is not a member, so
        the Add sheet never offers them and the Add refuses them (``not_arrived``); a member is offered."""
        pending = make_admin('admin', owning_org=self.org, first_seen_at=None)
        working = make_working_admin('admin', owning_org=self.org)
        r = authed_client(self.lead).get(CANDIDATES.format('reviewers'))
        self.assertEqual(r.status_code, 200, r.content[:300])
        rows = {c['id']: c for c in r.json()['candidates']}
        self.assertNotIn(pending.pk, rows)
        self.assertIs(rows[working.pk]['signed_in'], True)
        self.assertEqual(self.act(self.lead, 'reviewers', pending, 'add').json()['code'], 'not_arrived')


class Fences(_Base):
    def test_only_a_super_or_an_org_admin_knocks(self):
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        for role in ('admin', 'finance', 'qc', 'reviewer'):
            caller = make_admin(role, owning_org=self.org, first_seen_at=None)
            self.assertEqual(self.act(caller, 'admins', rev, 'add').status_code, 403, role)
            self.assertEqual(authed_client(caller).get(CANDIDATES.format('admins')).status_code, 403, role)
        rohini = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'], first_seen_at=None)
        self.assertEqual(self.act(rohini, 'admins', rev, 'add').status_code, 403)
        self.assertIsNone(self.fresh(rev).permissions)

    def test_another_organisations_people_are_404_and_never_listed(self):
        theirs = make_admin('reviewer', owning_org=self.other, first_seen_at=None)
        self.assertEqual(self.act(self.lead, 'admins', theirs, 'add').status_code, 404)
        self.assertEqual(self.act(self.lead, 'reviewers', theirs, 'remove').status_code, 404)
        self.assertNotIn(theirs.pk, self.candidates(self.lead, 'admins'))
        self.assertIsNone(self.fresh(theirs).permissions)

    def test_a_revoked_person_is_not_offered_and_cannot_be_re_added(self):
        gone = make_admin('reviewer', owning_org=self.org, is_active=False, first_seen_at=None)
        self.assertNotIn(gone.pk, self.candidates(self.lead, 'admins'))
        r = self.act(self.lead, 'admins', gone, 'add')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'not_active'))
        self.assertIsNone(self.fresh(gone).permissions)

    def test_a_super_is_never_a_target(self):
        boss = make_admin('super', super_admin=True)
        caller = make_admin('super', super_admin=True)
        self.assertEqual(self.act(caller, 'admins', boss, 'remove').status_code, 404)

    def test_bad_requests_are_400(self):
        c = authed_client(self.lead)
        for body in ({}, {'admin_id': 'x', 'action': 'add'}, {'admin_id': self.lead.pk, 'action': 'grant'}):
            self.assertEqual(c.post(TEAM.format('admins'), body, format='json').status_code, 400, body)
        self.assertEqual(c.post(TEAM.format('mentors'), {'admin_id': self.lead.pk, 'action': 'add'},
                                format='json').status_code, 400)


class Remove(_Base):
    def test_rohini_leaves_admins_keeping_review_only(self):
        rohini = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'], first_seen_at=None)
        r = self.act(self.lead, 'admins', rohini, 'remove')
        self.assertEqual(r.status_code, 200, r.content[:300])
        rohini = self.fresh(rohini)
        self.assertEqual((rohini.role, rohini.permissions), ('reviewer', ['review']))   # back on the preset
        self.assertEqual(st.tables(rohini), ('reviewers',))

    def test_rohini_leaves_reviewers_and_becomes_an_admin_with_her_admin_keys(self):
        rohini = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'])
        dry = self.act(self.lead, 'reviewers', rohini, 'remove', dry_run=True).json()
        self.assertTrue(dry['opens_admin_pages'])                 # Q2b: a GAIN, said in plain words first
        self.assertEqual(self.act(self.lead, 'reviewers', rohini, 'remove').status_code, 200)
        rohini = self.fresh(rohini)
        # M2b: becoming an Admin stores ADMIN_PRESET_V2 (what the label opened before M2b).
        self.assertEqual((rohini.role, rohini.permissions), ('admin', ['see_all', 'spending', *v2.ADMIN_PRESET_V2]))
        self.assertEqual(st.tables(rohini), ('admins',))
        self.assertTrue(st.may_do_admin_work(rohini))             # one Admin, as an invited Admin

    def test_an_admin_with_review_leaves_admins_and_becomes_a_reviewer(self):
        adm = make_admin('admin', owning_org=self.org, permissions=['review', 'see_all', 'spending'], first_seen_at=None)
        self.assertEqual(self.act(self.lead, 'admins', adm, 'remove').status_code, 200)
        adm = self.fresh(adm)
        self.assertEqual((adm.role, adm.permissions), ('reviewer', ['review']))
        self.assertFalse(st.may_do_admin_work(adm))

    def test_an_admin_with_qc_leaves_admins_and_becomes_a_reviewer_keeping_see_all_and_qc(self):
        # S6c (TD-663): no writer gives the retired `qc` label; the same keys sit on a Reviewer (before: label `qc`).
        adm = make_admin('admin', owning_org=self.org,
                         permissions=['see_all', 'qc', 'spending', 'payments_prepare'], first_seen_at=None)
        self.assertEqual(self.act(self.lead, 'admins', adm, 'remove').status_code, 200)
        adm = self.fresh(adm)
        self.assertEqual((adm.role, adm.permissions), ('reviewer', ['see_all', 'qc']))

    def test_the_last_table_is_refused_revoke_instead(self):
        adm = make_admin('admin', owning_org=self.org, first_seen_at=None)
        r = self.act(self.lead, 'admins', adm, 'remove')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'last_table'))
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        self.assertEqual(self.act(self.lead, 'reviewers', rev, 'remove').json()['code'], 'last_table')

    def test_only_mentors_left_is_refused_for_one_who_never_signed_in(self):
        # T3 lifted T2's refusal only where the mentor-login shape is safe (`test_team_tables_t3.py`); a
        # staff mentor who has never signed in is still refused. S6b (owner 6 Dec: only members hold roles):
        # such a row does not mentor at all (`mentors_now`), so Admins is its LAST table: `last_table`.
        from apps.scholarship.models import Mentor
        adm = make_admin('admin', owning_org=self.org, mentor=Mentor.objects.create(organisation=self.org), first_seen_at=None)
        self.assertIsNone(adm.first_seen_at)
        r = self.act(self.lead, 'admins', adm, 'remove')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'last_table'))
        self.assertFalse(adm.mentors_now)

    def test_reviewers_refused_while_open_cases_remain(self):
        rohini = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'], first_seen_at=None)
        make_application('assigned', reviewer=rohini, cohort=self.cohort)
        r = self.act(self.lead, 'reviewers', rohini, 'remove')
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_open_cases'))
        self.assertEqual(self.fresh(rohini).role, 'reviewer')

    def test_the_lead_never_leaves_admins(self):
        caller = make_admin('super', super_admin=True)
        self.assertEqual(self.act(caller, 'admins', self.lead, 'remove').status_code, 404)
        self.assertEqual(self.act(self.lead, 'admins', self.lead, 'remove').status_code, 404)

    def test_a_finance_person_leaving_admins_says_the_credit_check_goes(self):
        fin = make_admin('finance', owning_org=self.org, permissions=['review', 'payments_approve'],
                         first_seen_at=timezone.now())                  # TD-560: a signed-in checker
        dry = self.act(self.lead, 'admins', fin, 'remove', dry_run=True).json()
        self.assertTrue(dry['finance_check_off'])
        self.assertEqual(self.act(self.lead, 'admins', fin, 'remove').status_code, 200)
        fin = self.fresh(fin)
        self.assertEqual((fin.role, fin.permissions), ('reviewer', ['review']))
        self.assertFalse(fin.has_perm('payments_approve'))

    def test_td475_an_admin_holding_approve_leaving_admins_says_the_credit_check_goes(self):
        # TD-475 (A1.10a): the KEY, not the finance label — an Admin given payments_approve on Team arms
        # the credit check, and taking it from the last holder says so.
        from apps.scholarship import payments
        adm = make_admin('admin', owning_org=self.org, permissions=['review', 'see_all', 'payments_approve'],
                         first_seen_at=timezone.now())
        self.assertTrue(payments.credit_check_required(self.org))
        self.assertTrue(self.act(self.lead, 'admins', adm, 'remove', dry_run=True).json()['finance_check_off'])

    def test_td560_a_holder_who_never_signed_in_takes_no_check_away(self):
        # TD-560 (S2 / M4a): they never armed it, so their leaving says nothing about it.
        never = make_admin('admin', owning_org=self.org, permissions=['review', 'see_all', 'payments_approve'], first_seen_at=None)
        self.assertFalse(self.act(self.lead, 'admins', never, 'remove', dry_run=True).json()['finance_check_off'])

    def test_td475_with_another_holder_the_credit_check_stays(self):
        now = timezone.now()                                            # TD-560: both signed in
        make_admin('admin', owning_org=self.org, permissions=['see_all', 'payments_approve'], first_seen_at=now)
        fin = make_admin('finance', owning_org=self.org, permissions=['review', 'payments_approve'],
                         first_seen_at=now)
        self.assertFalse(self.act(self.lead, 'admins', fin, 'remove', dry_run=True).json()['finance_check_off'])

    def test_the_list_serves_where_remove_is_accepted(self):
        rohini = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all', 'spending'], first_seen_at=None)
        make_application('assigned', reviewer=rohini, cohort=self.cohort)
        from django.utils import timezone
        adm = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now())
        never = make_admin('admin', owning_org=self.org, first_seen_at=None)    # TD-606: never signed in
        rows = {a['id']: a for a in authed_client(self.lead).get('/api/v1/admin/admins/').json()['admins']}
        self.assertEqual(rows[rohini.pk]['remove'], {'admins': None, 'reviewers': 'has_open_cases'})
        self.assertEqual(rows[rohini.pk]['admin_keys'], ['see_all', 'spending'])
        self.assertEqual(rows[rohini.pk]['reviewer_keys'], ['review'])
        self.assertEqual(rows[adm.pk]['remove'], {'admins': 'last_table'})
        self.assertEqual(rows[never.pk]['remove'], {'admins': 'not_arrived'})   # what the Remove answers
        self.assertEqual(rows[self.lead.pk]['remove'], {})       # an org admin is not theirs to act on
        self.assertTrue(rows[self.lead.pk]['lead'])


class OrgAdminJoinsReviewers(_Base):
    def test_self_add_works_and_keeps_the_stored_keys_with_review_first(self):
        # M3a A6: the row is the shape 0098 left it in; Add adds 'review' and keeps every stored key.
        self.lead_signs_in()                       # S6b Q1: the org admin joins Reviewers once a member
        self.assertEqual(self.fresh(self.lead).permissions, list(ORG_ADMIN_MIGRATED))
        self.assertIn(self.lead.pk, self.candidates(self.lead, 'reviewers'))
        r = self.act(self.lead, 'reviewers', self.lead, 'add')
        self.assertEqual(r.status_code, 200, r.content[:300])
        lead = self.fresh(self.lead)
        self.assertEqual(lead.permissions, ['review', *ORG_ADMIN_MIGRATED])
        self.assertEqual(lead.role, 'org_admin')
        self.assertEqual(sp.resolve(lead), ('review', 'see_all', 'scholars', 'qc', 'spending', 'award_withdraw_approve',
                                              'manage_team'))
        self.assertEqual(st.tables(lead), ('admins', 'reviewers'))

    def test_an_org_admin_row_is_read_strictly_since_m3a(self):
        # M3a A1: the stored list is read (0098 replaced every leftover key); manage_team (O15) comes with
        # Organisation admin powers (S2 / M4a: the stored `organisation.admin`, no longer the role).
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(permissions=['payments_approve', 'payments_check'])
        lead = self.fresh(self.lead)
        self.assertEqual(sp.resolve(lead), ('payments_check', 'payments_approve'))
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(
            permissions=['payments_approve', 'payments_check', sp.ORG_ADMIN_KEY])
        lead = self.fresh(self.lead)
        self.assertEqual(sp.resolve(lead), ('payments_check', 'payments_approve', 'manage_team'))
        self.assertFalse(st.in_reviewers(lead))
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(permissions=None)
        lead = self.fresh(self.lead)
        self.assertEqual(sp.resolve(lead), sp.preset_for('org_admin'))     # NULL reads as the full set
        self.assertFalse(lead.has_perm('payments_approve'))

    def test_the_generic_editor_opens_the_lead_to_a_super_only(self):
        # M3c (D1): a super may edit an organisation admin's card; a fellow organisation admin may not.
        caller = make_admin('super', super_admin=True)
        r = authed_client(caller).patch(f'/api/v1/admin/admins/{self.lead.pk}/permissions/',
                                        {'permissions': ['review', 'see_all', 'qc']}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        stored = self.fresh(self.lead).permissions        # a body without page keys keeps them (M2b)
        self.assertEqual(stored[:4], ['review', 'see_all', 'scholars', 'qc'])   # scholars.approve implies scholars
        self.assertEqual(set(stored[4:]), set(ORG_ADMIN_MIGRATED) - set(sp.ORG_ADMIN_KEYS))
        fellow = make_admin('org_admin', owning_org=self.org)
        r = authed_client(fellow).patch(f'/api/v1/admin/admins/{self.lead.pk}/permissions/',
                                        {'permissions': ['see_all']}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_a_fellow_org_admin_cannot_add_them(self):
        fellow = make_admin('org_admin', owning_org=self.org)
        self.assertEqual(self.act(fellow, 'reviewers', self.lead, 'add').status_code, 404)
        self.assertNotIn(self.lead.pk, self.candidates(fellow, 'reviewers'))
        self.assertEqual(self.fresh(self.lead).permissions, list(ORG_ADMIN_MIGRATED))

    def test_an_admin_cannot_add_an_org_admin_manage_team_is_no_door(self):
        adm = make_admin('admin', owning_org=self.org, permissions=['see_all', 'manage_team'], first_seen_at=None)
        self.assertNotIn('manage_team', sp.resolve(adm))
        self.assertEqual(self.act(adm, 'reviewers', self.lead, 'add').status_code, 403)
        self.assertEqual(self.fresh(self.lead).permissions, list(ORG_ADMIN_MIGRATED))

    def test_another_organisation_is_refused(self):
        theirs = make_admin('org_admin', owning_org=self.other)
        self.assertEqual(self.act(self.lead, 'reviewers', theirs, 'add').status_code, 404)
        self.assertEqual(self.act(theirs, 'reviewers', self.lead, 'add').status_code, 404)

    def test_a_super_may_add_and_remove_them(self):
        caller = make_admin('super', super_admin=True)
        self.lead_signs_in()                       # S6b Q1: only a member joins a role
        self.assertEqual(self.act(caller, 'reviewers', self.lead, 'add').status_code, 200)
        self.assertEqual(self.act(caller, 'reviewers', self.lead, 'remove').status_code, 200)
        self.assertEqual(self.fresh(self.lead).permissions, list(ORG_ADMIN_MIGRATED))   # M3a A6: not NULL

    def test_self_remove_takes_only_review_and_is_refused_with_open_cases(self):
        self.lead_signs_in()                       # S6b Q1: only a member joins a role
        self.assertEqual(self.act(self.lead, 'reviewers', self.lead, 'add').status_code, 200)
        app = make_application('assigned', reviewer=self.lead, cohort=self.cohort)
        self.assertEqual(self.act(self.lead, 'reviewers', self.lead, 'remove').json()['code'], 'has_open_cases')
        app.delete()
        self.assertEqual(self.act(self.lead, 'reviewers', self.lead, 'remove').status_code, 200)
        lead = self.fresh(self.lead)
        self.assertEqual(lead.permissions, list(ORG_ADMIN_MIGRATED))          # M3a A6: the keys stay
        self.assertEqual(sp.resolve(lead), sp.preset_for('org_admin'))
        self.assertEqual(st.tables(lead), ('admins',))

    def test_they_join_the_reviewers_list_and_the_assignment_picker(self):
        from apps.scholarship.services import may_assign_to
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(first_seen_at=timezone.now())   # M2d A1
        listed = lambda: {r['id'] for r in authed_client(self.lead).get(  # noqa: E731 — short local helper in a test
            '/api/v1/admin/reviewers/').json()['reviewers']}
        self.assertNotIn(self.lead.pk, listed())
        self.assertFalse(may_assign_to(self.lead, self.lead))
        self.act(self.lead, 'reviewers', self.lead, 'add')
        self.assertIn(self.lead.pk, listed())
        # M3b E3 (owner 2026-11-14): nobody gives a case to themselves; the other org admin and a super may.
        self.assertFalse(may_assign_to(self.fresh(self.lead), self.fresh(self.lead)))
        fellow = make_admin('org_admin', owning_org=self.org)
        self.assertTrue(may_assign_to(fellow, self.fresh(self.lead)))
        self.assertTrue(may_assign_to(make_admin('super', super_admin=True), self.fresh(self.lead)))
        for caller, picks in ((self.lead, False), (fellow, True)):
            rows = authed_client(caller).get('/api/v1/admin/scholarship/assignable-admins/').json()
            rows = rows.get('admins', rows) if isinstance(rows, dict) else rows
            mine = [a for a in rows if a.get('id') == self.lead.pk]
            self.assertEqual(len(mine), 1)                      # still LISTED (bug #66)
            self.assertIs(mine[0].get('assignable'), picks)

    def test_after_a_self_add_self_qc_still_blocks_their_own_reviewed_case(self):
        self.act(self.lead, 'reviewers', self.lead, 'add')
        app = make_application('awaiting_qc', outcome='recommend', reviewer=self.lead, cohort=self.cohort)
        app.refresh_from_db()
        self.assertEqual(app.status, 'interviewed')
        r = authed_client(self.lead).post(
            f'/api/v1/admin/scholarship/applications/{app.pk}/qc-decision/',
            {'decision': 'accept'}, format='json')
        self.assertEqual(r.status_code, 403, r.content[:300])
        self.assertIn(r.json()['code'], ('self_qc_forbidden', 'self_verdict_qc_forbidden'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class Invitations(TestCase):
    def setUp(self):
        self.org = make_org()
        self.lead = make_admin('org_admin', owning_org=self.org)

    def test_only_admin_and_reviewer_are_invitable_and_old_kinds_stay_cancellable(self):
        r = authed_client(self.lead).get('/api/v1/admin/invitations/?kind=admins')
        self.assertEqual(r.json()['invitable_roles'], ['admin'])
        self.assertEqual(list(invitations.KIND_CANCELLABLE_ROLES['admins']), ['admin', 'finance'])   # S6b: per row
        r = authed_client(self.lead).get('/api/v1/admin/invitations/?kind=reviewers')
        self.assertEqual(r.json()['invitable_roles'], ['reviewer'])

    def test_an_org_admin_may_no_longer_invite_finance_or_qc(self):
        for role in ('finance', 'qc'):
            r = authed_client(self.lead).post('/api/v1/admin/invite/', {
                'email': f'{role}@new.test', 'name': 'N', 'role': role}, format='json')
            self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'), role)

    def test_a_new_admin_row_stores_exactly_see_all_and_scholars(self):
        from apps.courses import staff_reinvite
        row, _, err = staff_reinvite.provision(None, email='new.admin@x.test', name='N', role='admin',
                                               org=None, owning_org=self.org)
        self.assertIsNone(err)
        self.assertEqual((row.role, row.permissions), ('member', []))   # S6b: a bare account until sign-in
        self.assertEqual(st.invite_account('admin'), ('member', []))
        self.assertEqual(st.invite_permissions('admin'), ['see_all', 'scholars', *v2.ADMIN_PRESET_V2])   # the join
        rev, _, _ = staff_reinvite.provision(None, email='new.rev@x.test', name='N', role='reviewer',
                                             org=None, owning_org=self.org)
        self.assertEqual((rev.role, rev.permissions), ('member', []))  # S6b: bare; the preset joins at sign-in

    def test_only_an_admin_starts_below_its_preset(self):
        self.assertEqual(st.invite_permissions('admin'), ['see_all', 'scholars', *v2.ADMIN_PRESET_V2])
        self.assertEqual(st.invite_permissions('reviewer'), ['review'])   # S6a: the preset as a list
        # S6c (TD-663): `finance` is no team role, so no new invitation writes it (before: ['payments_approve']);
        # an old open finance invitation joins as its successor (`staff_membership.join_invited`, `label_of`).
        self.assertIsNone(st.invite_permissions('finance'))

    def test_an_old_pending_finance_or_qc_invitation_still_accepts_onto_todays_preset(self):
        for role in ('finance', 'qc', 'admin'):
            account = make_admin(role, owning_org=self.org, first_seen_at=None)     # written when it was sent, before T2
            inv = invitations.create_or_refresh(
                audience='staff', email=account.email, role=role, organisation=self.org,
                partner_admin=account, credential_issued=True, ttl_days=7)
            r = authed_client(account).get('/api/v1/admin/role/')
            self.assertEqual(r.status_code, 200, role)
            account.refresh_from_db()
            self.assertIsNotNone(account.first_seen_at, role)
            # M2b: an admin row is the shape 0097 left it in (preset materialised + ADMIN_PRESET_V2); S4: then
            # 0101 appended Manage scholar files (pending rows alike, so a Restore gives back what was held).
            self.assertEqual(account.permissions,
                             [*sp.preset_for(role), *v2.ADMIN_PRESET_V2, 'scholars.approve'] if role == 'admin'
                             else None, role)
            # S6c: a leftover NULL row reads what its retired label held (`LEGACY_PRESETS`, frozen): the same
            # keys as before the label was retired, so no one gains or loses.
            held = sp.LEGACY_PRESETS.get(role, sp.preset_for(role))
            self.assertEqual(sp.resolve(account), held, role)
            self.assertEqual(r.json()['permissions'], list(held), role)
            inv.refresh_from_db()
            self.assertEqual(invitations.status_of(inv), 'accepted', role)

    def test_an_old_pending_finance_invitation_may_still_be_cancelled_by_the_org_admin(self):
        account = make_admin('finance', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=account.pk).update(supabase_user_id=None)
        inv = invitations.create_or_refresh(
            audience='staff', email=account.email, role='finance', organisation=self.org,
            partner_admin=account, credential_issued=False, ttl_days=7)
        r = authed_client(self.lead).post(f'/api/v1/admin/invitations/{inv.pk}/cancel/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertTrue(Invitation.objects.filter(pk=inv.pk, revoked_at__isnull=False).exists())


class PaymentChainUnchanged(TestCase):
    """Maker != checker != approver, re-read through T2's derivation: a finance-only person is an Admin
    holding `payments_approve`, and nothing T2 does gives a key without an explicit Add or tick."""

    def test_a_finance_person_is_an_admin_with_approve_and_the_chain_reads_keys(self):
        org = make_org()
        fin = make_admin('finance', owning_org=org)
        self.assertEqual(st.tables(fin), ('admins',))
        self.assertEqual(sta.table_keys(fin, sta.ADMINS), ['payments_approve'])
        self.assertTrue(fin.has_perm('payments_approve'))
        self.assertFalse(fin.has_perm('payments_prepare'))
        adm = make_admin('admin', owning_org=org)
        self.assertTrue(adm.has_perm('payments_prepare'))
        self.assertFalse(adm.has_perm('payments_approve'))
        self.assertEqual([a.pk for a in sp.holders(org, 'payments_approve')], [fin.pk])
        new = make_admin('admin', owning_org=org, permissions=['see_all'], first_seen_at=None)   # an invited Admin
        self.assertFalse(any(new.has_perm(k) for k in ('payments_prepare', 'payments_check',
                                                       'payments_approve', 'spending')))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ChangeRoleUnderT2(TestCase):
    """Review 2026-11-03 (lead ruling, revising Q3): the kept change-role endpoint may not route around T2.
    No switch INTO `finance` or `qc` (S6c: no choice any more, 400 `role_not_switchable`; before: 409 `label_retired`); a switch OUT keeps the resolved keys exactly."""

    def setUp(self):
        self.org = make_org()
        self.lead = make_admin('org_admin', owning_org=self.org)

    def switch(self, target, role, dry_run=False):
        return authed_client(self.lead).patch(f'/api/v1/admin/admins/{target.pk}/role/',
                                              {'role': role, 'dry_run': dry_run}, format='json')

    def test_no_switch_into_finance_or_qc(self):
        for start, into in (('admin', 'finance'), ('reviewer', 'qc')):
            person = make_admin(start, owning_org=self.org, first_seen_at=None)
            stored = person.permissions
            for dry in (True, False):
                r = self.switch(person, into, dry_run=dry)
                self.assertEqual((r.status_code, r.json()['code']), (400, 'role_not_switchable'), (start, dry))
            person.refresh_from_db()
            self.assertEqual((person.role, person.permissions), (start, stored))

    def test_finance_to_admin_keeps_exactly_payments_approve(self):
        fin = make_admin('finance', owning_org=self.org)
        r = self.switch(fin, 'admin', dry_run=True)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertFalse(r.json()['permissions_reset'])
        self.assertEqual(r.json()['consequences'], [])
        # TD-475 (A1.10a): the credit check is the KEY now, which the switch keeps, so nothing moves.
        self.assertIsNone(r.json()['consequence'])
        pages = v2.effective_v2_on_record(fin)
        self.assertEqual(self.switch(fin, 'admin').status_code, 200)
        fin.refresh_from_db()
        # S6c: the leftover row already reads as the Admin it becomes, so the switch stores nothing more (before
        # S6c it also stored ADMIN_PRESET_V2, a gain of the admin work pages that the D3 relabel never gives).
        self.assertEqual((fin.role, fin.permissions), ('admin', ['payments_approve']))
        self.assertEqual(sp.resolve(fin), ('payments_approve',))       # no gain (no see_all), no loss
        self.assertEqual(v2.effective_v2_on_record(fin), pages)       # no page key gained or lost

    def test_qc_to_reviewer_keeps_see_all_and_qc(self):
        qc = make_admin('qc', owning_org=self.org, permissions=['see_all', 'qc', 'spending'], first_seen_at=None)
        self.assertEqual(self.switch(qc, 'reviewer').status_code, 200)
        qc.refresh_from_db()
        self.assertEqual((qc.role, qc.permissions), ('reviewer', ['see_all', 'qc', 'spending']))

    def test_a_switch_out_keeps_both_parts_as_stored(self):
        # S6c: the old keys and the stored v2 part are both kept as they are (before S6c the v2 part grew to
        # ADMIN_PRESET_V2, so this row turned into the Admin preset; that was a gain of the admin work pages).
        # The row reads as an Admin already, so its Custom badge is the same on both sides of the switch.
        fin = make_admin('finance', owning_org=self.org, pre_s4=True,      # S4: the list as the preset holds it
                         permissions=['see_all', 'scholars', 'spending', 'payments_prepare'], first_seen_at=None)
        stored, custom, pages = list(fin.permissions), sp.is_custom(fin), v2.effective_v2_on_record(fin)
        self.assertEqual(self.switch(fin, 'admin').status_code, 200)
        fin.refresh_from_db()
        self.assertEqual((fin.role, fin.permissions), ('admin', stored))
        self.assertEqual((sp.is_custom(fin), v2.effective_v2_on_record(fin)), (custom, pages))


class MayActOnTheLockedRow(_Base):
    """Review 2026-11-03: `change` judges the caller again on the LOCKED row, so a target that moved out
    of the caller's remit between the view's check and the write is refused."""

    def test_a_target_that_left_the_callers_remit_is_refused_under_the_lock(self):
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=rev.pk).update(owning_organisation=self.other)   # moved meanwhile
        with self.assertRaises(sta.Refused) as caught:
            sta.change(rev.pk, sta.ADMINS, 'add', by=self.lead)
        self.assertEqual(caught.exception.code, 'not_found')
        self.assertIsNone(self.fresh(rev).permissions)

    def test_a_target_promoted_to_org_admin_meanwhile_is_refused(self):
        rev = make_admin('reviewer', owning_org=self.org, first_seen_at=None)
        PartnerAdmin.objects.filter(pk=rev.pk).update(role='org_admin')
        with self.assertRaises(sta.Refused) as caught:
            sta.change(rev.pk, sta.REVIEWERS, 'add', by=self.lead)
        self.assertEqual(caught.exception.code, 'not_found')
