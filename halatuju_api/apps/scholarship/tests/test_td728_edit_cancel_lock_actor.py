"""TD-728: editing a run's item and cancelling a run lock and re-read the ACTOR's row first.

TD-605 put `payments_chain.lock_actor` (the actor's row, then the run) in `create_run` and `sign`
only. A key or an organisation taken from someone while their edit or cancel was in flight was not
seen by that request. Now `set_item` and `cancel` start with `lock_preparer(actor, run)`: the row is
re-read under its lock, then Prepare (or Organisation admin powers) and the organisation are asked
again; a refusal is `wrong_role` and nothing is written. A system job passes no actor (the on-hold
sweep) and is unchanged. Every value here is MADE UP.
"""
from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings

from apps.courses.models import PartnerAdmin
from apps.scholarship import payments, payments_chain
from apps.scholarship.models import PaymentRun, PaymentRunItem
from apps.scholarship.tests.factories import authed_client, make_org
from apps.scholarship.tests.test_m1a_review_fixes import _first, _queries
from apps.scholarship.tests.test_m4a_maker_checker import API, _Chain
from apps.scholarship.tests.test_payments import _make_app, _make_cohort


class _Edit(_Chain):
    def setUp(self):
        self.run = self.run_for(status='admin_signed')
        app = _make_app(_make_cohort(self.org, code=f'td728-{self.org.pk}'), self.org)
        self.item = PaymentRunItem.objects.create(run=self.run, application=app, included=True,
                                                  amount=Decimal('500'), award_amount_snapshot=Decimal('2000'))

    def stale_maker(self, **change):
        stale = PartnerAdmin.objects.get(pk=self.maker.pk)         # loaded with Prepare
        PartnerAdmin.objects.filter(pk=self.maker.pk).update(**change)
        return stale

    def assert_nothing_written(self):
        self.run.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.run.status, 'admin_signed')          # an edit would have reverted it
        self.assertEqual(self.run.admin_signed_email, self.maker.email)
        self.assertEqual(self.item.amount, Decimal('500'))

    def refused(self, fn):
        with self.assertRaises(payments.PaymentsError) as caught:
            fn()
        return caught.exception.code


class TheEditSeesAChangeInFlight(_Edit):
    def test_Prepare_taken_away(self):
        stale = self.stale_maker(permissions=['see_all'])
        code = self.refused(lambda: payments.set_item(self.item, amount='100', actor=stale))
        self.assertEqual(code, 'wrong_role')
        self.assertEqual(stale.permissions, ['see_all'])      # the row was re-read onto the actor
        self.assert_nothing_written()

    def test_row_deactivated(self):
        stale = self.stale_maker(is_active=False)
        code = self.refused(lambda: payments.set_item(self.item, amount='100', actor=stale))
        self.assertEqual(code, 'wrong_role')
        self.assert_nothing_written()

    def test_moved_to_another_organisation(self):
        stale = self.stale_maker(owning_organisation=make_org())
        code = self.refused(lambda: payments.set_item(self.item, amount='100', actor=stale))
        self.assertEqual(code, 'wrong_role')
        self.assert_nothing_written()

    def test_a_fresh_actor_still_edits(self):
        payments.set_item(self.item, amount='100', actor=self.maker)
        self.run.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual((self.run.status, self.item.amount), ('draft', Decimal('100')))

    def test_the_actor_is_locked_before_any_run_query(self):
        item = PaymentRunItem.objects.select_related('run').get(pk=self.item.pk)
        seen, _ = _queries(lambda: payments.set_item(item, amount='100', actor=self.maker))
        actor, run = _first(seen, 'partner_admins', locks=True), _first(seen, PaymentRun._meta.db_table)
        self.assertIsNotNone(actor, 'no locking read of the actor')
        self.assertIsNotNone(run, 'no read of the payment runs')
        self.assertLess(actor, run)


class TheCancelSeesAChangeInFlight(_Edit):
    def test_Prepare_taken_away(self):
        stale = self.stale_maker(permissions=['see_all'])
        code = self.refused(lambda: payments.cancel(self.run, by=stale.email, actor=stale))
        self.assertEqual(code, 'wrong_role')
        self.assert_nothing_written()

    def test_row_deactivated(self):
        stale = self.stale_maker(is_active=False)
        code = self.refused(lambda: payments.cancel(self.run, by=stale.email, actor=stale))
        self.assertEqual(code, 'wrong_role')
        self.assert_nothing_written()

    def test_a_fresh_actor_still_cancels(self):
        payments.cancel(self.run, by=self.maker.email, actor=self.maker)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'cancelled')

    def test_the_actor_is_locked_before_any_run_query(self):
        run = PaymentRun.objects.get(pk=self.run.pk)
        seen, _ = _queries(lambda: payments.cancel(run, by=self.maker.email, actor=self.maker))
        actor, first_run = _first(seen, 'partner_admins', locks=True), _first(seen, PaymentRun._meta.db_table)
        self.assertIsNotNone(actor, 'no locking read of the actor')
        self.assertIsNotNone(first_run, 'no read of the payment runs')
        self.assertLess(actor, first_run)

    def test_no_actor_checks_nothing(self):
        """A system job (the on-hold sweep calls `set_item` with no actor) is unchanged."""
        payments.cancel(self.run, by='')
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, 'cancelled')


@override_settings(**API)
class TheViewsPassTheCaller(_Edit):
    def test_edit_and_cancel_hand_the_caller_to_the_lock(self):
        seen = []
        real = payments_chain.lock_preparer
        with patch.object(payments_chain, 'lock_preparer',
                          side_effect=lambda a, r: seen.append(getattr(a, 'pk', None)) or real(a, r)):
            base = f'/api/v1/admin/scholarship/payment-runs/{self.run.pk}'
            r = authed_client(self.maker).patch(f'{base}/items/{self.item.pk}/', {'amount': '100'},
                                                format='json')
            self.assertEqual(r.status_code, 200, r.content[:300])
            r = authed_client(self.maker).post(f'{base}/cancel/', {}, format='json')
            self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(seen, [self.maker.pk, self.maker.pk])
