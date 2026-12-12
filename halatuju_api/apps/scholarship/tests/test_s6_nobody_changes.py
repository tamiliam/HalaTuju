"""ACCESS-BY-SWITCHES S6a, D1 (owner, 6 Dec 2026): NOBODY's access changes when the NULL keys are written out
and the role memberships are seeded.

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D1, "the one principle"). For every kind of fixture
person (`test_s6a_d1_seed.make_d1_people`: each team label NULL / stored, signed in or not, suspended,
archived, the lead tier NULL / stored / in Reviewers, an odd-shaped row, and every non-team kind) the old
keys, the v2 keys (`effective_v2`), the menu keys, the tables (as they are and as a Restore gives them back),
the custom badge and its chips, Organisation admin powers, and who `team_holding` finds for every key are
read before D1 and after it, and must be equal. D1 changes no reader, so there is no declared difference.
"""
from django.test import TestCase

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses import staff_tables as st
from apps.courses.models import PartnerAdmin
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import make_org
from apps.scholarship.views_admin.staff import HISTORY_LIMIT, _permission_history
from apps.scholarship.tests.test_s6a_d1_seed import make_d1_people, run_d1_on_the_s6a_table as run_d1


def read(pk):
    """Everything a person's access is read from, for the row as stored now."""
    a = PartnerAdmin.objects.get(pk=pk)
    return {
        'resolve': sp.resolve(a),
        'effective_v2': v2.effective_v2(a),
        'page_keys': st.page_keys(a),
        'tables': st.tables(a),
        'tables_on_restore': st.tables(st.seated(a)),
        'is_custom': sp.is_custom(a),
        'preset_diff': sp.preset_diff(a),
        'powers': sp.holds_org_admin_powers(a),
        'lead_reviews': sp.lead_reviews(a),
    }


def holders():
    """For every old key, the ids `team_holding` finds (with and without the lead)."""
    return {(key, lead): sorted(PartnerAdmin.objects.filter(sp.team_holding((key,), with_lead=lead))
                                .values_list('id', flat=True))
            for key in sp.CATALOGUE for lead in (False, True)}


class NobodyChangesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.people = make_d1_people(cls.org)

    def test_every_person_reads_the_same_after_d1(self):
        before = {name: read(a.pk) for name, a in self.people.items()}
        held_before = holders()
        run_d1()
        self.assertGreater(PartnerAdmin.objects.filter(pk__in=[a.pk for a in self.people.values()],
                                                       permissions__isnull=True).count(), 0)  # non-team stay NULL
        for name, a in self.people.items():
            with self.subTest(name=name):
                self.assertEqual(read(a.pk), before[name])
        self.assertEqual(holders(), held_before)

    def test_the_served_history_is_unchanged_by_d1(self):
        """S6a review F1: D1's `edit_null` rows change no key, so the person page's "Changes" list serves
        exactly what it served before, and they never push a real change out of `HISTORY_LIMIT`."""
        viewer = self.people['super']
        served = {name: _permission_history(a, viewer) for name, a in self.people.items()}
        run_d1()
        self.assertTrue(StaffPermissionChange.objects.filter(kind='edit_null').exists())
        for name, a in self.people.items():
            with self.subTest(name=name):
                self.assertEqual(_permission_history(PartnerAdmin.objects.get(pk=a.pk), viewer), served[name])

    def test_a_real_change_is_not_pushed_out_by_d1_rows(self):
        a = self.people['reviewer_custom']
        for i in range(HISTORY_LIMIT):
            StaffPermissionChange.objects.create(target_id=a.pk, organisation_id=self.org.pk, kind='edit',
                                                 role='reviewer', before=['review'], after=['review', 'spending'],
                                                 changed_by_role='org_admin')
        oldest_real = StaffPermissionChange.objects.filter(target_id=a.pk).order_by('id').first()
        for _ in range(3):
            StaffPermissionChange.objects.create(target_id=a.pk, organisation_id=self.org.pk, kind='edit_null',
                                                 role='reviewer', before=['review'], after=['review'],
                                                 changed_by_role='migration')
        rows = _permission_history(a, self.people['super'])
        self.assertEqual(len(rows), HISTORY_LIMIT)
        self.assertTrue(all(r['added'] or r['removed'] for r in rows))
        self.assertEqual(rows[-1]['at'], oldest_real.created_at)

    def test_the_world_covers_every_kind_d1_fills(self):
        """The sweep above is only as good as its people: every label D1 fills appears NULL in it."""
        labels = {a.role for a in self.people.values() if a.permissions is None}
        self.assertLessEqual({*sp.TEAM_ROLES, sp.LEAD_ROLE}, labels)


