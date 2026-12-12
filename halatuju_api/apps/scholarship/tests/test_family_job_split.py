"""Job-list split by income (owner 9 Dec 2026).

The not-working codes now come in two groups:

* not working, HAS income: an earner with the normal card -- retired_pension, unable_allowance,
  unemployed_recent;
* not working, NO income: never an earner, no card -- homemaker, retired, unemployed, unable,
  deceased, no_contact.

What this file pins: card or no card for each of the nine; the earner kind; the #117 pension ask
only for plain retired / unable; the 12-month payslip rule for unemployed_recent only; the stale
slip ask; the labels; the serializer. Old cases (owner ruling "old b") stay pinned in
``test_family_old_ticks_kept.py``.

Invented names and numbers only. "Today" is fixed; the real clock is never read.
"""
import datetime
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import family, family_asks
from apps.scholarship.family import (
    BENEFIT_OCC, NON_EARNING, PROFESSION_CHOICES, RECENTLY_UNEMPLOYED, clean_other_members)
from apps.scholarship.family_earners import PENSION_OCCUPATION, _earner_kind, evidence_roles
from apps.scholarship.income_engine import freshness
from apps.scholarship.income_engine.evidence import member_income_evidenced, usable_salary_slip
from apps.scholarship.income_engine.freshness import (
    _INCOME_DOC_CURRENT_MONTHS, RECENTLY_UNEMPLOYED_SLIP_MONTHS, slip_too_old_for_member,
    stale_income_proof)
from apps.scholarship.income_engine.occupation import unemployed_members
from apps.scholarship.income_engine.pension import pension_members
from apps.scholarship.serializers.application import ApplicationDetailsUpdateSerializer
from apps.scholarship.tests.factories import create_document, make_application, make_student

TODAY = datetime.date(2026, 12, 15)
TODAY_AT_NOON = datetime.datetime(2026, 12, 15, 4, 0, 0, tzinfo=datetime.timezone.utc)
CUT = datetime.datetime(2026, 12, 8, 4, 0, 0, tzinfo=datetime.timezone.utc)   # patched cut-off
OLD = CUT - datetime.timedelta(days=3)          # submitted before it: an old case ("old b")
NEW = CUT + datetime.timedelta(hours=2)         # submitted after it: a new case

HAS_INCOME = ('retired_pension', 'unable_allowance', 'unemployed_recent')
NO_INCOME = ('homemaker', 'retired', 'unemployed', 'unable', 'deceased', 'no_contact')

LABELS = {
    'retired_pension': 'Retired, gets a pension',
    'unable_allowance': 'Unable to work, gets an allowance (JKM / PERKESO)',
    'unemployed_recent': 'Unemployed, job ended in the last 12 months',
    'homemaker': 'Homemaker',
    'retired': 'Retired, no pension',
    'unemployed': 'Unemployed for more than 12 months, no income',
    'unable': 'Unable to work, no allowance',
    'deceased': 'Passed away',
    'no_contact': 'Not in contact',
}


