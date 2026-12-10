"""TD-921 (owner "921 ok"): courses 0106 gives "Manage applications" (`students.manage`) to every stored list
holding `students.approve`, whatever the staff role, and removes nothing.

Done-when: a list (any staff role) holding approve and not the key gains the key, INSERTED BEFORE its Mentor part
(appended when it has none) and nothing else moves; NULL or non-list rows, supers, partners and a row already
holding the key are untouched; active, revoked, archived and pending alike; one truthful audit row each;
idempotent; a reverse that puts back only untouched rows and deletes only their audit rows; the re-run is bounded
by the cutover; the hand SQL is pinned to `plan_row` and to that bound.
"""
import datetime

from importlib import import_module

from django.apps import apps as live_apps
from django.test import TestCase
from django.utils import timezone

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.courses.models_staff import MEMBER_ROLE
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import make_admin, make_org

M = import_module('apps.courses.migrations.0106_grant_students_manage')
LEAD = ['students.view', 'students.edit', 'students.approve', 'scholars.view']
TEAM = ['students.view', 'students.approve', 'qc']
MENTORED = ['students.view', 'students.approve', 'mentor.stored', 'mentor.assigned']


class FrozenConstants(TestCase):
    def test_they_equal_the_live_code(self):
        self.assertEqual(M.KEY, 'students.manage')
        self.assertEqual(v2.CATALOGUE_V2[M.KEY][2], v2.MANAGE)
        self.assertEqual(v2.CATALOGUE_V2[M.SOURCE][1:3], ('students', v2.APPROVE))
        self.assertEqual(set(M.ROLES), {sp.LEAD_ROLE, *sp.TEAM_ROLES, *sp.LEGACY_LABELS, MEMBER_ROLE})
        self.assertEqual(M.MENTOR_ENTRIES, sp.MENTOR_ENTRIES)
        self.assertIn(M.KEY, v2.ORG_ADMIN_V2)          # a NULL organisation admin reads the key: left alone
        self.assertNotIn(M.KEY, v2.ADMIN_PRESET_V2)    # a new Admin starts with Manage off

    def test_the_module_imports_no_app_code(self):
        body = open(M.__file__).read().split('"""', 2)[2]
        self.assertNotIn('from apps', body)
        self.assertNotIn('import apps', body)


