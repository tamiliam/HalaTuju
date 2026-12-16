"""#117 — a retired / unable parent's PENSION is household income the means test was blind to.

A 'retired' parent sits in family.NON_EARNING, so member_income_status returns 'satisfied' and we
never ask what they draw nor count it. The error runs toward UNDERstating income — the direction a
fiscal steward must mind. So, mirroring #126 exactly: ASK FIRST ("does he draw a pension / benefit,
and roughly how much?"), hear the answer, and only on an explicit YES ask for the statement (reusing
the salary_slip slot — no new doc type, no migration). Negation is checked first, so "he gets no
pension" never drags a genuinely-nothing parent into a demand for a document they cannot produce.

Owner ruling 9 Dec 2026 (job-list split): 'retired' / 'unable' now read "Retired, no pension" /
"Unable to work, no allowance", so the #117 ask runs ONLY on a case submitted before the cut-off
(owner ruling "old b"). The #117 pins below therefore read an old case (the cut-off is patched and
the case stamped before it); the new-case and draft side is pinned at the end of this file.

TD-1174 (a), owner ruling 16 Dec 2026 ("a pension counts as income like a payslip"): on an old case the
pension paper of a retired parent the ticks leave out joins the after-submit household sum
(``family_earners.pension_sum_roles``), read exactly as a payslip of that amount. Pinned last.
"""
from datetime import datetime, timedelta, timezone as _tz
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import family_asks, family_earners
from apps.scholarship.card_chips_income import income_card_input
from apps.scholarship.check2_queries import _clarify_params, _gap_sets, sync_check2_queries
from apps.scholarship.fact_bands import CERTAIN, RULE_NOT_MET
from apps.scholarship.family_earners import (
    derivation_off, evidence_roles, kept_as_live, pension_sum_roles, submitted_before_cut_off)
from apps.scholarship.income_engine import (
    _member_income_documented, _parent_has_income_evidence, informal_income_detail_gap,
    informal_income_members, member_income_status, pension_claim, pension_claimed,
    pension_context, pension_members, str_earner_income_document_gap,
)
from apps.scholarship.income_engine.relationships import effective_working_members
from apps.scholarship.models import (ApplicantDocument, ResolutionItem, ScholarshipApplication,
                                     ScholarshipCohort)
from apps.scholarship.tests.factories import make_application, make_student
from apps.scholarship.tests.test_req90_p2f2c_income_switch import (
    FATHER, FATHER_NRIC, MOTHER, MOTHER_NRIC, IncomeSwitchBase)

CUT = datetime(2026, 12, 8, 4, 0, 0, tzinfo=_tz.utc)     # the go-live cut-off, patched per test
OLD = CUT - timedelta(days=3)                            # submitted before it: an old case
NEW = CUT + timedelta(hours=2)                           # submitted after it: a new case
PENSION_CODES = ('pension_amount_unknown', 'father_pension_proof_missing',
                 'mother_pension_proof_missing')


def _patch_cut_off(test):
    patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
    patcher.start()
    test.addCleanup(patcher.stop)


def pension_rule_from(test, when=None):
    """TD-1174 round 2: the pension rule reads on a row decided from ``family_earners.PENSION_RULE_FROM`` on.
    Fixed per test (by default a day before now), so no test hangs on the real release date; a "before"
    test passes a time after now, so a decision made now falls before it."""
    when = when or timezone.now() - timedelta(days=1)
    patcher = mock.patch.object(family_earners, 'PENSION_RULE_FROM', when)
    patcher.start()
    test.addCleanup(patcher.stop)


