"""The DuitNow column on the officer's Students tab (spending item 5, 2026-11-28).

What it shows: the money a student RECEIVED FROM PEOPLE by DuitNow — the person types in
`spending_types.PERSON_DUITNOW_TYPES`, stored as `RECEIVED`. It explains a negative balance:
somebody else put money in the wallet, and the student spent it.

⚠ Written from the harms, not the code:
  * a bursary TOP-UP counted here would make our own money read as somebody else's;
  * a shop payment counted here would turn spending into income;
  * the figure reaching a SPONSOR would tell a donor about a family's private transfers.

Merchant names below are shops; every person and wallet is invented.
"""
import datetime
import json
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import spend_report as sr
from apps.scholarship import spend_sponsor as sp
from apps.scholarship.models import BursarySpendTxn, Disbursement
from apps.scholarship.serializers.sponsor_students import SponsorMyStudentDetailSerializer
from apps.scholarship.spending_types import TX_RECEIVED, TX_SPEND
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org,
)

D = Decimal
_SEQ = {'n': 0}
MERCHANT_QR = 'STATIC_MERCHANT_QR_CODE_DUITNOW'
DYNAMIC_MERCHANT_QR = 'DYNAMIC_MERCHANT_QR_CODE_DUITNOW'
PERSON_STATIC_QR = 'STATIC_CUSTOMER_QR_CODE_DUITNOW_P2P'
PERSON_DYNAMIC_QR = 'DYNAMIC_CUSTOMER_QR_CODE_DUITNOW_P2P'
PERSON_BY_ACCOUNT = 'P2P_DUITNOW_BY_ACCOUNT'


def _wallet():
    _SEQ['n'] += 1
    return f'80004{_SEQ["n"]:08d}'


def _app(cohort):
    return make_application('awarded', cohort=cohort, vircle_id=_wallet())


def _row(app, amount, duitnow, tx_type, merchant='A SHOP'):
    _SEQ['n'] += 1
    return BursarySpendTxn.objects.create(
        application=app, txn_id=f'DN{_SEQ["n"]:08d}', txn_date=datetime.date(2026, 11, 20),
        wallet_id=app.vircle_id, merchant=merchant, amount=D(str(amount)),
        duitnow_type=duitnow, entry_type='DEBIT', tx_type=tx_type, status='00',
        category='food' if tx_type == TX_SPEND else '', source_file='fixture.xlsx')


def spend(app, amount, duitnow=MERCHANT_QR):
    return _row(app, amount, duitnow, TX_SPEND)


def received(app, amount, duitnow=PERSON_STATIC_QR):
    return _row(app, amount, duitnow, TX_RECEIVED, merchant='A PERSON')


def release(app, amount):
    """A bursary top-up: how OUR money reaches the wallet (a released `Disbursement`)."""
    return Disbursement.objects.create(
        application=app, amount=D(str(amount)), status='released', sequence=1,
        released_at=timezone.now())


class _Base(TestCase):

    def setUp(self):
        self.org = make_org()
        self.cohort = make_cohort(owning_organisation=self.org)
        self.app = _app(self.cohort)

    def row(self, app=None):
        app = app or self.app
        return next(r for r in sr.student_rows(self.org) if r['application_id'] == app.id)


class TestTheSum(_Base):

    def test_every_person_type_is_counted(self):
        spend(self.app, 10)
        received(self.app, 20, PERSON_STATIC_QR)
        received(self.app, '5.50', PERSON_DYNAMIC_QR)
        received(self.app, 100, PERSON_BY_ACCOUNT)
        self.assertEqual(self.row()['duitnow_received'], D('125.50'))

    def test_a_student_with_none_reads_zero(self):
        spend(self.app, 10)
        self.assertEqual(self.row()['duitnow_received'], D('0.00'))

    def test_a_shop_payment_is_never_counted_as_received(self):
        """Both merchant types are SPEND. Counting one here would turn spending into income."""
        spend(self.app, 40, MERCHANT_QR)
        spend(self.app, 60, DYNAMIC_MERCHANT_QR)
        self.assertEqual(self.row()['duitnow_received'], D('0.00'))

    def test_it_is_per_student(self):
        other = _app(self.cohort)
        spend(self.app, 1)
        spend(other, 1)
        received(self.app, 30)
        received(other, 7)
        self.assertEqual(self.row()['duitnow_received'], D('30.00'))
        self.assertEqual(self.row(other)['duitnow_received'], D('7.00'))

    def test_the_rest_of_the_row_does_not_move(self):
        """Money in from a person is not spending: Spent, Transactions and Balance are unchanged."""
        release(self.app, 100)
        spend(self.app, 150)
        received(self.app, 80)
        row = self.row()
        self.assertEqual(row['spent'], D('150.00'))
        self.assertEqual(row['transactions'], 1)
        self.assertEqual(row['balance'], D('-50.00'))
        self.assertEqual(row['duitnow_received'], D('80.00'))


