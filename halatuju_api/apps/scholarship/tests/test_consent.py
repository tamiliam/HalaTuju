"""Tests for consent + minor/guardian gate (Sprint 5a)."""
import jwt
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.courses.models import StudentProfile
from apps.scholarship.models import Consent
from apps.scholarship.services import CONSENT_VERSION, age_from_nric, is_minor
from apps.scholarship.tests.factories import (
    APPROVED_INFORMAL_FIELDS, TEST_JWT_SECRET, auth_token, clean_card_documents, make_application, make_cohort,
    make_student, matched_str_pair,
)

ADULT = 'consent-adult'
MINOR = 'consent-minor'


def _token(uid, secret=TEST_JWT_SECRET):
    """`auth_token` for the shared secret; the explicit-secret form stays because several
    tests below sign with a DIFFERENT secret to prove the token is actually verified."""
    if secret == TEST_JWT_SECRET:
        return auth_token(uid)
    return jwt.encode(
        {'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
        secret, algorithm='HS256',
    )


class TestAgeMinor(TestCase):
    def test_age_parses_valid_nric(self):
        self.assertIsInstance(age_from_nric('030303-14-1234'), int)

    def test_age_none_for_unparseable(self):
        self.assertIsNone(age_from_nric(''))
        self.assertIsNone(age_from_nric('xx'))

    def test_is_minor_distinguishes(self):
        self.assertFalse(is_minor(StudentProfile(nric='030303-14-1234')))  # 2003 -> adult
        self.assertTrue(is_minor(StudentProfile(nric='110101-14-1234')))   # 2011 -> minor
        self.assertFalse(is_minor(None))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestConsentApi(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)
        # `make_student` (not `make_shortlistable_student`): these two are DELIBERATELY
        # incomplete, and `test_consent_blocked_until_profile_complete` asserts
        # `quiz_incomplete` is among the blockers.
        cls.adult = make_student(supabase_user_id=ADULT, nric='030303-14-1234')
        cls.minor = make_student(supabase_user_id=MINOR, nric='110101-14-5678')
        cls.app_adult = make_application('shortlisted', cohort=cls.cohort, student=cls.adult)
        cls.app_minor = make_application('shortlisted', cohort=cls.cohort, student=cls.minor)

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _make_ready(self, app, profile, *, parent_ic=True, ic_nric=None, ic_name=None):
        """Bring an application to consent-ready (passes consent_blockers): quiz +
        story + address + funding done, and ic + results_slip + parent_ic + income
        proof uploaded, with the student's OWN ic OCR matching the profile name/NRIC.
        Minor tests pass parent_ic=False and add their own OCR'd parent_ic for the
        guardian gate."""
        from django.utils import timezone
        from apps.scholarship.models import ApplicantDocument, FundingNeed
        if ic_name:
            profile.name = ic_name
        elif not profile.name:
            profile.name = 'Student Name'
        profile.student_signals = {'aptitude': 'science'}
        profile.address, profile.postal_code, profile.city = '1 Jalan Test', '50000', 'KL'
        profile.save()
        app.aspirations, app.plans = 'Become an engineer.', 'Study hard and apply.'
        app.daily_life, app.fears = 'I help at home each evening.', 'I worry about textbook costs.'
        # Gate v2: a consent-ready income cluster = STR route, father earner (no BC),
        # with the earner IC + the STR doc; plus the now-compulsory offer letter.
        app.income_route, app.income_earner = 'str', 'father'
        # 2026-06 redesign: the structured family roster is compulsory for consent.
        app.father_name, app.father_occupation = 'AROON', 'driver'
        app.mother_name, app.mother_occupation = 'KOMATHI', 'homemaker'
        app.siblings_in_school, app.siblings_in_tertiary = 1, 0
        app.save()
        FundingNeed.objects.update_or_create(
            application=app, defaults={'categories': ['tuition'], 'programme_months': 24})
        now = timezone.now()
        ApplicantDocument.objects.create(
            application=app, doc_type='ic', storage_path='x/ic',
            vision_nric=ic_nric or profile.nric, vision_name=ic_name or profile.name,
            vision_run_at=now, vision_error='')
        ApplicantDocument.objects.create(application=app, doc_type='results_slip', storage_path='x/r')
        ApplicantDocument.objects.create(application=app, doc_type='offer_letter', storage_path='x/o')
        # Owner ruling 2026-10-25: an STR is income proof only once a card MATCHED its recipient, so
        # the ready family's STR names the parent whose IC is on file (`_add_parent_ic_with_ocr` too).
        ApplicantDocument.objects.create(application=app, doc_type='str', storage_path='x/s',
                                         vision_fields=self._str_fields('AROON', '030303-14-0001'),
                                         vision_run_at=now)
        if parent_ic:
            ApplicantDocument.objects.create(application=app, doc_type='parent_ic', storage_path='x/pi',
                                             vision_name='AROON', vision_nric='030303-14-0001',
                                             vision_run_at=now, vision_error='')

    @staticmethod
    def _str_fields(name, nric):
        return {'fields': {'recipient_name': name, 'recipient_nric': nric, 'status': 'Lulus',
                           'year': '2026'}, 'student_verdict': 'ok', 'error': ''}

    def _ic_doc(self, app):
        from apps.scholarship.models import ApplicantDocument
        return ApplicantDocument.objects.filter(application=app, doc_type='ic').first()

    def test_adult_self_consent(self):
        self._make_ready(self.app_adult, self.adult)
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {'locale': 'en'}, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['version'], CONSENT_VERSION)
        self.assertEqual(resp.json()['granted_by'], 'self')

    def test_consent_records_the_forwarded_caller_not_the_proxy(self):
        """TD-429 (A1.9): the rightmost X-Forwarded-For hop (Cloud Run's), not REMOTE_ADDR;
        a forged left hop is ignored, and a value that is not an address is stored as None."""
        self._make_ready(self.app_adult, self.adult)
        self._auth(ADULT)
        self.client.post('/api/v1/scholarship/consent/', {'locale': 'en'}, format='json',
                         HTTP_X_FORWARDED_FOR='1.2.3.4, 198.51.100.7', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(Consent.objects.filter(application=self.app_adult).latest('pk').ip_address,
                         '198.51.100.7')
        self.client.post('/api/v1/scholarship/consent/', {'locale': 'en'}, format='json',
                         HTTP_X_FORWARDED_FOR='not-an-address', REMOTE_ADDR='10.0.0.1')
        self.assertIsNone(Consent.objects.filter(application=self.app_adult).latest('pk').ip_address)

    def test_every_signing_site_reads_the_signer_ip(self):
        """TD-429: the four signing call sites in the views package (onboarding complete, promotional consent,
        the data consent, the award acceptance) all go through `request_ip.signer_ip`."""
        from pathlib import Path
        from apps.scholarship import views
        # views is a package since A3.2: read every module of it, as the one file was read before.
        text = ''.join(f.read_text(encoding='utf-8') for f in sorted(Path(views.__file__).parent.glob('*.py')))
        self.assertNotIn('REMOTE_ADDR', text)
        self.assertEqual(text.count('ip=request_ip.signer_ip(request)'), 4)

    def test_consent_blocked_until_profile_complete(self):
        """The new gate: an incomplete application cannot give consent, and the
        response lists every outstanding item at once."""
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {'locale': 'en'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error'], 'consent_not_ready')
        blockers = set(resp.json()['blockers'])
        # All five outstanding categories surface together (not one at a time).
        self.assertTrue({'quiz_incomplete', 'story_incomplete', 'funding_incomplete',
                         'identity_unverifiable', 'academic_unverifiable'}.issubset(blockers))   # #90 P2c: red cards, not per-document codes

    def test_minor_requires_guardian(self):
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101-14-1234', name='Parent Name')
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {'granted_by': 'self'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def _add_parent_ic_with_ocr(self, *, nric='000101-14-1234', name='Parent Name'):
        """S19 helper: parent_ic doc with Vision OCR fields populated so the
        view's hard-gate name+NRIC match has something to compare against."""
        from django.utils import timezone
        from apps.scholarship.models import ApplicantDocument
        ApplicantDocument.objects.filter(application=self.app_minor, doc_type='str').update(
            vision_fields=self._str_fields(name, nric))      # this parent's own STR (see _make_ready)
        return ApplicantDocument.objects.create(
            application=self.app_minor, doc_type='parent_ic', storage_path='x/p',
            vision_nric=nric, vision_name=name,
            vision_run_at=timezone.now(), vision_error='',
        )

    def test_minor_with_guardian_ok(self):
        # S17/S19: parent_ic uploaded with OCR; typed name + NRIC must match.
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101-14-1234', name='Parent Name')
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Parent Name',
            'guardian_relationship': 'mother',
            'guardian_nric': '000101-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['guardian_name'], 'Parent Name')
        self.assertEqual(resp.json()['guardian_nric'], '000101-14-1234')

    def test_minor_rejected_without_parent_ic(self):
        """parent_ic is part of the completeness gate now (compulsory for everyone),
        so a missing parent_ic surfaces as a consent_not_ready blocker rather than
        the old single 'parent_ic_required' error."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)  # everything but parent_ic
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Parent',
            'guardian_relationship': 'mother',
            'guardian_nric': '000101-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error'], 'consent_not_ready')
        self.assertIn('parent_ic_missing:father', resp.json()['blockers'])   # member-qualified (STR earner)

    def test_minor_non_parent_ok_without_letter(self):
        """The guardianship letter is now OPTIONAL — a non-parent guardian
        (grandparent etc.) can consent without it (was a hard block before)."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='030303-14-1234', name='Grandma')
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Grandma',
            'guardian_relationship': 'grandparent',
            'guardian_nric': '030303-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['guardian_relationship'], 'grandparent')

    def test_minor_non_parent_ok_with_letter(self):
        """Both docs uploaded + non-parent relationship → 201 accept."""
        from apps.scholarship.models import ApplicantDocument
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='030303-14-1234', name='Grandma')
        ApplicantDocument.objects.create(
            application=self.app_minor, doc_type='guardianship_letter', storage_path='x/l',
        )
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Grandma',
            'guardian_relationship': 'grandparent',
            'guardian_nric': '030303-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.json()['guardian_relationship'], 'grandparent')

    def test_invalid_relationship_rejected(self):
        """Free-text gibberish is rejected by the serializer (400 with field error)."""
        self._add_parent_ic_with_ocr()
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'X',
            'guardian_relationship': 'random-typed-text',
            'guardian_nric': '000101-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('guardian_relationship', resp.json())

    # ─── S19 hard-gate tests ───────────────────────────────────────────────

    def test_minor_rejected_when_typed_nric_mismatches_parent_ic(self):
        """S19: typed parent NRIC must match the parent_ic Vision OCR.
        Was a soft anomaly flag in S17; lawyers won't accept anyone being
        able to type a fake parent NRIC in someone else's session."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101-14-1234', name='Parent Name')
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Parent Name',
            'guardian_relationship': 'mother',
            'guardian_nric': '030303-14-9999',  # wrong NRIC
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error'], 'parent_ic_nric_mismatch')

    def test_minor_rejected_when_typed_name_mismatches_parent_ic(self):
        """S19: typed parent name must match (token-set) the parent_ic Vision OCR."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101-14-1234', name='Real Parent Name')
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Totally Different Person',
            'guardian_relationship': 'mother',
            'guardian_nric': '000101-14-1234',
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()['error'], 'parent_ic_name_mismatch')

    def test_minor_rejected_when_guardian_nric_missing(self):
        """S19: guardian_nric is now required alongside name + relationship."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr()
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Parent',
            'guardian_relationship': 'mother',
            # guardian_nric omitted
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        # The first guardian-required check fires (combined error message).
        self.assertIn('error', resp.json())

    def test_nric_match_strips_hyphens(self):
        """S19: typed NRIC with hyphens must match Vision-OCR NRIC without
        hyphens (and vice versa) — comparison strips non-digits."""
        self._make_ready(self.app_minor, self.minor, parent_ic=False)
        self._add_parent_ic_with_ocr(nric='000101141234', name='Parent Name')  # no hyphens
        self._auth(MINOR)
        resp = self.client.post('/api/v1/scholarship/consent/', {
            'granted_by': 'guardian', 'guardian_name': 'Parent Name',
            'guardian_relationship': 'mother',
            'guardian_nric': '000101-14-1234',  # with hyphens
        }, format='json')
        self.assertEqual(resp.status_code, 201)

    def test_consent_supersedes_prior(self):
        self._make_ready(self.app_adult, self.adult)
        self._auth(ADULT)
        self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(
            Consent.objects.filter(application=self.app_adult, is_active=True).count(), 1,
        )
        self.assertEqual(Consent.objects.filter(application=self.app_adult).count(), 2)

    # ─── Consent-readiness gate: student IC identity (name + NRIC) ─────────

    def test_ic_nric_mismatch_alone_no_longer_blocks_consent(self):
        # #90 key doc v1.2: a red chip alone no longer blocks; a red card does. A wrong NRIC with the
        # name matching costs 3 points = Probable, so the Identity card is not red. (Was: ic_nric_mismatch.)
        # The wrong-person IC (NRIC and name both wrong) still blocks: test_ic_name_mismatch_blocks_consent.
        self._make_ready(self.app_adult, self.adult)
        ic = self._ic_doc(self.app_adult)
        ic.vision_nric = '999999-99-9999'   # doesn't match the profile NRIC
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 201)

    def test_ic_name_mismatch_blocks_consent(self):
        # A name mismatch blocks ONLY when the NRIC ALSO fails (a genuinely wrong
        # IC). With a matching NRIC the name mismatch is treated as a soft OCR miss
        # and does not block — see test_ic_name_mismatch_with_nric_match_allowed.
        self._make_ready(self.app_adult, self.adult)
        ic = self._ic_doc(self.app_adult)
        ic.vision_nric = '999999-99-9999'             # NRIC also wrong → genuine wrong IC
        ic.vision_name = 'Totally Different Person'    # disjoint tokens → mismatch
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('identity_unverifiable', resp.json()['blockers'])   # #90 P2c: the red Identity card blocks

    def test_ic_name_mismatch_with_nric_match_allowed(self):
        # The hard key is the NRIC. A flaky name OCR (e.g. a locality picked up as
        # the name) must NOT block a student whose NRIC verified.
        self._make_ready(self.app_adult, self.adult)
        ic = self._ic_doc(self.app_adult)
        ic.vision_name = 'TAMAN SRI CONTOH'            # name OCR miss; NRIC still matches
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        # Not blocked by the name; consent goes through (or fails only on other gates).
        if resp.status_code == 400:
            self.assertNotIn('identity_unverifiable', resp.json().get('blockers', []))

    def test_ic_partial_name_does_not_block(self):
        """A subset name (same person, shorter/longer form) passes — NRIC is the
        hard identity key, so 'partial' is allowed."""
        self._make_ready(self.app_adult, self.adult, ic_name='Priya Devi Kumar')
        ic = self._ic_doc(self.app_adult)
        ic.vision_name = 'Priya Kumar'   # subset of the profile name → 'partial'
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 201)

    def test_ic_unreadable_blocks_consent(self):
        """OCR ran but read nothing usable (poor image) → re-upload."""
        self._make_ready(self.app_adult, self.adult)
        ic = self._ic_doc(self.app_adult)
        ic.vision_nric, ic.vision_name, ic.vision_error = '', '', ''
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('identity_unverifiable', resp.json()['blockers'])   # #90 P2c: the red Identity card blocks

    def test_ic_service_down_blocks_consent(self):
        """A Vision service error (down / quota / config) → try later, not re-upload."""
        self._make_ready(self.app_adult, self.adult)
        ic = self._ic_doc(self.app_adult)
        ic.vision_error = 'API quota exceeded'
        ic.save()
        self._auth(ADULT)
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('ic_service_down', resp.json()['blockers'])

    def test_ready_application_has_no_blockers(self):
        self._make_ready(self.app_adult, self.adult)
        self._auth(ADULT)
        resp = self.client.get('/api/v1/scholarship/consent/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['blockers'], [])

    def test_get_returns_blockers_when_incomplete(self):
        self._auth(ADULT)
        resp = self.client.get('/api/v1/scholarship/consent/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('blockers', resp.json())
        self.assertIn('identity_unverifiable', resp.json()['blockers'])   # #90 P2c: the red Identity card blocks

    def test_get_consent_status_minor(self):
        self._auth(MINOR)
        resp = self.client.get('/api/v1/scholarship/consent/')
        self.assertEqual(resp.status_code, 200)
        # S19: GET surfaces student context + parent_ic OCR values so the FE
        # can render parent-voice text + run the live mismatch check in one fetch.
        body = resp.json()
        self.assertIn('student_name', body)
        self.assertIn('student_nric', body)
        self.assertIn('student_gender', body)
        self.assertIn('parent_ic_vision_nric', body)
        self.assertIn('parent_ic_vision_name', body)
        self.assertTrue(resp.json()['is_minor'])
        self.assertEqual(resp.json()['consent_version'], CONSENT_VERSION)

    def test_consent_requires_auth(self):
        resp = self.client.post('/api/v1/scholarship/consent/', {}, format='json')
        self.assertEqual(resp.status_code, 401)


class TestIncomeGateV2(TestCase):
    """Gate v2 (2026-06-05): route-aware compulsory income docs + a compulsory offer
    letter + grandfathering for already-submitted apps. Tested directly against
    `income_doc_blockers` / `consent_blockers` / `application_completeness`."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='gv2', name='B40', year=2026)

    def _app(self, *, route='', earner='', members=None, submitted=False):
        prof = make_student(nric='030303-14-1234', name='Student')
        return make_application(
            'profile_complete' if submitted else 'shortlisted',
            cohort=self.cohort, student=prof,
            income_route=route, income_earner=earner, income_working_members=members or [])

    def _doc(self, app, doc_type, member=''):
        from apps.scholarship.models import ApplicantDocument
        return ApplicantDocument.objects.create(
            application=app, doc_type=doc_type, storage_path=f'x/{doc_type}/{member}',
            household_member=member)

    def _blockers(self, app):
        from apps.scholarship.services import income_doc_blockers
        return income_doc_blockers(app)

    def _red_blockers(self, app):
        from apps.scholarship.services import document_red_blockers
        return document_red_blockers(app)

    # ── route-aware income requirements ──────────────────────────────────────
    def test_blank_route_is_income_incomplete(self):
        self.assertEqual(self._blockers(self._app(route='')), ['income_incomplete'])

    def test_str_father_needs_earner_ic_and_str_no_bc(self):
        app = self._app(route='str', earner='father')
        # STR doc leads, then the earner IC (matches the Documents-UI display order);
        # the IC code is member-qualified so the checklist names the earner.
        self.assertEqual(self._blockers(app), ['str_missing', 'parent_ic_missing:father'])
        ic, s = self._doc(app, 'parent_ic'), self._doc(app, 'str')
        # Owner ruling 2026-10-25: an STR nobody has read yet matches no card — "try later", ours.
        self.assertEqual(self._blockers(app), ['ic_service_down'])
        self._read_as_one_person(ic, s)
        self.assertEqual(self._blockers(app), [])   # father → patronymic, no BC

    def _read_as_one_person(self, ic, str_doc):
        """The IC and the STR READ, and naming the same parent (the ruling's genuine family)."""
        from django.utils import timezone
        ic.vision_name, ic.vision_nric, ic.vision_run_at = 'Rani A/P Muthu', '030303-14-5006', timezone.now()
        ic.save()
        str_doc.vision_fields = {'fields': {'recipient_name': 'RANI A/P MUTHU', 'recipient_nric': '030303-14-5006',
                                            'status': 'Lulus', 'year': '2026'}, 'student_verdict': 'ok'}
        str_doc.save()

    def test_str_mother_also_needs_birth_certificate(self):
        app = self._app(route='str', earner='mother')
        self._read_as_one_person(self._doc(app, 'parent_ic'), self._doc(app, 'str'))
        self.assertEqual(self._blockers(app), ['birth_certificate_missing'])
        self._doc(app, 'birth_certificate')
        self.assertEqual(self._blockers(app), [])

    def test_salary_mother_needs_ic_income_and_bc(self):
        app = self._app(route='salary', members=['mother'])
        # Income shown ANY ONE way (owner 2026-07-25) → the code is income_evidence_missing, not a
        # lonely salary_slip. A payslip is one way to satisfy it.
        self.assertEqual(set(self._blockers(app)),
                         {'parent_ic_missing:mother', 'income_evidence_missing:mother', 'birth_certificate_missing'})
        self._doc(app, 'parent_ic', member='mother')
        self._doc(app, 'salary_slip', member='mother')
        self._doc(app, 'birth_certificate')   # single household doc, untagged
        self.assertEqual(self._blockers(app), [])

    def _epf_with_value(self, app, member, contribution='200'):
        d = self._doc(app, 'epf', member=member)
        d.vision_fields = {'fields': {'avg_monthly_contribution': contribution}}  # → a monthly figure
        d.save()
        return d

    def test_salary_epf_with_value_satisfies_income(self):
        # Owner 2026-07-25 (decision #2): a readable EPF (a monthly figure derivable) counts as
        # income evidence on its own — no separate payslip required.
        app = self._app(route='salary', members=['father'])
        self._doc(app, 'parent_ic', member='father')
        self._epf_with_value(app, 'father')
        self.assertEqual(self._blockers(app), [])   # father → patronymic, no BC; income shown via EPF

    def test_salary_bare_epf_without_value_does_not_satisfy(self):
        # A blank/unreadable EPF (no derivable figure) is NOT income evidence.
        app = self._app(route='salary', members=['father'])
        self._doc(app, 'parent_ic', member='father')
        self._doc(app, 'epf', member='father')      # present but no readable value
        self.assertEqual(self._blockers(app), ['income_evidence_missing:father'])

    def _support_letter(self, app, member):
        d = self._doc(app, 'income_support_doc', member=member)
        d.vision_fields = {'student_verdict': 'ok',   # a real, readable supporting letter — approved (2A, #374)
                           'fields': dict(APPROVED_INFORMAL_FIELDS)}
        d.save()
        return d

    def test_declared_plus_support_letter_satisfies_income(self):
        # Revathi (owner 2026-07-25): father deceased, mother earns informally, no STR. A declared
        # amount + a supporting letter (a ketua-kampung / school / employer letter) clears the
        # income gate — no payslip needed.
        app = self._app(route='salary', members=['mother'])
        app.income_declared = {'mother': 800}
        app.save()
        self._doc(app, 'parent_ic', member='mother')
        self._doc(app, 'birth_certificate')
        # A declared amount ALONE (no letter yet) does NOT satisfy — stays blocked.
        self.assertEqual(set(self._blockers(app)), {'income_evidence_missing:mother'})
        self._support_letter(app, 'mother')
        self.assertEqual(self._blockers(app), [])

    def test_declared_amount_alone_without_letter_does_not_satisfy(self):
        app = self._app(route='salary', members=['father'])
        app.income_declared = {'father': 1500}
        app.save()
        self._doc(app, 'parent_ic', member='father')
        self.assertEqual(self._blockers(app), ['income_evidence_missing:father'])

    def test_salary_multi_member_each_member_checked(self):
        app = self._app(route='salary', members=['father', 'mother'])
        self._doc(app, 'parent_ic', member='father')
        self._doc(app, 'salary_slip', member='father')   # father complete; mother's missing
        b = set(self._blockers(app))
        self.assertEqual(b, {'parent_ic_missing:mother', 'income_evidence_missing:mother', 'birth_certificate_missing'})

    def test_salary_tagging_is_member_scoped(self):
        # Father's slip must NOT satisfy the mother's requirement (tag-scoped).
        app = self._app(route='salary', members=['mother'])
        self._doc(app, 'parent_ic', member='father')     # wrong member
        self._doc(app, 'salary_slip', member='father')
        self.assertEqual(set(self._blockers(app)),
                         {'parent_ic_missing:mother', 'income_evidence_missing:mother', 'birth_certificate_missing'})

    # ── STR-as-means-test: a non-breached STR makes the salary SLIP supportive (P3, #45) ─────
    def _str_doc(self, app, *, member='', auth='genuine', **fields):
        from apps.scholarship.models import ApplicantDocument
        from django.utils import timezone
        fields.setdefault('status', 'Lulus')
        fields.setdefault('year', '2026')
        return ApplicantDocument.objects.create(
            application=app, doc_type='str', storage_path=f'x/str/{member}', household_member=member,
            vision_fields={'fields': fields, 'authenticity': {'status': auth}}, vision_run_at=timezone.now())

    def test_salary_slip_supportive_when_non_breached_str_present(self):
        # #45: an e-hailing father with no payslip no longer traps a genuinely-B40 family at submission
        # when a valid STR is on file — the STR is the means-test, so the slip is supportive, not required.
        # Owner ruling 2026-10-25: the STR carries his income only once his card MATCHED its recipient.
        app = self._app(route='salary', members=['father', 'mother'])
        ic = self._doc(app, 'parent_ic', member='father')
        ic.vision_name, ic.vision_nric = 'Rajan A/L Muthu', '030303-14-5555'
        ic.save()
        self._doc(app, 'parent_ic', member='mother')
        self._doc(app, 'salary_slip', member='mother')     # mother's slip present; father's (informal) absent
        self._doc(app, 'birth_certificate')
        self._str_doc(app, member='father', recipient_name='RAJAN A/L MUTHU',
                      recipient_nric='030303-14-5555')     # a valid, non-breached STR (the father's)
        self.assertEqual(self._blockers(app), [])          # no salary_slip_missing:father

    def test_income_evidence_still_required_when_str_breached(self):
        # A wrong-type STR (a non-STR in the slot) does NOT stand in for income — the member still
        # needs SOME income evidence (a payslip / EPF / declared+letter).
        app = self._app(route='salary', members=['father'])
        self._doc(app, 'parent_ic', member='father')
        self._str_doc(app, member='father', status='approved', source_type='unknown')   # → wrong_type
        self.assertIn('income_evidence_missing:father', self._blockers(app))

    def test_member_ic_still_required_even_with_non_breached_str(self):
        # The STR stands in for INCOME, not identity: the member IC is still compulsory.
        app = self._app(route='salary', members=['father'])
        self._str_doc(app, member='father')                # valid STR but no father IC on file
        self.assertIn('parent_ic_missing:father', self._blockers(app))
        self.assertNotIn('income_evidence_missing:father', self._blockers(app))

    # ── #4 (2026-06-11): an OPTIONAL wrong-person income proof must not hard-block ─────
    def test_str_route_optional_salary_slip_mismatch_does_not_block(self):
        # The father's payslip dropped onto a mother-STR cluster: the STR is the income proof,
        # so the slip is OPTIONAL. It IS a person-mismatch, but it must NOT trap submission.
        from apps.scholarship.income_engine import student_income_proof_check
        app = self._app(route='str', earner='mother')
        ic = self._doc(app, 'parent_ic')                          # mother's IC (untagged on STR)
        ic.vision_name, ic.vision_nric = 'Saraswathi Muthaiyah', '030303-01-6280'
        ic.save()
        str_doc = self._doc(app, 'str')                           # the actual income proof (matches)
        str_doc.vision_fields = {'fields': {'recipient_name': 'Saraswathi Muthaiyah',
                                            'recipient_nric': '030303-01-6280',
                                            'status': 'diluluskan', 'year': '2026'}}
        str_doc.save()
        slip = self._doc(app, 'salary_slip')                      # untagged → the STR earner cluster
        slip.vision_fields = {'fields': {'name': 'Subramaniam Karuppaiyah', 'nric': '030303-05-5058'}}
        slip.save()
        self.assertEqual(student_income_proof_check(slip)['name_status'], 'mismatch')  # it IS wrong-person
        self.assertNotIn('salary_slip_person_mismatch', self._red_blockers(app))       # …but does NOT block

    def test_str_route_optional_epf_mismatch_does_not_block(self):
        app = self._app(route='str', earner='mother')
        ic = self._doc(app, 'parent_ic')
        ic.vision_name, ic.vision_nric = 'Saraswathi Muthaiyah', '030303-01-6280'
        ic.save()
        str_doc = self._doc(app, 'str')
        str_doc.vision_fields = {'fields': {'recipient_name': 'Saraswathi Muthaiyah',
                                            'recipient_nric': '030303-01-6280',
                                            'status': 'diluluskan', 'year': '2026'}}
        str_doc.save()
        epf = self._doc(app, 'epf')
        epf.vision_fields = {'fields': {'name': 'Subramaniam Karuppaiyah', 'nric': '030303-05-5058'}}
        epf.save()
        self.assertEqual(self._red_blockers(app), [])   # EPF mismatch on the STR route never blocks

    def test_salary_route_compulsory_slip_mismatch_still_blocks(self):
        # A salary-route slip tagged to a SELECTED member IS the compulsory income proof — a
        # wrong-person upload there must still block (re-upload the right one).
        app = self._app(route='salary', members=['father'])
        ic = self._doc(app, 'parent_ic', member='father')
        ic.vision_name, ic.vision_nric = 'Ravi Govindasamy', '030303-10-5655'
        ic.save()
        slip = self._doc(app, 'salary_slip', member='father')
        slip.vision_fields = {'fields': {'name': 'Someone Else Entirely', 'nric': '999999-99-9999'}}
        slip.save()
        self.assertIn('salary_slip_person_mismatch', self._red_blockers(app))

    # ── offer letter + documents_done + grandfather ──────────────────────────
    def test_offer_letter_compulsory(self):
        from apps.scholarship.services import consent_blockers
        app = self._app(route='str', earner='father')
        self._doc(app, 'parent_ic')
        self._doc(app, 'str')
        self.assertIn('pathway_unverifiable', consent_blockers(app))   # income done, offer not (#90 P2c: the red Pathway card)

    def test_documents_done_strict_for_new_submission(self):
        from apps.scholarship.services import application_completeness
        # Request #90 sprint 3, owner permission 12 dec 2026: the cards decide at submit,
        # so the papers here are read and clean instead of bare rows.
        app = self._app(route='str', earner='father')          # shortlisted
        app.profile.name = 'PRIYA A/P AROON'
        app.profile.save()
        clean_card_documents(app, only=('ic', 'results_slip'))
        matched_str_pair(app)
        self.assertFalse(application_completeness(app)['documents_done'])  # no offer letter
        clean_card_documents(app, only=('offer_letter',))
        self.assertTrue(application_completeness(app)['documents_done'])

    def test_slip_name_mismatch_blocks_submission(self):
        from apps.scholarship.services import application_completeness
        from apps.scholarship.models import ApplicantDocument
        from django.utils import timezone
        app = self._app(route='str', earner='father')
        for dt in ('ic', 'parent_ic', 'str', 'offer_letter'):
            self._doc(app, dt)
        # A results slip in someone else's name is unusable → does NOT satisfy the bar;
        # the student must re-upload the correct slip before submitting.
        ApplicantDocument.objects.create(
            application=app, doc_type='results_slip', storage_path='x/results_slip/m',
            vision_fields={'fields': {}, 'warnings': [], 'student_verdict': 'name_mismatch', 'error': ''},
            vision_run_at=timezone.now())
        self.assertFalse(application_completeness(app)['documents_done'])

    def test_grandfathered_submitted_app_keeps_old_bar(self):
        from apps.scholarship.services import application_completeness
        # Already submitted, blank route, no offer letter — but the OLD docs present.
        app = self._app(route='', submitted=True)
        for dt in ('ic', 'results_slip', 'parent_ic', 'str'):
            self._doc(app, dt)
        # Lenient (old) bar for a submitted app → stays done, so revert never fires.
        self.assertTrue(application_completeness(app)['documents_done'])

    # ── the grandfathered bar drifted from the live one (BrightPath #21) ─────
    #
    # The frozen copy asked for one of three DOCUMENT TYPES. On 2026-07-25 income became
    # showable a fourth way — a declared amount + a support letter — which has no document
    # type, so the frozen copy could not see it. Application 144 proved her income that way,
    # was marked incomplete, and stuck at Interview with every officer verdict already
    # recorded. These four tests pin the fix AND the two things it must not become.

    def _support_letter(self, app, member, *, read=True):
        """An income_support_doc that READ (student_verdict 'ok') — mere presence has not
        counted since V1 finding #2, so a test that just creates the row proves nothing."""
        from apps.scholarship.models import ApplicantDocument
        return ApplicantDocument.objects.create(
            application=app, doc_type='income_support_doc',
            storage_path=f'x/income_support_doc/{member}', household_member=member,
            vision_fields={'fields': {'kind': 'community_letter', 'amount': 'RM3500',
                                      **APPROVED_INFORMAL_FIELDS},   # 2A (#374): an approved letter
                           'student_verdict': 'ok' if read else 'wrong_doc'})

    def test_grandfathered_declared_plus_support_letter_is_income_shown(self):
        """Application 144's exact shape: submitted, salary route, mother declared at RM3,500
        with a community letter, and NOT one of str/salary_slip/epf on file. Before the fix she
        read incomplete and could not be accepted to QC."""
        from apps.scholarship.services import application_completeness
        app = self._app(route='salary', members=['mother'], submitted=True)
        app.income_declared = {'mother': 3500}
        app.save()
        for dt in ('ic', 'results_slip'):
            self._doc(app, dt)
        self._doc(app, 'parent_ic', member='mother')
        self._support_letter(app, 'mother')
        self.assertTrue(application_completeness(app)['documents_done'])

    def test_grandfathered_declared_alone_is_not_income_shown(self):
        """A declared amount with NO letter behind it stays unproven — the same rule the live
        bar keeps (`member_income_evidenced`). The widening adds one way, not a free pass."""
        from apps.scholarship.services import application_completeness
        app = self._app(route='salary', members=['mother'], submitted=True)
        app.income_declared = {'mother': 3500}
        app.save()
        for dt in ('ic', 'results_slip'):
            self._doc(app, dt)
        self._doc(app, 'parent_ic', member='mother')
        self.assertFalse(application_completeness(app)['documents_done'])
        # ... and an UNREAD letter is no better than none (V1 finding #2).
        self._support_letter(app, 'mother', read=False)
        self.assertFalse(application_completeness(app)['documents_done'])

    def test_grandfathered_new_arm_can_only_unblock(self):
        """⚠ THE DANGEROUS DIRECTION. `revert_if_profile_incomplete` UN-SUBMITS on a fail, so a
        widening that accidentally narrows would eject already-submitted students. Every set the
        frozen three-document rule accepted must still pass — here with no working member, no
        declared amount and no letter, i.e. nothing the new arm could ever answer for."""
        from apps.scholarship.services import application_completeness
        for legacy in ('str', 'salary_slip', 'epf'):
            app = self._app(route='', submitted=True)
            for dt in ('ic', 'results_slip', 'parent_ic', legacy):
                self._doc(app, dt)
            self.assertTrue(application_completeness(app)['documents_done'],
                            f'grandfathered bar stopped accepting {legacy}')

    def test_grandfathered_arm_does_not_require_a_proven_relationship(self):
        """⚠ IT MUST NOT BE TIGHTENED TO `member_cluster_complete`. That predicate also demands
        the earner's IC link to the student — for a mother, through the birth certificate.
        Applicant 144's birth certificate scored `not_birth_certificate` with every field blank,
        so her cluster is not complete and this branch must not ask that it be: the relationship
        is the reviewer's judgement at interview, not a precondition for reaching the reviewer."""
        from apps.scholarship.services import application_completeness
        from apps.scholarship.income_engine import member_cluster_complete
        app = self._app(route='salary', members=['mother'], submitted=True)
        app.income_declared = {'mother': 3500}
        app.save()
        for dt in ('ic', 'results_slip'):
            self._doc(app, dt)
        self._doc(app, 'parent_ic', member='mother')      # no birth certificate at all
        self._support_letter(app, 'mother')
        self.assertFalse(member_cluster_complete(app, 'mother'))
        self.assertTrue(application_completeness(app)['documents_done'])


class TestOfferValidityGate(TestCase):
    """Owner policy: only a genuine OFFICIAL public offer lets a student submit. A conditional /
    IPTS / non-official (pemakluman / semakan) offer is gated at SUBMISSION (so they can upload the
    right doc), but an already-submitted student is grandfathered — never reverted."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='ovg', name='B40', year=2026)

    def _app(self, *, submitted=False):
        prof = make_student(nric='030303-14-1234', name='Student')
        return make_application(
            'profile_complete' if submitted else 'shortlisted',
            cohort=self.cohort, student=prof)

    def _offer(self, app, status):
        from apps.scholarship.models import ApplicantDocument
        from django.utils import timezone
        return ApplicantDocument.objects.create(
            application=app, doc_type='offer_letter', storage_path=f'{app.id}/offer/x',
            vision_fields={'fields': {}, 'authenticity': {
                'status': status, 'probability': 0.9 if status == 'genuine' else 0.4,
                'model_version': '1.1'}},
            vision_run_at=timezone.now())

    def test_offer_gate_blocks_a_red_pathway_card_and_never_an_unsure_one(self):
        # #90 P2c key doc v1.2 "What blocks consent": the offer gate is the Pathway CARD. A red card
        # (Can't verify / Rule not met) blocks as pathway_unverifiable / pathway_rule_not_met; an Unsure
        # or better card never blocks, whatever the authenticity chip says. (Was: offer_not_official.)
        from unittest.mock import patch
        from apps.scholarship.fact_bands import UNSURE, UNVERIFIABLE
        from apps.scholarship.services import consent_blockers
        app = self._app()
        self._offer(app, 'suspect')
        with patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                {'fact': 'pathway', 'status': 'recommend', 'band': UNSURE, 'points': 4, 'evidence': [],
                 'unresolved': []}]):
            self.assertNotIn('pathway_unverifiable', consent_blockers(app))
        app.documents.all().delete()
        self._offer(app, 'not_offer_letter')
        with patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                {'fact': 'pathway', 'status': 'review', 'band': UNVERIFIABLE, 'points': 8, 'evidence': [],
                 'unresolved': []}]):
            self.assertIn('pathway_unverifiable', consent_blockers(app))

    def test_stpm_route_not_official_offer_now_blocks_as_pathway_unverifiable(self):
        # #90 P2c key doc v1.2: the STPM exemption is gone (owner ruling Q3): a red Pathway card blocks an
        # STPM student too, with the plain pathway_unverifiable. (Was: STPM never blocked on offer_not_official.)
        from unittest.mock import patch
        from apps.scholarship.fact_bands import UNVERIFIABLE
        from apps.scholarship.services import consent_blockers
        app = self._app()
        app.chosen_pathway = 'stpm'
        app.save(update_fields=['chosen_pathway'])
        self._offer(app, 'not_offer_letter')
        with patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                {'fact': 'pathway', 'status': 'review', 'band': UNVERIFIABLE, 'points': 8, 'evidence': [],
                 'unresolved': []}]):
            self.assertIn('pathway_unverifiable', consent_blockers(app))
            self.assertNotIn('offer_not_official', consent_blockers(app))
        # …and PRESENCE is still required: nothing uploaded is a red Pathway card too.
        app.documents.all().delete()
        self.assertIn('pathway_unverifiable', consent_blockers(app))

    def test_offer_gate_allows_blue_and_above(self):
        # #90 P2c: the VERDICT BAND (the Pathway card) decides; Unsure and better never block.
        from unittest.mock import patch
        from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNSURE
        from apps.scholarship.services import consent_blockers
        app = self._app()
        self._offer(app, 'suspect')  # authenticity is irrelevant now: the card BAND decides
        for band in (CERTAIN, PROBABLE, UNSURE):
            with patch('apps.scholarship.verdict_engine.build_verdict', return_value=[
                    {'fact': 'pathway', 'status': 'review', 'band': band, 'points': 2, 'evidence': [],
                     'unresolved': []}]):
                codes = consent_blockers(app)
                self.assertNotIn('pathway_unverifiable', codes)
                self.assertNotIn('pathway_rule_not_met', codes)

    def test_submitted_student_grandfathered_not_blocked(self):
        # An already-submitted student with a now-non-genuine offer is NOT gated by the offer-
        # validity check (grandfathered on profile_completed_at) — so it can never appear as a
        # blocker that would trip a re-submission.
        from apps.scholarship.services import consent_blockers
        app = self._app(submitted=True)
        self._offer(app, 'suspect')
        self.assertNotIn('pathway_unverifiable', consent_blockers(app))   # #90 P2c: no card block after submit

    def test_offer_validity_not_in_application_completeness(self):
        # Status invariant: the offer-validity check lives ONLY in the submission gate, NOT in
        # application_completeness — so revert_if_profile_incomplete (which keys on 'complete')
        # can never roll a submitted student back because their offer became non-genuine.
        from apps.scholarship.services import application_completeness
        app = self._app()
        self._offer(app, 'genuine')
        genuine_complete = application_completeness(app)['complete']
        app.documents.all().delete()
        self._offer(app, 'suspect')
        self.assertEqual(application_completeness(app)['complete'], genuine_complete)
