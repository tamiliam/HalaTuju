"""Sprint S6d part 3c (owner, 10 Dec 2026): the second Mentor key, "Super mentor" (`mentor.super`), the mentor's
`qc`. THE SWITCH ONLY: in S6f it will let a person see the mentoring of every scholar in the organisation and act on
what mentors escalate; today it grants nothing.

- The read rule: no marker reads it OFF, the opposite of `mentor.assigned` (no marker reads ON); a row with the
  marker reads what is stored.
- The ONE Mentors door serves it (`GET admin/mentors/<id>/` `switches.keys`, after `mentor.assigned` as `qc` sits
  after `review`) with `inactive: ['mentor.super']` ("Not active yet"), and `PATCH .../switches/` takes it with
  the same refusals and the same fail-closed write (`stored_with_switches`).
- Switching it off is never refused (it holds no scholars); `affected_scholars` counts `mentor.assigned` only.
- It never moves `mentor.assigned` or any other key, and switched ON it opens nothing: every mentor door, the
  Scholars list and the file answer exactly as when it is off.
- D4 (`store_mentor_switches`, not run live) stores it OFF for everyone.
"""
import json

from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import mentor_switches_admin as msa
from apps.scholarship import mentoring, staff_mentor
from apps.scholarship.management.commands import store_mentor_switches as d4
from apps.scholarship.models import MentoringSession, StaffPermissionChange, StudentActivity
from apps.scholarship.tests.factories import authed_client, make_admin
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor
from apps.scholarship.tests.test_s6d3b_mentor_assigned import _Base

SCHOLARS = '/api/v1/admin/scholarship/scholars/'
BOTH = [sp.MENTOR_ASSIGNED, sp.MENTOR_SUPER]


def _ids(body):
    """Every scholar id a list answer names (an `id` or `application_id`, at any depth)."""
    if isinstance(body, list):
        return {i for item in body for i in _ids(item)}
    if isinstance(body, dict):
        own = {v for k, v in body.items() if k in ('id', 'application_id') and isinstance(v, int)}
        return own | {i for v in body.values() for i in _ids(v)}
    return set()


def reload(row):
    return PartnerAdmin.objects.get(pk=row.pk)


class TestTheReadRule(TestCase):
    """Default OFF for Super mentor, next to default ON for Mentor assigned students."""

    def test_the_two_keys_in_the_reviewers_order(self):
        self.assertEqual(sp.MENTOR_KEYS, ('mentor.assigned', 'mentor.super'))      # as ('review', 'qc')
        self.assertEqual(sp.MENTOR_DEFAULT_ON, ('mentor.assigned',))
        self.assertEqual(sp.MENTOR_INACTIVE, ('mentor.super',))
        for key in sp.MENTOR_KEYS:
            self.assertNotIn(key, v2.V2_KEYS)
            self.assertNotIn(key, sp.CATALOGUE)
            self.assertNotIn(key, sp.IMPLIES)                                       # qc implies see_all; this nothing

    def test_no_marker_assigned_reads_on_and_super_reads_off(self):
        for stored in (None, [], ['scholars.view'], ['scholars.view', sp.MENTOR_SUPER]):   # a key without the marker
            with self.subTest(stored=stored):
                row = PartnerAdmin(role='mentor', permissions=stored)
                held = sp.mentor_switches_on_record(row)
                self.assertIn(sp.MENTOR_ASSIGNED, held)
                self.assertNotIn(sp.MENTOR_SUPER, held)

    def test_with_the_marker_each_key_reads_what_is_stored(self):
        for stored, held in (([sp.MENTOR_STORED], ()),
                             ([sp.MENTOR_STORED, sp.MENTOR_SUPER], (sp.MENTOR_SUPER,)),
                             ([sp.MENTOR_STORED, sp.MENTOR_ASSIGNED], (sp.MENTOR_ASSIGNED,)),
                             ([sp.MENTOR_STORED, sp.MENTOR_SUPER, sp.MENTOR_ASSIGNED], tuple(BOTH))):
            with self.subTest(stored=stored):
                self.assertEqual(sp.mentor_switches_on_record(PartnerAdmin(role='mentor', permissions=stored)), held)

    def test_a_null_team_row_stays_null_only_for_the_defaults(self):
        self.assertIsNone(sp.with_mentor_switches(None, sp.MENTOR_DEFAULT_ON, may_be_null=True))
        for on in (BOTH, (sp.MENTOR_SUPER,), ()):
            with self.subTest(on=on), self.assertRaises(ValueError):
                sp.with_mentor_switches(None, on, may_be_null=True)

    def test_the_write_value_stores_it_in_catalogue_order_and_moves_nothing_else(self):
        row = PartnerAdmin(pk=1, role='reviewer', permissions=['review', 'scholars.view'])
        out = sp.stored_with_switches(row, [sp.MENTOR_SUPER, sp.MENTOR_ASSIGNED])
        self.assertEqual(out, ['review', 'scholars.view', sp.MENTOR_STORED, *BOTH])
        self.assertEqual(sp.without_mentor_part(out), ['review', 'scholars.view'])


