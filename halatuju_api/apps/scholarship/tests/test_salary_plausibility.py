"""TD-151 (2) and TD-323 — a payslip's monthly figure outside the plausibility window is a misread, not a fact.

It takes the existing "unreliable read" path (`_salary_monthly_amount` → None → income 'unknown',
verify at interview), exactly as net > gross already does — no new state, no new copy. The bounds
and where they come from are in `income_engine/salary_figures.py` and docs/decisions.md 2026-10-02.

Helpers are borrowed through the MODULE so no TestCase is collected twice (lessons.md 2026-09-30).
"""
from django.test import SimpleTestCase

from apps.scholarship.income_engine import earner_monthly_income
from apps.scholarship.income_engine import (_member_has_epf_value, member_income_evidenced,
                                            slip_epf_divergence)
from apps.scholarship.income_engine.salary_figures import (_EPF_AVG_OVER_LAST_MAX,
                                                           _EPF_AVG_UNDER_LAST_MIN,
                                                           _SLIP_MONTHLY_MAX, _SLIP_MONTHLY_MIN,
                                                           _epf_monthly_salary, epf_average_fits,
                                                           _salary_monthly_amount, epf_band_salary,
                                                           epf_figure_refused, slip_figure_refused)
from apps.scholarship.income_shown import income_shown
from apps.scholarship.tests import test_income_engine as tie
from apps.scholarship.tests import test_income_evidence_homes as hom


class SalaryPlausibilityTest(SimpleTestCase):

    def test_a_hundredfold_misread_with_no_net_to_contradict_it_is_unusable(self):
        # #66's ringgit|sen concatenation (RM326.00 → 32600) on a slip that printed no net: the
        # net > gross rule cannot fire, so only the window catches it.
        self.assertIsNone(_salary_monthly_amount({'gross_income': '32600'}))

    def test_a_dropped_decimal_misread_is_unusable(self):
        self.assertIsNone(_salary_monthly_amount({'gross_income': 'RM0.50'}))
        self.assertIsNone(_salary_monthly_amount({'net_income': 'RM17.00'}))

    def test_the_window_edges(self):
        self.assertEqual(_salary_monthly_amount({'gross_income': str(_SLIP_MONTHLY_MIN)}), 100.0)
        self.assertEqual(_salary_monthly_amount({'gross_income': str(_SLIP_MONTHLY_MAX)}), 20000.0)
        self.assertIsNone(_salary_monthly_amount({'gross_income': '99.99'}))
        self.assertIsNone(_salary_monthly_amount({'gross_income': '20000.01'}))

    def test_the_real_extremes_we_hold_still_read(self):
        # The smallest and largest real monthly figures in the 2026-10-02 corpus measurement.
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM357.22'}), 357.22)
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM9,900.04'}), 9900.04)

    def test_an_implausible_year_to_date_falls_back_to_the_month(self):
        # A YTD misread (×100) must not inflate the figure, nor throw the good month away.
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM3,000',
                                                 'gross_income_ytd': 'RM3,600,000'}), 3000.0)

    def test_the_window_applies_before_the_currency_conversion(self):
        # Review F4b: a S$7,000 Singapore slip is inside the window in its OWN currency and is then
        # converted (×3.15 → RM22,050) — above the ceiling, and rightly kept: the window judges
        # what the document printed, not the ringgit figure we derive from it.
        from django.test import override_settings
        app = tie._app([tie._bill('salary_slip', {'gross_income': 'S$7,000.00',
                                                  'employer': 'Acme Pte Ltd'})])
        app.status = 'submitted'
        with override_settings(SGD_TO_MYR_RATE=3.15):
            amt, src = earner_monthly_income(app, 'father')
        self.assertEqual(src, 'salary')
        self.assertAlmostEqual(amt, 22050.0, places=2)

    def test_the_engine_reads_an_implausible_slip_as_unknown(self):
        app = tie._app([tie._bill('salary_slip', {'gross_income': '32600'})])
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))


