"""ACCESS-BY-SWITCHES S6c (TD-663): an invite naming a RETIRED label (`finance`, `qc`) is refused plainly.

Before S6c part 2d a platform super's invite naming `finance` fell through the forgiving default and became a
Reviewer invite (and then asked for a gift: `gift_required`) — a silent change of what was asked. Now it is 400
`role_not_invitable` and nothing is written. An organisation admin's answer is unchanged since T2 (403
`role_not_allowed`: it never could grant those labels). No real data: synthetic names, example.test addresses.
"""
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.scholarship.models import Invitation
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin

INVITE = '/api/v1/admin/invite/'
CREATE = 'apps.courses.views_admin.http_requests.post'
WELCOME = 'apps.courses.views_staff.send_partner_welcome_email'
EMAIL = 'retired.label@example.test'


@override_settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   SUPABASE_URL='https://x.supabase.co', SUPABASE_SERVICE_ROLE_KEY='k')
class InviteNamingARetiredLabel(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.bp = PartnerOrganisation.objects.get(code='brightpath')
        cls.boss = make_admin('super', super_admin=True, uid='s6c-invite-super')
        cls.org_admin = make_admin('org_admin', owning_org=cls.bp, uid='s6c-invite-oa')

    def _invite(self, caller, role):
        payload = {'email': EMAIL, 'name': 'Retired Label', 'role': role, 'org_id': self.bp.id,
                   'gift_scope': 'every'}
        with patch(CREATE) as create, patch(WELCOME, return_value=True):
            create.return_value = MagicMock(status_code=200, text='ok', json=lambda: {'id': 's6c-new-uid'})
            return authed_client(caller).post(INVITE, payload, format='json')

    def _nothing_written(self):
        self.assertFalse(PartnerAdmin.objects.filter(email=EMAIL).exists())
        self.assertFalse(Invitation.objects.filter(email__iexact=EMAIL).exists())

    def test_a_super_is_refused_plainly(self):
        for role in sorted(sp.LEGACY_LABELS):
            with self.subTest(role=role):
                r = self._invite(self.boss, role)
                self.assertEqual((r.status_code, r.json()['code']), (400, 'role_not_invitable'))
                self._nothing_written()

    def test_an_org_admin_answer_is_unchanged(self):
        for role in sorted(sp.LEGACY_LABELS):
            with self.subTest(role=role):
                r = self._invite(self.org_admin, role)
                self.assertEqual((r.status_code, r.json()['code']), (403, 'role_not_allowed'))
                self._nothing_written()

    def test_an_unknown_role_still_takes_the_super_default(self):
        # Unchanged super behaviour for anything that is not a retired label: the forgiving Reviewer default.
        r = self._invite(self.boss, 'no-such-role')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Invitation.objects.get(email__iexact=EMAIL).role, 'reviewer')
