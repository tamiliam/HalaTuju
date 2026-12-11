"""The officer's spending screen — S4 (docs/plans/2026-09-10-sponsor-spending-roadmap.md).

⚠ **THE TWO TESTS THAT CARRY THIS SPRINT ARE WRITTEN FROM THE HARM, NOT FROM THE CODE:**

  * `TestTheCorrectionSticks` does NOT assert "the field was written". It asserts the promise the
    screen makes to a person: **a corrected shop survives the next full `--all` re-sort, and the
    money moves with it.** A correction that a routine sweep silently undoes would make the whole
    screen a lie, and "the row saved" is true in that world too.
  * `TestNothingIdentifyingLeaks` plants a real NRIC, phone, address, email and school on the
    fixture and asserts none of them appears in the rendered JSON. The payload is built key by key
    from plain dicts, so the guarantee is allowlist-by-construction — this proves it rather than
    promising it (the sponsor-pool serializer pattern, v2.24.0).

Merchant names below are shops. Student identifiers are invented.
"""
import datetime
import json
from decimal import Decimal
from unittest import mock

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, PartnerOrganisation, StudentProfile
from apps.scholarship import spend_category as sc
from apps.scholarship import spend_report as sr
from apps.scholarship import spending_import as si
from apps.scholarship.models import (
    BursarySpendTxn, Disbursement, MerchantCategory, Programme,
    ScholarshipApplication, ScholarshipCohort,
)

D = Decimal
_SEQ = {'n': 0}
TEST_JWT_SECRET = 'test-supabase-jwt-secret'
SEAM = 'apps.scholarship.vision._call_gemini_json'
MERCHANT_QR = 'STATIC_MERCHANT_QR_CODE_DUITNOW'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


def make_org(code):
    _SEQ['n'] += 1
    org = PartnerOrganisation.objects.create(code=f'{code}-{_SEQ["n"]}', name=code)
    programme, _ = Programme.objects.get_or_create(
        organisation=org, code=f'{org.code}-prog', defaults={'name_en': 'Bursary'})
    cohort = ScholarshipCohort.objects.create(
        code=f'{org.code}-c', name='B40', year=2026, owning_organisation=org,
        programme=programme)
    return org, cohort


def make_app(org, cohort, wallet='8000400170001', *, status='awarded', **profile_extra):
    _SEQ['n'] += 1
    i = _SEQ['n']
    profile = StudentProfile.objects.create(
        supabase_user_id=f'sr-stud-{i}', nric=f'{i:06d}-16-{i:04d}',
        name=f'Student {i}', contact_phone=f'03{i:08d}', **profile_extra)
    return ScholarshipApplication.objects.create(
        cohort=cohort, profile=profile, owning_organisation=org, status=status,
        chosen_pathway='matric', award_amount=D('2000'), vircle_id=wallet)


def txn(app, merchant, amount, *, when=None, category='', decided_by='', duitnow=MERCHANT_QR):
    _SEQ['n'] += 1
    return BursarySpendTxn.objects.create(
        application=app, txn_id=f'S{_SEQ["n"]:08d}', txn_date=when or datetime.date(2026, 8, 30),
        wallet_id=app.vircle_id, merchant=si.norm_text(merchant), amount=D(str(amount)),
        duitnow_type=duitnow, entry_type='CREDIT', tx_type='SPEND', status='00',
        category=category, decided_by=decided_by, source_file='fixture.xlsx')


# ── the figures ───────────────────────────────────────────────────────────────

class TestTotals(TestCase):

    def setUp(self):
        self.org, self.cohort = make_org('tot')
        self.app = make_app(self.org, self.cohort)

    def test_an_organisation_with_no_spending_reads_zero_not_a_crash(self):
        """⚠ A percentage over an empty set is a division by zero, and 100% would be a lie."""
        t = sr.totals(self.org)
        self.assertEqual(t['spent'], D('0.00'))
        self.assertEqual(t['placed_pct'], 0)

    def test_the_split_is_computed_and_adds_up(self):
        txn(self.app, 'DELIMA MATANG CAFE', 30, category='food', decided_by='rule')
        txn(self.app, 'EY VENTURE', 70, category='unsorted', decided_by='')
        t = sr.totals(self.org)
        self.assertEqual(t['spent'], D('100.00'))
        self.assertEqual(t['placed'], D('30.00'))
        self.assertEqual(t['unplaced'], D('70.00'))
        self.assertEqual(t['placed'] + t['unplaced'], t['spent'])
        self.assertEqual(t['placed_pct'], 30)

    def test_never_sorted_and_unsorted_both_count_as_not_placed(self):
        """They are DIFFERENT states and neither is an answer a sponsor could read."""
        txn(self.app, 'A SHOP', 10, category='', decided_by='')
        txn(self.app, 'B SHOP', 10, category='unsorted', decided_by='')
        self.assertEqual(sr.totals(self.org)['unplaced'], D('20.00'))