class NegativeSlipFigureTest(SimpleTestCase):
    """TD-1022: '-RM1,000' on a payslip is no salary; the sign used to be dropped (RM1,000 earned)."""

    def test_a_negative_gross_or_net_is_no_figure(self):
        for raw in ('-RM1,000', 'RM-1,000.00', '-1,000', '-1000', 'MYR-1,000', '-MYR1,000',
                    ' -RM1,000', 'rm-1,000'):
            with self.subTest(raw=raw):
                self.assertIsNone(_salary_monthly_amount({'gross_income': raw}))
                self.assertIsNone(_salary_monthly_amount({'net_income': raw}))

    def test_a_dash_with_a_space_after_it_is_no_minus(self):
        # Review of batch 41: a bullet, a voucher's fill dash and a table border are not signs.
        for raw, amount in (('- RM1,000', 1000.0), ('RM -2,500.00', 2500.0),
                            ('-   1,000.00', 1000.0), ('- RM 1,000', 1000.0),
                            ('MYR - 1,500', 1500.0), ('RM- 1,200', 1200.0)):
            with self.subTest(raw=raw):
                self.assertEqual(_salary_monthly_amount({'gross_income': raw}), amount)
                self.assertEqual(_salary_monthly_amount({'net_income': raw}), amount)
                self.assertFalse(slip_figure_refused({'gross_income': raw}))

    def test_the_other_dashes_stay_positive(self):
        for raw in ('RM1,000-', '(RM1,000)', 'RM--1,000', 'Jumlah - RM1,000'):
            with self.subTest(raw=raw):
                self.assertEqual(_salary_monthly_amount({'gross_income': raw}), 1000.0)

    def test_a_negative_figure_is_a_refused_read(self):
        self.assertTrue(slip_figure_refused({'gross_income': '-RM1,000'}))

    def test_a_range_and_a_trailing_slash_dash_stay_positive(self):
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM1,000 - RM2,000'}), 1000.0)
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM1,000/-'}), 1000.0)
        self.assertFalse(slip_figure_refused({'gross_income': 'RM1,000/-'}))

    def test_a_negative_year_to_date_cannot_lift_the_month(self):
        self.assertEqual(_salary_monthly_amount({'gross_income': 'RM3,000',
                                                 'gross_income_ytd': '-RM84,000'}), 3000.0)


class EpfBandFloorTest(SimpleTestCase):
    """TD-323 after review F1: the EPF estimate takes the payslip FLOOR, for the band only."""

    def test_the_band_figure_takes_the_floor_and_no_ceiling(self):
        # A single RM110 employee share over a twelve-month statement: RM83.33 a month.
        self.assertIsNone(epf_band_salary({'employee_contribution_total': 'RM110.00',
                                           'months_counted': '12'}))
        self.assertEqual(epf_band_salary({'employee_contribution_total': '11',
                                          'months_counted': '1'}), _SLIP_MONTHLY_MIN)
        self.assertEqual(epf_band_salary({'employee_contribution_total': 'RM2,750.00',
                                          'months_counted': '1'}), 25000.0)       # no ceiling

    def test_the_unwindowed_reader_is_what_it_was(self):
        self.assertEqual(_epf_monthly_salary({'employee_contribution_total': 'RM110.00',
                                              'months_counted': '12'}), 83.33)
        self.assertEqual(_epf_monthly_salary({'employee_contribution_total': 'RM2,750.00',
                                              'months_counted': '1'}), 25000.0)

    def test_an_employer_less_statement_still_reads_as_unemployed(self):
        self.assertEqual(epf_band_salary({'employer_number': '000000000'}), 0.0)
        self.assertFalse(epf_figure_refused({'employer_number': '000000000'}))

    def test_the_real_statements_we_hold_still_read(self):
        # The lowest and highest of the five corpus statements with a table (2026-10-03).
        self.assertEqual(epf_band_salary({'employer_contribution_total': 'RM1071.00',
                                          'employee_contribution_total': 'RM906.00',
                                          'months_counted': '5'}), 1647.69)
        self.assertEqual(epf_band_salary({'employer_contribution_total': 'RM5707.00',
                                          'employee_contribution_total': 'RM4587.00',
                                          'months_counted': '6'}), 7316.67)

    def test_the_refusal_for_each_kind(self):
        self.assertTrue(epf_figure_refused({'employee_contribution_total': 'RM110.00',
                                            'months_counted': '12'}))
        self.assertFalse(epf_figure_refused({'employee_contribution_total': 'RM2,750.00',
                                             'months_counted': '1'}))           # high stays a figure
        self.assertFalse(epf_figure_refused({}))                     # nothing read: nothing refused
        self.assertTrue(slip_figure_refused({'gross_income': '32600'}))            # the window
        self.assertTrue(slip_figure_refused({'gross_income': '1000', 'net_income': '9000'}))  # net>gross
        self.assertTrue(slip_figure_refused({'gross_income': 'RM0.00'}))           # a zero
        self.assertFalse(slip_figure_refused({'gross_income': 'RM1,800.00'}))
        self.assertFalse(slip_figure_refused({'period': '08/2026'}))               # nothing read


