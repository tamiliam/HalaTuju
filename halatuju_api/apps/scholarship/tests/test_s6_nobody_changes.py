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
from apps.scholarship.tests.factories import make_org
from apps.scholarship.tests.test_s6a_d1_seed import make_d1_people, run_d1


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

    def test_the_world_covers_every_kind_d1_fills(self):
        """The sweep above is only as good as its people: every label D1 fills appears NULL in it."""
        labels = {a.role for a in self.people.values() if a.permissions is None}
        self.assertLessEqual({*sp.TEAM_ROLES, sp.LEAD_ROLE}, labels)
