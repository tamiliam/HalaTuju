"""Student maintenance S7d (2026-11-01): a STAFF member may ALSO be a mentor, on the same login.

Doors, each driven through the real endpoints where one exists:

- ADD (`admin/mentors/staff/`): org_admin / admin / reviewer of the caller's organisation only (S6c: a leftover
  qc row as a reviewer, a leftover finance row as an admin); a super, a source user, a mentor login, a revoked row
  → refused; already a mentor → 409; another
  organisation's staff → 404; an admin (read-only) and a reviewer → 403. No email; no invitation.
- IN: the staff mentor reaches the 7c desk AND keeps every staff route of their role; a staff member
  WITHOUT a mentor record is refused the desk; `admin/role/` says `mentoring`. S6e 1c: My students' doors are
  gone, so "the desk" is the mentor path on the Scholars doors (the list's `mentee_ids`, the file, a meeting as a
  mentor entry) and "refused the desk" is its one gate shut (`mentor_desk.mentor_of`, My students' own 403).
- OUT, each ending the open assignments ("Mentor stopped mentoring", no email, a line on each file), the
  staff login exactly as it was unless the staff action itself changes it: Stop mentoring; People →
  Revoke; a staff invitation's Cancel; People → Delete (refused once they have mentored); Admin →
  Finance. Mentor again brings the mentor back, never an assignment; a Restore or a role change back
  brings nothing back.
- 7a's mentor doors refuse a staff mentor, and `_switch_off` is NEVER reached for one.
- A LEFTOVER FINANCE ROW mentors as the Admin it reads as (S6c; before, the 2026-11-01 lead ruling refused it).
- READERS: the Mentors list's tag and counts, the student's tab (the phone only once switched on),
  the profile's rules (`works_with_students`, `mentoring_area`), the self-mentor rule.
"""
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.courses.models import PartnerAdmin
from apps.scholarship import invitations, mentor_desk, mentor_invite, mentoring, staff_mentor
from apps.scholarship.models import (
    Invitation, Mentor, MentorAssignment, MentoringSession, ReviewerProfile, StudentActivity,
)
from apps.scholarship.staff_contact import new_profile_defaults, works_with_students
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_org, make_student,
)
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.views_admin.base import reads_application

MENTORS = '/api/v1/admin/mentors/'
STAFF = '/api/v1/admin/mentors/staff/'
SCHOLARS = '/api/v1/admin/scholarship/scholars/'   # S6e 1c: the mentor path (My students removed)
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
SUPABASE = ('apps.courses.supabase_admin.kill_temp_password', 'apps.courses.supabase_admin.set_password',
            'apps.courses.supabase_admin.delete_auth_user', 'apps.courses.supabase_admin.issue_temp_password')


def desk_shut(login):
    """The mentor path's one gate is shut for ``login`` (My students' 403 until S6e 1c)."""
    return mentor_desk.mentor_of(PartnerAdmin.objects.get(pk=login.pk)) is None


def tab(app_id):
    return f'/api/v1/admin/scholarship/scholars/{app_id}/mentoring/'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='NUR AISYAH', contact_email='aisyah@example.test'))
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org, name='Siti Rahmah')
        self.lead2 = make_admin('org_admin', owning_org=self.org)   # so a revoke is never the last one
        seen = {'first_seen_at': timezone.now()}   # S6b: a staff mentor is a MEMBER (signed in), or mentors nobody
        self.officer = make_admin('admin', owning_org=self.org, name='Encik Faizal', **seen)
        self.reviewer = make_admin('reviewer', owning_org=self.org, name='Ravi Kumar', **seen)
        self.qc = make_admin('qc', owning_org=self.org, **seen)
        self.finance = make_admin('finance', owning_org=self.org, **seen)
        self.kavitha = make_mentor(self.org)
        mail.outbox.clear()

    def add(self, target, caller=None):
        return authed_client(caller or self.lead).post(STAFF, {'admin_id': target.pk}, format='json')

    def added(self, target):
        r = self.add(target)
        self.assertEqual(r.status_code, 201, r.content)
        target.refresh_from_db()
        return target.mentor

    def act(self, mentor, action, caller=None):
        return authed_client(caller or self.lead).post(f'{MENTORS}{mentor.pk}/{action}/', {}, format='json')

    def assign(self, mentor, app=None):
        r = authed_client(self.lead).post(tab((app or self.app).id) + 'assign/',
                                          {'mentor_id': mentor.pk, 'email_student': False}, format='json')
        self.assertEqual(r.status_code, 200, r.content)

    def open_count(self, mentor):
        return MentorAssignment.objects.filter(mentor=mentor, ended_at__isnull=True).count()

    def stop(self, mentor):
        """M1a (owner O5): Stop mentoring is refused while a scholar is still mentored; end the scholar's
        mentoring on their tab first, then stop."""
        if self.open_count(mentor):
            r = self.act(mentor, 'stop')
            self.assertEqual((r.status_code, r.json().get('code')), (409, 'has_scholars'), r.content)
            mentoring.end(self.lead, self.app)
        return self.act(mentor, 'stop')

    def login_snapshot(self, login):
        login.refresh_from_db()
        return (login.is_active, login.role, login.supabase_user_id, login.email, login.permissions,
                login.paused_at, list(Invitation.objects.filter(partner_admin=login)
                                      .values_list('pk', 'revoked_at', 'accepted_at')))