class TestMerchantRows(TestCase):

    def setUp(self):
        self.org, self.cohort = make_org('mer')
        self.app = make_app(self.org, self.cohort)

    def test_one_row_per_shop_with_the_money_and_the_visits(self):
        txn(self.app, 'DELIMA MATANG CAFE', 5, category='food', decided_by='rule')
        txn(self.app, 'DELIMA MATANG CAFE', 7, category='food', decided_by='rule')
        txn(self.app, '99 SPEEDMART', 40, category='groceries', decided_by='rule')
        rows = {r['merchant']: r for r in sr.merchant_rows(self.org)}
        self.assertEqual(rows['DELIMA MATANG CAFE']['visits'], 2)
        self.assertEqual(rows['DELIMA MATANG CAFE']['total'], D('12.00'))
        self.assertEqual(rows['99 SPEEDMART']['visits'], 1)

    def test_the_biggest_spend_is_first(self):
        txn(self.app, 'SMALL', 5, category='food', decided_by='rule')
        txn(self.app, 'BIG', 500, category='food', decided_by='rule')
        self.assertEqual([r['merchant'] for r in sr.merchant_rows(self.org)][0], 'BIG')

    def test_last_seen_is_a_date_and_can_never_carry_a_time(self):
        """⚠ The hour was discarded at import, deliberately and for ever. No sponsor may ever be
        able to see what time a student ate, so the column is a DateField and this is structural."""
        txn(self.app, 'A SHOP', 5, when=datetime.date(2026, 7, 1), category='food',
            decided_by='rule')
        txn(self.app, 'A SHOP', 5, when=datetime.date(2026, 8, 30), category='food',
            decided_by='rule')
        row = sr.merchant_rows(self.org)[0]
        self.assertEqual(row['last_seen'], datetime.date(2026, 8, 30))
        self.assertNotIsInstance(row['last_seen'], datetime.datetime)

    def test_the_stored_merchant_verdict_wins_over_the_rows(self):
        MerchantCategory.objects.create(
            merchant='A SHOP', category='study', decided_by='owner', decided_by_email='o@x.com')
        txn(self.app, 'A SHOP', 5, category='food', decided_by='rule')
        row = sr.merchant_rows(self.org)[0]
        self.assertEqual((row['category'], row['decided_by']), ('study', 'owner'))

    def test_held_back_counts_the_rows_the_ceiling_kept_out_of_food(self):
        """⚠ The RM424 across six real payments. Surfacing it is the point: those rows are honestly
        unsorted and an officer is the only one who can place them."""
        MerchantCategory.objects.create(
            merchant='AL HUDHA ENTERPRISE', category='food', decided_by='inferred')
        for _ in range(8):
            txn(self.app, 'AL HUDHA ENTERPRISE', '7.20', category='food', decided_by='inferred')
        txn(self.app, 'AL HUDHA ENTERPRISE', '200.00', category='unsorted', decided_by='')
        row = sr.merchant_rows(self.org)[0]
        self.assertEqual(row['held_back'], 1)

    def test_held_back_is_silent_for_a_shop_the_ceiling_had_nothing_to_do_with(self):
        """Repeating the count for a plainly-unknown shop would read as "the ceiling did this",
        which is a claim about a mechanism that never ran."""
        MerchantCategory.objects.create(
            merchant='EY VENTURE', category='unsorted', decided_by='ai')
        txn(self.app, 'EY VENTURE', 5, category='unsorted', decided_by='ai')
        row = sr.merchant_rows(self.org)[0]
        self.assertEqual(row['held_back'], 0)


class TestTheStudentBalance(TestCase):
    """`paid - spent`, per student. ⚠ NOT floored at zero — see the test that says why."""

    def setUp(self):
        self.org, self.cohort = make_org('bal')
        self.app = make_app(self.org, self.cohort, '8000400170001')

    def _release(self, app, amount):
        return Disbursement.objects.create(
            application=app, amount=D(amount), status='released', sequence=1,
            released_at=timezone.now())

    def test_it_is_what_we_released_minus_what_they_spent(self):
        self._release(self.app, '600')
        txn(self.app, 'A SHOP', 250, category='food', decided_by='rule')
        row = sr.student_rows(self.org)[0]
        self.assertEqual(row['paid'], D('600.00'))
        self.assertEqual(row['spent'], D('250.00'))
        self.assertEqual(row['balance'], D('350.00'))

    def test_A_NEGATIVE_BALANCE_SURVIVES_AND_IS_NOT_FLOORED(self):
        """⚠⚠ FOUND BY A SILENT BITE. Flooring it at zero passed every test.

        The sponsor card DOES floor its version, deliberately: a donor must never read a negative
        as *"your student overspent your money"*, because the wallet is the student's own and a
        parent may top it up. **The officer is the person who should notice exactly that and ask**,
        so on this screen the real figure is the useful one. Flooring here would hide the only row
        on the page worth a phone call, and hide it behind a plausible RM0.00.
        """
        self._release(self.app, '50')
        txn(self.app, 'A SHOP', 90, category='food', decided_by='rule')
        self.assertEqual(sr.student_rows(self.org)[0]['balance'], D('-40.00'))

    def test_a_SCHEDULED_disbursement_has_not_been_paid(self):
        Disbursement.objects.create(
            application=self.app, amount=D('600'), status='scheduled', sequence=1)
        txn(self.app, 'A SHOP', 10, category='food', decided_by='rule')
        row = sr.student_rows(self.org)[0]
        self.assertEqual(row['paid'], D('0.00'))
        self.assertEqual(row['balance'], D('-10.00'))

    def test_transactions_counts_PURCHASES_not_disbursements(self):
        """⚠ The column was called `payments` and sat beside a balance derived from what we PAID —
        two different money words on one row. It counts rows in the Vircle export."""
        self._release(self.app, '600')
        self._release(self.app, '200')
        for _ in range(3):
            txn(self.app, 'A SHOP', 5, category='food', decided_by='rule')
        self.assertEqual(sr.student_rows(self.org)[0]['transactions'], 3)