class TestPensionClaim(TestCase):
    """The classifier — pure, deterministic, negation-first (the #130 protection)."""

    def test_plain_yes_variants(self):
        for t in ('He receives a pension', 'yes he draws a monthly pension',
                  'ada pencen', 'my father gets a PERKESO benefit', 'dia dapat bantuan'):
            with self.subTest(answer=t):
                self.assertEqual(pension_claim(t), 'yes')

    def test_negation_is_read_first(self):
        # "no pension" CONTAINS 'pension' — reading that as a yes would re-form the #130 dead end.
        for t in ('He gets no pension', "He doesn't receive a pension", 'tiada pencen',
                  'no benefit at all', 'tidak dapat bantuan'):
            with self.subTest(answer=t):
                self.assertEqual(pension_claim(t), 'no')

    def test_an_answer_that_never_mentions_it_is_unclear(self):
        for t in ('He is retired and stays home', 'about RM500 a month', ''):
            with self.subTest(answer=t):
                self.assertEqual(pension_claim(t), 'unclear')


class TestPensionChain(TestCase):
    """#117 on an OLD case (submitted before the cut-off): kept exactly as on live."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026)

    def setUp(self):
        _patch_cut_off(self)

    def _app(self, uid='p1', father_occupation='retired'):
        profile = StudentProfile.objects.create(
            supabase_user_id=uid, name='THAMILARASAN A/L TESTAN', nric='030303-07-0101',
            household_income=1200, household_size=5,
        )
        # A retired father, mother a homemaker — the father's pension is the invisible income.
        return ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=profile, status='profile_complete',
            profile_completed_at=OLD, income_route='salary',
            father_name='TESTAN A/L RAMU', father_occupation=father_occupation,
            mother_name='TESTAMMAL A/P SAMY', mother_occupation='homemaker',
        )

    def _answer(self, app, text):
        """Answer the ask-first pension clarify exactly as the resolve endpoint does."""
        return ResolutionItem.objects.create(
            application=app, source='check2', code='pension_amount_unknown',
            fact='income', kind='clarify', status='resolved', resolution_text=text,
            resolved_at=timezone.now(), resolved_by='student',
            params={'pension_claim': pension_claim(text)},
        )

    def test_a_retired_parent_is_asked_first(self):
        app = self._app()
        self.assertEqual(pension_members(app), ['father'])
        gaps, _ = _gap_sets(app)
        self.assertIn('pension_amount_unknown', gaps)

    def test_before_any_answer_no_statement_is_demanded(self):
        # Ask-first: nothing is demanded until the student says there is a pension to evidence.
        app = self._app()
        _, proof_wanted = _gap_sets(app)
        self.assertNotIn('father_pension_proof_missing', proof_wanted)

    def test_a_yes_opens_the_pension_statement_request(self):
        app = self._app()
        self._answer(app, 'Yes, my father draws a government pension')
        self.assertTrue(pension_claimed(app, 'father'))
        _, proof_wanted = _gap_sets(app)
        self.assertIn('father_pension_proof_missing', proof_wanted)

    def test_a_no_demands_nothing(self):
        app = self._app('p2')
        self._answer(app, 'He is retired and gets no pension')
        self.assertFalse(pension_claimed(app, 'father'))
        _, proof_wanted = _gap_sets(app)
        self.assertNotIn('father_pension_proof_missing', proof_wanted)

    def test_an_employed_parent_is_not_a_pension_case(self):
        app = self._app('p3', father_occupation='factory')
        self.assertEqual(pension_members(app), [])
        gaps, _ = _gap_sets(app)
        self.assertNotIn('pension_amount_unknown', gaps)


class TestStrRouteSalaryPicture(TestCase):
    """Owner 2026-07-16 (off #117): the STR route settles the B40 verdict, but it must NOT stop the
    system building the household's complete SALARY PICTURE — a fuller sponsor profile. So an
    STR-recipient parent is still inquired about: retired→pension, informal→ask-first, formal→slip.
    The verdict + submission gate are untouched (the STR stays dispositive there)."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='cstr', name='B40', year=2026)

    def _app(self, *, uid, father_occupation, earner='father', submitted_at=None):
        profile = StudentProfile.objects.create(
            supabase_user_id=uid, name='THAMILARASAN A/L TESTAN', nric='030303-07-0102',
            household_income=1200, household_size=5)
        app = ScholarshipApplication.objects.create(
            cohort=self.cohort, profile=profile, status='profile_complete',
            profile_completed_at=submitted_at or timezone.now(), income_route='str', income_earner=earner,
            father_name='TESTAN A/L RAMU', father_occupation=father_occupation,
            mother_name='TESTAMMAL A/P SAMY', mother_occupation='homemaker')
        # A live STR tagged to the earner — the doc that used to mask them as 'evidenced'.
        ApplicantDocument.objects.create(
            application=app, doc_type='str', household_member=earner,
            storage_path=f'{app.id}/str/{earner}')
        return app

    def _add_salary(self, app, member='father'):
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member=member,
            storage_path=f'{app.id}/salary_slip/{member}')

    def test_retired_str_earner_is_still_asked_about_pension(self):
        # The #117 case: father retired AND the STR recipient. Pre-fix the STR masked him. An OLD
        # case (owner ruling 9 Dec 2026: the #117 ask now runs only there).
        _patch_cut_off(self)
        app = self._app(uid='str-retired', father_occupation='retired', submitted_at=OLD)
        self.assertEqual(pension_members(app), ['father'])
        gaps, _ = _gap_sets(app)
        self.assertIn('pension_amount_unknown', gaps)

    def test_informal_str_earner_gets_the_ask_first_clarify(self):
        app = self._app(uid='str-informal', father_occupation='driver')
        self.assertIn('father', informal_income_members(app))
        self.assertTrue(informal_income_detail_gap(app))
        gaps, _ = _gap_sets(app)
        self.assertIn('informal_income_detail', gaps)

    def test_formal_str_earner_is_asked_for_their_salary_slip(self):
        app = self._app(uid='str-formal', father_occupation='factory')
        self.assertEqual(str_earner_income_document_gap(app), 'father')
        _, proof_wanted = _gap_sets(app)
        self.assertIn('father_income_proof_missing', proof_wanted)

    def test_a_documented_str_earner_is_not_re_asked(self):
        # Once the STR earner's OWN salary slip is on file, the salary-picture ask clears.
        app = self._app(uid='str-documented', father_occupation='factory')
        self._add_salary(app)
        self.assertIsNone(str_earner_income_document_gap(app))
        _, proof_wanted = _gap_sets(app)
        self.assertNotIn('father_income_proof_missing', proof_wanted)

    def test_household_size_tick_and_gate_reads_are_unchanged(self):
        # Guard the decoupling: for the means test the STR earner stays 'evidenced' (the STR is
        # dispositive), so member_income_status is still 'satisfied' and the household-size verified
        # tick (which reads household_status_gaps → member_income_status) is untouched.
        app = self._app(uid='str-tick', father_occupation='factory')
        self.assertTrue(_parent_has_income_evidence(app, 'father'))     # STR-aware: still evidenced
        self.assertFalse(_member_income_documented(app, 'father'))      # salary picture: undocumented
        self.assertEqual(member_income_status(app, 'father'), 'satisfied')


