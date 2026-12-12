"""Request #90 P2f2c1-d, the Income card. (1) The amount printed on an earner's approved support letter counts in
Within limit when the student typed none, and the card is then Probable at best (key document v1.3, Route 3).
(2) A reason that only explains the officer's card (``income_open_reason``) raises no student ticket and no email.

Synthetic people only.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.scholarship.fact_bands import PROBABLE, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.income_engine import earner_monthly_income
from apps.scholarship.income_informal_cap import REASON, card_income, printed_monthly_amount
from apps.scholarship.income_open_reason import CARD_ONLY
from apps.scholarship.models import ResolutionItem
from apps.scholarship.resolution import _ticketable_unresolved, after_document_deleted, sync_resolution_items
from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS
from apps.scholarship.tests.test_req90_p2f2c_income_switch import (
    BROTHER, BROTHER_NRIC, FATHER, FATHER_NRIC, LINE, IncomeSwitchBase)

OVER = 'income_above_b40_line'


class LetterBase(IncomeSwitchBase):
    def letter_of(self, app, member='father', name=FATHER, nric=FATHER_NRIC, amount='RM900', more=None, **fields):
        return self.doc(app, 'income_support_doc', member, {
            'name': name, 'nric': nric, 'amount': amount, 'kind': 'employer_letter',
            **APPROVED_INFORMAL_FIELDS, **fields}, more=more or {})

    def case(self, declared=None, occupation='factory_worker', **letter):
        app = self.app(occupation=occupation)
        if declared is not None:
            app.income_declared = {'father': declared}
            app.save(update_fields=['income_declared'])
        self.ic(app)
        self.letter_of(app, **letter)
        return app


class LetterAmountTests(LetterBase):
    def test_under_the_limit_the_letter_counts_and_the_card_is_probable_at_best(self):
        for occupation in ('factory_worker', 'hawker'):
            with self.subTest(occupation=occupation):
                app = self.case(occupation=occupation)
                self.assertIn(REASON, self.codes(self.assertCard(app, PROBABLE, 0)))

    def test_the_letter_scores_as_the_same_amount_typed_would(self):
        untyped, typed = self.fact(self.case()), self.fact(self.case(declared=900))
        self.assertEqual((untyped['band'], untyped['points']), (typed['band'], typed['points']))

    def test_over_the_limit_the_card_is_rule_not_met_and_the_line_prints_the_letters_amount(self):
        fact = self.assertCard(self.case(amount='RM9,000'), RULE_NOT_MET)
        item = next(i for i in fact['unresolved'] if i['code'] == OVER)
        self.assertEqual(item['params'], {'amount': 2250.0, 'ceiling': LINE / 4})

    def test_an_unclear_pay_period_stays_unread(self):
        for fields in ({'amount': 'RM900', 'period': '2026'}, {'amount': 'RM900', 'period': 'daily'},
                       {'amount': 'RM80 sehari'}, {'amount': 'RM9,000', 'period': 'Jan - Dec 2026'}):
            with self.subTest(**fields):
                app = self.case(**fields)
                self.assertNotIn(OVER, self.codes(self.assertCard(app, UNVERIFIABLE)))
                self.assertEqual(card_income(app, 'father', ['father']), (None, False))

    def test_a_typed_figure_wins_over_the_letter(self):
        app = self.case(declared=1000, amount='RM9,000')
        self.assertEqual(card_income(app, 'father', ['father']), (1000, True))
        self.assertNotIn(OVER, self.codes(self.assertCard(app, PROBABLE)))

    def test_a_letter_unread_flagged_or_not_approved_changes_nothing(self):
        cases = {
            'wrong type': {'more': {'authenticity': {'status': 'not_income_support_doc'}}},
            'suspect': {'more': {'authenticity': {'status': 'suspect'}}},
            'unread': {'more': {'student_verdict': 'unreadable'}},
            'not approved': {'issuer_header': '', 'approver_name': '', 'approver_title': '',
                             'has_stamp_or_signature': 'no'},
            'bank statement': {'kind': 'bank_statement'},
        }
        for tag, letter in cases.items():
            with self.subTest(tag):
                app = self.case(**letter)
                self.assertIsNone(card_income(app, 'father', ['father'])[0])
                self.assertEqual(self.fact(app)['band'], UNVERIFIABLE)

    def test_an_approved_declaration_form_counts_like_a_letter(self):
        app = self.case(more={'authenticity': {'status': 'suspect', 'doc_seen': 'declaration'}})
        self.assertEqual(card_income(app, 'father', ['father']), (900, True))

    def test_the_payslip_amount_wins_over_the_letter(self):
        app = self.case(amount='RM9,000')
        self.slip(app)
        self.assertEqual(card_income(app, 'father', ['father']), (2000, False))

    def two_earners(self, amount):
        app = self.app(members=('father', 'brother'), occupation='')
        self.ic(app)
        self.slip(app)
        self.ic(app, 'brother', BROTHER, BROTHER_NRIC)
        self.letter_of(app, 'brother', BROTHER, BROTHER_NRIC, amount=amount)
        app.profile_completed_at = timezone.now()              # after submit every earner is added up
        app.save()
        return app

    def test_two_earners_one_with_only_a_letter(self):
        under, over = self.two_earners('RM900'), self.two_earners('RM9,000')
        members = ['father', 'brother']
        self.assertEqual([card_income(under, m, members) for m in members], [(2000, False), (900, True)])
        self.assertNotIn(OVER, self.codes(self.fact(under)))
        self.assertNotEqual(self.fact(under)['band'], RULE_NOT_MET)
        item = next(i for i in self.assertCard(over, RULE_NOT_MET)['unresolved'] if i['code'] == OVER)
        self.assertEqual(item['params']['amount'], 2750.0)

    def test_one_untagged_letter_is_never_counted_for_two_earners(self):
        app = self.app(route='', earner='', members=('father', 'brother'))
        self.letter_of(app, member='')
        self.assertEqual([card_income(app, m, ['father', 'brother'])[0] for m in ('father', 'brother')],
                         [None, None])
        self.assertEqual(card_income(app, 'father', ['father']), (900, True))

    def test_the_other_readers_of_the_income_do_not_change(self):
        self.assertEqual(earner_monthly_income(self.case(), 'father'), (None, 'unknown'))


class PrintedAmountTests(SimpleTestCase):
    def test_a_clearly_monthly_figure_is_read(self):
        for amount, period, want in (
                ('RM900', '', 900), ('900', '', 900), ('RM1,200.50', '', 1200.5), ('RM 1200 sebulan', '', 1200),
                ('RM1,200 per month', '2026', 1200), ('RM1,200/bulan', '', 1200), ('RM1,200 (monthly)', '', 1200),
                ('RM1,200', 'monthly', 1200), ('RM900/-', '', 900), ('RM1,200', 'September 2026', 1200), ('RM1,200', 'Mac 2026', 1200),
                ('RM1,200', '09/2026', 1200), ('RM1,200', '2026-09', 1200)):
            with self.subTest(amount=amount, period=period):
                self.assertEqual(printed_monthly_amount({'amount': amount, 'period': period}), want)

    def test_anything_else_is_unread(self):
        for amount, period in (
                ('', ''), ('RM80 per day', ''), ('RM300 seminggu', ''), ('RM12,000 setahun', ''),
                ('RM900 - RM1,200', ''), ('S$900', ''), ('RM0', ''), ('RM50', ''), ('RM900,000', ''),
                ('RM900', '2026'), ('RM900', 'Jan - Mac 2026'), ('RM900', 'weekly'), ('RM900', 'since 2015'),
                ('RM900', '01/09/2026')):
            with self.subTest(amount=amount, period=period):
                self.assertIsNone(printed_monthly_amount({'amount': amount, 'period': period}))

    def test_a_singapore_issuers_figure_is_unread(self):
        self.assertIsNone(printed_monthly_amount({'amount': '900', 'issuer': 'CONTOH PTE LTD'}))


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class OfficerOnlyReasonTests(IncomeSwitchBase):
    """No route chosen, a clean payslip, no IC: only ``open_reasons`` says ``earner_ic_missing``."""
    CODE = 'earner_ic_missing'

    def submitted(self, app):
        app.status = 'profile_complete'
        app.profile_completed_at = timezone.now() - datetime.timedelta(days=5)
        app.query_raised_notified_at = timezone.now() - datetime.timedelta(days=4)
        app.save()
        return app

    def card_only_case(self):
        app = self.app(route='', earner='', members=())
        self.slip(app)
        self.submitted(app)
        # The other cards of this bare fixture ask for their own papers; only the real Income fact is under test.
        patcher = mock.patch('apps.scholarship.resolution.build_verdict', side_effect=lambda a: [self.fact(a)])
        patcher.start()
        self.addCleanup(patcher.stop)
        return app

    def income_items(self, app):
        return list(app.resolution_items.filter(fact='income').values_list('code', 'status'))

    def test_the_reason_is_on_the_card_and_marked(self):
        app = self.card_only_case()
        items = self.fact(app)['unresolved']
        self.assertIn(self.CODE, [i['code'] for i in items])
        self.assertTrue(all(i[CARD_ONLY] is True for i in items), items)
        self.assertTrue(_ticketable_unresolved(app)[self.CODE][CARD_ONLY])

    def test_it_raises_no_ticket_and_leaves_the_notify_stamp(self):
        app = self.card_only_case()
        stamp = app.query_raised_notified_at
        sync_resolution_items(app)
        app.refresh_from_db()
        self.assertEqual(app.resolution_items.count(), 0)
        self.assertEqual(app.query_raised_notified_at, stamp)

    def ticket(self, app, **kw):
        return ResolutionItem.objects.create(application=app, source='system', code=self.CODE, fact='income',
                                             kind='doc_request', doc_type='parent_ic', **kw)

    def test_a_ticket_already_open_stays_open(self):
        app = self.card_only_case()
        item = self.ticket(app)
        sync_resolution_items(app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')

    def test_a_deleted_document_does_not_re_ask_for_it(self):
        app = self.card_only_case()
        item = self.ticket(app, status='resolved', resolved_by='system', resolved_at=timezone.now())
        stamp = app.query_raised_notified_at
        after_document_deleted(app, 'parent_ic')
        item.refresh_from_db()
        app.refresh_from_db()
        self.assertEqual((item.status, app.query_raised_notified_at), ('resolved', stamp))

    def test_a_normal_reason_still_raises_its_ticket_and_clears_the_stamp(self):
        app = self.app()                  # the salary route is tapped: the route builder asks for the IC itself
        self.slip(app)
        self.submitted(app)
        self.assertFalse(any(CARD_ONLY in i for i in self.fact(app)['unresolved']))
        sync_resolution_items(app)
        app.refresh_from_db()
        self.assertIn((self.CODE, 'open'), self.income_items(app))
        self.assertIsNone(app.query_raised_notified_at)
