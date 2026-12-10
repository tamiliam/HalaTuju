"""S6c part 2d, check 6: an editor save never drops `organisation.admin` from a PRE-S6b organisation-admin invitee.

The shape: a row LABELLED `org_admin` (invited before S6b put the intended role on the invitation), never signed
in, so the D1 seed gave it no membership (`joined=False`), its stored list holding Organisation admin powers.
Since S6c (TD-632) the lead tier is the open Organisation admin membership, not the label, so this row is not the
lead tier and its powers key is not "on record" (`org_admin_powers_on_record`). The worry: a save from the editor
(a tab sending the list without the key, or a tab from before S2 that cannot show it) writing the list back WITHOUT
the key, so the organisation's lead arrives without their powers.

Found: every such save is REFUSED whole (`not_editable`: an organisation admin's switches are not a team
member's), by a super and an organisation admin alike, in both tab shapes, so the stored list, with its key, is
untouched and nothing is recorded. (At S6b the label made the row the lead tier, and a super's save kept the key.)
"""
from django.test import TestCase

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import staff_permissions_admin as spa
from apps.scholarship.models import StaffPermissionChange
from apps.scholarship.tests.factories import make_admin, make_org


class PreS6bOrgAdminInvitee(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.boss = make_admin('super', super_admin=True)
        cls.invitee = make_admin('org_admin', owning_org=cls.org, first_seen_at=None, joined=False)

    def test_the_shape(self):
        row = PartnerAdmin.objects.get(pk=self.invitee.pk)
        self.assertIsNone(row.first_seen_at)
        self.assertIn(sp.ORG_ADMIN_KEY, row.permissions)
        self.assertFalse(sp.is_lead_tier(row))

    def test_no_save_drops_the_powers_key(self):
        stored = list(PartnerAdmin.objects.get(pk=self.invitee.pk).permissions)
        without = [k for k in stored if k != sp.ORG_ADMIN_KEY]
        for by in (self.boss, self.lead):
            for with_powers in (True, False):
                with self.subTest(by=by.role, with_powers=with_powers):
                    with self.assertRaises(spa.PermissionChangeRefused) as refused:
                        spa.change_permissions(self.invitee.pk, without, by=by, with_powers=with_powers)
                    self.assertEqual(refused.exception.code, 'not_editable')
                    row = PartnerAdmin.objects.get(pk=self.invitee.pk)
                    self.assertEqual(row.permissions, stored)
                    self.assertIn(v2.ORG_ADMIN_KEY, row.permissions)
        self.assertFalse(StaffPermissionChange.objects.filter(target_id=self.invitee.pk).exists())