class _Super(_Base):
    """A mentor login holding one scholar (`_Base`), changed on the ONE Mentors door by their org admin."""

    def url(self, mentor=None):
        return f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/switches/'

    def put(self, keys, by=None, mentor=None, **extra):
        return authed_client(by or self.org_admin).patch(self.url(mentor), {'mentor_switches': keys, **extra},
                                                         format='json')

    def box(self, mentor=None):
        r = authed_client(self.org_admin).get(f'/api/v1/admin/mentors/{(mentor or self.mentor).pk}/')
        self.assertEqual(r.status_code, 200, r.content[:200])
        return r.json()['switches'], r.json()['history']

    def held(self, row=None):
        return sp.mentor_switches_on_record(reload(row or self.login))


class TestTheDoor(_Super):
    def test_the_box_offers_it_off_and_not_active_yet(self):
        box, history = self.box()
        self.assertEqual(box, {'keys': BOTH, 'held': [sp.MENTOR_ASSIGNED], 'inactive': [sp.MENTOR_SUPER],
                               'locked': [], 'may_change': True})
        self.assertEqual(history, [])

    def test_on_and_off_round_trip_never_blocked_while_scholars_are_held(self):
        self.assertEqual(mentoring.scholars_now([self.mentor.pk]), {self.mentor.pk: 1})
        dry = self.put(BOTH, dry_run=True)
        self.assertEqual((dry.status_code, dry.json()['changed'], dry.json()['affected_scholars']), (200, True, 0))
        self.assertEqual(self.held(), (sp.MENTOR_ASSIGNED,))                     # a dry run writes nothing
        for keys, held in ((BOTH, tuple(BOTH)), ([sp.MENTOR_ASSIGNED], (sp.MENTOR_ASSIGNED,))):
            with self.subTest(keys=keys):
                r = self.put(keys)
                self.assertEqual(r.status_code, 200, r.content)
                self.assertEqual((r.json()['changed'], r.json()['mentor_switches'], r.json()['affected_scholars']),
                                 (True, list(held), 0))
                self.assertEqual(self.held(), held)
                self.assertEqual(self.box()[0]['held'], list(held))
        self.assertEqual(mentoring.scholars_now([self.mentor.pk]), {self.mentor.pk: 1})   # nothing moved

    def test_off_never_blocked_when_assigned_is_off_too(self):
        mentoring.end_for_mentor(self.mentor, by='t', reason=mentoring.REASON_STOPPED, cause=mentoring.CAUSE_STOPPED)
        self.assertEqual(self.put([sp.MENTOR_SUPER]).status_code, 200)
        self.assertEqual(self.held(), (sp.MENTOR_SUPER,))
        r = self.put([])
        self.assertEqual((r.status_code, r.json()['affected_scholars']), (200, 0))
        self.assertEqual(self.held(), ())

    def test_the_has_scholars_block_stays_on_assigned_only(self):
        self.put(BOTH)
        r = self.put([sp.MENTOR_SUPER], dry_run=True)
        self.assertEqual((r.status_code, r.json()['code'], r.json()['affected_scholars']), (409, 'has_scholars', 1))
        self.assertEqual(self.held(), tuple(BOTH))

    def test_history_rows_name_it(self):
        self.put(BOTH)
        self.put([sp.MENTOR_ASSIGNED])
        rows = self.box()[1]
        self.assertEqual([(h['kind'], h['before'], h['after'], h['added'], h['removed']) for h in rows], [
            ('edit', BOTH, [sp.MENTOR_ASSIGNED], [], [sp.MENTOR_SUPER]),          # newest first
            ('edit', [sp.MENTOR_ASSIGNED], BOTH, [sp.MENTOR_SUPER], []),
        ])

    def test_the_same_refusals(self):
        for body, code in (({'mentor_switches': ['mentor.superr']}, 'unknown_permission'),
                           ({'mentor_switches': sp.MENTOR_SUPER}, 'bad_request')):
            with self.subTest(code=code):
                r = authed_client(self.org_admin).patch(self.url(), body, format='json')
                self.assertEqual((r.status_code, r.json()['code']), (400, code))
        r = authed_client(self.login).patch(self.url(), {'mentor_switches': BOTH}, format='json')
        self.assertEqual(r.status_code, 403)                                     # never their own
        self.assertEqual(self.held(), (sp.MENTOR_ASSIGNED,))