class TestATopUpIsNeverCounted(_Base):
    """⚠⚠ THE ONE THAT MATTERS. Our bursary top-ups are `Disbursement` rows; none of it is DuitNow
    money from a person, however much of it there is."""

    def test_a_released_top_up_is_not_counted(self):
        release(self.app, 600)
        spend(self.app, 10)
        row = self.row()
        self.assertEqual(row['paid'], D('600.00'))           # it IS in the Paid figure …
        self.assertEqual(row['duitnow_received'], D('0.00'))  # … and NOT in this one

    def test_a_top_up_beside_a_real_transfer_adds_nothing_to_it(self):
        release(self.app, 600)
        spend(self.app, 10)
        received(self.app, 25)
        self.assertEqual(self.row()['duitnow_received'], D('25.00'))

    def test_a_received_row_of_any_other_type_is_not_counted(self):
        """The allowlist wall: if a top-up ever reached the spending table as RECEIVED under a
        non-person type (or a blank one), it still adds nothing."""
        spend(self.app, 10)
        _row(self.app, 500, 'VIRCLE_WALLET_TOPUP', TX_RECEIVED)
        _row(self.app, 300, '', TX_RECEIVED)
        _row(self.app, 200, MERCHANT_QR, TX_RECEIVED)
        self.assertEqual(self.row()['duitnow_received'], D('0.00'))


class TestOneQueryNotOnePerStudent(_Base):

    def test_the_sum_is_one_aggregate_query(self):
        others = [_app(self.cohort) for _ in range(3)]
        for app in [self.app, *others]:
            received(app, 5)
        ids = [self.app.id, *(a.id for a in others)]
        with self.assertNumQueries(1):
            totals = sr._duitnow_received_by_application(self.org, None, ids)
        self.assertEqual(len(totals), 4)

    def test_more_students_cost_no_more_queries(self):
        spend(self.app, 1)
        received(self.app, 1)
        with self.assertNumQueries(3) as one:   # spend rows, released, DuitNow
            sr.student_rows(self.org)
        for _ in range(4):
            app = _app(self.cohort)
            spend(app, 1)
            received(app, 1)
        with self.assertNumQueries(len(one.captured_queries)):
            sr.student_rows(self.org)


class TestTheFenceHoldsForTheSum(TestCase):

    def test_another_tenants_transfers_never_reach_this_tenant(self):
        org_a, org_b = make_org(), make_org()
        app_a = _app(make_cohort(owning_organisation=org_a))
        app_b = _app(make_cohort(owning_organisation=org_b))
        spend(app_a, 1)
        spend(app_b, 1)
        received(app_a, 11)
        received(app_b, 99)
        rows = sr.student_rows(org_a)
        self.assertEqual([r['application_id'] for r in rows], [app_a.id])
        self.assertEqual(rows[0]['duitnow_received'], D('11.00'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheEndpoint(_Base):
    URL = '/api/v1/admin/scholarship/spending/'

    def setUp(self):
        super().setUp()
        self.admin = make_admin('admin', owning_org=self.org)
        self.client = authed_client(self.admin)

    def _student(self):
        body = self.client.get(self.URL).json()
        return next(s for s in body['students'] if s['application_id'] == self.app.id)

    def test_the_sum_crosses_the_wire_as_a_string(self):
        spend(self.app, 10)
        received(self.app, '12.30')
        received(self.app, 20, PERSON_BY_ACCOUNT)
        self.assertEqual(self._student()['duitnow_received'], '32.30')

    def test_zero_is_sent_as_zero_not_left_out(self):
        spend(self.app, 10)
        self.assertEqual(self._student()['duitnow_received'], '0.00')

    def test_a_top_up_is_not_counted_through_the_endpoint(self):
        release(self.app, 600)
        spend(self.app, 10)
        student = self._student()
        self.assertEqual(D(student['paid']), D('600'))     # it IS in Paid …
        self.assertEqual(student['duitnow_received'], '0.00')  # … and NOT here


class TestASponsorNeverSeesIt(TestCase):
    """⚠ OFFICER ONLY. A family's private transfers are not a donor's business."""

    def setUp(self):
        self.app = _app(make_cohort())
        spend(self.app, 30)
        received(self.app, '77.70')
        self.app.refresh_from_db()   # the factory leaves `award_amount` an int in memory
        self.card = sp.sponsor_card(self.app)
        self.blob = json.dumps(self.card, default=str)

    def test_the_sponsor_card_keys_are_unchanged(self):
        self.assertEqual(set(self.card),
                         {'promised', 'released', 'spent', 'left', 'as_at', 'categories'})

    def test_the_received_money_appears_nowhere_on_the_card(self):
        self.assertNotIn('77.70', self.blob)
        self.assertNotIn('duitnow', self.blob.lower())
        self.assertEqual(self.card['spent'], '30.00')

    def test_the_sponsor_serializer_has_no_such_field(self):
        fields = set(SponsorMyStudentDetailSerializer().fields)
        self.assertFalse({f for f in fields if 'duitnow' in f or 'received' in f}, fields)