def _case(father='factory', mother='homemaker', **kw):
    fields = dict(income_route='salary', income_working_members=[], income_declared={},
                  father_name='Test Father One', father_occupation=father,
                  mother_name='Test Mother One', mother_occupation=mother,
                  other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    return make_application('interviewing', student=make_student(name='Test Student One'), **fields)


def _slip(app, member, period):
    return create_document(
        application=app, doc_type='salary_slip', household_member=member,
        storage_path=f'fake/salary_slip/{member}/{period}/{app.id}',
        vision_fields={'fields': {'gross_income': 'RM 1,500.00', 'net_income': 'RM 1,500.00',
                                  'period': period}})


class TestLabels(SimpleTestCase):
    def test_the_nine_not_working_labels(self):
        choices = dict(PROFESSION_CHOICES)
        for code, label in LABELS.items():
            self.assertEqual(choices[code], label, code)

    def test_the_sets(self):
        self.assertEqual(set(NO_INCOME), set(NON_EARNING))
        self.assertFalse(set(HAS_INCOME) & set(NON_EARNING))
        self.assertEqual(BENEFIT_OCC, {'retired', 'unable'})
        self.assertEqual(RECENTLY_UNEMPLOYED, 'unemployed_recent')
        self.assertEqual(RECENTLY_UNEMPLOYED_SLIP_MONTHS, 12)
        self.assertEqual(_INCOME_DOC_CURRENT_MONTHS, 3)


class TestEarnerKind(SimpleTestCase):
    def test_has_income_codes_earn(self):
        self.assertEqual(PENSION_OCCUPATION, 'retired_pension')
        self.assertEqual(_earner_kind('retired_pension'), 'pension')
        self.assertEqual(_earner_kind('unable_allowance'), 'work')
        self.assertEqual(_earner_kind('unemployed_recent'), 'work')
        self.assertEqual(_earner_kind('other'), 'work')

    def test_no_income_codes_never_earn(self):
        for code in NO_INCOME:
            self.assertEqual(_earner_kind(code), '', code)


class TestCardOrNoCard(TestCase):
    def test_each_has_income_code_gets_the_card(self):
        for code in HAS_INCOME:
            with self.subTest(code=code):
                app = _case(father=code)
                self.assertIn('father', evidence_roles(app))
                self.assertIn('father', family.earning_members(app))

    def test_each_no_income_code_gets_no_card(self):
        for code in NO_INCOME:
            with self.subTest(code=code):
                app = _case(father=code)
                self.assertNotIn('father', evidence_roles(app))

    def test_a_brother_on_a_has_income_code_gets_the_card(self):
        app = _case(father='deceased', other_family_members=[
            {'role': 'brother', 'occupation': 'unable_allowance', 'name': 'Test Brother One'}])
        self.assertEqual(evidence_roles(app), ['brother'])

    def test_a_household_with_both(self):
        app = _case(father='retired_pension', mother='retired')
        self.assertEqual(evidence_roles(app), ['father'])


class TestPensionAsk117(TestCase):
    """Owner ruling 9 Dec 2026: the #117 ask runs only on a case submitted before the cut-off, so
    these pins read an old case (stamped before the patched cut-off). New cases and drafts: below
    and in ``test_pension.py``."""

    def setUp(self):
        patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_asked_only_for_plain_retired_or_unable(self):
        self.assertEqual(
            pension_members(_case(father='retired', mother='unable', profile_completed_at=OLD)),
            ['father', 'mother'])

    def test_never_for_the_new_codes(self):
        for code in HAS_INCOME:
            with self.subTest(code=code):
                self.assertEqual(
                    pension_members(_case(father=code, mother=code, profile_completed_at=OLD)), [])

    def test_never_on_a_new_case(self):
        self.assertEqual(
            pension_members(_case(father='retired', mother='unable', profile_completed_at=NEW)), [])


class TestUnemploymentDetail(TestCase):
    def test_recently_unemployed_raises_no_unemployment_ask(self):
        self.assertEqual(unemployed_members(_case(father='unemployed_recent')), [])

    def test_plain_unemployed_keeps_todays_ask(self):
        self.assertEqual(unemployed_members(_case(father='unemployed')), ['father'])


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestTwelveMonthSlipRule(TestCase):
    def _read(self, period, code='unemployed_recent'):
        app = _case(father=code)
        doc = _slip(app, 'father', period)
        return app, doc

    def test_3_4_and_12_months_are_usable(self, _today):
        for period in ('09/2026', '08/2026', '12/2025'):
            with self.subTest(period=period):
                app, doc = self._read(period)
                self.assertFalse(slip_too_old_for_member(app, doc))
                self.assertTrue(usable_salary_slip(app, 'father'))
                self.assertTrue(member_income_evidenced(app, 'father'))

    def test_13_months_is_not_usable(self, _today):
        app, doc = self._read('11/2025')
        self.assertTrue(slip_too_old_for_member(app, doc))
        self.assertFalse(usable_salary_slip(app, 'father'))
        self.assertFalse(member_income_evidenced(app, 'father'))

    def test_an_unreadable_period_is_not_rejected_by_age(self, _today):
        app, doc = self._read('not a date')
        self.assertFalse(slip_too_old_for_member(app, doc))
        self.assertTrue(usable_salary_slip(app, 'father'))

    def test_the_rule_is_for_unemployed_recent_only(self, _today):
        app, doc = self._read('11/2025', code='factory')
        self.assertFalse(slip_too_old_for_member(app, doc))
        self.assertTrue(usable_salary_slip(app, 'father'))


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestStaleSlipAsk(TestCase):
    def test_a_4_to_12_month_slip_of_the_recently_unemployed_does_not_raise_it(self, _today):
        for period in ('08/2026', '12/2025'):
            with self.subTest(period=period):
                app = _case(father='unemployed_recent')
                _slip(app, 'father', period)
                self.assertFalse(stale_income_proof(app))

    def test_a_13_month_slip_of_the_recently_unemployed_raises_no_stale_ask_the_missing_one_covers_it(
            self, _today):
        # Review round 2 (S1, R3): a slip older than 12 months counts for nothing, not even as the
        # source of the "send a current slip" ask; the paper is asked for as missing instead.
        app = _case(father='unemployed_recent')
        _slip(app, 'father', '11/2025')
        self.assertFalse(stale_income_proof(app))

    def test_a_13_month_slip_with_clean_papers_does_not_stop_the_submission(self, _today):
        """Key doc, payslip Date: older than 12 months is red, 3 points, Probable; it "does not block on its
        own". Same for the recently unemployed and for a working father."""
        from apps.scholarship.services.document_gate import document_codes
        from apps.scholarship.services.income_gate import scored_card
        for father in ('unemployed_recent', 'factory'):
            for period, points in (('11/2025', 3), ('10/2026', 0)):
                with self.subTest(father=father, period=period):
                    app = make_application(
                        'interviewing', student=make_student(name='Test Student A/L Test Father'),
                        income_route='salary', income_working_members=[], income_declared={},
                        father_name='Test Father', father_occupation=father, mother_name='Test Mother One',
                        mother_occupation='homemaker', other_family_members=[], siblings_in_school=0,
                        siblings_in_tertiary=0)
                    create_document(application=app, doc_type='parent_ic', household_member='father',
                                    storage_path=f'fake/ic/{app.id}', vision_name='Test Father',
                                    vision_nric='700101-14-5555', vision_run_at=TODAY_AT_NOON)
                    slip = _slip(app, 'father', period)
                    slip.vision_fields['fields'].update(name='Test Father', nric='700101-14-5555')
                    slip.save()
                    app.profile_completed_at = None           # the gate is silent on a row that has submitted
                    self.assertEqual(scored_card(app)[1]['points'], points)
                    self.assertEqual([c for c in document_codes(app) if c.startswith('income')], [])

    def test_a_working_members_old_slip_still_raises_it(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', '08/2026')
        self.assertTrue(stale_income_proof(app))

    def test_a_household_with_both_still_raises_it_for_the_worker(self, _today):
        app = _case(father='unemployed_recent', mother='clerk')
        _slip(app, 'father', '08/2026')
        _slip(app, 'mother', '07/2026')
        self.assertTrue(stale_income_proof(app))

    def test_a_household_with_both_and_a_current_worker_slip(self, _today):
        app = _case(father='unemployed_recent', mother='clerk')
        _slip(app, 'father', '08/2026')
        _slip(app, 'mother', '11/2026')
        self.assertFalse(stale_income_proof(app))


class TestStaleSlipClockIsMalaysian(TestCase):
    """TD-209: "today" for a slip's age is the Malaysian date (``timezone.localdate()``), not the
    UTC date. At 00:30 on 1 January 2027 in Malaysia it is still 31 December 2026 in UTC."""

    def test_the_slip_age_reads_the_malaysian_date(self):
        app = _case(father='factory')
        _slip(app, 'father', '09/2026')
        just_after_midnight_myt = datetime.datetime(2026, 12, 31, 16, 30, tzinfo=datetime.timezone.utc)
        with mock.patch.object(freshness.timezone, 'now', return_value=just_after_midnight_myt):
            self.assertTrue(stale_income_proof(app))          # 4 months old on 1 Jan 2027
        self.assertFalse(stale_income_proof(app, today=datetime.date(2026, 12, 31)))   # 3 months


class TestSerializerAcceptsTheNewCodes(SimpleTestCase):
    def test_father_and_mother(self):
        for code in HAS_INCOME:
            with self.subTest(code=code):
                s = ApplicationDetailsUpdateSerializer(
                    data={'father_occupation': code, 'mother_occupation': code})
                self.assertTrue(s.is_valid(), s.errors)

    def test_an_unknown_code_is_refused(self):
        s = ApplicationDetailsUpdateSerializer(data={'father_occupation': 'astronaut'})
        self.assertFalse(s.is_valid())
        self.assertIn('father_occupation', s.errors)

    def test_other_members_keep_the_new_codes_and_drop_an_unknown_one(self):
        pool = [{'role': 'brother', 'occupation': code} for code in HAS_INCOME]
        pool.append({'role': 'sister', 'occupation': 'astronaut'})
        kept = [m['occupation'] for m in clean_other_members(pool)]
        self.assertEqual(kept, list(HAS_INCOME))