class HandSql(TestCase):
    """The test database cannot run jsonb, so the hand SQL's text is pinned to the frozen constants."""

    def setUp(self):
        self.flat = ''.join(M.__doc__.split())
        self.pre = self.flat.split('PRE-CHECK(read-only)', 1)[1].split('DATAblock(onetransaction', 1)[0]
        self.data = self.flat.split('DATAblock(onetransaction', 1)[1].split('RE-RUNPRE-CHECK(read-only', 1)[0]
        self.rerun = self.flat.split('RE-RUNPRE-CHECK(read-only', 1)[1].split('POST-DEPLOYCHECK(read-only', 1)[0]
        self.post = self.flat.split('POST-DEPLOYCHECK(read-only', 1)[1].split('Reverse:', 1)[0]
        self.mentors = 'ARRAY[' + ','.join(f"'{k}'" for k in M.MENTOR_ENTRIES) + ']'
        self.mentors_in = '(' + ','.join(f"'{k}'" for k in M.MENTOR_ENTRIES) + ')'

    def where(self):
        roles = ','.join(f"'{r}'" for r in M.ROLES)
        return (f"WHEREroleIN({roles})ANDjsonb_typeof(permissions)='array'"
                f"ANDpermissions?'{M.SOURCE}'ANDNOTpermissions?'{M.KEY}'")

    def test_the_where_matches_plan_row_in_every_part(self):
        # PRE-CHECK x3 (by seat, reviewer-only, mentor part), DATA, RE-RUN PRE-CHECK, POST query 1.
        self.assertEqual(self.flat.count(self.where()), 6)
        self.assertEqual(self.pre.count(self.where()), 3)
        for part in (self.data, self.rerun, self.post):
            self.assertEqual(part.count(self.where()), 1)

    def test_the_pre_check_counts_by_seat_and_never_names(self):
        self.assertIn("string_agg(m.role,'+'ORDERBYm.role)FROMteam_role_membershipsm"
                      "WHEREm.partner_admin_id=a.idANDm.left_atISNULL),'(none)')ASseats,count(*)", self.pre)
        self.assertIn("'reviewer_only'ASseat", self.pre)
        self.assertIn("ANDm.role<>'reviewer'", self.pre)
        self.assertIn(f"'with_mentor_part'ASshape,count(*)", self.pre)
        self.assertIn(f"permissions?|{self.mentors}", self.pre)
        self.assertIn("'org_admin_not_a_list'ASshape", self.pre)
        self.assertIn("'0105_retire_finance_qc_labels','0106_grant_students_manage'", self.pre)
        for part in (self.pre, self.post):
            self.assertNotIn('email', part)
            self.assertNotIn('a.name', part)

    def test_the_writes_match_plan_row_and_nothing_is_removed(self):
        self.assertIn(f"CASEWHENm.atISNULLTHENh.permissions||'[\"{M.KEY}\"]'::jsonb", self.data)
        self.assertIn(f"ELSEjsonb_insert(h.permissions,ARRAY[m.at::text],'\"{M.KEY}\"'::jsonb)ENDASafter",
                      self.data)
        self.assertIn(f"SELECTmin(x.n)-1ASatFROMjsonb_array_elements_text(h.permissions)WITHORDINALITYx(k,n)"
                      f"WHEREx.kIN{self.mentors_in})mONtrue", self.data)
        self.assertIn('holdersASMATERIALIZED', self.data)
        self.assertIn(f"'{M.KIND}'ASkind", self.data)
        self.assertNotIn("permissions-'", self.flat)

    def test_jsonb_insert_at_the_zero_based_index_matches_with_key(self):
        """`jsonb_insert(list, ARRAY[i], v)` puts v BEFORE element i (0-based); the SQL's `at` is the 1-based
        ordinality of the first Mentor entry minus 1. Mirror that arithmetic in Python against `with_key`."""
        for stored in (MENTORED, ['students.approve', 'mentor.stored'], ['mentor.super', 'students.approve'],
                       TEAM):
            ords = [n for n, k in enumerate(stored, start=1) if k in M.MENTOR_ENTRIES]
            at = min(ords) - 1 if ords else None
            sql = [*stored, M.KEY] if at is None else [*stored[:at], M.KEY, *stored[at:]]
            with self.subTest(stored=stored):
                self.assertEqual(sql, M.with_key(stored))

    def test_the_re_run_is_bounded_by_the_cutover(self):
        bound = ("a.created_at<cut.atANDa.first_seen_at<cut.atANDNOTEXISTS(SELECT1FROMstaff_permission_changesc"
                 "WHEREc.target_id=a.idANDc.created_at>=cut.at)")
        self.assertIn('WITHcutAS(SELECTNULL::timestamptzASat),eligibleAS(', self.data)
        self.assertIn('WHEREcut.atISNULLOR(' + bound + ')', self.data)
        self.assertIn('FROMeligible', self.data)
        self.assertIn('ANDNOT(' + bound + ')', self.rerun)
        self.assertIn('EXPECTEDTOBESKIPPED', self.rerun)
        self.assertIn(f"ANDNOTpermissions?'{M.KEY}'AND" + bound, self.post)
        cut = "WITHcutAS(SELECTTIMESTAMPTZ'2026-12-1111:00:00+08'ASat)"
        self.assertEqual(self.rerun.count(cut), 1)
        self.assertEqual(self.post.count(cut), 1)
        self.assertIn('THERE-RUNISBOUNDEDBYTHECUTOVER', self.flat)

    def test_the_post_check_finds_a_key_after_the_mentor_part(self):
        self.assertIn(f"WHEREjsonb_typeof(permissions)='array'ANDpermissions?'{M.KEY}')", self.post)
        self.assertIn(f"WHEREx.kIN{self.mentors_in})<(SELECTmin(y.n)", self.post)
        self.assertIn(f"WHEREy.k='{M.KEY}')", self.post)
        self.assertEqual(self.post.count('SELECTcount(*)'), 2)
        self.assertIn("SELECT'informational'ASnote", self.post)

    def test_the_audit_row_and_the_ledger(self):
        self.assertIn(f"SELECTid,COALESCE(email,''),owning_organisation_id,kind,role,base,after,'','{M.BY_ROLE}',"
                      "now()", self.data)
        body = self.data.split('BEGIN;', 1)[1].split('COMMIT;', 1)[0]
        for words in ('UPDATEpartner_adminsp', 'INSERTINTOstaff_permission_changes', 'INSERTINTOdjango_migrations',
                      "'courses','0106_grant_students_manage'", 'WHERENOTEXISTS(SELECT1FROMdjango_migrations'):
            self.assertIn(words, body)
        self.assertEqual(self.flat.count('INSERTINTOdjango_migrations'), 1)

    def test_the_checks_are_read_only(self):
        for part in (self.pre, self.rerun, self.post):
            self.assertIn('BEGINREADONLY;', part)
            self.assertNotIn('UPDATE', part)
            self.assertNotIn('INSERT', part)

    def test_the_warnings_are_carried(self):
        for words in ('INVISIBLETOTHEOLDIMAGE', 'REMOVESNOTHING', 'INSERTEDBEFOREthefirstMentorentry',
                      'REVIEWER-ONLY', 'NEWEST', 'ReverseonlyundertheOLDimage', 'WRITTENANDTESTEDONLY'):
            with self.subTest(words=words):
                self.assertIn(words, self.flat.replace('`', ''))


