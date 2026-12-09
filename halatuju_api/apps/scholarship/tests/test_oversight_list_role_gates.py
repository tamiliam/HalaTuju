"""TD-153 (b) — the oversight lists (the graduation queue was retired 2026-11-07, TD-496) that any admin could read now gate on ROLE.

Each gate is the union of roles that legitimately reach the data (decisions.md 2026-09-30):

  endpoint                                  allowed (super always passes)
  /admin/sponsorships/                      org_admin, admin, finance   (the Sponsors roles)
  /admin/scholarship/verdict-metrics/       org_admin, admin, qc (F4, 2026-11-23: never a reviewer)

lessons.md 2026-09-28: "for a rule keyed on role, loop EVERY role that can reach the screen" — so
every test below walks the whole `PartnerAdmin.ROLE_CHOICES` vocabulary, not a sample.
"""
from django.test import TestCase, override_settings

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_cohort,
)

ROLES = tuple(code for code, _ in PartnerAdmin.ROLE_CHOICES)
#: S6c (TD-663): `finance` and `qc` left the vocabulary, but a LEFTOVER row (before D3 relabels it) still
#: reaches these screens by its own keys, so every gate walks it too: nobody gains or loses a door.
CHECKED = (*ROLES, *sp.LEGACY_LABELS)

GATES = {
    '/api/v1/admin/sponsorships/': {'super', 'org_admin', 'admin', 'finance'},
    '/api/v1/admin/scholarship/verdict-metrics/': {'super', 'org_admin', 'admin', 'qc'},   # F4: no reviewer
}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class OversightListRoleGateTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_cohort().owning_organisation
        # One active admin per role, inside the organisation, so a refusal can only be the ROLE.
        cls.admins = {role: make_admin(role, owning_org=cls.org, super_admin=(role == 'super'))
                      for role in CHECKED}

    def test_the_vocabulary_is_the_one_the_gates_were_derived_from(self):
        # A new role must be placed in (or out of) each gate by a person, not by default.
        # Source sign-in S1 (2026-10-30): `source_partner` is placed OUT of all three (deny by default).
        # Student maintenance S7a (2026-10-31): `mentor` is placed OUT of all three the same way.
        # Team membership M1a (2026-11-10): `member` ("No group") is placed OUT of all three (deny by default).
        # S6c (TD-663): `qc` and `finance` are retired labels, walked as leftover rows (`CHECKED`).
        self.assertEqual(set(ROLES), {'super', 'admin', 'org_admin', 'partner', 'reviewer',
                                      'source_partner', 'mentor', 'member'})
        self.assertEqual(set(CHECKED) - set(ROLES), {'qc', 'finance'})

    def _check(self, path):
        allowed = GATES[path]
        got = {role: authed_client(self.admins[role]).get(path).status_code for role in CHECKED}
        want = {role: (200 if role in allowed else 403) for role in CHECKED}
        self.assertEqual(got, want, path)

    def test_the_sponsorships_list(self):
        self._check('/api/v1/admin/sponsorships/')

    def test_the_verdict_metrics(self):
        self._check('/api/v1/admin/scholarship/verdict-metrics/')

    def test_a_super_passes_every_gate(self):
        super_admin = make_admin('super', owning_org=self.org)
        for path in GATES:
            self.assertEqual(authed_client(super_admin).get(path).status_code, 200, path)
