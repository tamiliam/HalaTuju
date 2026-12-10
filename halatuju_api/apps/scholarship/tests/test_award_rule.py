"""Standardised assistance amount (2026-06-29).

The award is fixed by pathway (STPM → RM3,000, else RM2,000), auto-applied when a reviewer
records an APPROVE verdict, cleared on DECLINE, and only a SUPER may override it (tested in
test_sponsorship). Here: the pure rule + the record-verdict auto-apply/clear behaviour +
the proposed_award_amount serializer field.
"""
import datetime
from decimal import Decimal

from django.test import TestCase, override_settings

from rest_framework.test import APIClient

from django.utils import timezone

from apps.courses.models import StudentProfile, PartnerAdmin
from apps.scholarship import award
from apps.scholarship.models import ScholarshipApplication, ScholarshipCohort, ApplicantDocument
from apps.scholarship.tests.test_sponsorship import _token, TEST_JWT_SECRET


def _cohort():
    return ScholarshipCohort.objects.create(code='pa', name='B40', year=2026)


#: A fresh-entrant reporting date in the cohort year (2026). TD-465: an STPM case needs a KNOWN
#: course-start year to be sized at all, so the tests that mean "an STPM fresh entrant" carry one.
FRESH = datetime.date(2026, 6, 8)


def _app(cohort, *, pathway='matric', status='interviewed', suffix='1', reporting_date=None):
    p = StudentProfile.objects.create(supabase_user_id=f'aw-{suffix}', grades={'bm': 'A'}, exam_type='spm')
    return ScholarshipApplication.objects.create(
        cohort=cohort, profile=p, status=status, chosen_pathway=pathway,
        reporting_date=reporting_date)


def _add_not_genuine_offer(app):
    """A non-official offer — MODEL_VERSION 1.4.0 scores a private/IPTS (or otherwise unrecognisable)
    offer 'not_offer_letter' (fake, p<0.35). The pathway red-chip ladder makes that a −2 step and
    emits the confident 'offer_not_official' caveat (an award CONFIDENT_DISQUALIFIER); a mid-band
    'suspect' offer is a cropped OFFICIAL one → the softer 'document_not_genuine', not a disqualifier."""
    return ApplicantDocument.objects.create(
        application=app, doc_type='offer_letter', storage_path=f'{app.id}/offer/x',
        vision_fields={'authenticity': {'status': 'not_offer_letter'}}, vision_run_at=timezone.now())


class TestProposedAmountRule(TestCase):
    def setUp(self):
        self.cohort = _cohort()

    def test_stpm_with_an_unknown_start_year_has_no_amount(self):
        # TD-465: no offer intake and no reporting date = the size cannot be established. This
        # used to fall through to RM3,000; now there is no automatic amount (QC's date stop holds it).
        app = _app(self.cohort, pathway='stpm', suffix='s')
        self.assertIsNone(award.proposed_award_amount(app))

    def test_stpm_continuing_is_1000(self):
        # Cohort year is 2026; a 2025 reporting date = started last year → one year left.
        import datetime
        app = _app(self.cohort, pathway='stpm', suffix='cont')
        app.reporting_date = datetime.date(2025, 6, 10)
        app.save(update_fields=['reporting_date'])
        self.assertEqual(award.proposed_award_amount(app), Decimal('1000'))

    def test_stpm_fresh_entrant_is_3000(self):
        import datetime
        app = _app(self.cohort, pathway='stpm', suffix='fresh')
        app.reporting_date = datetime.date(2026, 6, 8)   # this intake year → full amount
        app.save(update_fields=['reporting_date'])
        self.assertEqual(award.proposed_award_amount(app), Decimal('3000'))

    def test_degree_bound_under_a_stale_stpm_code_is_2000(self):
        # #251 (owner decision 7, 2026-11-07): chosen_pathway 'stpm' left over, programme a named
        # degree, no start year. The bursary is sized by the FUNDED PERIOD: a degree-bound student
        # is on the 12-month RM2,000 basis, never STPM's 18-month RM3,000 and never the
        # course_start_unknown stop.
        app = _app(self.cohort, pathway='stpm', suffix='deg')
        app.chosen_programme = {'course_name': 'SARJANA MUDA SAINS GUNAAN (SAINS SUMBER ASLI) '
                                               'DENGAN KEPUJIAN'}
        app.save(update_fields=['chosen_programme'])
        self.assertEqual(award.proposed_award_amount(app), Decimal('2000'))
        self.assertFalse(award.course_start_unknown(app))

    def test_degree_bound_continuing_is_still_2000(self):
        app = _app(self.cohort, pathway='stpm', suffix='degc',
                   reporting_date=datetime.date(2025, 6, 10))
        app.chosen_programme = {'course_name': 'Ijazah Sarjana Muda Sejarah'}
        app.save(update_fields=['chosen_programme'])
        self.assertEqual(award.proposed_award_amount(app), Decimal('2000'))

    def test_real_form_six_is_unchanged(self):
        app = _app(self.cohort, pathway='stpm', suffix='f6', reporting_date=FRESH)
        app.chosen_programme = {'course_name': 'Tingkatan Enam'}
        app.save(update_fields=['chosen_programme'])
        self.assertEqual(award.proposed_award_amount(app), Decimal('3000'))
        self.assertTrue(award.course_start_unknown(_app(self.cohort, pathway='stpm', suffix='f6u')))

    def test_others_are_2000(self):
        for i, pw in enumerate(['matric', 'poly', 'university', 'asasi', 'pismp', '', 'unknown']):
            app = _app(self.cohort, pathway=pw, suffix=f'o{i}')
            self.assertEqual(award.proposed_award_amount(app), Decimal('2000'), pw)

    def test_allowed_amounts(self):
        for ok in ('1000', '1500', '2000', '2500', '3000'):
            self.assertTrue(award.is_allowed_amount(Decimal(ok)), ok)
        for bad in ('900', '2300', '3500', 'abc'):
            self.assertFalse(award.is_allowed_amount(bad), bad)