class TestWalletGaps(TestCase):
    """⚠⚠ **REWRITTEN 2026-09-12.** This class used to assert `students_without_wallet` — funded
    students with no wallet id, **whether or not any money had reached them**. The owner looked at
    the live list and said so plainly: one of the two names was a TEST record, and *"more
    importantly no money has been paid to the student"*. Nothing is blocked for somebody nobody has
    paid, and the Payments screen already refuses to pay a student with no wallet — so the list was
    a to-do item on a screen that owns neither half of it.

    What replaced it is the question the owner was actually asking when they found the gap: **these
    students were paid — where is their spending?** Do not restore the old list here; if a
    pre-payment wallet check is ever wanted, it belongs beside Payments.
    """

    def setUp(self):
        self.org, self.cohort = make_org('wal')

    def _paid(self, app, when=datetime.date(2026, 8, 10)):
        """Release money to `app` on `when`.

        ⚠ A RELEASED DISBURSEMENT, not a completed run item. `payments.py` names released
        disbursements the one truth for "paid to date", and completing a run is simply one of
        the things that WRITES them (`disbursement.release_tranche` is another). A test that
        set up the run instead would pass while the code read a different table."""
        return Disbursement.objects.create(
            application=app, amount=D('200'), status='released', sequence=1,
            released_at=timezone.make_aware(
                datetime.datetime.combine(when, datetime.time(12, 0))))

    def test_a_student_we_were_paid_for_but_cannot_see_is_named(self):
        seen = make_app(self.org, self.cohort, '8000400170001')
        unseen = make_app(self.org, self.cohort, '8000400170002')
        txn(seen, 'A SHOP', 5, when=datetime.date(2026, 8, 30))
        self._paid(seen)
        self._paid(unseen)
        gaps = sr.wallet_gaps(self.org)
        self.assertEqual([r['application_id'] for r in gaps['unseen_students']], [unseen.id])
        # ⚠ THE NAME TRAVELS WITH THE ID (owner, 2026-09-12): a list of numbers is not a list
        # of people, and the officer reading it has to look every one of them up.
        self.assertEqual(gaps['unseen_students'][0]['name'],
                         ScholarshipApplication.objects.get(pk=unseen.id).profile.name)
        self.assertEqual(gaps['data_to'], '2026-08-30')

    def test_each_row_carries_WHAT_THEY_WERE_PAID_and_what_we_can_see(self):
        """⚠ The owner asked for these two columns beside the name (2026-09-12): a list of names is
        an accusation, `paid RM600 / spent RM0.00` is the evidence for it.

        `spent` is COMPUTED, never written as zero. It is zero on every row under today's rule —
        which is exactly why a literal would be dangerous: loosen the rule to "spent less than we
        released" and a hardcoded RM0.00 goes on lying beside a real figure."""
        seen = make_app(self.org, self.cohort, '8000400170001')
        unseen = make_app(self.org, self.cohort, '8000400170002')
        txn(seen, 'A SHOP', 5, when=datetime.date(2026, 8, 30))
        self._paid(seen)
        self._paid(unseen)
        row = sr.wallet_gaps(self.org)['unseen_students'][0]
        self.assertEqual(row['application_id'], unseen.id)
        self.assertEqual(row['paid'], D('200.00'))
        self.assertEqual(row['spent'], D('0.00'))

    def test_the_money_crosses_the_wire_as_a_STRING(self):
        """⚠ A bare Decimal in a plain dict is rendered by DRF as a FLOAT — `30.00` reached a
        sponsor's screen as `30.0` in S5, with a green unit test, because the values ARE Decimals
        until the boundary. Only a test at the endpoint can see it."""
        from apps.scholarship.views_admin import _spending_gaps
        wired = _spending_gaps({'unseen_students': [
            {'application_id': 1, 'name': 'A', 'paid': D('600.00'), 'spent': D('0.00')}],
            'shared_wallets': {}, 'data_to': '2026-08-30'})
        row = wired['unseen_students'][0]
        self.assertIsInstance(row['paid'], str)
        self.assertIsInstance(row['spent'], str)
        self.assertEqual((row['paid'], row['spent']), ('600.00', '0.00'))

    def test_a_student_PAID_AFTER_THE_DATA_ENDS_is_not_a_gap(self):
        """⚠ THE HALF THAT STOPS A FALSE ALARM, and it is not hypothetical: ten live students got
        their first payment on 1 September while the newest file ended on 31 August. Listing them
        would have invented ten problems out of a calendar."""
        seen = make_app(self.org, self.cohort, '8000400170001')
        later = make_app(self.org, self.cohort, '8000400170002')
        txn(seen, 'A SHOP', 5, when=datetime.date(2026, 8, 30))
        self._paid(seen)
        self._paid(later, when=datetime.date(2026, 9, 1))
        self.assertEqual(sr.wallet_gaps(self.org)['unseen_students'], [])

    def test_a_student_NOBODY_HAS_PAID_is_not_a_gap(self):
        """The owner's own words. A student no money has reached is not this screen's problem."""
        make_app(self.org, self.cohort, '')
        seen = make_app(self.org, self.cohort, '8000400170001')
        txn(seen, 'A SHOP', 5, when=datetime.date(2026, 8, 30))
        self._paid(seen)
        self.assertEqual(sr.wallet_gaps(self.org)['unseen_students'], [])

    def test_a_SCHEDULED_disbursement_does_not_count_as_paid(self):
        """Money not yet released has not moved, so it cannot create a missing-spending gap."""
        seen = make_app(self.org, self.cohort, '8000400170001')
        scheduled_only = make_app(self.org, self.cohort, '8000400170002')
        txn(seen, 'A SHOP', 5, when=datetime.date(2026, 8, 30))
        self._paid(seen)
        Disbursement.objects.create(
            application=scheduled_only, amount=D('200'), status='scheduled', sequence=1,
            scheduled_for=datetime.date(2026, 8, 10))
        self.assertEqual(sr.wallet_gaps(self.org)['unseen_students'], [])

    def test_with_no_spending_at_all_nothing_is_unseen_yet(self):
        """⚠ The day before the first import, every funded student would otherwise be listed."""
        app = make_app(self.org, self.cohort, '8000400170001')
        self._paid(app)
        gaps = sr.wallet_gaps(self.org)
        self.assertEqual(gaps['unseen_students'], [])
        self.assertIsNone(gaps['data_to'])

    def test_a_wallet_claimed_by_two_students_is_named(self):
        a = make_app(self.org, self.cohort, '8000400170001')
        b = make_app(self.org, self.cohort, '8000400170001')
        gaps = sr.wallet_gaps(self.org)
        self.assertEqual(gaps['shared_wallets'], {'8000400170001': sorted([a.id, b.id])})


