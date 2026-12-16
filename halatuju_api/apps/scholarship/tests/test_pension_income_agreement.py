"""TD-1174 round 2, item 2: the officer's household total and the card's sum agree on a pension case.

The officer reads ``household.household_income_reconciliation`` (every earner and every counted paper
holder); the card reads the salary route's Within limit entry (``card_chips_income``), which adds an old
case's held pension through ``family_earners.pension_sum_roles``. On the cases TD-1174 moves, before and
after the stamped decision (made after ``family_earners.PENSION_RULE_FROM``):

* the officer's ``read_total`` is the sum of the card's counted figures;
* the officer's "all known" is True exactly when the card has nothing unread.

Cases: (a) an old case's held pension (under the line, over it, unreadable); (b) a new case's father
"Retired, gets a pension" with only a no-employer EPF; and an old case's kept plain retired father with
only a no-employer EPF (the officer has no figure for him, so the card waits on him too).
Invented names only."""
from apps.scholarship.income_engine.household import household_income_reconciliation
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.test_family_earners_stamp import _decide
from apps.scholarship.tests.test_pension import HeldPensionBase
from apps.scholarship.tests.test_pension_epf import NO_EMPLOYER, PensionEpfBase


class AgreementMixin:
    def entry(self, app):
        raise NotImplementedError

    def assertAgree(self, app):
        """The officer and the card read the same household; returns both for further checks."""
        officer, entry = household_income_reconciliation(app), self.entry(app)
        self.assertEqual(officer['read_total'], sum(entry['counted']), (officer, entry))
        self.assertEqual(officer['all_known'], entry['unread'] == [], (officer, entry))
        return officer, entry

    def assertAgreeThroughTheDecision(self, app):
        """Agreement at awaiting QC and on the stamped row; the decision moves neither side."""
        before = self.assertAgree(app)
        row = _decide(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(self.assertAgree(row), before)
        return before


class TestAHeldPensionAgrees(AgreementMixin, HeldPensionBase):
    def entry(self, app):
        return self.within(app)[0]

    def test_under_the_line(self):
        officer, entry = self.assertAgreeThroughTheDecision(self.pension(self.case(stage='awaiting_qc'), 'RM800'))
        self.assertEqual(sorted(entry['counted']), [800.0, 1500.0])
        self.assertTrue(officer['all_known'])

    def test_over_the_line(self):
        officer, entry = self.assertAgreeThroughTheDecision(self.pension(self.case(stage='awaiting_qc')))
        self.assertEqual(officer['read_total'], 10500.0)

    def test_unreadable(self):
        officer, entry = self.assertAgreeThroughTheDecision(self.pension(self.case(stage='awaiting_qc'), ''))
        self.assertFalse(officer['all_known'])
        self.assertEqual(entry['unread'], [{'doc': 'salary_slip', 'member': 'father'}])

    def test_a_kept_father_with_only_a_no_employer_epf(self):
        """The officer has no figure for him (his EPF is skipped); the card waits on him too."""
        app = self.case(stage='awaiting_qc')
        self.doc(app, 'epf', 'father', dict(NO_EMPLOYER))
        app = ScholarshipApplication.objects.get(pk=app.pk)
        officer, entry = self.assertAgreeThroughTheDecision(app)
        self.assertFalse(officer['all_known'])
        self.assertIn({'member': 'father', 'reason': 'unread'}, officer['unchecked'])
        self.assertEqual(entry['counted'], [1500.0])
        self.assertEqual(entry['unread'], [{'doc': 'epf', 'member': 'father'}])


class TestANoEmployerEpfAgrees(AgreementMixin, PensionEpfBase):
    def entry(self, app):
        return self.within(app)

    def test_retired_with_a_pension_and_only_the_epf(self):
        officer, entry = self.assertAgreeThroughTheDecision(self.case(stage='awaiting_qc', outcome='recommend'))
        self.assertFalse(officer['all_known'])
        self.assertEqual(entry['counted'], [1500.0])
        self.assertEqual(entry['unread'], [{'doc': 'epf', 'member': 'father'}])