class TestVerdictDisqualifier(TestCase):
    """The confident-disqualifier markers zero the proposed amount; the merely-uncertain
    codes (a missing offer / income-needs-interview) keep the standard pathway amount."""
    def setUp(self):
        self.cohort = _cohort()

    def test_disqualifier_detected(self):
        for code in award.CONFIDENT_DISQUALIFIERS:
            v = [{'fact': 'pathway', 'status': 'review', 'evidence': [],
                  'unresolved': [{'code': code, 'params': {}}]}]
            self.assertEqual(award.verdict_disqualifier(v), code, code)

    def test_uncertain_codes_are_not_disqualifiers(self):
        for code in ('offer_letter_missing', 'income_unverified_needs_interview',
                     'offer_unreadable', 'pathway_confirm'):
            v = [{'fact': 'pathway', 'status': 'gap', 'evidence': [],
                  'unresolved': [{'code': code, 'params': {}}]}]
            self.assertEqual(award.verdict_disqualifier(v), '', code)

    def test_empty_or_none_verdict(self):
        self.assertEqual(award.verdict_disqualifier(None), '')
        self.assertEqual(award.verdict_disqualifier([]), '')

    def test_proposed_amount_is_by_type_despite_disqualifier(self):
        # 2026-07-04: the bursary is purely by-type — a confident disqualifier no longer
        # zeroes it (it still shows as a red verdict fact for the officer to weigh).
        app = _app(self.cohort, pathway='stpm', suffix='dq1', reporting_date=FRESH)
        v = [{'fact': 'pathway', 'status': 'review', 'evidence': [],
              'unresolved': [{'code': 'offer_not_official', 'params': {}}]}]
        self.assertEqual(award.proposed_award_amount(app, verdict=v), Decimal('3000'))

    def test_proposed_amount_keeps_value_on_uncertain(self):
        app = _app(self.cohort, pathway='stpm', suffix='dq2', reporting_date=FRESH)
        v = [{'fact': 'pathway', 'status': 'gap', 'evidence': [],
              'unresolved': [{'code': 'offer_letter_missing', 'params': {}}]}]
        self.assertEqual(award.proposed_award_amount(app, verdict=v), Decimal('3000'))

    def test_proposed_amount_is_by_type_even_with_a_not_genuine_offer(self):
        # A real not-genuine offer no longer affects the amount — matric → RM2,000 by type.
        app = _app(self.cohort, pathway='matric', suffix='dq3')
        _add_not_genuine_offer(app)
        self.assertEqual(award.proposed_award_amount(app), Decimal('2000'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestAutoApplyOnVerdict(TestCase):
    """record-verdict auto-applies the pathway amount on approve, clears on decline."""
    @classmethod
    def setUpTestData(cls):
        cls.cohort = _cohort()
        PartnerAdmin.objects.create(supabase_user_id='rev', role='reviewer', is_active=True,
                                    name='Rev', email='r@x.com', first_seen_at=timezone.now())

    def setUp(self):
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("rev", "r@x.com")}')

    def _record(self, app, overall):
        return self.client.post(
            f'/api/v1/admin/scholarship/applications/{app.id}/record-verdict/',
            {'officer_verdict': {'identity': 'pass', 'academic': 'pass', 'pathway': 'pass',
                                 'income': 'pass', 'overall': overall},
             'reason': 'ok'}, format='json')

    def _app_assigned(self, pathway, suffix, reporting_date=FRESH):
        app = _app(self.cohort, pathway=pathway, status='interviewed', suffix=suffix,
                   reporting_date=reporting_date)
        app.assigned_to = PartnerAdmin.objects.get(supabase_user_id='rev')
        app.save(update_fields=['assigned_to'])
        return app

    def test_approve_sets_stpm_3000(self):
        app = self._app_assigned('stpm', 'a1')
        r = self._record(app, 'accept')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.award_amount, Decimal('3000'))

    def test_approve_sets_other_2000(self):
        app = self._app_assigned('poly', 'a2')
        self._record(app, 'accept')
        app.refresh_from_db()
        self.assertEqual(app.award_amount, Decimal('2000'))

    def test_decline_clears_amount(self):
        app = self._app_assigned('matric', 'a3')
        ScholarshipApplication.objects.filter(id=app.id).update(award_amount=Decimal('2000'))
        self._record(app, 'decline')
        app.refresh_from_db()
        self.assertIsNone(app.award_amount)

    def test_approve_preserves_super_override(self):
        # A pre-set (super-overridden) amount is NOT clobbered by a re-record on approve.
        app = self._app_assigned('poly', 'a4')
        ScholarshipApplication.objects.filter(id=app.id).update(award_amount=Decimal('2500'))
        self._record(app, 'accept')
        app.refresh_from_db()
        self.assertEqual(app.award_amount, Decimal('2500'))

    def test_approve_applies_by_type_amount_even_when_disqualified(self):
        # 2026-07-04: the bursary is by-type regardless of a confident disqualifier — approve
        # now persists the pathway amount (matric → RM2,000), not None.
        app = self._app_assigned('matric', 'dq')
        _add_not_genuine_offer(app)
        r = self._record(app, 'accept')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.award_amount, Decimal('2000'))

    def test_serializer_exposes_proposed(self):
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        app = _app(self.cohort, pathway='stpm', suffix='ser', reporting_date=FRESH)
        data = AdminApplicationDetailSerializer(app).data
        self.assertEqual(data['proposed_award_amount'], '3000')
        self.assertIsNone(data['award_disqualifier'])

    def test_serializer_disqualified_keeps_by_type_amount_and_flags_reason(self):
        # The amount is by-type (matric → 2000) even when disqualified; award_disqualifier
        # still names the marker so the cockpit can show it as a red fact.
        from apps.scholarship.serializers_admin import AdminApplicationDetailSerializer
        app = _app(self.cohort, pathway='matric', suffix='serdq')
        _add_not_genuine_offer(app)
        data = AdminApplicationDetailSerializer(app).data
        self.assertEqual(data['proposed_award_amount'], '2000')
        # Request #90 P2b2: a not-genuine offer is Can't verify, no longer a confident disqualifier
        # (offer_not_official left CONFIDENT_DISQUALIFIERS in award.py and cockpitVerdict.ts).
        self.assertFalse(data['award_disqualifier'])


    def test_the_engine_version_is_stamped_with_the_snapshot(self):
        """⚠ WHAT THE AI SAID AND WHICH ENGINE SAID IT ARE ONE FACT, written in one breath.

        Before 2026-09-11 the snapshot was stored and its generation was not, so the AI Reliability
        roll-up averaged every version of `verdict_engine` as if it were one model (88 pairs, and
        the engine changed on 2026-09-10). This is the assertion that the gap stays closed.
        """
        from apps.scholarship.verdict_engine import VERDICT_ENGINE_VERSION
        app = self._app_assigned('stpm', 'ver1')
        self.assertEqual(app.ai_verdict_engine_version, '')   # nothing decided yet
        r = self._record(app, 'accept')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.ai_verdict_engine_version, VERDICT_ENGINE_VERSION)
        # ⚠ And it rides WITH a snapshot — a version on an empty snapshot would be a label with
        # nothing under it, which is worse than no label.
        self.assertTrue(app.ai_verdict_snapshot)