# ── S6b-2c' (owner 6 Dec: Invite > Sign-in > Membership > Role): nobody who has SIGNED IN changes ─────────────
# A realistic world, built the same way on the commit BEFORE S6b (10b8cc50a, S6a stage 4: no stored-membership
# reader) and now. `fixtures/s6_nobody_changes_frozen.json` is what the pre-S6b readers answered for every row
# (`effective_v2`, `page_keys`, `tables`), written by that commit with `S6_WRITE_FROZEN=1` and never regenerated:
# a moved cell is a bug or a new, declared line in `NEVER_SIGNED_IN`. The ONLY rows allowed to differ are the
# never-signed-in ones (only a member holds roles and keys), and they are listed here. D3 is S6c's.
import contextlib
import json
import os
from pathlib import Path

FROZEN = Path(__file__).parent / 'fixtures' / 's6_nobody_changes_frozen.json'
WRITE_FROZEN = os.environ.get('S6_WRITE_FROZEN', '')

#: The never-signed-in rows: they held a table and keys before (the label did it), and now hold none.
NEVER_SIGNED_IN = ('invitee_admin', 'invitee_reviewer', 'invitee_org_admin')


def make_world(org):
    """Same call on both commits: ``(name, role, keys, signed in)``; a `None` key list is the role's default."""
    from django.utils import timezone
    from apps.scholarship.tests import factories
    now = timezone.now()
    rows = (
        ('super', 'super', None, True), ('org_admin', 'org_admin', None, True),
        ('org_admin_reviews', 'org_admin', ['review'], True),
        ('admin', 'admin', None, True), ('admin_custom', 'admin', ['see_all', 'scholars'], True),
        ('reviewer', 'reviewer', None, True), ('reviewer_custom', 'reviewer', ['review', 'spending'], True),
        ('reviewer_admin_keys', 'reviewer', ['review', 'see_all', 'scholars', 'spending'], True),
        ('finance', 'finance', None, True), ('finance_custom', 'finance', ['payments_approve'], True),
        ('qc', 'qc', None, True), ('mentor', 'mentor', None, True),
        ('invitee_admin', 'admin', None, False), ('invitee_reviewer', 'reviewer', None, False),
        ('invitee_org_admin', 'org_admin', None, False),
    )
    people = {}
    for name, role, keys, signed in rows:
        kw = {'owning_org': org, 'first_seen_at': now if signed else None}
        if role == 'super':
            kw = {'super_admin': True, 'first_seen_at': now}
        if keys is not None:
            kw['permissions'] = keys
        unjoined = getattr(factories, 'unjoined', None)
        with (unjoined() if (unjoined and not signed) else contextlib.nullcontext()):
            people[name] = factories.make_admin(role, **kw)
    return people


def served(a):
    return {'effective_v2': list(v2.effective_v2(a)), 'page_keys': list(st.page_keys(a)),
            'tables': list(st.tables(a))}


#: Keys added to the catalogue after the frozen file was written (TD-921, TD-965).
LATER_KEYS = ('students.manage', 'team.edit', 'sponsors.platform_approve', 'billing.approve', 'settings.view',
              'programmes.view')


class NobodyChangesAcrossTheInviteOrderTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.people = make_world(cls.org)

    def read(self):
        # TD-921 (owner "921 ok", 6 Dec 2026): the new switch `students.manage` is in the organisation admin's
        # set (and a super's every key), so it is taken out before the compare; it moves nothing else.
        # TD-965 (owner 12 Dec 2026): likewise the five new keys an organisation admin and a super now hold.
        return {n: {k: [x for x in v if x not in LATER_KEYS] for k, v in
                    served(PartnerAdmin.objects.get(pk=a.pk)).items()} for n, a in self.people.items()}

    def test_every_signed_in_row_reads_as_it_did_before_the_invite_order(self):
        now = self.read()
        if WRITE_FROZEN:                    # run on the pre-S6b commit only
            FROZEN.write_text(json.dumps(now, indent=1, sort_keys=True) + '\n')
            return
        frozen = json.loads(FROZEN.read_text())
        self.assertEqual(set(frozen), set(now))
        for name in now:
            if name in NEVER_SIGNED_IN:
                continue
            with self.subTest(name=name):
                self.assertEqual(now[name], frozen[name])

    def test_only_the_never_signed_in_rows_differ_and_they_hold_nothing(self):
        now = self.read()
        frozen = json.loads(FROZEN.read_text())
        differing = sorted(n for n in now if now[n] != frozen[n])
        self.assertEqual(differing, sorted(NEVER_SIGNED_IN))
        for name in NEVER_SIGNED_IN:
            with self.subTest(name=name):
                self.assertEqual(now[name], {'effective_v2': [], 'page_keys': [], 'tables': []})
                self.assertTrue(frozen[name]['tables'] or frozen[name]['effective_v2'])