# ── the correction ────────────────────────────────────────────────────────────

class TestTheCorrectionSticks(TestCase):
    """⚠⚠ THE PROMISE THE SCREEN MAKES: what you change is kept for good.

    Asserting "the row saved" would pass in a world where the next nightly sweep quietly undoes
    it. These tests assert the thing a person actually relies on."""

    def setUp(self):
        self.org, self.cohort = make_org('cor')
        self.app = make_app(self.org, self.cohort)

    def test_a_correction_moves_every_payment_at_that_shop(self):
        rows = [txn(self.app, 'DELIMA MATANG CAFE', 5, category='food', decided_by='rule')
                for _ in range(3)]
        changed, err = sr.set_owner_category('DELIMA MATANG CAFE', 'study', 'o@x.com', self.org)
        self.assertIsNone(err)
        self.assertEqual(changed, 3)
        for row in rows:
            row.refresh_from_db()
            self.assertEqual((row.category, row.decided_by), ('study', 'owner'))

    def test_a_correction_survives_a_full_resort(self):
        """⚠ THE WHOLE POINT. A keyword rule says this shop is food; the officer says study.
        Running the sorter over everything must leave the officer's answer standing."""
        row = txn(self.app, 'DELIMA MATANG CAFE', 5, category='food', decided_by='rule')
        sr.set_owner_category('DELIMA MATANG CAFE', 'study', 'o@x.com', self.org)
        with mock.patch(SEAM):
            sc.sort_transactions(apply=True, resort=True)
        row.refresh_from_db()
        self.assertEqual((row.category, row.decided_by), ('study', 'owner'))

    def test_a_correction_also_claims_the_payments_THAT_HAVE_NOT_ARRIVED_YET(self):
        """⚠⚠ FOUND BY A SILENT BITE-CHECK, 2026-09-10.

        Setting only the ROWS looks identical in every other test: the existing payments move and
        they survive a re-sort, because `decided_by='owner'` takes them out of the sweep. But the
        shop is visited every week. If the MERCHANT verdict is not also `owner`, next week's
        payment arrives undecided, the ladder re-decides it from a keyword rule, and the officer's
        answer quietly stops applying — to a shop they have already fixed, with nothing failing
        and nothing to see.

        This is the promise the screen actually makes, and it was the half nothing asserted.
        """
        # A shop can only be corrected once it has been visited — that is the fence on the write.
        txn(self.app, 'DELIMA MATANG CAFE', 5, category='food', decided_by='rule')
        _, err = sr.set_owner_category('DELIMA MATANG CAFE', 'study', 'o@x.com', self.org)
        self.assertIsNone(err)
        later = txn(self.app, 'DELIMA MATANG CAFE', 5)      # arrives next week, undecided
        with mock.patch(SEAM):
            sc.sort_transactions(apply=True)
        later.refresh_from_db()
        self.assertEqual((later.category, later.decided_by), ('study', 'owner'),
                         'a new payment at a corrected shop must inherit the correction')
        stored = MerchantCategory.objects.get(merchant='DELIMA MATANG CAFE')
        self.assertEqual(stored.decided_by, 'owner',
                         "the MERCHANT verdict is what makes that true - not the rows")

    def test_the_totals_move_with_it(self):
        txn(self.app, 'DELIMA MATANG CAFE', 40, category='unsorted', decided_by='')
        self.assertEqual(sr.totals(self.org)['unplaced'], D('40.00'))
        sr.set_owner_category('DELIMA MATANG CAFE', 'study', 'o@x.com', self.org)
        after = sr.totals(self.org)
        self.assertEqual(after['unplaced'], D('0.00'))
        self.assertEqual(after['placed_pct'], 100)

    def test_the_email_is_recorded_so_a_correction_has_an_author(self):
        txn(self.app, 'A SHOP', 5)
        sr.set_owner_category('A SHOP', 'study', 'officer@example.com', self.org)
        stored = MerchantCategory.objects.get(merchant='A SHOP')
        self.assertEqual(stored.decided_by_email, 'officer@example.com')

    def test_an_over_long_email_is_capped_to_its_column(self):
        """⚠ A plain Serializer does not inherit a model's max_length, and an over-long value is
        an atomic rollback ("could not save"), not a clean refusal."""
        txn(self.app, 'A SHOP', 5)
        sr.set_owner_category('A SHOP', 'study', 'x' * 400, self.org)
        self.assertEqual(len(MerchantCategory.objects.get(merchant='A SHOP').decided_by_email), 254)

    def test_an_unknown_category_is_refused_not_silently_ignored(self):
        txn(self.app, 'A SHOP', 5)
        changed, err = sr.set_owner_category('A SHOP', 'petrol', 'o@x.com', self.org)
        self.assertEqual((changed, err), (0, 'unknown_category'))
        self.assertFalse(MerchantCategory.objects.exists())

    def test_a_blank_merchant_is_refused(self):
        self.assertEqual(sr.set_owner_category('  ', 'food', 'o@x.com', self.org)[1],
                         'merchant_required')