class PlanRow(TestCase):
    def test_each_shape(self):
        cases = (
            (('org_admin', list(LEAD)), [*LEAD, M.KEY]),
            (('admin', ['students.approve']), ['students.approve', M.KEY]),
            (('reviewer', list(TEAM)), [*TEAM, M.KEY]),                    # reviewer-only: accepted
            (('qc', list(TEAM)), [*TEAM, M.KEY]),
            (('finance', ['students.approve']), ['students.approve', M.KEY]),
            (('member', ['students.approve']), ['students.approve', M.KEY]),
            (('admin', list(MENTORED)), ['students.view', 'students.approve', M.KEY, 'mentor.stored',
                                        'mentor.assigned']),
            (('org_admin', ['students.approve', 'mentor.super']), ['students.approve', M.KEY, 'mentor.super']),
            (('admin', [*LEAD, M.KEY]), None),                             # already holds it
            (('admin', ['students.view']), None),                          # no approve
            (('org_admin', None), None), (('admin', None), None),
            (('org_admin', {'students.approve': True}), None),
            (('super', list(LEAD)), None), (('partner', list(LEAD)), None),
            (('mentor', ['students.approve']), None), (('source', ['students.approve']), None),
        )
        for args, after in cases:
            with self.subTest(args=args):
                got = M.plan_row(*args)
                self.assertEqual(got, None if after is None else (M.KIND, list(args[1]), after))

    def test_no_mentor_entry_moves(self):
        after = M.plan_row('admin', list(MENTORED))[2]
        self.assertEqual([k for k in after if k in M.MENTOR_ENTRIES], ['mentor.stored', 'mentor.assigned'])
        self.assertEqual(after[-2:], ['mentor.stored', 'mentor.assigned'])


