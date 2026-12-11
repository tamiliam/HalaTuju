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
"""
from datetime import datetime, timedelta, timezone as _tz
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.courses.models import StudentProfile
from apps.scholarship import family_asks
from apps.scholarship.check2_queries import _clarify_params, _gap_sets, sync_check2_queries
from apps.scholarship.family_earners import evidence_roles, submitted_before_cut_off
from apps.scholarship.income_engine import (
    _member_income_documented, _parent_has_income_evidence, informal_income_detail_gap,
    informal_income_members, member_income_status, pension_claim, pension_claimed,
    pension_context, pension_members, str_earner_income_document_gap,
)
from apps.scholarship.models import (ApplicantDocument, ResolutionItem, ScholarshipApplication,
                                     ScholarshipCohort)
from apps.scholarship.tests.factories import make_application, make_student

CUT = datetime(2026, 12, 8, 4, 0, 0, tzinfo=_tz.utc)     # the go-live cut-off, patched per test
OLD = CUT - timedelta(days=3)                            # submitted before it: an old case
NEW = CUT + timedelta(hours=2)                           # submitted after it: a new case
PENSION_CODES = ('pension_amount_unknown', 'father_pension_proof_missing',
                 'mother_pension_proof_missing')


def _patch_cut_off(test):
    patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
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
    question; when the student's own edit sends it back to the wizard
    (``revert_if_profile_incomplete``), the first submit date is kept in ``first_submitted_at``, so
    it is still old, and after it is submitted again (stamped after the cut-off) it is STILL old:
    the question stays open and the next sync leaves it open. (Replaces
    ``TestAnOldCaseSentBackAndResubmitted``, which pinned the reverse: draft, then new.)"""

    def setUp(self):
        _patch_cut_off(self)

    def test_the_question_stays_through_a_send_back_and_a_resubmit(self):
        from apps.scholarship.services import confirmation
        from apps.scholarship.services.offer_sync import revert_if_profile_incomplete
        app = _case(profile_completed_at=OLD)
        self.assertEqual(pension_members(app), ['father', 'mother'])
        item = ResolutionItem.objects.create(
            application=app, source='check2', code='pension_amount_unknown', fact='income',
            kind='clarify', status='open', params=pension_context(app))
        sync_check2_queries(app)
        item.refresh_from_db()
        self.assertEqual(item.status, 'open')                 # old case: an open question stays open

        self.assertTrue(revert_if_profile_incomplete(app))    # sent back (the bare fixture is incomplete)
        app.refresh_from_db()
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