# ── the fence ─────────────────────────────────────────────────────────────────

class TestTheFenceIsOnTheQuery(TestCase):
    """⚠ A ROW question, not a field question. An allowlist protects a column and does nothing
    about a row (TD-201)."""

    def setUp(self):
        self.org_a, self.cohort_a = make_org('fen-a')
        self.org_b, self.cohort_b = make_org('fen-b')
        self.app_a = make_app(self.org_a, self.cohort_a, '8000400170001')
        self.app_b = make_app(self.org_b, self.cohort_b, '8000400170002')
        txn(self.app_a, 'SHOP A', 10, category='food', decided_by='rule')
        txn(self.app_b, 'SHOP B', 99, category='food', decided_by='rule')

    def test_one_tenant_never_sees_the_other_s_money(self):
        self.assertEqual(sr.totals(self.org_a)['spent'], D('10.00'))
        self.assertEqual(sr.totals(self.org_b)['spent'], D('99.00'))

    def test_one_tenant_never_sees_the_other_s_shops(self):
        self.assertEqual([r['merchant'] for r in sr.merchant_rows(self.org_a)], ['SHOP A'])

    def test_one_tenant_never_sees_the_other_s_students(self):
        self.assertEqual([r['application_id'] for r in sr.student_rows(self.org_a)],
                         [self.app_a.id])

    def test_a_tenant_cannot_correct_a_shop_it_has_never_used(self):
        """⚠ The verdict is GLOBAL by design, so the fence has to be on who may SET it — otherwise
        any tenant's admin could write a verdict for any shop on the platform by guessing a name."""
        changed, err = sr.set_owner_category('SHOP B', 'study', 'a@x.com', self.org_a)
        self.assertEqual((changed, err), (0, 'unknown_merchant'))
        self.assertFalse(MerchantCategory.objects.filter(merchant='SHOP B').exists())

    def test_a_global_verdict_still_only_reaches_the_tenant_that_used_the_shop(self):
        """⚠ REPLACES `test_the_model_decision_list_is_fenced…` (S7, 2026-09-11). That list is
        gone; the verdict it showed now rides on the shop ROW, so the same property has to be
        proved where the data moved to. `MerchantCategory` is global by design — what is fenced
        is WHOSE shops are listed."""
        MerchantCategory.objects.create(merchant='SHOP B', category='food', decided_by='ai')
        self.assertEqual([r['merchant'] for r in sr.merchant_rows(self.org_a)], ['SHOP A'])
        b = sr.merchant_rows(self.org_b)
        self.assertEqual([r['merchant'] for r in b], ['SHOP B'])
        self.assertEqual(b[0]['decided_by'], 'ai')
        self.assertIsNotNone(b[0]['decided_at'])


class TestThePlatformScope(TestCase):
    """`ALL_ORGS` — the second scope, added S6 (2026-09-11) because a super was refused by their
    own console. Everything here is about the ONE property that makes it safe to exist."""

    def setUp(self):
        self.org_a, self.cohort_a = make_org('all-a')
        self.org_b, self.cohort_b = make_org('all-b')
        self.app_a = make_app(self.org_a, self.cohort_a, '8000400170001')
        self.app_b = make_app(self.org_b, self.cohort_b, '8000400170002')
        txn(self.app_a, 'SHOP A', 10, category='food', decided_by='rule')
        txn(self.app_b, 'SHOP B', 99, category='food', decided_by='rule')

    def test_it_pools_every_tenant(self):
        self.assertEqual(sr.totals(sr.ALL_ORGS)['spent'], D('109.00'))
        self.assertEqual(sorted(r['merchant'] for r in sr.merchant_rows(sr.ALL_ORGS)),
                         ['SHOP A', 'SHOP B'])
        self.assertEqual(sorted(r['application_id'] for r in sr.student_rows(sr.ALL_ORGS)),
                         sorted([self.app_a.id, self.app_b.id]))

    def test_it_pools_the_wallet_gaps_too(self):
        """The gaps read a DIFFERENT queryset from `_txns`, so widening one and forgetting the
        other would give a super a platform table above a single tenant's fault list.

        Asserted through `shared_wallets`, which needs no payment run to exist — the point
        here is the SCOPE, not which fault is being counted."""
        dup_a = [make_app(self.org_a, self.cohort_a, '8000400179001') for _ in range(2)]
        dup_b = [make_app(self.org_b, self.cohort_b, '8000400179002') for _ in range(2)]
        self.assertEqual(len(sr.wallet_gaps(sr.ALL_ORGS)['shared_wallets']), 2)
        self.assertEqual(list(sr.wallet_gaps(self.org_a)['shared_wallets']),
                         ['8000400179001'])
        self.assertEqual(sorted(sr.wallet_gaps(self.org_a)['shared_wallets']['8000400179001']),
                         sorted(a.id for a in dup_a))
        self.assertEqual(len(sr.wallet_gaps(self.org_b)['shared_wallets']), 1)
        self.assertEqual(len(dup_b), 2)

    def test_a_super_may_correct_a_shop_from_any_tenant(self):
        changed, err = sr.set_owner_category('SHOP B', 'study', 's@x.com', sr.ALL_ORGS)
        self.assertEqual((changed, err), (1, None))
        self.assertEqual(MerchantCategory.objects.get(merchant='SHOP B').decided_by, 'owner')

    def test_a_super_still_cannot_invent_a_shop(self):
        """The platform scope widens WHOSE shops are listed. It is not a free-text write."""
        self.assertEqual(sr.set_owner_category('NO SUCH SHOP', 'food', 's@x.com', sr.ALL_ORGS),
                         (0, 'unknown_merchant'))

    def test_None_is_NOT_the_platform_scope_and_still_reads_nothing(self):
        """⚠⚠ THE WHOLE REASON `ALL_ORGS` IS A SENTINEL OBJECT AND NOT `None`.

        Every accident that loses an organisation — an unset attribute, a missed keyword, a
        `.get()` on a dict — hands `None` to these functions. That must stay an EMPTY read
        (`owning_organisation=None` matches applications belonging to no organisation), never a
        silent widening to every tenant. If somebody ever "simplifies" the sentinel away to
        `None`, this test is what fails.
        """
        self.assertEqual(sr.totals(None)['spent'], D('0.00'))
        self.assertEqual(sr.merchant_rows(None), [])
        self.assertEqual(sr.student_rows(None), [])
        self.assertEqual(sr.wallet_gaps(None)['unseen_students'], [])
        self.assertEqual(sr.wallet_gaps(None)['shared_wallets'], {})
        self.assertEqual(sr.set_owner_category('SHOP A', 'food', 's@x.com', None),
                         (0, 'unknown_merchant'))


