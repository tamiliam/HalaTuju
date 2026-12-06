"""Family roster: profile-level home + two-way link with an OPEN application.

The structured roster lives on the StudentProfile (the durable home, edited on
/profile for everyone). While a B40 application is OPEN the two copies stay in
sync (edit either side → both update); once the application is DECIDED its copy
freezes and a /profile edit no longer touches it. Also covers the /profile GET
surfaces (family fields, merit score, Google-identity email verified, pathway).
"""
import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import StudentProfile
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services import save_application_details
from apps.scholarship.family import (
    copy_family_roster, PROFILE_FAMILY_FIELDS, copy_pathway, PROFILE_PATHWAY_FIELDS,
)
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET as _TEST_JWT_SECRET, make_application, make_cohort, make_student,
)

_PATHWAY = {
    'pathway_certainty': 'sure', 'chosen_pathway': 'matric', 'pre_u_track': 'sains',
    'pre_u_institution': 'KM Melaka', 'chosen_programme': {}, 'pathways_considered': [],
    'uncertainty_reasons': [], 'uncertainty_note': '',
}

def _token(uid, email=''):
    payload = {'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'}
    if email:
        payload['email'] = email
    return jwt.encode(payload, _TEST_JWT_SECRET, algorithm='HS256')


_ROSTER = {
    'father_name': 'MURUGAN A/L SAMY', 'father_occupation': 'driver',
    'father_occupation_other': '',
    'mother_name': 'KAMALA A/P RAJU', 'mother_occupation': 'homemaker',
    'mother_occupation_other': '',
    'other_family_members': [{'role': 'brother', 'occupation': 'factory'}],
    'siblings_in_school': 2, 'siblings_in_tertiary': 0,
}
#: The /profile door (family list P1) refuses an ADDED member without a name; the service tests
#: above keep the nameless roster (the service itself does not check names).
_ROSTER_PUT = {**_ROSTER, 'other_family_members': [
    {'role': 'brother', 'occupation': 'factory', 'name': 'Sample Name A'}]}


class TestCopyRoster(TestCase):
    def test_copy_is_field_for_field(self):
        prof = make_student(supabase_user_id='cp1', **_ROSTER)
        app = make_application(
            'submitted', cohort=make_cohort(code='cp', name='B40', year=2026), student=prof)
        copy_family_roster(prof, app)
        for f in PROFILE_FAMILY_FIELDS:
            self.assertEqual(getattr(app, f), getattr(prof, f), f)