class TestAdding(_Base):
    def test_an_eligible_staff_member_is_added_with_no_email(self):
        invites = Invitation.objects.count()
        before = self.login_snapshot(self.officer)
        r = self.add(self.officer)
        self.assertEqual(r.status_code, 201, r.content)
        row = r.json()
        self.assertEqual((row['staff_role'], row['status'], row['name']), ('admin', 'active', 'Encik Faizal'))
        self.officer.refresh_from_db()
        self.assertEqual(self.officer.mentor.organisation_id, self.org.pk)
        self.assertTrue(self.officer.mentors_now)
        self.assertTrue(self.officer.is_staff_mentor and not self.officer.is_mentor)
        self.assertEqual(self.login_snapshot(self.officer), before)   # role, sign-in, invitations untouched
        self.assertEqual(Invitation.objects.count(), invites)
        self.assertEqual(mail.outbox, [])

    def test_every_eligible_role(self):
        # S6c: a leftover `qc` row reads as Reviewer and a leftover `finance` row as Admin (`label_of`, as D3
        # relabels them), so both may mentor as their successor may: no lock-out, and D3 changes no one.
        for who in (self.lead2, self.officer, self.reviewer, self.qc, self.finance):
            self.assertEqual(self.add(who).status_code, 201, who.role)

    def test_the_candidates_are_the_eligible_staff_of_the_organisation(self):
        other = make_admin('reviewer', owning_org=make_org())
        revoked = make_admin('reviewer', owning_org=self.org, is_active=False)
        source = make_admin('source_partner', owning_org=self.org)
        self.added(self.qc)
        ids = {s['id'] for s in authed_client(self.lead).get(STAFF).json()['staff']}
        # S6c: the leftover finance row reads as Admin (`label_of`), so it is offered as an Admin is.
        self.assertEqual(ids, {self.lead.pk, self.lead2.pk, self.officer.pk, self.reviewer.pk, self.finance.pk})
        for absent in (other, revoked, source, self.qc, mentoring._login(self.kavitha)):
            self.assertNotIn(absent.pk, ids)

    def test_the_refusals(self):
        revoked = make_admin('reviewer', owning_org=self.org, is_active=False)
        source = make_admin('source_partner', owning_org=self.org)
        org_super = make_admin('super', owning_org=self.org, super_admin=True)
        for who in (revoked, source, org_super, mentoring._login(self.kavitha)):   # S6c: finance reads as Admin
            r = self.add(who)
            self.assertEqual((r.status_code, r.json().get('code')), (400, 'not_eligible'), who.role)
            who.refresh_from_db()
            self.assertIsNone(who.mentor_id if who.role != 'mentor' else None)
        self.added(self.reviewer)
        r = self.add(self.reviewer)
        self.assertEqual((r.status_code, r.json().get('code')), (409, 'already_mentor'))
        # Stopped is still a mentor record: "Mentor again", never a second record.
        self.assertEqual(self.act(self.reviewer.mentor, 'stop').status_code, 200)
        self.assertEqual(self.add(self.reviewer).status_code, 409)
        self.assertEqual(Mentor.objects.filter(organisation=self.org).count(), 2)

    def test_who_may_add(self):
        other_lead = make_admin('org_admin', owning_org=make_org())
        self.assertEqual(self.add(self.reviewer, other_lead).status_code, 404)
        self.assertEqual(authed_client(other_lead).get(STAFF).json()['staff'][0]['id'], other_lead.pk)
        for caller in (self.officer, self.reviewer, self.qc, self.finance, mentoring._login(self.kavitha)):
            self.assertEqual(self.add(self.qc, caller).status_code, 403, caller.role)
            self.assertEqual(authed_client(caller).get(STAFF).status_code, 403, caller.role)
        sup = make_admin('super', super_admin=True)
        self.assertEqual(self.add(self.qc, sup).status_code, 201)
        self.qc.refresh_from_db()
        self.assertIsNotNone(self.qc.mentor_id)

    def test_a_bad_body(self):
        for body in ({}, {'admin_id': 'x'}, {'admin_id': True}):
            self.assertEqual(authed_client(self.lead).post(STAFF, body, format='json').status_code, 400)
        self.assertEqual(authed_client(self.lead).post(STAFF, {'admin_id': 999999}, format='json')
                         .status_code, 404)

    def test_an_existing_profile_stops_sharing_the_phone_unless_they_review(self):
        ReviewerProfile.objects.create(partner_admin=self.officer, phone='012-777 8899',
                                       share_phone_with_students=True)
        ReviewerProfile.objects.create(partner_admin=self.reviewer, phone='019-111 2222',
                                       share_phone_with_students=True)
        self.added(self.officer)
        self.added(self.reviewer)
        self.assertFalse(ReviewerProfile.objects.get(partner_admin=self.officer).share_phone_with_students)
        self.assertTrue(ReviewerProfile.objects.get(partner_admin=self.reviewer).share_phone_with_students)
        # A NEW profile for a staff mentor starts off too; a pure mentor keeps 7a's ON.
        self.assertEqual(new_profile_defaults(self.lead2), {'share_phone_with_students': False})
        self.added(self.lead2)
        self.assertEqual(new_profile_defaults(self.lead2), {'share_phone_with_students': False})
        self.assertEqual(new_profile_defaults(mentoring._login(self.kavitha)), {'share_phone_with_students': True})