class TestTheGiftNarrowsInsideTheFence(TestCase):
    """TD-241 (2026-09-11) — Spending moved to the PROGRAMME section.

    ⚠⚠ **THE ONE PROPERTY THAT MATTERS: THE GIFT NARROWS, IT NEVER WIDENS.** The organisation is
    the security fence; the gift is a restriction inside it. If a future edit ever makes those an
    either/or, a caller naming a gift escapes the tenant wall — so the widening case is tested
    directly, not merely implied by the narrowing one.
    """

    def setUp(self):
        self.org_a, self.cohort_a = make_org('gift-a')
        self.org_b, self.cohort_b = make_org('gift-b')
        self.gift_a = self.cohort_a.programme
        self.gift_b = self.cohort_b.programme
        self.app_a = make_app(self.org_a, self.cohort_a, '8000400170001')
        self.app_b = make_app(self.org_b, self.cohort_b, '8000400170002')
        txn(self.app_a, 'SHOP A', 10, category='food', decided_by='rule')
        txn(self.app_b, 'SHOP B', 99, category='food', decided_by='rule')

    def test_naming_a_gift_narrows_to_it(self):
        self.assertEqual(sr.totals(self.org_a, self.gift_a)['spent'], D('10.00'))
        self.assertEqual([r['merchant'] for r in sr.merchant_rows(self.org_a, self.gift_a)],
                         ['SHOP A'])

    def test_naming_NO_gift_shows_everything_the_fence_allows(self):
        """⚠ An absent gift means DO NOT NARROW — never "pick one for them". The client resolves
        a single gift itself and refuses to guess between several, so a missing value here means
        the client genuinely could not say, and a guess would be the 2026-09-03 defect."""
        self.assertEqual(sr.totals(self.org_a)['spent'], D('10.00'))
        self.assertEqual(sr.totals(self.org_a, None)['spent'], D('10.00'))

    def test_ANOTHER_TENANTS_GIFT_WIDENS_NOTHING(self):
        """⚠⚠ THE TEST THIS CLASS EXISTS FOR. Org A naming org B's gift must see NOTHING — not
        org B's money. The two filters are AND, and this is what proves it. A service that
        treated the gift as an alternative to the organisation would return RM99 here."""
        self.assertEqual(sr.totals(self.org_a, self.gift_b)['spent'], D('0.00'))
        self.assertEqual(sr.merchant_rows(self.org_a, self.gift_b), [])
        self.assertEqual(sr.student_rows(self.org_a, self.gift_b), [])

    def test_even_the_platform_scope_still_narrows_by_gift(self):
        """A super sees every organisation — and naming a gift still means that gift only."""
        self.assertEqual(sr.totals(sr.ALL_ORGS)['spent'], D('109.00'))
        self.assertEqual(sr.totals(sr.ALL_ORGS, self.gift_b)['spent'], D('99.00'))

    def test_the_wallet_gaps_narrow_with_everything_else(self):
        """They read a DIFFERENT queryset from `_txns`, so narrowing one and forgetting the other
        would put another gift's faults on this gift's to-do list."""
        [make_app(self.org_a, self.cohort_a, '8000400179001') for _ in range(2)]
        self.assertEqual(list(sr.wallet_gaps(self.org_a, self.gift_a)['shared_wallets']),
                         ['8000400179001'])
        self.assertEqual(sr.wallet_gaps(self.org_a, self.gift_b)['shared_wallets'], {})

    def test_a_correction_is_refused_for_a_shop_outside_the_gift_you_are_looking_at(self):
        """The verdict is global, so the fence is on WHO MAY SET IT — and since this screen is now
        gift-scoped, the gift is part of who. An officer looking at gift B cannot reach into a
        shop only gift A's students used, even within their own organisation."""
        org_c, cohort_c = make_org('gift-c')
        second = ScholarshipCohort.objects.create(
            code='gift-c-c2', name='B40', year=2026, owning_organisation=org_c,
            programme=Programme.objects.create(organisation=org_c, code='gift-c-p2',
                                               name_en='Second Gift'))
        app_one = make_app(org_c, cohort_c, '8000400170003')
        txn(app_one, 'ONLY GIFT ONE', 5, category='food', decided_by='rule')

        self.assertEqual(
            sr.set_owner_category('ONLY GIFT ONE', 'study', 'o@x.com', org_c, second.programme),
            (0, 'unknown_merchant'))
        changed, err = sr.set_owner_category('ONLY GIFT ONE', 'study', 'o@x.com', org_c,
                                             cohort_c.programme)
        self.assertEqual((changed, err), (1, None))