class TestItNeverMovesAnotherKey(_Super):
    def team_mentor(self, role, keys):
        row = make_admin(role, owning_org=self.org, first_seen_at=timezone.now(), permissions=list(keys))
        mentor, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        return reload(row), mentor

    def test_a_mentor_also_on_reviewers_keeps_every_other_key(self):
        row, mentor = self.team_mentor('reviewer', ['review', 'scholars.view'])
        resolved, pages = tuple(sp.resolve(row)), tuple(v2.effective_v2(row))
        for keys in (BOTH, [sp.MENTOR_ASSIGNED]):
            with self.subTest(keys=keys):
                self.assertEqual(self.put(keys, mentor=mentor).status_code, 200)
                after = reload(row)
                self.assertEqual(sp.without_mentor_part(after.permissions), ['review', 'scholars.view'])
                self.assertEqual((tuple(sp.resolve(after)), tuple(v2.effective_v2(after))), (resolved, pages))
                self.assertTrue(sp.mentor_assigned_on(after))

    def test_switching_super_never_switches_assigned(self):
        mentoring.end_for_mentor(self.mentor, by='t', reason=mentoring.REASON_STOPPED, cause=mentoring.CAUSE_STOPPED)
        self.put([])
        self.put([sp.MENTOR_SUPER])
        self.assertFalse(sp.mentor_assigned_on(reload(self.login)))              # off stays off
        self.put([sp.MENTOR_ASSIGNED])
        self.put(BOTH)
        self.assertTrue(sp.mentor_assigned_on(reload(self.login)))

    def test_an_admin_row_with_null_keys_fails_closed(self):
        row = make_admin('admin', owning_org=self.org, first_seen_at=timezone.now(), permissions=None)
        mentor, err = staff_mentor.add(None, row)
        self.assertIsNone(err)
        PartnerAdmin.objects.filter(pk=row.pk).update(permissions=None)
        history = StaffPermissionChange.objects.filter(target_id=row.pk).count()
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                r = self.put(BOTH, mentor=mentor, dry_run=dry_run)
                self.assertEqual((r.status_code, r.json()['code']), (409, msa.MENTOR_NOT_STORED), r.content)
                self.assertIsNone(reload(row).permissions)
        self.assertEqual(StaffPermissionChange.objects.filter(target_id=row.pk).count(), history)


class TestItGrantsNothing(_Super):
    """Switched ON, the person sees and does nothing more: another mentor's scholar stays shut on every mentor
    door, the Scholars list and the file, with the very answer they get when it is off."""

    def setUp(self):
        super().setUp()
        self.other_mentor = make_mentor(self.org, 'Other Mentor', email='s6d3c-other@example.test')
        self.other = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.org_admin, self.other, self.other_mentor, email_student=False)

    def answers(self):
        client = authed_client(self.login)
        out = {name: (lambda r: (r.status_code, r.content))(client.get(url))
               for name, url in self.reads(self.other.id).items()}
        out['scholars list'] = (lambda r: (r.status_code, r.content))(client.get(SCHOLARS))
        for name, (url, body) in self.writes(self.other.id).items():
            r = client.post(url, body, format='json')
            out[f'write {name}'] = (r.status_code, r.content)
        return out

    def test_on_answers_exactly_as_off(self):
        off = self.answers()
        self.assertEqual(self.put(BOTH).status_code, 200)
        self.assertEqual(self.held(), tuple(BOTH))
        on = self.answers()
        self.assertEqual(on, off)
        for name, (code, content) in on.items():
            with self.subTest(door=name):
                if name in ('list', 'scholars list'):                          # the lists: their own scholar only
                    self.assertEqual(code, 200)
                    ids = _ids(json.loads(content))
                    self.assertIn(self.app.id, ids)
                    self.assertNotIn(self.other.id, ids)
                else:
                    self.assertGreaterEqual(code, 400, name)
        self.assertFalse(MentoringSession.objects.filter(assignment__application=self.other).exists())
        self.assertFalse(StudentActivity.objects.filter(body='S6d 3b').exists())

    def test_assigned_off_super_on_still_refuses_every_door(self):
        mentoring.end_for_mentor(self.mentor, by='t', reason=mentoring.REASON_STOPPED, cause=mentoring.CAUSE_STOPPED)
        self.assertEqual(self.put([sp.MENTOR_SUPER]).status_code, 200)
        client = authed_client(self.login)
        for pk in (self.app.id, self.other.id):
            for name, url in self.reads(pk).items():
                with self.subTest(door=name, pk=pk):
                    self.assertEqual(client.get(url).status_code, 403, url)


class TestD4StoresItOff(_Super):
    def test_apply_stores_assigned_on_and_super_off(self):
        totals = d4.store(apply=False, out=lambda *_: None)
        d4.store(apply=True, expect={k: totals[k] for k in d4.EXPECT}, out=lambda *_: None)
        row = reload(self.login)
        self.assertIn(sp.MENTOR_STORED, row.permissions)
        self.assertIn(sp.MENTOR_ASSIGNED, row.permissions)
        self.assertNotIn(sp.MENTOR_SUPER, row.permissions)
        self.assertEqual(sp.mentor_switches_on_record(row), (sp.MENTOR_ASSIGNED,))
