"""ACCESS-BY-SWITCHES S6a, D1 (owner rulings 6 Dec 2026): `seed_role_memberships` fills the NULL keys and
seeds the stored role memberships, and nobody gains or loses a key.

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D1); order `docs/plans/s6a-deploy-order.md` (b). Pinned
here: the dry run writes nothing; the command is idempotent; NULL rows become the explicit list they read as,
each with one 'migration' audit row; no key outside today's catalogue (TD-921's key does not exist yet) is
written; an archived row or one that never signed in gets no membership; a seeded membership is dated
`first_seen_at`; and every list in the deploy-order file's SQL equals the code. `make_d1_people` is the
fixture world `test_s6_nobody_changes` and `test_s6_membership_drift` read as well.
"""
import io
import json
import os
import re
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_membership as sm
from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin, TeamRoleMembership
from apps.scholarship.management.commands import seed_role_memberships as d1
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import make_admin, make_org, unjoined

DEPLOY_ORDER = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..',
                                             'docs', 'plans', 's6a-deploy-order.md'))


def make_d1_people(org):
    """Every kind of person D1 can meet, by name: each team label with NULL keys (signed in, never signed in,
    suspended, archived), stored lists, the lead tier NULL and stored (with and without Reviewers), a row whose
    keys are neither NULL nor a list, one already synced by the dual write, and the non-team kinds."""
    now = timezone.now()

    def signed(role, **kw):
        return make_admin(role, owning_org=org, first_seen_at=now, **kw)


    def never(role, **kw):
        with unjoined():   # S6b: an invitee written before S6b holds no membership row (the factory joins)
            return make_admin(role, owning_org=org, **{'first_seen_at': None, **kw})

    people = {
        'reviewer_null': signed('reviewer'),
        'reviewer_null_never_signed_in': never('reviewer'),
        'reviewer_null_suspended': signed('reviewer', is_active=False),
        'reviewer_null_archived': signed('reviewer', is_active=False, archived_at=now),
        'reviewer_custom': signed('reviewer', permissions=['review', 'spending']),
        'reviewer_odd_shape': signed('reviewer', permissions={'odd': True}),
        'qc_null': signed('qc'),
        'admin_null': signed('admin', pre_m2b=True),
        'admin_stored': signed('admin'),
        'finance_null': signed('finance'),
        'finance_stored': signed('finance', permissions=['payments_approve']),
        'org_admin_null': signed('org_admin', pre_m3=True),
        'org_admin_stored': signed('org_admin'),
        'org_admin_reviews': signed('org_admin', permissions=['review']),
        'org_admin_null_never_signed_in': never('org_admin', pre_m3=True),
        'member': signed('member'),
        'mentor': make_admin('mentor', owning_org=org, first_seen_at=now),
        'partner': signed('partner'),
        'source': make_admin('source_partner', owning_org=org, first_seen_at=now),
        'super': make_admin('super', super_admin=True, first_seen_at=now),
    }
    synced = signed('reviewer')
    sm.sync(synced)                                  # the dual write already ran for this one
    people['reviewer_null_synced'] = synced
    return people


def run_d1(*args):
    out = io.StringIO()
    call_command('seed_role_memberships', *args, stdout=out)
    return out.getvalue()


def run_d1_on_the_s6a_table(*args):
    """D1 as it runs in production: once, on the S6a-era table, which held no membership row. The factory
    joins every fixture row (the shape D1 leaves), so the table is emptied first, then D1 seeds it again
    (S6b review R3: D1 refuses once any row exists)."""
    TeamRoleMembership.objects.all().delete()
    return run_d1(*args)


def _state():
    return (sorted(PartnerAdmin.objects.values_list('id', 'permissions')),
            StaffPermissionChange.objects.count(),
            sorted(TeamRoleMembership.objects.values_list('id', 'role', 'left_at')))


