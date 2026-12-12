"""TD-965 Phase B1 (owner, 13 Dec 2026): the Programme Overview's money sections (`money`, `money_series`) open on
Spending VIEW (`surface_gates.may_read_spending`: `spending.view`, which `spending.edit` and the old key `spending`
both mean), not only on the old key. Before, a team member given Spending View alone opened the Spending page
but got an Overview with no money — the same aggregate figures withheld on one page and shown on the next.

Both ways: View alone sees the totals; neither Spending nor Payments sees none (absent, never zeroed); another
organisation's View holder never reads this organisation's money. No real people: every row is a factory row.
"""
from datetime import date
from decimal import Decimal

from django.test import TestCase, override_settings

from apps.scholarship import programme_overview
from apps.scholarship.models import PaymentRun
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
)
from apps.scholarship.tests.test_td965_a3_doors import _fresh, _set

OVERVIEW = '/api/v1/admin/scholarship/programme-overview/'
MONEY = ('money', 'money_series')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET, BURSARY_AGREEMENT_ENABLED=False)
class OverviewMoneyOpensOnSpendingView(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.gift, cls.other_gift = make_programme(cls.org), make_programme(cls.other_org)
        for org, gift, tag in ((cls.org, cls.gift, 'a'), (cls.other_org, cls.other_gift, 'b')):
            make_application('awarded', cohort=make_cohort(programme=gift, owning_organisation=org),
                             award_amount=Decimal('2000'))
            PaymentRun.objects.create(organisation=org, programme=gift, reference=f'PR-B1-{tag}',
                                      payment_date=date(2026, 8, 1), period_month=date(2026, 8, 1))
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.viewer = make_admin('reviewer', owning_org=cls.org)
        cls.changer = make_admin('reviewer', owning_org=cls.org)
        cls.neither = make_admin('reviewer', owning_org=cls.org)
        cls.other_viewer = make_admin('reviewer', owning_org=cls.other_org)

    def setUp(self):
        _set(self.lead, self.viewer, ['review', 'spending.view'])
        _set(self.lead, self.changer, ['review', 'spending.edit'])
        _set(self.lead, self.neither, ['review', 'settings.view'])
        _set(self.other_lead, self.other_viewer, ['review', 'spending.view'])

    def get(self, who, gift=None):
        """The organisation's Overview (no gift named: a team member who does not see every gift opens a NAMED
        gift only where a case is theirs, `my_programmes.may_open_overview`), or a named gift's."""
        return authed_client(who).get(OVERVIEW, {'programme': gift.code} if gift else {})

    def test_spending_view_alone_sees_the_totals(self):
        self.assertIn('money', programme_overview.sections_for(_fresh(self.viewer)))
        r = self.get(self.viewer)
        self.assertEqual(r.status_code, 200, r.content[:300])
        body = r.json()
        for key in MONEY:
            self.assertIn(key, body)
            self.assertIn(key, body['sections'])
        self.assertEqual(body['money']['students'], 1)

    def test_spending_change_and_the_old_key_see_them_too(self):
        for who in (self.changer, self.lead):
            with self.subTest(role=who.role):
                body = self.get(who).json()
                self.assertEqual(body['money']['students'], 1)

    def test_neither_spending_nor_payments_sees_no_money(self):
        self.assertFalse(set(MONEY) & set(programme_overview.sections_for(_fresh(self.neither))))
        r = self.get(self.neither)
        if r.status_code == 200:
            body = r.json()
            for key in MONEY:
                self.assertNotIn(key, body)
                self.assertNotIn(key, body['sections'])
        else:
            self.assertEqual(r.status_code, 403)

    def test_another_organisations_view_holder_never_reads_this_money(self):
        r = self.get(self.other_viewer, self.gift)
        self.assertIn(r.status_code, (403, 404), r.content[:300])
        own = self.get(self.other_viewer).json()
        self.assertEqual(own['money']['students'], 1)    # its own organisation's one award, never ours