# ── the endpoints ─────────────────────────────────────────────────────────────

@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _EndpointBase(TestCase):
    URL = '/api/v1/admin/scholarship/spending/'
    WRITE_URL = '/api/v1/admin/scholarship/spending/category/'

    def setUp(self):
        self.org, self.cohort = make_org('ep')
        self.app = make_app(self.org, self.cohort)
        self.client = APIClient()
        self.admin = PartnerAdmin.objects.create(
            supabase_user_id='ep-admin', role='admin', is_active=True,
            owning_organisation=self.org, name='Admin', email='adm@x.com', first_seen_at=timezone.now())

    def auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')


class TestTheEndpointServesTheScreen(_EndpointBase):

    def test_it_returns_every_section_the_page_draws(self):
        txn(self.app, 'DELIMA MATANG CAFE', 5, category='food', decided_by='rule')
        self.auth('ep-admin')
        body = self.client.get(self.URL).json()
        for key in ('totals', 'merchants', 'students', 'wallet_gaps',
                    'categories'):
            self.assertIn(key, body, key)

    def test_money_is_a_string_never_a_float(self):
        """⚠ It is summed, compared against a released total and shown to a person."""
        txn(self.app, 'A SHOP', '12.30', category='food', decided_by='rule')
        self.auth('ep-admin')
        body = self.client.get(self.URL).json()
        self.assertEqual(body['totals']['spent'], '12.30')
        self.assertIsInstance(body['merchants'][0]['total'], str)

    def test_the_category_list_comes_from_the_model_so_the_dropdown_cannot_drift(self):
        self.auth('ep-admin')
        codes = [c['code'] for c in self.client.get(self.URL).json()['categories']]
        self.assertEqual(codes, list(sc.CATEGORY_CODES))

    def test_a_correction_through_the_endpoint_moves_the_rows(self):
        row = txn(self.app, 'A SHOP', 5, category='food', decided_by='rule')
        self.auth('ep-admin')
        res = self.client.post(self.WRITE_URL, {'merchant': 'A SHOP', 'category': 'study'},
                               format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['rows_changed'], 1)
        row.refresh_from_db()
        self.assertEqual((row.category, row.decided_by), ('study', 'owner'))

    def test_the_correction_records_the_signed_in_officer(self):
        txn(self.app, 'A SHOP', 5)
        self.auth('ep-admin')
        self.client.post(self.WRITE_URL, {'merchant': 'A SHOP', 'category': 'study'},
                         format='json')
        self.assertEqual(MerchantCategory.objects.get(merchant='A SHOP').decided_by_email,
                         'adm@x.com')

    def test_a_bad_category_is_a_400_with_a_code(self):
        txn(self.app, 'A SHOP', 5)
        self.auth('ep-admin')
        res = self.client.post(self.WRITE_URL, {'merchant': 'A SHOP', 'category': 'petrol'},
                               format='json')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()['code'], 'unknown_category')