#: Review F1's two shapes: a statement implying RM25,000 a month (over the payslip ceiling), and one
#: implying RM83.33 (under the floor).
EPF_HIGH = {'employee_contribution_total': 'RM2,750.00', 'months_counted': '1'}
EPF_LOW = {'employee_contribution_total': 'RM110.00', 'months_counted': '12'}


class EachReaderClassOnTheReviewShapes(hom.IncomeHomesBase):
    """One test per reader class, on real documents: the band, the divergence anomaly, and the
    evidence/submission gates. The > RM20,000 shape behaves exactly as before the batch in all
    three; the < RM100 shape changes the BAND figure only, and nobody is newly blocked."""

    def _with_epf(self, fields, slip=None):
        app = self._app(route='salary', members=('father',))
        self._ic(app)
        hom._doc(app, 'epf', 'father', fields=fields)
        if slip:
            hom._doc(app, 'salary_slip', 'father', fields={'gross_income': slip})
        return app

    def test_band_a_high_estimate_stays_a_figure(self):
        self.assertEqual(earner_monthly_income(self._with_epf(EPF_HIGH), 'father'),
                         (25000.0, 'epf_estimate'))

    def test_band_a_sub_floor_estimate_is_no_figure(self):
        self.assertEqual(earner_monthly_income(self._with_epf(EPF_LOW), 'father'),
                         (None, 'unknown'))

    def test_divergence_still_fires_on_a_small_slip_beside_a_high_epf(self):
        d = slip_epf_divergence(self._with_epf(EPF_HIGH, slip='RM2,000.00'), 'father')
        self.assertIsNotNone(d, 'a doctored RM2,000 slip beside a real RM25,000 EPF went silent')
        self.assertEqual(d['epf_implied'], 25000.0)

    def test_divergence_skips_a_negative_slip_figure(self):
        # TD-1022: '-RM2,000' is no salary, so there is no slip figure to compare.
        self.assertIsNone(slip_epf_divergence(self._with_epf(EPF_HIGH, slip='-RM2,000.00'), 'father'))

    def test_evidence_and_gates_still_count_both_shapes_as_read(self):
        for name, fields in (('high', EPF_HIGH), ('low', EPF_LOW)):
            with self.subTest(shape=name):
                app = self._with_epf(fields)
                self.assertTrue(member_income_evidenced(app, 'father'))
                # Read on its own too: the gate's predicate reaches EPF through `income_shown`, so a
                # window on this one would go unseen by the line above (a silent bite, 2026-10-03).
                self.assertTrue(_member_has_epf_value(app, 'father'))
                self.assertTrue(income_shown(app, 'father').shown)
                self.assertTrue(self.served_household(app))


class TheRefusalIsServedToTheOfficerOnly(hom.IncomeHomesBase):
    """TD-323 review F2: `figure_refused` is on the OFFICER's document payload and nowhere on the
    student's — pinned in both directions, through the real serializers."""

    def test_officer_has_it_and_student_does_not(self):
        from apps.scholarship.serializers import ApplicantDocumentSerializer
        from apps.scholarship.sgd_conversion import AdminApplicantDocumentSerializer
        app = self._app(route='salary', members=('father',))
        self._ic(app)
        cases = (('salary_slip', {'gross_income': '32600'}, True),
                 ('salary_slip', {'gross_income': 'RM1,800.00'}, False),
                 ('epf', EPF_LOW, True),
                 ('epf', EPF_HIGH, False))
        for doc_type, fields, refused in cases:
            with self.subTest(doc_type=doc_type, fields=fields):
                doc = hom._doc(app, doc_type, 'father', fields=fields)
                officer = AdminApplicantDocumentSerializer(doc).data
                student = ApplicantDocumentSerializer(doc).data
                self.assertIs(officer['figure_refused'], refused)
                self.assertNotIn('figure_refused', student)
                self.assertIsNotNone(student['income_proof_check'])   # the check itself is there...
                self.assertNotIn('figure_refused', student['income_proof_check'])   # ...without it
                self.assertNotIn('figure_refused', officer['income_proof_check'])
        ic = app.documents.filter(doc_type='parent_ic').first()
        self.assertIsNone(AdminApplicantDocumentSerializer(ic).data['figure_refused'])


