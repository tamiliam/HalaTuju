"""S6b: the assign reads the reviewer's Reviewers seat in the SAME locking query as the reviewer's row.

`services.assignment._locked(reviewer, seat=True)` is ONE statement (on PostgreSQL):

    SELECT partner_admins.*, <the three open-membership flags>
      FROM partner_admins INNER JOIN team_role_memberships ON ...
     WHERE partner_admins.id = X AND team_role_memberships.role = 'reviewer'
       AND team_role_memberships.left_at IS NULL
     ORDER BY partner_admins.id LIMIT 1 FOR NO KEY UPDATE

THE RACE WITH REMOVE, argued (the brief's proof; PostgreSQL READ COMMITTED):

1. Lock order. With no ``OF``, ``FOR NO KEY UPDATE`` locks the matching row of EVERY table in FROM, in
   range-table order: the person's `partner_admins` row, then their open Reviewers row. Remove
   (`staff_tables_admin.change`) takes the SAME person row ``FOR UPDATE`` first, then UPDATEs the
   membership row (`staff_membership.leave`). Both take person, then seat: no deadlock between them.
2. Remove commits first. The assign waits on the person row. When the wait ends, PostgreSQL re-checks the
   WHERE on the newest versions of the locked rows (EvalPlanQual), so ``left_at IS NULL`` is false and
   no row comes back. `_locked` then reads the person alone, with no reviewer seat, and `may_hand_to`
   refuses `not_reviewer`, so the case never lands on someone who has just left Reviewers.
3. The assign locks first. Remove's ``FOR UPDATE`` on the person row waits for the assign to commit,
   then plans against the case the assign has just given them (`has_open_cases`).
4. Every older re-check (active, paused, archived, organisation, signed in) still reads the locked row.

WHAT SQLITE CAN AND CANNOT PROVE. SQLite drops ``FOR UPDATE`` and runs one writer at a time, so no test
here can show a wait or an EvalPlanQual re-check. These tests pin what makes the argument true: the
statement's SHAPE as PostgreSQL would run it (an offline compile), that it is the ONLY membership read
in an assign, that Remove reads the person row before it writes the seat, and that a seat closed
before the assign (point 2's outcome) is refused even when the caller holds a stale "in Reviewers" copy.
"""
from unittest.mock import patch

from django.db import connection
from django.db.backends.postgresql.base import DatabaseWrapper
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses.models import PartnerAdmin
from apps.scholarship import staff_tables_admin as sta
from apps.scholarship.services.assignment import AssignmentError, assign_reviewer
from apps.scholarship.tests.factories import make_admin, make_application, make_cohort, make_org, make_programme

MEMBERSHIPS = '"team_role_memberships"'


def _offline_postgres():
    """A PostgreSQL connection object that only COMPILES SQL (it never connects)."""
    pg = DatabaseWrapper({'NAME': 'offline', 'USER': '', 'PASSWORD': '', 'HOST': '', 'PORT': '', 'OPTIONS': {},
                          'TIME_ZONE': None, 'CONN_MAX_AGE': 0, 'CONN_HEALTH_CHECKS': False,
                          'AUTOCOMMIT': False, 'ATOMIC_REQUESTS': False, 'TEST': {}}, alias='offline-pg')
    pg.connection = object()      # "inside a transaction": select_for_update compiles instead of refusing
    pg.autocommit = False
    return pg


class TheAssignSeatLock(TestCase):
    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(programme=make_programme(organisation=self.org), owning_organisation=self.org)
        lead = make_admin('org_admin', owning_org=self.org, first_seen_at=timezone.now())
        # S6c (TD-632): the lead tier is the open membership row; the request's own admin is read through
        # `staff_membership.annotate` (as the endpoint's is), so asking it costs no query of its own.
        self.lead = sm.annotate(PartnerAdmin.objects.filter(pk=lead.pk)).get()
        self.rev = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        self.app = make_application('profile_complete', cohort=self.cohort)

    def test_a_closed_seat_is_refused_even_from_a_stale_in_reviewers_copy(self):
        stale = sm.annotate(PartnerAdmin.objects.filter(pk=self.rev.pk)).get()
        self.assertTrue(stale._m_reviewer)                   # the copy the endpoint read: in Reviewers
        self.assertTrue(sm.leave(stale, sm.REVIEWER, by=self.lead))   # Remove's write, committed first
        with self.assertRaises(AssignmentError) as refused:
            assign_reviewer(self.app, reviewer=stale, by_admin=self.lead)
        self.assertEqual(str(refused.exception), 'not_reviewer')
        self.app.refresh_from_db()
        self.assertIsNone(self.app.assigned_to_id)

    def test_the_seat_is_read_once_in_the_locking_query(self):
        with CaptureQueriesContext(connection) as captured:
            assign_reviewer(self.app, reviewer=self.rev, by_admin=self.lead)
        self.app.refresh_from_db()
        self.assertEqual(self.app.assigned_to_id, self.rev.pk)
        seat_reads = [q['sql'] for q in captured.captured_queries if MEMBERSHIPS in q['sql']]
        self.assertEqual(len(seat_reads), 1, seat_reads)     # no separate membership read anywhere
        self.assertIn(f'FROM "partner_admins" INNER JOIN {MEMBERSHIPS}', seat_reads[0])

    def test_on_postgres_it_is_one_statement_locking_person_then_seat(self):
        built, annotate = [], sm.annotate                    # the very queryset `_locked` runs, captured
        with patch.object(sm, 'annotate', side_effect=lambda qs: built.append(annotate(qs)) or built[-1]):
            assign_reviewer(self.app, reviewer=self.rev, by_admin=self.lead)
        self.assertEqual(len(built), 1)
        q = built[0].order_by('pk')[:1]                      # what `.first()` sends
        sql, _ = q.query.get_compiler(connection=_offline_postgres()).as_sql()
        self.assertIn(f'FROM "partner_admins" INNER JOIN {MEMBERSHIPS}', sql)   # person first, then seat
        self.assertIn(f'{MEMBERSHIPS}."left_at" IS NULL', sql)                 # re-checked after a wait
        self.assertTrue(sql.endswith('FOR NO KEY UPDATE'), sql[-80:])
        self.assertNotIn(' OF ', sql[sql.rindex('FOR NO KEY UPDATE'):])         # no OF: BOTH rows locked

    def test_remove_locks_the_person_before_it_writes_the_seat(self):
        sta.change(self.rev.pk, sta.ADMINS, 'add', by=self.lead)    # so Reviewers is not their last group
        with CaptureQueriesContext(connection) as captured:
            sta.change(self.rev.pk, sta.REVIEWERS, 'remove', by=self.lead)
        sqls = [q['sql'] for q in captured.captured_queries]
        person = next(i for i, s in enumerate(sqls) if s.startswith('SELECT') and 'FROM "partner_admins"' in s)
        seat = next(i for i, s in enumerate(sqls) if s.startswith(f'UPDATE {MEMBERSHIPS}'))
        self.assertLess(person, seat)
        self.assertNotIn(sm.REVIEWER, sm.open_roles(PartnerAdmin.objects.get(pk=self.rev.pk)))