class TestTheDesk(_Base):
    def test_a_staff_mentor_reaches_the_desk_and_keeps_their_staff_routes(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        client = authed_client(self.officer)
        r = client.get(SCHOLARS)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['mentee_ids'], [self.app.pk])
        self.assertEqual(client.get(f'{SCHOLARS}{self.app.pk}/').status_code, 200)
        r = client.post(f'{tab(self.app.pk)}sessions/', {'met_on': timezone.localdate().isoformat(),
                                                         'mode': 'video', 'notes': 'Hello.'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(MentoringSession.objects.get(application=self.app).logged_by_mentor)   # the mentor's entry
        # … and every staff page of an admin still answers.
        self.assertEqual(client.get('/api/v1/admin/admins/').status_code, 200)
        self.assertEqual(client.get(MENTORS).status_code, 200)
        self.assertEqual(client.get(tab(self.app.pk)).status_code, 200)
        role = client.get('/api/v1/admin/role/').json()
        self.assertEqual((role['role'], role['mentoring']), ('admin', True))

    def test_staff_without_a_mentor_record_are_refused_the_desk(self):
        for who in (self.lead, self.officer, self.reviewer, self.qc, self.finance):
            client = authed_client(who)
            self.assertTrue(desk_shut(who), who.role)
            self.assertFalse(client.get('/api/v1/admin/role/').json()['mentoring'])

    def test_staff_without_a_mentor_record_get_no_mentor_path_over_http(self):
        """S6e 1c review round 2 (L1): the refusal through the real doors, seat by seat. A seat with the `scholars`
        key lists no mentee and does not act as a mentor, and its file is not its mentee's; the phone and email
        come only with the Applications read of the case (`reads_application`). Without the key: 403 on both."""
        self.assign(self.kavitha)                       # the scholar HAS a mentor, just not any of these seats
        scholars_only = make_admin('admin', owning_org=self.org, permissions=['scholars'], pre_m2b=True,
                                   joined=False, first_seen_at=timezone.now())
        #: `{seat: (list and file status, the contact on the file)}`.
        expected = {'lead': (200, True), 'officer': (200, True), 'reviewer': (403, False), 'qc': (403, False),
                    'finance': (403, False), 'scholars_only': (200, False)}
        seats = {'lead': self.lead, 'officer': self.officer, 'reviewer': self.reviewer, 'qc': self.qc,
                 'finance': self.finance, 'scholars_only': scholars_only}
        for name, who in seats.items():
            with self.subTest(seat=name):
                code, contact = expected[name]
                client = authed_client(who)
                listed, opened = client.get(SCHOLARS), client.get(f'{SCHOLARS}{self.app.pk}/')
                self.assertEqual((listed.status_code, opened.status_code), (code, code))
                if code != 200:
                    continue
                self.assertEqual((listed.json()['mentee_ids'], listed.json()['acts_as_mentor']), ([], False))
                self.assertIn(self.app.pk, [r['id'] for r in listed.json()['results']])     # listed, not theirs
                body = opened.json()
                self.assertIs(body['is_your_mentee'], False)
                self.assertEqual(('phone' in body, 'email' in body), (contact, contact))
                self.assertEqual(contact, reads_application(who, self.app))

    def test_a_staff_mentor_never_mentors_themself(self):
        self.officer.email = 'aisyah@example.test'
        self.officer.save(update_fields=['email'])
        mentor = self.added(self.officer)
        r = authed_client(self.lead).post(tab(self.app.id) + 'assign/', {'mentor_id': mentor.pk}, format='json')
        self.assertEqual(r.json().get('code'), 'own_application')

    def test_a_pause_keeps_mentoring(self):
        mentor = self.added(self.reviewer)
        self.assign(mentor)
        PartnerAdmin.objects.filter(pk=self.reviewer.pk).update(paused_at=timezone.now())
        self.reviewer.refresh_from_db()
        self.assertTrue(self.reviewer.mentors_now)
        self.assertEqual(authed_client(self.reviewer).get(SCHOLARS).json()['mentee_ids'], [self.app.pk])


class TestTheWaysOut(_Base):
    def _stopped(self, mentor, login):
        mentor.refresh_from_db()
        login.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        self.assertEqual(self.open_count(mentor), 0)
        self.assertFalse(login.mentors_now)
        ended = MentorAssignment.objects.filter(mentor=mentor).latest('id')
        self.assertEqual(ended.end_reason, mentoring.REASON_STOPPED)
        line = StudentActivity.objects.filter(application=self.app, event='mentor_ended').latest('id')
        self.assertEqual(line.meta['cause'], 'mentor_stopped')
        self.assertEqual(mail.outbox, [])
        self.assertTrue(desk_shut(login))

    def test_stop_mentoring_never_touches_the_staff_login(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        before = self.login_snapshot(self.officer)
        with patch(SUPABASE[0]) as kill, patch(SUPABASE[1]) as setpw, patch(SUPABASE[2]) as drop, \
                patch(SUPABASE[3]) as issue:
            refused = self.act(mentor, 'stop')
            # M1a (owner O5): refused while the scholar is still mentored, and nothing is ended.
            self.assertEqual((refused.status_code, refused.json()['code'], refused.json()['scholars_now']),
                             (409, 'has_scholars', 1))
            self.assertEqual(self.open_count(mentor), 1)
            mentor.refresh_from_db()
            self.assertIsNone(mentor.deactivated_at)
            r = self.stop(mentor)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()['status'], r.json()['ended']), ('inactive', 0))
        for m in (kill, setpw, drop, issue):
            m.assert_not_called()
        self.assertEqual(self.login_snapshot(self.officer), before)
        mentor.refresh_from_db()
        self.officer.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        self.assertFalse(self.officer.mentors_now)
        self.assertEqual(mail.outbox, [])
        self.assertTrue(desk_shut(self.officer))
        self.assertEqual(authed_client(self.officer).get('/api/v1/admin/admins/').status_code, 200)
        self.assertEqual(self.act(mentor, 'stop').json().get('code'), 'not_active')

    def test_mentor_again_restores_the_mentor_and_no_assignment(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        self.stop(mentor)
        r = self.act(mentor, 'resume')
        self.assertEqual((r.status_code, r.json()['status']), (200, 'active'))
        self.officer.refresh_from_db()
        self.assertTrue(self.officer.mentors_now)
        self.assertEqual(self.open_count(mentor), 0)
        self.assertEqual(self.act(mentor, 'resume').json().get('code'), 'active')
        self.assertEqual(mail.outbox, [])

    def test_seven_a_doors_refuse_a_staff_mentor_and_switch_off_is_never_reached(self):
        mentor = self.added(self.officer)
        before = self.login_snapshot(self.officer)
        with patch.object(mentor_invite, '_switch_off', side_effect=AssertionError('reached')) as off:
            for action in ('deactivate', 'revoke', 'resend', 'reactivate'):
                r = self.act(mentor, action)
                self.assertEqual((r.status_code, r.json().get('code')), (400, 'staff_mentor'), action)
            r = authed_client(self.lead).patch(f'{MENTORS}{mentor.pk}/', {'name': 'X'}, format='json')
            self.assertEqual((r.status_code, r.json().get('code')), (400, 'staff_mentor'))
            # … and the functions themselves, should any later door call them.
            self.assertEqual(mentor_invite.deactivate(self.lead, mentor, self.officer), (False, 'staff_mentor'))
            self.assertEqual(mentor_invite.revoke_invite(self.lead, mentor, self.officer), (False, 'staff_mentor'))
            self.assertEqual(mentor_invite.reactivate(self.lead, mentor, self.officer)[2], 'staff_mentor')
            self.assertEqual(mentor_invite.resend_invite(self.lead, mentor, self.officer)[1], 'staff_mentor')
            self.assertEqual(mentor_invite.edit(self.lead, mentor, self.officer, name='X')[2], 'staff_mentor')
            off.assert_not_called()
        self.assertEqual(mentor_invite._switch_off(self.lead, mentor, self.officer), (False, 'staff_mentor'))
        self.assertEqual(self.login_snapshot(self.officer), before)
        mentor.refresh_from_db()
        self.assertIsNone(mentor.deactivated_at)

    def test_a_pure_mentor_keeps_its_own_doors(self):
        for action in ('stop', 'resume'):
            r = self.act(self.kavitha, action)
            self.assertEqual((r.status_code, r.json().get('code')), (400, 'not_staff'))

    def test_a_revoke_is_refused_with_scholars_and_a_restore_does_not_bring_mentoring_back(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        url = f'/api/v1/admin/admins/{self.officer.pk}/revoke/'
        # Owner O18: Suspend is refused while they mentor anyone, and nothing is ended.
        r = authed_client(self.lead).patch(url, {'action': 'revoke'}, format='json')
        self.assertEqual((r.status_code, r.json()['code'], r.json()['scholars_now']), (409, 'has_scholars', 1))
        self.assertEqual(self.open_count(mentor), 1)
        self.officer.refresh_from_db()
        mentor.refresh_from_db()
        self.assertTrue(self.officer.is_active)
        self.assertIsNone(mentor.deactivated_at)
        MentorAssignment.objects.filter(mentor=mentor, ended_at__isnull=True).update(ended_at=timezone.now())
        r = authed_client(self.lead).patch(url, {'action': 'revoke'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.officer.refresh_from_db()
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        self.assertFalse(self.officer.mentors_now)
        self.assertFalse(self.officer.is_active)   # the staff action's own change
        authed_client(self.lead).patch(f'/api/v1/admin/admins/{self.officer.pk}/revoke/',
                                       {'action': 'restore'}, format='json')
        self.officer.refresh_from_db()
        mentor.refresh_from_db()
        self.assertTrue(self.officer.is_active)
        self.assertIsNotNone(mentor.deactivated_at)
        self.assertFalse(self.officer.mentors_now)
        self.assertEqual(self.act(mentor, 'resume').status_code, 200)   # by hand, it can

    def test_mentor_again_is_refused_for_a_revoked_login(self):
        mentor = self.added(self.reviewer)
        authed_client(self.lead).patch(f'/api/v1/admin/admins/{self.reviewer.pk}/revoke/',
                                       {'action': 'revoke'}, format='json')
        self.assertEqual(self.act(mentor, 'resume').json().get('code'), 'not_eligible')

    def test_cancelling_a_staff_invitation_is_refused_while_they_mentor(self):
        # S1b (owner, 2026-11-19): Cancel ARCHIVES the invitee, so it takes the archive's refusal (owner O7,
        # "refuse, never end"): 409 `has_unfinished_work` while they mentor anybody, and nothing changes.
        # S6b: only a member (signed in) is assigned, so the assignment is made first and the row then reads
        # as never signed in — the shape a pre-S6b staff mentor's open assignment can still have.
        invitee = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        mentor = self.added(invitee)
        self.assign(mentor)
        PartnerAdmin.objects.filter(pk=invitee.pk).update(first_seen_at=None)
        inv = invitations.create_or_refresh(audience='staff', email=invitee.email, name=invitee.name,
                                            role='reviewer', organisation=self.org, partner_admin=invitee,
                                            invited_by=self.lead, credential_issued=False)
        r = authed_client(self.lead).post(f'/api/v1/admin/invitations/{inv.pk}/cancel/', {}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (409, 'has_unfinished_work'), r.content)
        self.assertEqual(r.json()['work']['mentors']['scholars_now'], 1)
        mentor.refresh_from_db()
        invitee.refresh_from_db()
        inv.refresh_from_db()
        self.assertIsNone(mentor.deactivated_at)
        self.assertEqual(self.open_count(mentor), 1)
        self.assertTrue(invitee.is_active)
        self.assertIsNone(invitee.archived_at)
        self.assertIsNone(inv.revoked_at)

    def test_a_re_invite_of_a_switched_off_staff_mentor_is_a_new_start(self):
        from apps.courses import staff_reinvite
        invitee = make_admin('admin', owning_org=self.org)
        mentor = self.added(invitee)
        staff_mentor.leave(invitee, by='x')
        PartnerAdmin.objects.filter(pk=invitee.pk).update(is_active=False, first_seen_at=None,
                                                          supabase_user_id=None)
        invitee.refresh_from_db()
        # Even to a role or an organisation the old mentor record could never bind to.
        row, _, err = staff_reinvite.bring_back(invitee, name='N', role='partner', org=None,
                                                owning_org=make_org(), temp_password=None)
        self.assertIsNone(err)
        self.assertIsNone(row.mentor_id)
        self.assertFalse(row.mentors_now)
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)

    def test_delete_is_refused_once_they_have_mentored(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        self.act(mentor, 'stop')
        PartnerAdmin.objects.filter(pk=self.officer.pk).update(first_seen_at=None)   # S6b: Delete needs never-signed-in
        r = authed_client(self.lead).delete(f'/api/v1/admin/admins/{self.officer.pk}/')
        self.assertEqual((r.status_code, r.json().get('code')), (409, 'has_work'))
        self.assertEqual(r.json()['work'], {'scholars_mentored': 1})
        self.assertTrue(PartnerAdmin.objects.filter(pk=self.officer.pk).exists())

    def test_a_never_assigned_staff_mentor_may_be_deleted(self):
        mentor = self.added(self.officer)
        PartnerAdmin.objects.filter(pk=self.officer.pk).update(first_seen_at=None)   # S6b: Delete needs never-signed-in
        r = authed_client(self.lead).delete(f'/api/v1/admin/admins/{self.officer.pk}/')
        self.assertEqual(r.status_code, 200, r.content)
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        listed = {m['id'] for m in authed_client(self.lead).get(MENTORS).json()['mentors']}
        self.assertNotIn(mentor.pk, listed)

    def test_admin_to_finance_is_refused_and_mentoring_is_untouched(self):
        # Team tables T2 (review 2026-11-03): no switch INTO finance any more (S6c: 400 `role_not_switchable`; before: 409 `label_retired`), so this
        # way out of mentoring is gone; the staff mentor keeps mentoring.
        mentor = self.added(self.officer)
        self.assign(mentor)
        url = f'/api/v1/admin/admins/{self.officer.pk}/role/'
        for dry in (True, False):
            r = authed_client(self.lead).patch(url, {'role': 'finance', 'dry_run': dry}, format='json')
            self.assertEqual((r.status_code, r.json()['code']), (400, 'role_not_switchable'))
        self.officer.refresh_from_db()
        self.assertEqual(self.officer.role, 'admin')
        self.assertTrue(self.officer.mentors_now)
        self.assertEqual(self.open_count(mentor), 1)

    def test_qc_to_reviewer_keeps_mentoring(self):
        PartnerAdmin.objects.filter(pk=self.reviewer.pk).update(role='qc')
        self.reviewer.refresh_from_db()
        mentor = self.added(self.reviewer)
        self.assign(mentor)
        url = f'/api/v1/admin/admins/{self.reviewer.pk}/role/'
        self.assertFalse(authed_client(self.lead).patch(url, {'role': 'reviewer', 'dry_run': True},
                                                        format='json').json()['stops_mentoring'])
        self.assertEqual(authed_client(self.lead).patch(url, {'role': 'reviewer'}, format='json').status_code, 200)
        self.reviewer.refresh_from_db()
        self.assertTrue(self.reviewer.mentors_now)
        self.assertEqual(self.open_count(mentor), 1)


class TestALeftoverFinanceRowMentorsAsAnAdmin(_Base):
    """Lead ruling 2026-11-01 kept a finance row from ever mentoring actively. S6c (TD-663): `finance` is retired
    and a leftover row reads as the Admin that D3 relabels it to (`staff_permissions.label_of`), so it may be
    added and may Mentor again exactly as an Admin may, before and after D3 alike (D3 changes no one). The
    readers still ask the mentor RECORD only (S6b), so a stopped record reads as not mentoring."""

    def test_through_every_door(self):
        # The role change into finance is gone; a LEGACY finance row (made by the old switch, which stopped the
        # mentoring in the same write) is reproduced here.
        mentor = self.added(self.officer)
        r = authed_client(self.lead).patch(f'/api/v1/admin/admins/{self.officer.pk}/role/', {'role': 'finance'},
                                           format='json')
        self.assertEqual(r.json()['code'], 'role_not_switchable')
        staff_mentor.leave(self.officer, by='legacy')
        PartnerAdmin.objects.filter(pk=self.officer.pk).update(role='finance')
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        # While the record is stopped, every reader says no (the record, never the label):
        self.officer.refresh_from_db()
        self.assertFalse(self.officer.mentors_now)
        self.assertFalse(works_with_students(self.officer))
        self.assertTrue(desk_shut(self.officer))
        self.assertFalse(authed_client(self.officer).get('/api/v1/admin/role/').json()['mentoring'])
        self.assertNotIn(mentor.pk, [m['id'] for m in mentoring.assignable_mentors(self.app)])
        self.assertEqual(mentoring.refusal_for_mentor(self.app, mentor), 'mentor_inactive')
        # 7a's Reactivate: refused (a staff login).
        self.assertEqual(self.act(mentor, 'reactivate').json().get('code'), 'staff_mentor')
        # Mentor again: as for an Admin (S6c; before, refused `not_eligible`).
        self.assertEqual(self.act(mentor, 'resume').status_code, 200)
        self.officer.refresh_from_db()
        self.assertTrue(self.officer.mentors_now)
        # Add: a leftover finance row with no mentor record is added as an Admin is (before, `not_eligible`).
        self.assertEqual(self.add(self.finance).status_code, 201)


class TestTheReaders(_Base):
    def test_the_mentors_list_tags_and_counts(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        rows = {m['id']: m for m in authed_client(self.lead).get(MENTORS).json()['mentors']}
        self.assertEqual((rows[mentor.pk]['staff_role'], rows[mentor.pk]['scholars_now'],
                          rows[mentor.pk]['manageable']), ('admin', 1, True))
        self.assertIsNone(rows[self.kavitha.pk]['staff_role'])
        self.stop(mentor)
        body = authed_client(self.lead).get(MENTORS).json()
        self.assertEqual({m['id']: m['status'] for m in body['mentors']}[mentor.pk], 'inactive')
        self.assertEqual(body['counts']['inactive'], 1)
        # An admin reads the list and the tag, and acts on nothing.
        row = [m for m in authed_client(self.officer).get(MENTORS).json()['mentors'] if m['id'] == mentor.pk][0]
        self.assertFalse(row['manageable'])
        self.assertEqual(self.act(mentor, 'resume', self.officer).status_code, 403)

    def test_the_student_sees_the_phone_only_once_switched_on(self):
        ReviewerProfile.objects.create(partner_admin=self.officer, phone='012-777 8899', about='Programme lead.',
                                       english_fluency='fluent', share_phone_with_students=True)
        mentor = self.added(self.officer)
        self.assign(mentor)
        student = authed_client(self.app.profile.supabase_user_id)
        body = student.get('/api/v1/scholarship/bursary/mentoring/').json()
        self.assertEqual(set(body['mentor']), {'name', 'area', 'languages', 'other_language', 'about', 'email',
                                               'phone', 'since'})   # 7b's allowlist, unchanged
        self.assertEqual((body['mentor']['name'], body['mentor']['phone'], body['mentor']['about']),
                         ('Encik Faizal', '', 'Programme lead.'))
        r = authed_client(self.officer).patch('/api/v1/admin/me/', {'share_phone_with_students': True},
                                              format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(student.get('/api/v1/scholarship/bursary/mentoring/').json()['mentor']['phone'],
                         '012-777 8899')

    def test_the_profile_rules(self):
        client = authed_client(self.officer)
        self.assertNotIn('mentoring_area', client.get('/api/v1/admin/me/').json())
        self.assertEqual(client.patch('/api/v1/admin/me/', {'mentoring_area': 'X'}, format='json')
                         .json().get('code'), 'not_editable')
        self.assertEqual(client.get('/api/v1/admin/reviewer-profile/').status_code, 403)
        mentor = self.added(self.officer)
        me = client.get('/api/v1/admin/me/').json()
        self.assertEqual((me['mentoring_area'], me['share_phone_with_students'], me['role']), ('', False, 'admin'))
        r = client.patch('/api/v1/admin/me/', {'mentoring_area': 'Accounting, finance'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        mentor.refresh_from_db()
        self.assertEqual(mentor.area, 'Accounting, finance')
        self.assertEqual(client.patch('/api/v1/admin/me/', {'phone': ''}, format='json').json().get('code'),
                         'phone_required')
        self.assertEqual(client.get('/api/v1/admin/reviewer-profile/').status_code, 200)
        self.assertEqual(client.patch('/api/v1/admin/reviewer-profile/', {'paused': True}, format='json')
                         .json().get('code'), 'not_reviewable')
        # Stopped: back to their staff rule.
        self.act(mentor, 'stop')
        self.assertEqual(client.patch('/api/v1/admin/me/', {'phone': ''}, format='json').status_code, 200)
        self.assertEqual(client.get('/api/v1/admin/reviewer-profile/').status_code, 403)

    def test_the_mentoring_tab_names_the_staff_mentor(self):
        mentor = self.added(self.officer)
        self.assign(mentor)
        current = authed_client(self.lead).get(tab(self.app.pk)).json()['current']
        self.assertEqual((current['mentor_id'], current['name'], current['status']),
                         (mentor.pk, 'Encik Faizal', 'active'))
        offered = [m['id'] for m in mentoring.assignable_mentors(self.app)]
        self.assertIn(mentor.pk, offered)
        self.stop(mentor)
        self.assertNotIn(mentor.pk, [m['id'] for m in mentoring.assignable_mentors(self.app)])

    def test_leave_writes_nothing_for_anybody_but_a_staff_mentor(self):
        mentor = self.added(self.officer)
        self.assertEqual(staff_mentor.leave(self.reviewer), 0)
        self.assertEqual(staff_mentor.leave(mentoring._login(self.kavitha)), 0)
        self.kavitha.refresh_from_db()
        self.assertIsNone(self.kavitha.deactivated_at)
        self.assertEqual(PartnerAdmin.objects.filter(mentor=mentor).count(), 1)


class TestReviewFixes(_Base):
    """S7d adversarial review (2026-11-01): the staff phone, the races, a mentor never made staff."""

    # ── 1. a STAFF mentor's phone on staff screens follows the team rule ───────────────────────
    def _phone_on_staff_screens(self, mentor):
        # M1a (owner O16): the Mentors list carries no phone; the rule now reads on the person page.
        row = {m['id']: m for m in authed_client(self.lead).get(MENTORS).json()['mentors']}[mentor.pk]
        self.assertNotIn('phone', row)
        page = authed_client(self.lead).get(f'{MENTORS}{mentor.pk}/').json()
        tab_body = authed_client(self.lead).get(tab(self.app.pk)).json()
        return page['person']['profile']['phone'], (tab_body['current'] or {}).get('phone'), str(tab_body)

    def test_a_staff_mentor_phone_needs_team_sharing_before_and_after_stop(self):
        ReviewerProfile.objects.create(partner_admin=self.officer, phone='012-777 8899',
                                       share_phone_with_team=False)
        mentor = self.added(self.officer)
        self.assign(mentor)
        listed, on_tab, whole = self._phone_on_staff_screens(mentor)
        self.assertEqual((listed, on_tab), ('', ''))
        self.assertNotIn('012-777 8899', whole)
        self.stop(mentor)
        listed, on_tab, whole = self._phone_on_staff_screens(mentor)
        self.assertEqual((listed, on_tab), ('', None))
        self.assertNotIn('012-777 8899', whole)
        # Shown to the team: shown here too (People's own rule).
        ReviewerProfile.objects.filter(partner_admin=self.officer).update(share_phone_with_team=True)
        self.assertEqual(self._phone_on_staff_screens(mentor)[0], '012-777 8899')

    def test_a_reviewer_mentor_follows_the_reviewer_detail_and_a_mentor_login_is_unchanged(self):
        ReviewerProfile.objects.create(partner_admin=self.reviewer, phone='019-111 2222',
                                       share_phone_with_team=False)
        mentor = self.added(self.reviewer)
        self.assertEqual(self._phone_on_staff_screens(mentor)[0], '019-111 2222')   # holds `review`
        # A mentor login's own number, whatever its team switch (7a: the inviting organisation sees it).
        self.assertEqual(self._phone_on_staff_screens(self.kavitha)[0], '012-345 6789')

    # ── 2. a Revoke / Cancel racing an Add ────────────────────────────────────────────────────
    def test_leave_decides_on_the_row_as_it_is_now(self):
        stale = PartnerAdmin.objects.get(pk=self.officer.pk)   # read before the Add committed
        mentor = self.added(self.officer)
        self.assign(mentor)
        self.assertIsNone(stale.mentor_id)
        from apps.courses.views_admin import staff_mentor_leaves
        self.assertEqual(staff_mentor_leaves(stale, by='x'), 1)
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)
        self.assertEqual(self.open_count(mentor), 0)

    def test_a_revoked_login_is_never_assignable_even_if_its_mentor_was_left_on(self):
        mentor = self.added(self.officer)
        PartnerAdmin.objects.filter(pk=self.officer.pk).update(is_active=False)   # a race's leftover
        mentor.refresh_from_db()
        self.assertIsNone(mentor.deactivated_at)
        self.assertEqual(mentoring.refusal_for_mentor(self.app, mentor), 'mentor_inactive')
        self.assertNotIn(mentor.pk, [m['id'] for m in mentoring.assignable_mentors(self.app)])
        r = authed_client(self.lead).post(tab(self.app.id) + 'assign/', {'mentor_id': mentor.pk}, format='json')
        self.assertEqual(r.json().get('code'), 'mentor_inactive')
        row = {m['id']: m for m in authed_client(self.lead).get(MENTORS).json()['mentors']}[mentor.pk]
        self.assertEqual(row['status'], 'inactive')
        self.assertEqual(self.act(mentor, 'resume').json().get('code'), 'not_eligible')

    def test_a_mentor_record_with_no_login_is_never_assignable(self):
        orphan = Mentor.objects.create(organisation=self.org)
        self.assertEqual(mentoring.refusal_for_mentor(self.app, orphan), 'mentor_not_found')
        self.assertNotIn(orphan.pk, [m['id'] for m in mentoring.assignable_mentors(self.app)])

    def test_a_re_invite_stamps_a_mentor_left_on_by_a_race(self):
        from apps.courses import staff_reinvite
        mentor = self.added(self.officer)
        PartnerAdmin.objects.filter(pk=self.officer.pk).update(is_active=False, first_seen_at=None,
                                                               supabase_user_id=None)
        self.officer.refresh_from_db()
        row, _, err = staff_reinvite.bring_back(self.officer, name='N', role='admin', org=None,
                                                owning_org=self.org, temp_password=None)
        self.assertIsNone(err)
        self.assertIsNone(row.mentor_id)
        mentor.refresh_from_db()
        self.assertIsNotNone(mentor.deactivated_at)

    # ── 3. a pure mentor login is never turned into staff ─────────────────────────────────────
    def test_no_role_door_turns_a_mentor_login_into_staff(self):
        from apps.courses import staff_reinvite
        from apps.scholarship import staff_lifecycle
        login = mentoring._login(self.kavitha)
        for role in ('admin', 'finance', 'reviewer', 'qc', 'org_admin'):
            with self.assertRaises(staff_lifecycle.RoleChangeRefused):
                staff_lifecycle.change_role(login.pk, role)
            r = authed_client(self.lead).patch(f'/api/v1/admin/admins/{login.pk}/role/', {'role': role},
                                               format='json')
            self.assertEqual(r.status_code, 404)
        # A re-invite never reuses it, at either door.
        PartnerAdmin.objects.filter(pk=login.pk).update(is_active=False, first_seen_at=None,
                                                        supabase_user_id=None)
        login.refresh_from_db()
        self.assertFalse(staff_reinvite.may_reuse(self.lead, login))
        self.assertEqual(staff_reinvite.bring_back(login, name='N', role='reviewer', org=None,
                                                   owning_org=self.org, temp_password=None)[2], 'not_reusable')
        r = authed_client(self.lead).post('/api/v1/admin/invite/', {'email': login.email, 'name': 'N',
                                                                    'role': 'reviewer'}, format='json')
        self.assertEqual(r.status_code, 409)
        login.refresh_from_db()
        self.assertEqual((login.role, login.mentor_id), ('mentor', self.kavitha.pk))