class D1SeedTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.people = make_d1_people(cls.org)

    def setUp(self):
        # S6b review R3: D1 writes only while NO membership row exists (once only), and the factory joins
        # every fixture row; so each seed test starts from the S6a-era table, empty.
        TeamRoleMembership.objects.all().delete()

    def fresh(self, name):
        return PartnerAdmin.objects.get(pk=self.people[name].pk)

    def test_the_dry_run_writes_nothing_and_reports_count_8(self):
        before = _state()
        out = run_d1('--dry-run')
        self.assertEqual(_state(), before)
        self.assertIn('DRY RUN, nothing written', out)
        self.assertIn('NULL keys to fill, by role: admin 1, finance 1, org_admin 2, qc 1, reviewer 5', out)
        self.assertIn('Keys neither NULL nor a list (left alone): reviewer 1', out)
        self.assertIn('  org_admin: 3 (org_admin 3)', out)
        self.assertIn('  admin: 5 (admin 2, finance 2, reviewer 1)', out)     # count 8: Admins by key alone

    def test_null_rows_become_the_explicit_list_they_read_as(self):
        expect = {name: list(d1.null_reads_as(a)) for name, a in self.people.items()
                  if a.permissions is None and d1.null_reads_as(a) is not None}
        self.assertEqual(expect['reviewer_null'], ['review'])
        self.assertEqual(expect['qc_null'], ['see_all', 'qc'])
        self.assertEqual(expect['admin_null'], ['see_all', 'scholars', 'spending', 'payments_prepare'])
        self.assertEqual(expect['finance_null'], ['payments_approve'])
        self.assertEqual(expect['org_admin_null'], list(v2.ORG_ADMIN_FULL))
        run_d1()
        for name, keys in expect.items():
            with self.subTest(name=name):
                self.assertEqual(self.fresh(name).permissions, keys)
                audit = StaffPermissionChange.objects.get(target_id=self.people[name].pk)
                self.assertEqual((audit.kind, audit.changed_by_role, audit.changed_by_email, audit.before,
                                  audit.after), ('edit_null', 'migration', '', keys, keys))
        self.assertEqual(StaffPermissionChange.objects.count(), len(expect))
        self.assertIn('reviewer_null_archived', expect)            # archived rows are filled too
        for name in ('member', 'mentor', 'partner', 'source', 'super'):
            self.assertIsNone(self.fresh(name).permissions, name)
        self.assertEqual(self.fresh('reviewer_odd_shape').permissions, {'odd': True})
        self.assertEqual(self.fresh('reviewer_custom').permissions, ['review', 'spending'])

    def test_no_key_outside_todays_catalogue_is_ever_written(self):
        """TD-921's "Manage applications" key does not exist when D1 runs: only catalogue keys are written."""
        known = set(sp.CATALOGUE) | set(v2.V2_KEYS)
        run_d1()
        for audit in StaffPermissionChange.objects.all():
            self.assertLessEqual(set(audit.after), known)
            self.assertFalse([k for k in audit.after if 'application' in k and k != 'see_all'], audit.after)

    def test_a_second_run_refuses_and_writes_nothing(self):
        """S6b review R3: once only. The seed's own rows (and its closes, which set `left_at`) refuse a re-run."""
        from django.core.management.base import CommandError
        run_d1()
        state = _state()
        with self.assertRaises(CommandError) as ctx:
            run_d1()
        self.assertIn('D1 runs once', str(ctx.exception))
        self.assertEqual(_state(), state)
        self.assertIn('A write (without --dry-run) would refuse.', run_d1('--dry-run'))

    def test_memberships_only_for_signed_in_rows_not_archived(self):
        run_d1()
        for name in ('reviewer_null_never_signed_in', 'reviewer_null_archived', 'org_admin_null_never_signed_in',
                     'member', 'mentor', 'partner', 'source', 'super'):
            with self.subTest(name=name):
                self.assertFalse(TeamRoleMembership.objects.filter(partner_admin_id=self.people[name].pk).exists())
        self.assertEqual(sm.open_roles(self.fresh('reviewer_null_suspended')), {sm.REVIEWER})
        self.assertEqual(sm.open_roles(self.fresh('admin_null')), {sm.ADMIN})
        self.assertEqual(sm.open_roles(self.fresh('org_admin_reviews')), {sm.ORG_ADMIN, sm.REVIEWER})

    def test_a_seeded_membership_is_dated_first_seen_and_joined_by_nobody(self):
        run_d1()
        person = self.fresh('reviewer_null')
        row = TeamRoleMembership.objects.get(partner_admin=person)
        self.assertEqual((row.joined_at, row.joined_by_id, row.invitation_id), (person.first_seen_at, None, None))

    def test_any_existing_row_refuses_even_one_with_no_marker(self):
        """S6b review R3: an editor change or a Django-admin join leaves no `joined_by`, `invitation` or
        `left_at`; one such open row still refuses the write, and nothing is written."""
        from django.core.management.base import CommandError
        TeamRoleMembership.objects.create(partner_admin=self.people['reviewer_null'], role=sm.ADMIN)
        state = _state()
        with self.assertRaises(CommandError) as ctx:
            run_d1()
        self.assertIn('REFUSED: 1 membership row(s) already exist', str(ctx.exception))
        self.assertEqual(_state(), state)

    def test_one_transaction(self):
        """A failure part-way leaves nothing written."""
        before = _state()
        with patch.object(d1.staff_membership, 'sync', side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                run_d1()
        self.assertEqual(_state(), before)


class D1RefusesAfterS6bTest(TestCase):
    """S6b fix A1 + review R3: once ANY membership row exists (a sign-in's join, an Add, a Remove, an archive,
    the seed's own), the write refuses and writes nothing; the dry run still reports."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.people = make_d1_people(cls.org)

    def test_a_seed_after_an_s6b_join_refuses_and_writes_nothing(self):
        from django.core.management.base import CommandError
        from apps.scholarship.models import Invitation
        person = self.people['reviewer_null']
        inv = Invitation.objects.create(audience='staff', email='a1@example.test', role='reviewer',
                                        partner_admin=person, organisation=self.org)
        # the S6b sign-in shape: the join carries the invitation that brought them
        TeamRoleMembership.objects.filter(partner_admin=person).update(invitation=inv)
        before = _state()
        with self.assertRaises(CommandError) as ctx:
            run_d1()
        self.assertIn(f'REFUSED: {TeamRoleMembership.objects.count()} membership row(s)', str(ctx.exception))
        self.assertEqual(_state(), before)
        out = run_d1('--dry-run')
        self.assertIn('DRY RUN, nothing written', out)
        self.assertIn('A write (without --dry-run) would refuse.', out)
        self.assertEqual(_state(), before)

    def test_an_add_or_a_remove_also_refuses(self):
        TeamRoleMembership.objects.all().delete()
        person = self.people['admin_stored']
        sm.join(person, sm.ADMIN, by=self.people['org_admin_stored'])   # an Add
        self.assertEqual(d1.existing_rows(), 1)
        with self.assertRaises(d1.StaleSeed):
            d1.seed(apply=True)
        sm.leave(person, sm.ADMIN)                       # a Remove: a closed row still counts
        self.assertEqual(d1.existing_rows(), 1)
        with self.assertRaises(d1.StaleSeed):
            d1.seed(apply=True)

    def test_an_empty_table_still_seeds(self):
        TeamRoleMembership.objects.all().delete()
        self.assertEqual(d1.existing_rows(), 0)
        run_d1()
        self.assertGreater(d1.existing_rows(), 0)


class D1NeverOverwritesAnEditTest(TestCase):
    """S6a review F2: the write requires the row still NULL (SQL NULL or JSON null), so a permission edit saved
    between D1's read and its write stands, with no audit row and no count for it."""

    def setUp(self):
        self.org = make_org()
        self.target = make_admin('reviewer', owning_org=self.org, first_seen_at=timezone.now())
        self.other = make_admin('qc', owning_org=self.org, first_seen_at=timezone.now())
        TeamRoleMembership.objects.all().delete()    # R3: D1 writes only into an empty table (once only)

    def test_a_concurrent_custom_save_is_left_alone(self):
        read = d1._fill_rows

        def stale_then_saved():
            rows = read()                                           # D1 has read the row as NULL ...
            PartnerAdmin.objects.filter(pk=self.target.pk).update(permissions=['review', 'qc'])   # ... then a save
            return rows

        with patch.object(d1, '_fill_rows', stale_then_saved):
            report = d1.seed(apply=True)
        self.assertEqual(PartnerAdmin.objects.get(pk=self.target.pk).permissions, ['review', 'qc'])
        self.assertFalse(StaffPermissionChange.objects.filter(target_id=self.target.pk).exists())
        self.assertEqual(dict(report['filled']), {'qc': 1})
        self.assertEqual(PartnerAdmin.objects.get(pk=self.other.pk).permissions, list(sp.LEGACY_PRESETS['qc']))   # S6c: frozen

    def test_a_json_null_is_filled_like_a_sql_null(self):
        from django.db.models import JSONField, Value
        PartnerAdmin.objects.filter(pk=self.target.pk).update(permissions=Value(None, JSONField()))
        self.assertFalse(PartnerAdmin.objects.filter(pk=self.target.pk, permissions__isnull=True).exists())
        self.assertTrue(PartnerAdmin.objects.filter(d1.STILL_NULL, pk=self.target.pk).exists())
        run_d1()
        self.assertEqual(PartnerAdmin.objects.get(pk=self.target.pk).permissions, ['review'])
        self.assertEqual(StaffPermissionChange.objects.filter(target_id=self.target.pk).count(), 1)


class DeployOrderSqlTest(TestCase):
    """The SQL in `docs/plans/s6a-deploy-order.md` (b) writes exactly what the command writes."""

    def test_every_sql_list_equals_the_code(self):
        with open(DEPLOY_ORDER, encoding='utf-8') as fh:
            text = fh.read()
        found = dict(re.findall(r"WHEN '(\w+)'\s+THEN '(\[[^']*\])'::jsonb", text))
        want = {role: list(sp.preset_for(role)) for role in sp.TEAM_ROLES}
        # S6c (TD-663): D1's SQL also spelt the two retired labels; they are compared with their frozen copy
        # (`LEGACY_PRESETS`, what D1 wrote for them), never edited out of the history.
        want.update({role: list(keys) for role, keys in sp.LEGACY_PRESETS.items()})
        # TD-921 ("921 ok"): `students.manage` joined the lead set after D1 ran; D1's history is never edited.
        # TD-965: nor `settings.view` / `programmes.view` (migration 0107).
        want[sp.LEAD_ROLE] = [k for k in v2.ORG_ADMIN_FULL
                              if k not in ('students.manage', 'settings.view', 'programmes.view')]
        self.assertEqual({role: json.loads(keys) for role, keys in found.items()}, want)
        self.assertIn("'edit_null'", text)
        self.assertIn("'migration'", text)
        # F2: the by-hand UPDATE re-checks the row is still NULL (SQL NULL or JSON null), as `STILL_NULL` does,
        # and the audit rows come from what it actually changed.
        self.assertIn("AND (p.permissions IS NULL OR p.permissions = 'null'::jsonb)", text)
        self.assertIn('FROM filled;', text)