class ForwardAndBack(TestCase):
    @classmethod
    def setUpTestData(cls):
        org = make_org()

        def row(role, keys, **kw):
            a = make_admin(role, owning_org=org, pre_td921=True, **kw)
            PartnerAdmin.objects.filter(pk=a.pk).update(permissions=keys)
            return a
        cls.lead = row('org_admin', list(LEAD))
        cls.revoked = row('admin', list(TEAM), is_active=False)
        cls.archived = row('admin', list(TEAM))
        PartnerAdmin.objects.filter(pk=cls.archived.pk).update(archived_at=timezone.now())
        cls.pending = row('reviewer', list(TEAM), first_seen_at=None)
        cls.mentored = row('admin', list(MENTORED))
        cls.changed = (cls.lead, cls.revoked, cls.archived, cls.pending, cls.mentored)
        cls.untouched = (row('org_admin', None), row('admin', [*LEAD, M.KEY]), row('admin', ['students.view']),
                         row('org_admin', {'students.approve': True}), make_admin('super', super_admin=True))

    def perms(self, a):
        return PartnerAdmin.objects.get(pk=a.pk).permissions

    def snapshot(self):
        return {a.pk: self.perms(a) for a in (*self.changed, *self.untouched)}

    def test_forward_writes_with_one_truthful_audit_row_each(self):
        untouched = {a.pk: self.perms(a) for a in self.untouched}
        changed = M.grant_students_manage(live_apps, None)
        self.assertEqual(sorted(changed), sorted(a.pk for a in self.changed))
        self.assertEqual(self.perms(self.lead), [*LEAD, M.KEY])
        for a in (self.revoked, self.archived, self.pending):
            self.assertEqual(self.perms(a), [*TEAM, M.KEY])
        self.assertEqual(self.perms(self.mentored), M.with_key(MENTORED))
        for a in self.untouched:
            self.assertEqual(self.perms(a), untouched[a.pk], a.role)
        rows = {r.target_id: r for r in StaffPermissionChange.objects.all()}
        self.assertEqual(set(rows), set(changed))
        one = rows[self.mentored.pk]
        self.assertEqual((one.kind, one.role, one.changed_by_email, one.changed_by_role, one.before, one.after),
                         ('edit', 'admin', '', 'migration', MENTORED, M.with_key(MENTORED)))

    def test_it_is_idempotent(self):
        M.grant_students_manage(live_apps, None)
        after = self.snapshot()
        self.assertEqual(M.grant_students_manage(live_apps, None), [])
        self.assertEqual(self.snapshot(), after)
        self.assertEqual(StaffPermissionChange.objects.count(), len(self.changed))

    def test_backwards_is_exact(self):
        before = self.snapshot()
        M.grant_students_manage(live_apps, None)
        restored = M.take_back_students_manage(live_apps, None)
        self.assertEqual(sorted(restored), sorted(a.pk for a in self.changed))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(StaffPermissionChange.objects.exists())

    def test_backwards_leaves_a_row_changed_since_and_keeps_its_audit_rows(self):
        M.grant_students_manage(live_apps, None)
        PartnerAdmin.objects.filter(pk=self.lead.pk).update(permissions=['students.view'])   # edited since
        restored = M.take_back_students_manage(live_apps, None)
        self.assertNotIn(self.lead.pk, restored)
        self.assertEqual(self.perms(self.lead), ['students.view'])
        self.assertEqual(self.perms(self.mentored), MENTORED)
        left = StaffPermissionChange.objects.filter(changed_by_role='migration')
        self.assertEqual(set(left.values_list('target_id', flat=True)), {self.lead.pk})

    def test_the_newest_audit_row_decides(self):
        M.grant_students_manage(live_apps, None)
        PartnerAdmin.objects.filter(pk=self.revoked.pk).update(permissions=['students.approve'])   # switched off
        self.assertEqual(M.grant_students_manage(live_apps, None), [self.revoked.pk])             # re-run, unbounded
        M.take_back_students_manage(live_apps, None)
        self.assertEqual(self.perms(self.revoked), ['students.approve'])


class TheReRunIsBoundedByTheCutover(TestCase):
    """Re-run after the publish, the step skips every row touched since the cutover (an org admin may have
    switched Manage off) and still writes an untouched row."""

    @classmethod
    def setUpTestData(cls):
        org = make_org()
        cls.cut = timezone.now()
        before, after = cls.cut - datetime.timedelta(days=3), cls.cut + datetime.timedelta(minutes=5)

        def row(created, seen):
            a = make_admin('admin', owning_org=org, pre_td921=True)
            PartnerAdmin.objects.filter(pk=a.pk).update(permissions=list(TEAM), created_at=created,
                                                        first_seen_at=seen)
            return a
        cls.untouched = row(before, before)
        cls.invited = row(after, None)
        cls.restored = row(before, None)
        cls.seen_since = row(before, after)
        cls.edited = row(before, before)
        StaffPermissionChange.objects.create(
            target_id=cls.edited.pk, organisation_id=org.pk, kind='edit', role='admin', before=[],
            after=list(TEAM), changed_by_email='', changed_by_role='org_admin')
        StaffPermissionChange.objects.filter(target_id=cls.edited.pk).update(created_at=after)
        cls.skipped = (cls.invited, cls.restored, cls.seen_since, cls.edited)

    def test_the_re_run_writes_only_rows_untouched_since_the_cutover(self):
        changed = M.grant_students_manage(live_apps, None, cutover=self.cut)
        self.assertEqual(changed, [self.untouched.pk])
        for a in self.skipped:
            self.assertEqual(PartnerAdmin.objects.get(pk=a.pk).permissions, TEAM, a.pk)
            self.assertFalse(StaffPermissionChange.objects.filter(target_id=a.pk, changed_by_role='migration')
                             .exists())

    def test_the_first_run_is_unbounded(self):
        changed = M.grant_students_manage(live_apps, None)
        self.assertEqual(sorted(changed), sorted(a.pk for a in (self.untouched, *self.skipped)))