# ── Owner ruling 9 Dec 2026: no #117 ask on a draft or a new case ─────────────────────────────
def _case(stage='profile_complete', father='retired', mother='unable', **kw):
    """A household with a plain retired father and a plain unable mother (no income paper)."""
    fields = dict(income_route='salary', income_working_members=[], income_declared={},
                  father_name='Sample Name A', father_occupation=father,
                  mother_name='Sample Name B', mother_occupation=mother,
                  other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    return make_application(stage, student=make_student(name='Sample Name C'), **fields)


def _yes(app):
    """A stray answered YES on the pension question (as the resolve endpoint stores it)."""
    return ResolutionItem.objects.create(
        application=app, source='check2', code='pension_amount_unknown', fact='income',
        kind='clarify', status='resolved', resolution_text='Yes, he draws a pension',
        resolved_at=timezone.now(), resolved_by='student', params={'pension_claim': 'yes'})


class TestNoPensionAskOnNewOrDraftCase(TestCase):
    """A plain retired / unable parent of a new case or a draft is a no-income member: no pension
    question, no pension-proof ask, no pension context (the conftest cut-off makes every case new)."""

    def _assert_no_pension_ask(self, app):
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(pension_members(app), [])
        self.assertIsNone(pension_context(app))
        self.assertEqual(_clarify_params(app, 'pension_amount_unknown'), {})
        gaps, proof_wanted = _gap_sets(app)
        for code in PENSION_CODES:
            self.assertNotIn(code, gaps | proof_wanted)

    def test_a_new_case(self):
        self._assert_no_pension_ask(_case())

    def test_a_draft(self):
        self._assert_no_pension_ask(_case('shortlisted'))

    def test_a_new_case_ignores_a_stray_yes(self):
        app = _case()
        _yes(app)
        self._assert_no_pension_ask(app)

    def test_the_sync_raises_no_pension_item_on_a_new_case(self):
        app = _case()
        sync_check2_queries(app)
        self.assertFalse(app.resolution_items.filter(code__in=PENSION_CODES).exists())


class TestRetiredPensionIsAnOrdinaryEarner(TestCase):
    """'Retired, gets a pension' carries the normal earner card and never the #117 ask, on a new
    case and on an old one alike."""

    def test_a_new_case(self):
        app = _case(father='retired_pension', mother='homemaker')
        self.assertIn('father', evidence_roles(app))
        self.assertEqual(pension_members(app), [])

    def test_an_old_case(self):
        _patch_cut_off(self)
        app = _case(father='retired_pension', mother='homemaker', profile_completed_at=OLD)
        self.assertTrue(submitted_before_cut_off(app))
        self.assertIn('father', evidence_roles(app))
        self.assertEqual(pension_members(app), [])


class TestAnOldCaseSentBackAndResubmittedStaysOld(TestCase):
    """The edge, "first submit date decides old" (9 Dec 2026): an old case keeps its open #117
    question; a past send-back to the wizard (``factories.historic_send_back``; the product makes
    none since 13 Dec 2026) kept the first submit date in ``first_submitted_at``, so it is still old, and after it is submitted again (stamped after the cut-off) it is STILL old:
    the question stays open and the next sync leaves it open. (Replaces
    ``TestAnOldCaseSentBackAndResubmitted``, which pinned the reverse: draft, then new.)"""

    def setUp(self):
        _patch_cut_off(self)

    def test_the_question_stays_through_a_send_back_and_a_resubmit(self):
        from apps.scholarship.services import confirmation
        from apps.scholarship.tests.factories import historic_send_back
        app = _case(profile_completed_at=OLD)
        self.assertEqual(pension_members(app), ['father', 'mother'])
        item = ResolutionItem.objects.create(
            application=app, source='check2', code='pension_amount_unknown', fact='income',
            kind='clarify', status='open', params=pension_context(app))
        sync_check2_queries(app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')                 # old case: an open question stays open

        historic_send_back(app)
        self.assertEqual((app.status, app.profile_completed_at, app.first_submitted_at),
                         ('shortlisted', None, OLD))
        self.assertTrue(submitted_before_cut_off(app))
        self.assertEqual(pension_members(app), ['father', 'mother'])

        with mock.patch.object(confirmation, 'application_completeness',
                               return_value={'complete': True}), \
                mock.patch.object(confirmation.timezone, 'now', return_value=NEW):
            self.assertTrue(confirmation.confirm_profile(app))     # submitted again, after the cut-off
        app.refresh_from_db()
        self.assertEqual((app.status, app.profile_completed_at, app.first_submitted_at),
                         ('profile_complete', NEW, OLD))
        self.assertTrue(submitted_before_cut_off(app))
        self.assertEqual(pension_members(app), ['father', 'mother'])
        sync_check2_queries(app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')


# ── TD-1174 (a), owner ruling 16 Dec 2026: an old case's held pension is summed like a payslip ──
class HeldPensionBase(IncomeSwitchBase):
    """An old case (first sent before the patched cut-off): the father is plain retired ("old b": his
    pension paper is kept as on live), the mother works and is the one the stored ticks name. Her IC and
    a RM1,500 payslip are on file; the household line is RM6,336 (4 people, ``IncomeSwitchBase``)."""

    def setUp(self):
        super().setUp()
        _patch_cut_off(self)
        pension_rule_from(self)

    def case(self, when=OLD, ticks=('mother',), stage='profile_complete', route='salary', earner='mother',
             submitted=True, **kw):
        if stage == 'awaiting_qc':
            kw['outcome'] = 'recommend'
        student = make_student(name='ANIS A/P RAMAN', household_size=4)     # a fresh IC number each case
        app = make_application(stage, student=student, income_route=route, income_earner=earner,
                               income_working_members=list(ticks), income_declared={},
                               father_name=FATHER, father_occupation='retired',
                               mother_name=MOTHER, mother_occupation='clerk', other_family_members=[],
                               siblings_in_school=0, siblings_in_tertiary=0, **kw)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            profile_completed_at=when if submitted else None, first_submitted_at=when)
        self.ic(app, 'mother', MOTHER, MOTHER_NRIC)
        self.slip(app, 'mother', MOTHER, MOTHER_NRIC, gross='RM1,500')
        return ScholarshipApplication.objects.get(pk=app.pk)

    def pension(self, app, gross='RM9,000', **kw):
        """The father's pension statement, in the payslip slot (#117); '' = an amount that cannot be read."""
        if kw.get('vision_run_at', '') is None:
            self.doc(app, 'salary_slip', 'father', **kw)          # still being read
        else:
            self.slip(app, 'father', FATHER, FATHER_NRIC, gross=gross, **kw)
        return ScholarshipApplication.objects.get(pk=app.pk)

    def ticked_father(self, gross='RM9,000', **kw):
        """The comparison: the same household with the father ticked, so the same paper is an ordinary
        earner's payslip (his IC sent, as a ticked earner sends it)."""
        app = self.case(ticks=('father', 'mother'))
        self.ic(app, 'father', FATHER, FATHER_NRIC)
        return self.pension(app, gross, **kw)

    def within(self, app):
        """The salary route's household Within limit entry (the sum), and the members with entries."""
        route = next(r for r in income_card_input(app) if r['kind'] == 'salary')
        entry = next(e for e in route['entries'] if e['track'] == 'within_limit')
        return entry, {e.get('member') for e in route['entries']} - {None}


class TestAnOldCaseSumsAHeldPension(HeldPensionBase):
    def test_the_other_parent_ticked_and_the_pension_counted(self):
        app = self.pension(self.case(), 'RM800')
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(effective_working_members(app, any_route=True), ['mother'])
        self.assertEqual(pension_sum_roles(app, ['mother']), ['father'])
        entry, with_entries = self.within(app)
        self.assertEqual(entry['counted'], [1500.0, 800.0])
        self.assertEqual(entry['rows'][0][1:3], ('verified', 'ok'))
        self.assertEqual(with_entries, {'mother'})      # in the sum only: no card, IC or Relationship ask

    def test_a_pension_over_the_line_reads_as_a_payslip_of_that_amount(self):
        held, ticked = self.pension(self.case()), self.ticked_father()
        (got, _), (want, _) = self.within(held), self.within(ticked)
        self.assertEqual(got['counted'], [1500.0, 9000.0])
        self.assertEqual((got['rows'], sorted(got['counted'])), (want['rows'], sorted(want['counted'])))
        self.assertEqual(got['rows'][0][1:3], ('not', 'over_limit'))
        fact, same = self.assertCard(held, RULE_NOT_MET), self.assertCard(ticked, RULE_NOT_MET)
        self.assertEqual(fact['unresolved'][0], same['unresolved'][0])
        self.assertEqual(fact['unresolved'][0]['code'], 'income_above_b40_line')
        self.assertEqual(fact['unresolved'][0]['params']['amount'], 2625.0)     # (1,500 + 9,000) / 4

    def test_without_the_pension_paper_nothing_is_added(self):
        app = self.case()
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(pension_sum_roles(app, ['mother']), [])
        self.assertEqual(self.within(app)[0]['counted'], [1500.0])

    def test_an_unreadable_pension_reads_as_an_unreadable_payslip(self):
        held, ticked = self.pension(self.case(), ''), self.ticked_father('')
        (got, _), (want, _) = self.within(held), self.within(ticked)
        self.assertEqual(got['rows'][0][1:3], ('not', 'unreadable'))
        self.assertEqual((got['rows'], got['unread'], sorted(got['counted'])),
                         (want['rows'], want['unread'], sorted(want['counted'])))
        self.assertEqual(got['unread'], [{'doc': 'salary_slip', 'member': 'father'}])
        fact = self.fact(held)
        self.assertNotIn(fact['band'], (CERTAIN, RULE_NOT_MET))
        self.assertNotEqual(fact['status'], 'verified')

    def test_a_pension_still_being_read_waits(self):
        held, ticked = self.pension(self.case(), vision_run_at=None), self.ticked_father(vision_run_at=None)
        (got, _), (want, _) = self.within(held), self.within(ticked)
        self.assertEqual(got['rows'][0][1:3], ('unknown', 'pending'))
        self.assertEqual((got['rows'], got['unread']), (want['rows'], want['unread']))
        fact = self.fact(held)
        self.assertTrue(fact['waiting'], fact)
        self.assertNotEqual(fact['status'], 'verified')

    def test_a_new_case_is_unchanged(self):
        """First sent from the cut-off on: a plain retired father is no earner and his paper is archived."""
        app = self.pension(self.case(when=NEW))
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(pension_sum_roles(app, ['mother']), [])
        self.assertEqual(self.within(app)[0]['counted'], [1500.0])

    def test_a_case_not_yet_submitted_is_unchanged(self):
        """An old case sent back and not yet sent again: the Check 1 card, one earner at a time."""
        app = self.pension(self.case(stage='shortlisted', submitted=False))
        self.assertTrue(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(pension_sum_roles(app, ['mother']), [])
        self.assertEqual([e['counted'] for r in income_card_input(app) for e in r['entries']
                          if e['track'] == 'within_limit'], [[1500.0]])

    def test_nobody_ticked_is_not_counted_twice(self):
        """Empty ticks: live's own fall-back already names both paper holders, so nothing is held back."""
        app = self.pension(self.case(ticks=()), 'RM800')
        members = effective_working_members(app, any_route=True)
        self.assertEqual(sorted(members), ['father', 'mother'])
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(pension_sum_roles(app, members), [])
        self.assertEqual(sorted(self.within(app)[0]['counted']), [800.0, 1500.0])

    def test_derivation_off_is_unchanged(self):
        app = self.pension(self.case())
        with derivation_off():
            self.assertEqual(pension_sum_roles(app, ['mother']), [])
            self.assertEqual(self.within(app)[0]['counted'], [1500.0])


class TestTheStrFallThroughNeverCountsABlankSlipTwice(HeldPensionBase):
    """Off the salary route a blank-tagged slip is read as the named earner's, or with no earner named as
    anyone's (``identity_checks._cluster_docs``), so a role whose reading would take it is left out."""

    def blank_slip(self, app):
        self.doc(app, 'salary_slip', '', {'name': MOTHER, 'nric': MOTHER_NRIC, 'gross_income': 'RM2,000',
                                          'period': timezone.localdate().replace(day=1).strftime('%B %Y')})
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_no_earner_named(self):
        app = self.blank_slip(self.pension(self.case(route='str', earner='')))
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(pension_sum_roles(app, ['mother']), [])
        self.assertEqual(len(self.within(app)[0]['counted']), 1)       # the blank slip once, never his too

    def test_the_retired_father_named_the_earner(self):
        app = self.blank_slip(self.pension(self.case(route='str', earner='father')))
        self.assertEqual(pension_sum_roles(app, ['mother']), [])

    def test_another_earner_named_reads_only_his_own_tag(self):
        app = self.blank_slip(self.pension(self.case(route='str', earner='mother'), 'RM800'))
        self.assertEqual(pension_sum_roles(app, ['mother']), ['father'])
        self.assertEqual(self.within(app)[0]['counted'][-1], 800.0)