# ── Audit 14 part 2.5 (TD-1080): an EPF average that does not fit the last month is not counted ──
# Invented figures only. Keys as the readers store them: the split totals (AI reads, parser 1.x),
# or the old average field beside months_counted; monthly_contribution holds the last month.

def _old(avg, months, last=''):
    return {'avg_monthly_contribution': avg, 'months_counted': months, 'monthly_contribution': last}


def _split(er, ee, months, last=''):
    return {'employer_contribution_total': er, 'employee_contribution_total': ee,
            'months_counted': months, 'monthly_contribution': last}


#: The wrong-average shapes: each is "cannot read the amount" (None), never a guessed amount.
EPF_UNFIT = {
    'a year total in the average field': _old('RM4,800.00', '12', 'RM400.00'),
    'one month counted, its average is not that month': _split('RM520.00', 'RM440.00', '1', 'RM480.00'),
    'split totals of many months, no month count': _split('RM2,600.00', 'RM2,200.00', '', 'RM400.00'),
    'the months cannot hold the last month': _old('RM100.00', '2', 'RM400.00'),
    'average over three times the last month': _split('RM4,550.00', 'RM3,850.00', '6', 'RM400.00'),
    'average under a fifth of the last month': _old('RM60.00', '12', 'RM400.00'),
    'a last month of nothing under a positive average': _old('RM400.00', '5', 'RM0.00'),
    'a positive average over no month': _old('RM400.00', '0'),
    'one share alone, six times the last month': {'employee_contribution_total': 'RM1,320.00',
                                                   'months_counted': '1', 'monthly_contribution': 'RM480.00'},
}
#: Normal statements: each keeps the figure it had before part 2.5.
EPF_FITS = {
    'an AI read of six months': (_split('RM1560.00', 'RM1320.00', '6', 'RM480.00'), 2000.0),
    'a parser read of five months': (_old('RM434.00', '5', 'RM434.00'), 1808.33),
    "case 1085's shape (average 1.85 x the last month, 4 months)": (_old('RM740.00', '4', 'RM400.00'), 3083.33),
    'a last month carrying a 3-month bonus': (_old('RM500.00', '12', 'RM1,600.00'), 2083.33),
    'a last month that is half a month': (_old('RM400.00', '12', 'RM200.00'), 1666.67),
    'an AI read giving the member share as the last month': (
        _split('RM1560.00', 'RM1320.00', '6', 'RM220.00'), 2000.0),
    'no last month to compare': (_old('RM900.00', '6'), 3750.0),
    'exactly three times the last month': (_old('RM1,200.00', '6', 'RM400.00'), 5000.0),
    'exactly a fifth of the last month': (_old('RM80.00', '12', 'RM400.00'), 333.33),
}