class TestStorySaveMirrorsToProfile(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    #: The stage each status under test is reached at. `rejected` is the DECIDED case whose
    #: copy freezes; the rest are live.
    _STAGE_FOR = {'profile_complete': 'profile_complete', 'shortlisted': 'shortlisted',
                  'recommended': 'recommended', 'rejected': 'rejected',
                  'submitted': 'submitted'}

    def _app(self, status):
        prof = make_student(supabase_user_id=f'{status}-{self.id()}')
        return make_application(self._STAGE_FOR[status], cohort=self.cohort,
                                student=prof), prof

    def test_open_app_story_save_mirrors_back_to_profile(self):
        app, prof = self._app('profile_complete')
        save_application_details(app, dict(_ROSTER))
        prof.refresh_from_db()
        self.assertEqual(prof.father_name, 'MURUGAN A/L SAMY')
        self.assertEqual(prof.siblings_in_school, 2)
        self.assertEqual(prof.other_family_members, [{'role': 'brother', 'occupation': 'factory'}])

    def test_decided_app_story_save_does_not_touch_profile(self):
        app, prof = self._app('recommended')          # frozen
        save_application_details(app, dict(_ROSTER))
        prof.refresh_from_db()
        self.assertEqual(prof.father_name, '')     # profile left untouched


@override_settings(SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestProfilePutMirrorsToOpenApp(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='c', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(supabase_user_id='put-1', nric='030303-05-0132')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(self.profile.supabase_user_id)}')

    def test_profile_edit_flows_into_open_app(self):
        app = make_application('shortlisted', cohort=self.cohort, student=self.profile)
        r = self.client.put('/api/v1/profile/', _ROSTER_PUT, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.father_name, 'MURUGAN A/L SAMY')
        self.assertEqual(app.siblings_in_school, 2)

    def test_profile_edit_does_not_touch_decided_app(self):
        app = make_application('rejected', cohort=self.cohort, student=self.profile,
                               father_name='OLD NAME')
        r = self.client.put('/api/v1/profile/', _ROSTER_PUT, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.father_name, 'OLD NAME')   # frozen


@override_settings(SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestProfileGetSurfaces(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _get(self, profile):
        email = 'arjun@gmail.com'
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {_token(profile.supabase_user_id, email=email)}')
        return self.client.get('/api/v1/profile/')

    def test_get_returns_family_fields(self):
        prof = make_student(supabase_user_id='g1', **_ROSTER)
        r = self._get(prof)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['father_name'], 'MURUGAN A/L SAMY')
        self.assertEqual(r.data['siblings_in_school'], 2)

    def test_contact_email_verified_when_it_is_the_google_identity(self):
        # contact_email == the authenticated Google address → verified (no false amber).
        prof = make_student(
            supabase_user_id='g2', contact_email='arjun@gmail.com',
            contact_email_verified=False)
        r = self._get(prof)
        self.assertTrue(r.data['contact_email_verified'])

    def test_contact_email_not_verified_when_different(self):
        prof = make_student(
            supabase_user_id='g3', contact_email='other@example.com',
            contact_email_verified=False)
        r = self._get(prof)
        self.assertFalse(r.data['contact_email_verified'])

    def test_merit_score_computed_from_grades(self):
        prof = make_student(
            supabase_user_id='g4',
            grades={'bm': 'A', 'eng': 'A', 'math': 'A', 'sci': 'B', 'hist': 'B'})
        r = self._get(prof)
        self.assertIsNotNone(r.data['merit_score'])
        self.assertIsInstance(r.data['merit_score'], float)

    def test_merit_score_none_without_grades(self):
        prof = make_student(supabase_user_id='g5', grades={})
        r = self._get(prof)
        self.assertIsNone(r.data['merit_score'])


@override_settings(SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestPathwayProfileLink(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='pw', name='B40', year=2026)

    def setUp(self):
        self.client = APIClient()
        self.profile = make_student(supabase_user_id='pw-1', nric='030303-05-0132')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(self.profile.supabase_user_id)}')

    def test_copy_pathway_field_for_field(self):
        prof = make_student(supabase_user_id='pw-cp', **_PATHWAY)
        app = make_application('submitted', cohort=self.cohort, student=prof)
        copy_pathway(prof, app)
        for f in PROFILE_PATHWAY_FIELDS:
            self.assertEqual(getattr(app, f), getattr(prof, f), f)

    def test_profile_pathway_edit_flows_into_open_app(self):
        app = make_application('shortlisted', cohort=self.cohort, student=self.profile)
        r = self.client.put('/api/v1/profile/', _PATHWAY, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_pathway, 'matric')
        self.assertEqual(app.pre_u_track, 'sains')
        self.assertEqual(app.pre_u_institution, 'KM Melaka')

    def test_profile_pathway_edit_does_not_touch_decided_app(self):
        app = make_application('recommended', cohort=self.cohort, student=self.profile,
                               chosen_pathway='stpm', pre_u_track='sains_sosial')
        r = self.client.put('/api/v1/profile/', _PATHWAY, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_pathway, 'stpm')        # frozen
        self.assertEqual(app.pre_u_track, 'sains_sosial')

    def test_blank_profile_pathway_never_erases_the_offer_letters_reading(self):
        """Request #7 (#119). The offer pipeline writes the pathway type, stream and school onto
        the APPLICATION; the profile is the student's own declaration and is never refreshed when
        that happens, so it stays empty for anyone who applied uncertain. A later /profile edit
        then copied those blanks straight over the letter's reading — her Form-6 stream and college
        were filled correctly on 17 July and blank again by the end of the month."""
        app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            chosen_pathway='stpm', pre_u_track='sains_sosial',
            pre_u_institution='Kolej Tingkatan Enam Sri Istana',
            chosen_programme={'course_name': 'Tingkatan Enam', 'source': 'offer_letter_confirmed'},
        )
        blank = dict(_PATHWAY, chosen_pathway='', pre_u_track='', pre_u_institution='',
                     pathway_certainty='uncertain')
        r = self.client.put('/api/v1/profile/', blank, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_pathway, 'stpm')
        self.assertEqual(app.pre_u_track, 'sains_sosial')
        self.assertEqual(app.pre_u_institution, 'Kolej Tingkatan Enam Sri Istana')
        self.assertEqual(app.pathway_certainty, 'uncertain')     # her own answer still flows

    def test_a_real_profile_edit_still_overwrites_the_application(self):
        """The dangerous direction is the opposite of the bug: a guard that freezes the record
        strands a student who is correcting it. Only a BLANK is refused."""
        app = make_application(
            'shortlisted', cohort=self.cohort, student=self.profile,
            chosen_pathway='stpm', pre_u_track='sains_sosial', pre_u_institution='SMK Lama')
        r = self.client.put('/api/v1/profile/', _PATHWAY, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_pathway, 'matric')
        self.assertEqual(app.pre_u_track, 'sains')
        self.assertEqual(app.pre_u_institution, 'KM Melaka')

    def test_a_profile_edit_after_a_type_switch_confirm_keeps_the_new_pathway(self):
        """TD-210 (#43). She declared STPM, then confirmed a PISMP offer. The confirm now refreshes
        the PROFILE too, so the /profile page — which reads the profile and PUTs its pathway back
        on any save — sends pismp, never the superseded stpm."""
        from apps.scholarship.services import confirm_pathway
        self.client.put('/api/v1/profile/', dict(
            _PATHWAY, chosen_pathway='stpm', pre_u_track='sains_sosial',
            pre_u_institution='SMK Lama'), format='json')
        app = make_application('profile_complete', cohort=self.cohort, student=self.profile,
                               chosen_pathway='stpm', pre_u_track='sains_sosial',
                               pre_u_institution='SMK Lama')
        ApplicantDocument.objects.create(
            application=app, doc_type='offer_letter', storage_path=f'{app.id}/offer/pismp',
            vision_fields={'fields': {
                'institution': 'INSTITUT PENDIDIKAN GURU KAMPUS TUANKU BAINUN',
                'programme': 'Program Ijazah Sarjana Muda Perguruan (PISMP)', 'stream': ''},
                'student_verdict': 'ok', 'authenticity': {'status': 'genuine', 'reason': 'x'}},
            vision_run_at=timezone.now())
        self.assertTrue(confirm_pathway(app))
        page = self.client.get('/api/v1/profile/').data          # what /profile shows her
        self.assertEqual(page['chosen_pathway'], 'pismp')
        edit = {f: page[f] for f in PROFILE_PATHWAY_FIELDS}
        edit['uncertainty_note'] = 'an unrelated edit'
        r = self.client.put('/api/v1/profile/', edit, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_pathway, 'pismp')
        self.assertEqual(app.pre_u_track, '')
        self.assertEqual(app.pre_u_institution, '')
        self.assertEqual(app.chosen_programme['source'], 'offer_letter_confirmed')

    def test_a_profile_save_keeps_the_institution_the_catalogue_filled(self):
        """Owner 2026-10-31, app #408. The offer upload filled her blank institution from the
        catalogue (a sole-campus course) — on the APPLICATION only, with no ``source``. Her profile
        still named the same course with no institution, and the next /profile save copied that
        over and erased it."""
        from apps.courses.models import Course, CourseInstitution, FieldTaxonomy, Institution
        from apps.scholarship.services import autofill_pathway_from_offer
        ft, _ = FieldTaxonomy.objects.get_or_create(
            key='multimedia', defaults={'name_en': 'Multimedia', 'name_ms': 'Multimedia',
                                        'name_ta': 'மல்டிமீடியா', 'image_slug': 'multimedia'})
        course = Course.objects.create(course_id='TST-USM', course='Sarjana Muda Sains',
                                       level='Ijazah Sarjana Muda', department='x', field='x',
                                       field_key=ft)
        inst = Institution.objects.create(institution_id='tst-usm', type='Universiti',
                                          institution_name='Universiti Sains Malaysia',
                                          acronym='USM', state='Pulau Pinang')
        CourseInstitution.objects.create(course=course, institution=inst)
        pick = {'course_id': 'TST-USM', 'course_name': 'Sarjana Muda Sains', 'field_key': ''}
        app = make_application('shortlisted', cohort=self.cohort, student=self.profile,
                               chosen_pathway='university', pathway_certainty='sure',
                               pre_u_track='', pre_u_institution='', chosen_programme=dict(pick))
        ApplicantDocument.objects.create(
            application=app, doc_type='offer_letter', storage_path=f'{app.id}/offer/usm',
            vision_fields={'fields': {
                'candidate_name': self.profile.name,
                'candidate_nric': self.profile.nric.replace('-', ''),
                'programme': 'SARJANA MUDA SAINS', 'institution': 'UNIVERSITI SAINS MALAYSIA'},
                'student_verdict': 'ok', 'warnings': [], 'error': ''},
            vision_run_at=timezone.now())
        autofill_pathway_from_offer(app)
        app.refresh_from_db()
        self.assertEqual(app.chosen_programme['institution'], 'Universiti Sains Malaysia')
        self.assertNotIn('source', app.chosen_programme)     # the guard below would hide the bug
        # /profile PUTs every plan field back — her own pick, still with no institution.
        r = self.client.put('/api/v1/profile/', dict(
            _PATHWAY, chosen_pathway='university', pre_u_track='', pre_u_institution='',
            chosen_programme=pick, uncertainty_note='an unrelated edit'), format='json')
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual(app.chosen_programme['institution'], 'Universiti Sains Malaysia')
        self.assertEqual(app.chosen_programme['course_id'], 'TST-USM')
        self.assertEqual(app.uncertainty_note, 'an unrelated edit')    # the rest still syncs

    def test_a_blank_profile_still_fills_a_blank_application(self):
        """Nothing to protect → the copy is unchanged (and must not start skipping fields)."""
        prof = make_student(supabase_user_id='pw-blank')
        app = make_application('submitted', cohort=self.cohort, student=prof,
                               chosen_pathway='')
        copy_pathway(prof, app)
        for f in PROFILE_PATHWAY_FIELDS:
            self.assertEqual(getattr(app, f), getattr(prof, f), f)

    def test_get_returns_pathway_fields_from_profile(self):
        prof = make_student(supabase_user_id='pw-get', **_PATHWAY)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(prof.supabase_user_id)}')
        r = self.client.get('/api/v1/profile/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data['chosen_pathway'], 'matric')
        self.assertEqual(r.data['pathway'], 'matric')        # back-compat alias
        self.assertEqual(r.data['pre_u_track'], 'sains')


@override_settings(SUPABASE_JWT_SECRET=_TEST_JWT_SECRET)
class TestIdentityVerified(TestCase):
    """The Name + IC "Verified" badges on /profile reflect the IC SCAN (name + IC No match
    the uploaded MyKad), not just the admin nric_verified lock."""
    @classmethod
    def setUpTestData(cls):
        cls.cohort = make_cohort(code='iv', name='B40', year=2026)

    def _get(self, profile):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(profile.supabase_user_id)}')
        return c.get('/api/v1/profile/')

    def _ic(self, prof, vname, vnric):
        app = make_application('shortlisted', cohort=self.cohort, student=prof)
        ApplicantDocument.objects.create(application=app, doc_type='ic',
                                         storage_path='ic/x', vision_name=vname, vision_nric=vnric)

    def test_verified_when_ic_scan_matches(self):
        prof = make_student(
            supabase_user_id='iv1', name='ANBUSELAN SENDURAJAN', nric='030303-02-5709')
        self._ic(prof, 'ANBUSELAN A/L SENDURAJAN', '030303-02-5709')   # A/L stripped → name match; NRIC match
        self.assertTrue(self._get(prof).data['identity_verified'])

    def test_not_verified_when_nric_differs(self):
        prof = make_student(
            supabase_user_id='iv2', name='ANBUSELAN SENDURAJAN', nric='030303-02-5709')
        self._ic(prof, 'ANBUSELAN A/L SENDURAJAN', '999999-99-9999')
        self.assertFalse(self._get(prof).data['identity_verified'])

    def test_not_verified_without_ic_doc(self):
        prof = make_student(
            supabase_user_id='iv3', name='ANBUSELAN SENDURAJAN', nric='030303-02-5709')
        self.assertFalse(self._get(prof).data['identity_verified'])

    def test_admin_lock_alone_verifies(self):
        prof = make_student(
            supabase_user_id='iv4', name='X', nric='030303-02-5709', nric_verified=True)
        self.assertTrue(self._get(prof).data['identity_verified'])