class TestWhoMayOpenIt(_EndpointBase):
    """⚠ `finance` is absent BY DECISION. `_b40_scope` promises a finance admin never sees student
    data beyond the Payments allowlist, and this screen carries names beside purchases."""

    def _admin(self, uid, role):
        PartnerAdmin.objects.create(
            supabase_user_id=uid, role=role, is_active=True,
            owning_organisation=self.org, name=role, email=f'{uid}@x.com', first_seen_at=timezone.now())

    def test_an_officer_may(self):
        for uid, role in (('ep-oa', 'org_admin'),):
            self._admin(uid, role)
            self.auth(uid)
            self.assertEqual(self.client.get(self.URL).status_code, 200, role)

    def test_a_reviewer_a_qc_a_partner_and_finance_may_not(self):
        for uid, role in (('ep-rev', 'reviewer'), ('ep-qc', 'qc'),
                          ('ep-part', 'partner'), ('ep-fin', 'finance')):
            self._admin(uid, role)
            self.auth(uid)
            self.assertEqual(self.client.get(self.URL).status_code, 403, role)
            self.assertEqual(
                self.client.post(self.WRITE_URL, {'merchant': 'A SHOP', 'category': 'food'},
                                 format='json').status_code, 403, role)

    def test_a_stranger_may_not(self):
        """401, not 403: no token is "who are you?", a wrong role is "not you"."""
        self.assertEqual(self.client.get(self.URL).status_code, 401)

    def test_a_super_with_no_organisation_sees_the_platform(self):
        """⚠ **REVERSED IN PLACE, 2026-09-11 (S6).** This test used to assert the opposite — a
        super with no organisation got `400 no_org` — on the S4a reasoning that "defaulting to
        unfenced is how every tenant's students happens by accident". That reasoning is about a
        DEFAULT, and the scope is now an explicit sentinel that `_spending_admin` alone hands out.
        The owner opened their own console as super, was refused, and asked for the platform view
        (`docs/decisions.md`, 2026-09-11). **Do not "restore" the refusal** — the property that
        replaced it is `test_None_is_NOT_the_platform_scope_and_still_reads_nothing`.

        RE-POINTED by TD-334 (2026-10-05): the super still opens the screen — on a GIFT, which
        the web gift gate always names. Naming none is `programme_required`, never every tenant
        pooled (the read and the correction both, through the one door).
        """
        PartnerAdmin.objects.create(
            supabase_user_id='ep-super', role='super', is_active=True,
            name='Super', email='s@x.com')
        self.auth('ep-super')
        res = self.client.get(f'{self.URL}?programme={self.cohort.programme.code}')
        self.assertEqual(res.status_code, 200)
        self.assertIn('totals', res.json())
        res = self.client.get(self.URL)
        self.assertEqual((res.status_code, res.json()['code']), (400, 'programme_required'))
        res = self.client.post(self.WRITE_URL, {'merchant': 'A SHOP', 'category': 'food'},
                               format='json')
        self.assertEqual((res.status_code, res.json()['code']), (400, 'programme_required'))

    def test_a_tenant_admin_sees_ONLY_their_own_tenant_through_the_endpoint(self):
        """⚠⚠ **THIS TEST EXISTS BECAUSE A BITE-CHECK FOUND ITS ABSENCE (S6, 2026-09-11).**

        `TestTheFenceIsOnTheQuery` proves `spend_report` fences a scope it is GIVEN. Nothing
        proved the VIEW gives it the right one. Widening `_spending_admin` to hand every caller
        `ALL_ORGS` failed only the orphan-account test above — an org_admin WITH an organisation
        would have seen every tenant's students' purchases, through the endpoint, silently, with
        a green suite. That is the exact fault adding a second scope can introduce, so the
        property is now asserted where it lives: at the door.
        """
        other_org, other_cohort = make_org('ep-other')
        other_app = make_app(other_org, other_cohort, '8000400179999')
        StudentProfile.objects.filter(pk=other_app.profile_id).update(
            name='SOMEBODY ELSES STUDENT')
        txn(other_app, 'ANOTHER TENANTS SHOP', 500, category='food', decided_by='rule')
        txn(self.app, 'MY OWN SHOP', 7, category='food', decided_by='rule')

        self.auth('ep-admin')
        body = self.client.get(self.URL).json()
        self.assertEqual(body['totals']['spent'], '7.00')
        self.assertEqual([m['merchant'] for m in body['merchants']], ['MY OWN SHOP'])
        rendered = json.dumps(body)
        self.assertNotIn('ANOTHER TENANTS SHOP', rendered)
        self.assertNotIn('SOMEBODY ELSES STUDENT', rendered)

    def test_the_gift_narrows_THROUGH_THE_ENDPOINT_and_a_foreign_one_is_404(self):
        """⚠ AT THE DOOR, not just in the service (TD-241).

        The lesson from the platform scope three commits ago: service tests prove the query
        filters a scope it is GIVEN; only an endpoint test proves the view gives it the right
        one. A foreign gift is **404, never 403** — a cross-tenant code must not confirm that
        gift exists.
        """
        other_org, other_cohort = make_org('ep-gift')
        foreign = other_cohort.programme
        txn(self.app, 'MY OWN SHOP', 7, category='food', decided_by='rule')

        self.auth('ep-admin')
        mine = self.cohort.programme
        body = self.client.get(f'{self.URL}?programme={mine.code}').json()
        self.assertEqual(body['totals']['spent'], '7.00')

        res = self.client.get(f'{self.URL}?programme={foreign.code}')
        self.assertEqual(res.status_code, 404)

        # …and an unknown code is the SAME answer, so the two are indistinguishable.
        self.assertEqual(self.client.get(f'{self.URL}?programme=no-such-gift').status_code, 404)

    def test_omitting_the_gift_still_shows_the_whole_organisation(self):
        """A client that never learned about `?programme=` reaches exactly what it always did."""
        txn(self.app, 'MY OWN SHOP', 7, category='food', decided_by='rule')
        self.auth('ep-admin')
        self.assertEqual(self.client.get(self.URL).json()['totals']['spent'], '7.00')

    def test_an_org_admin_with_no_organisation_still_gets_no_org(self):
        """⚠ THE HALF THAT DID NOT CHANGE. Widening the super's scope must not turn a broken
        account — an org_admin whose organisation was never set — into a platform reader."""
        PartnerAdmin.objects.create(
            supabase_user_id='ep-orphan', role='org_admin', is_active=True,
            name='Orphan', email='o@x.com', first_seen_at=timezone.now())
        self.auth('ep-orphan')
        res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()['code'], 'no_org')


class TestNothingIdentifyingLeaks(_EndpointBase):
    """⚠⚠ PROVEN, NOT PROMISED. A real NRIC, phone, address, email and school are planted and
    asserted ABSENT from the rendered JSON. The student NAME is present on purpose — this is the
    officer's own organisation's students on an admin-only surface."""

    PLANTED = {
        'nric': '030303-14-5501',
        'contact_phone': '0139998888',
        'address': '12 Jalan Rahsia, Taman Sulit',
        'contact_email': 'secret.student@example.com',
        'school': 'SMK Sangat Sulit',
    }

    def test_no_planted_identifier_reaches_the_payload(self):
        import json

        profile = self.app.profile
        for field, value in self.PLANTED.items():
            if hasattr(profile, field):
                setattr(profile, field, value)
        profile.name = 'Nurul Test'
        profile.save()
        txn(self.app, 'A SHOP', 5, category='food', decided_by='rule')

        self.auth('ep-admin')
        body = json.dumps(self.client.get(self.URL).json())
        for field, value in self.PLANTED.items():
            self.assertNotIn(value, body, f'{field} leaked into the officer payload')
        # `StudentProfile` normalises the name to upper case on save, so match that, not my typing.
        self.assertIn('NURUL TEST', body.upper(),
                      'the student name is shown to the officer on purpose')

    def test_the_wallet_id_never_reaches_the_payload_either(self):
        """The screen answers "what was bought", never "which account". The wallet is an alert's
        business, and an alert goes to staff by email, not onto a page."""
        import json

        txn(self.app, 'A SHOP', 5, category='food', decided_by='rule')
        self.auth('ep-admin')
        body = json.dumps(self.client.get(self.URL).json())
        self.assertNotIn('8000400170001', body)