class EpfAverageFitTest(SimpleTestCase):

    def test_each_wrong_average_is_cannot_read_the_amount(self):
        for shape, fields in EPF_UNFIT.items():
            with self.subTest(shape=shape):
                self.assertFalse(epf_average_fits(fields))
                self.assertIsNone(_epf_monthly_salary(fields))
                self.assertIsNone(epf_band_salary(fields))
                # "Cannot read", not "read but too small to be a wage" (TD-323's words).
                self.assertFalse(epf_figure_refused(fields))

    def test_normal_statements_keep_their_figure(self):
        for shape, (fields, salary) in EPF_FITS.items():
            with self.subTest(shape=shape):
                self.assertTrue(epf_average_fits(fields))
                self.assertEqual(_epf_monthly_salary(fields), salary)

    def test_just_past_each_limit_is_refused(self):
        self.assertIsNone(_epf_monthly_salary(_old('RM1,204.00', '6', 'RM400.00')))    # 3.01 x
        self.assertIsNone(_epf_monthly_salary(_old('RM79.00', '12', 'RM400.00')))      # under 1/5
        self.assertEqual((_EPF_AVG_OVER_LAST_MAX, _EPF_AVG_UNDER_LAST_MIN), (3.0, 0.2))

    def test_case_1010s_shape_a_genuine_zero_is_unchanged(self):
        # Average RM0.00 over months "0", no last month, status zero: no figure before, none after.
        fields = {**_old('RM0.00', '0'), 'contribution_status': 'zero'}
        self.assertTrue(epf_average_fits(fields))
        self.assertIsNone(_epf_monthly_salary(fields))

    def test_no_employer_is_still_a_fact(self):
        fields = {**EPF_UNFIT['a year total in the average field'], 'employer_number': '000000000'}
        self.assertEqual(_epf_monthly_salary(fields), 0.0)

    def test_blank_and_garbled_fields_never_crash(self):
        for fields in ({}, _old('', ''), _old('RM400.00', 'x'), _old('abc', '0', 'RM-'),
                       _split('', '', '0', ''), {'monthly_contribution': 'RM400.00'}):
            with self.subTest(fields=fields):
                self.assertIsInstance(epf_average_fits(fields), bool)
                _epf_monthly_salary(fields)


class EpfOneMonthTest(SimpleTestCase):
    """Review r1: a one-month statement whose last month is that month, or one share of it alone (an AI
    read sometimes gives the member share as the last month), keeps the figure it had before part 2.5."""

    def test_both_shares_and_each_share_alone_keep_the_figure(self):
        for shape, last in (('both shares', 'RM96.00'), ('employer share only', 'RM52.00'),
                            ('employee share only', 'RM44.00'), ('a share within RM1', 'RM44.90')):
            with self.subTest(shape=shape):
                fields = _split('RM52.00', 'RM44.00', '1', last)
                self.assertTrue(epf_average_fits(fields))
                self.assertEqual(_epf_monthly_salary(fields), 400.0)

    def test_a_last_month_that_is_no_share_is_still_refused(self):
        for last in ('RM70.00', 'RM45.50'):    # 70: inside the ratio limits; 45.50: just past RM1 of a share
            with self.subTest(last=last):
                fields = _split('RM52.00', 'RM44.00', '1', last)
                self.assertFalse(epf_average_fits(fields))
                self.assertIsNone(_epf_monthly_salary(fields))

    def test_split_totals_with_no_month_count_alone(self):
        # Average 4800 over the RM2,000 last month is 2.4x: the ratio limit lets it through, so only the
        # "no month count beside split totals = one month" rule refuses it. Counted over 3 months it fits.
        fields = _split('RM2,600.00', 'RM2,200.00', '', 'RM2,000.00')
        self.assertTrue(_EPF_AVG_UNDER_LAST_MIN <= 4800 / 2000 <= _EPF_AVG_OVER_LAST_MAX)
        self.assertFalse(epf_average_fits(fields))
        self.assertIsNone(_epf_monthly_salary(fields))
        self.assertTrue(epf_average_fits({**fields, 'months_counted': '3'}))


class EpfAverageFitInTheEngine(hom.IncomeHomesBase):
    """The engine, the evidence home and the officer's words on a stored read of each kind."""

    UNFIT = EPF_UNFIT['one month counted, its average is not that month']
    FITS = EPF_FITS['an AI read of six months'][0]

    def _with_epf(self, fields):
        app = self._app(route='salary', members=('father',))
        self._ic(app)
        hom._doc(app, 'epf', 'father', fields=fields)
        return app

    def test_an_unfit_average_leaves_no_readable_income(self):
        from apps.scholarship.income_paper_words import amount_read_on
        app = self._with_epf(self.UNFIT)
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))
        self.assertFalse(member_income_evidenced(app, 'father'))
        self.assertFalse(_member_has_epf_value(app, 'father'))
        self.assertFalse(income_shown(app, 'father').shown)
        self.assertEqual(amount_read_on(app, 'father', 'epf'), '')    # cannot be read, not "no monthly income"

    def test_a_normal_statement_is_unchanged(self):
        app = self._with_epf(self.FITS)
        self.assertEqual(earner_monthly_income(app, 'father'), (2000.0, 'epf_estimate'))
        self.assertTrue(member_income_evidenced(app, 'father'))
        self.assertTrue(income_shown(app, 'father').shown)
