"""
Tests for authentication enforcement on protected endpoints.

Covers:
- Protected endpoints return 401 without auth token
- Protected endpoints work with valid Supabase JWT
- Public endpoints remain accessible without auth
"""
import jwt
from unittest.mock import patch
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from apps.courses.models import StudentProfile

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
TEST_USER_ID = 'test-user-abc-123'


def _make_token(user_id=TEST_USER_ID, secret=TEST_JWT_SECRET):
    """Create a valid JWT token for testing."""
    return jwt.encode(
        {'sub': user_id, 'aud': 'authenticated', 'role': 'authenticated'},
        secret,
        algorithm='HS256',
    )


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestProtectedEndpointsRejectAnonymous(TestCase):
    """Protected endpoints must reject unauthenticated requests."""

    def setUp(self):
        self.client = APIClient()

    def test_saved_courses_get_rejected(self):
        response = self.client.get('/api/v1/saved-courses/')
        self.assertEqual(response.status_code, 401)

    def test_saved_courses_post_rejected(self):
        response = self.client.post(
            '/api/v1/saved-courses/',
            {'course_id': 'FAKE'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_saved_course_delete_rejected(self):
        response = self.client.delete('/api/v1/saved-courses/FAKE/')
        self.assertEqual(response.status_code, 401)

    def test_profile_get_rejected(self):
        response = self.client.get('/api/v1/profile/')
        self.assertEqual(response.status_code, 401)

    def test_profile_put_rejected(self):
        response = self.client.put(
            '/api/v1/profile/',
            {'gender': 'Lelaki'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_profile_sync_rejected(self):
        response = self.client.post(
            '/api/v1/profile/sync/',
            {'name': 'Test'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestProtectedEndpointsAcceptAuth(TestCase):
    """Protected endpoints must accept requests with valid Supabase JWT."""

    def setUp(self):
        self.client = APIClient()
        # Patch both jwt.get_unverified_header (called first to detect algorithm)
        # and jwt.decode (called second to verify token) in the middleware.
        self._header_patcher = patch(
            'halatuju.middleware.supabase_auth.jwt.get_unverified_header',
            return_value={'alg': 'HS256'},
        )
        self._decode_patcher = patch(
            'halatuju.middleware.supabase_auth.jwt.decode',
            return_value={
                'sub': TEST_USER_ID,
                'aud': 'authenticated',
                'role': 'authenticated',
            },
        )
        self._header_patcher.start()
        self._decode_patcher.start()
        self.client.credentials(HTTP_AUTHORIZATION='Bearer fake-but-patched')

    def tearDown(self):
        self._decode_patcher.stop()
        self._header_patcher.stop()

    def test_saved_courses_get_accepted(self):
        # Profile with NRIC needed to pass NricGateMiddleware
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234',
        )
        response = self.client.get('/api/v1/saved-courses/')
        self.assertEqual(response.status_code, 200)

    def test_profile_get_accepted(self):
        response = self.client.get('/api/v1/profile/')
        self.assertEqual(response.status_code, 200)

    def test_profile_put_accepted(self):
        # Profile must exist — protected views use .get() not get_or_create
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234',
        )
        response = self.client.put(
            '/api/v1/profile/',
            {'gender': 'Lelaki'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)

    def test_profile_sync_creates_profile(self):
        # User must have NRIC to pass NricGateMiddleware (sync not whitelisted)
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234',
        )
        response = self.client.post(
            '/api/v1/profile/sync/',
            {
                'name': 'Siti Aminah',
                'school': 'SMK Damansara Jaya',
                'grades': {'bm': 'A', 'eng': 'B+'},
                'gender': 'Perempuan',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['created'])  # Profile already exists from NRIC claim
        # Verify data persisted
        get_resp = self.client.get('/api/v1/profile/')
        self.assertEqual(get_resp.data['name'], 'SITI AMINAH')   # CAPS-normalised on save
        self.assertEqual(get_resp.data['school'], 'SMK Damansara Jaya')
        self.assertEqual(get_resp.data['grades'], {'bm': 'A', 'eng': 'B+'})

    def test_profile_sync_does_not_overwrite_existing_name(self):
        # Seed-only name: the browser sync pre-fills the name from the Google sign-in
        # handle, so it must NOT overwrite a name already on file (the real legal name
        # is set deliberately at apply submit). Other fields still sync normally.
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234',
            name='DEVIKA A/P SUNDRAM', school='Original School',
        )
        response = self.client.post(
            '/api/v1/profile/sync/',
            {'name': 'Devika 1204', 'school': 'New School'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        get_resp = self.client.get('/api/v1/profile/')
        self.assertEqual(get_resp.data['name'], 'DEVIKA A/P SUNDRAM')  # NOT clobbered
        self.assertEqual(get_resp.data['school'], 'New School')          # other fields still sync

    def test_profile_sync_seeds_blank_name(self):
        # A profile with no name yet → the sync MAY seed it (seed-only, not overwrite).
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234', name='',
        )
        response = self.client.post(
            '/api/v1/profile/sync/', {'name': 'Seeded Name'}, format='json')
        self.assertEqual(response.status_code, 200)
        get_resp = self.client.get('/api/v1/profile/')
        self.assertEqual(get_resp.data['name'], 'SEEDED NAME')   # CAPS-normalised on save

    def test_profile_put_accepts_name_school(self):
        # Create profile with NRIC
        StudentProfile.objects.create(
            supabase_user_id=TEST_USER_ID, nric='030303-01-1234',
            name='Test',
        )
        # Update via PUT
        response = self.client.put(
            '/api/v1/profile/',
            {'name': 'New Name', 'school': 'New School'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        get_resp = self.client.get('/api/v1/profile/')
        self.assertEqual(get_resp.data['name'], 'NEW NAME')   # CAPS-normalised on save
        self.assertEqual(get_resp.data['school'], 'New School')


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestPublicEndpointsRemainOpen(TestCase):
    """Public endpoints must NOT require authentication."""

    def setUp(self):
        self.client = APIClient()

    def test_eligibility_no_auth_required(self):
        response = self.client.post(
            '/api/v1/eligibility/check/',
            {'grades': {'bm': 'A'}, 'gender': 'male'},
            format='json',
        )
        self.assertNotIn(response.status_code, [401, 403])

    def test_courses_no_auth_required(self):
        response = self.client.get('/api/v1/courses/')
        self.assertEqual(response.status_code, 200)

    def test_institutions_no_auth_required(self):
        response = self.client.get('/api/v1/institutions/')
        self.assertEqual(response.status_code, 200)


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestUnknownKidTokenIsAnonymous(TestCase):
    """An ES256 token whose key ID the JWKS does not know is an invalid token, not a 500."""

    def test_unknown_kid_is_rejected_as_unauthenticated(self):
        # Unsigned-looking token with header {"alg":"ES256","typ":"JWT","kid":"made-up-kid"}
        token = (
            'eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6Im1hZGUtdXAta2lkIn0'
            '.eyJzdWIiOiJ4In0.c2ln'
        )

        class FakeClient:
            def get_signing_key_from_jwt(self, _token):
                raise jwt.PyJWKClientError('Unable to find a signing key that matches: "made-up-kid"')

        client = APIClient()
        with patch('halatuju.middleware.supabase_auth._get_jwks_client', return_value=FakeClient()):
            response = client.get(
                '/api/v1/profile/', HTTP_AUTHORIZATION=f'Bearer {token}',
            )
        self.assertEqual(response.status_code, 401)


# TD-1291: a JWKS key-fetch failure is "we could not check", never "no" and never "yes".
_ES256_TOKEN = (
    'eyJhbGciOiJFUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6Im1hZGUtdXAta2lkIn0'
    '.eyJzdWIiOiJ4In0.c2ln'
)


class _FetchFailsClient:
    def get_signing_key_from_jwt(self, _token):
        raise jwt.PyJWKClientConnectionError('Fail to fetch data from the url, err: "timed out"')


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestJwksFetchFailureIsRetryable(TestCase):
    """TD-1291: when the sign-in keys cannot be fetched a login door answers 503, not 401."""

    def _get(self, path, client_obj=None):
        with patch('halatuju.middleware.supabase_auth._get_jwks_client',
                   return_value=client_obj or _FetchFailsClient()):
            return APIClient().get(path, HTTP_AUTHORIZATION=f'Bearer {_ES256_TOKEN}')

    def test_protected_student_door_answers_503(self):
        response = self._get('/api/v1/profile/')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['detail'].code, 'auth_unavailable')
        self.assertIn('Please try again', response.json()['detail'])

    def test_admin_role_answers_503_not_a_clear_no(self):
        # The TD's case: a renewal's role check must not read as a 401 "no".
        response = self._get('/api/v1/admin/role/')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('is_admin', response.json())

    def test_real_client_timeout_answers_503(self):
        # The real PyJWKClient, its network call timing out: proves the exception type mapping.
        from jwt import PyJWKClient
        real = PyJWKClient('https://jwks.example.invalid/auth/v1/.well-known/jwks.json')
        with patch('urllib.request.OpenerDirector.open', side_effect=TimeoutError('timed out')):
            response = self._get('/api/v1/profile/', client_obj=real)
        self.assertEqual(response.status_code, 503)

    def test_unknown_kid_still_401(self):
        class UnknownKid:
            def get_signing_key_from_jwt(self, _token):
                raise jwt.PyJWKClientError('Unable to find a signing key that matches: "made-up-kid"')
        self.assertEqual(self._get('/api/v1/profile/', client_obj=UnknownKid()).status_code, 401)

    def test_public_door_stays_open_and_anonymous(self):
        self.assertEqual(self._get('/api/v1/courses/').status_code, 200)

    def test_no_token_still_401(self):
        self.assertEqual(APIClient().get('/api/v1/profile/').status_code, 401)


class TestJwksFetchFailureMiddleware(TestCase):
    """TD-1291: the middleware never accepts the unverified token; it only flags it."""

    def _run(self, client_obj):
        from django.test import RequestFactory
        from halatuju.middleware.supabase_auth import SupabaseAuthMiddleware
        seen = {}

        def view(req):
            seen.update(user_id=req.user_id, auth_sub=req.auth_sub, claims=req.auth_claims,
                        unavailable=req.auth_unavailable)
            return None
        request = RequestFactory().get('/', HTTP_AUTHORIZATION=f'Bearer {_ES256_TOKEN}')
        with patch('halatuju.middleware.supabase_auth._get_jwks_client', return_value=client_obj):
            SupabaseAuthMiddleware(view)(request)
        return seen

    def test_fetch_failure_flags_and_stays_anonymous(self):
        seen = self._run(_FetchFailsClient())
        self.assertEqual(seen, {'user_id': None, 'auth_sub': None, 'claims': None, 'unavailable': True})

    def test_good_hs256_token_is_not_flagged(self):
        from django.test import RequestFactory
        from halatuju.middleware.supabase_auth import SupabaseAuthMiddleware
        seen = {}
        request = RequestFactory().get('/', HTTP_AUTHORIZATION=f'Bearer {_make_token()}')
        with self.settings(SUPABASE_JWT_SECRET=TEST_JWT_SECRET):
            SupabaseAuthMiddleware(lambda r: seen.update(u=r.user_id, f=r.auth_unavailable))(request)
        self.assertEqual(seen, {'u': TEST_USER_ID, 'f': False})

    def test_require_auth_answers_503_on_fetch_failure(self):
        from django.test import RequestFactory
        from halatuju.middleware.supabase_auth import require_auth
        request = RequestFactory().get('/')
        request.user_id = None
        request.auth_unavailable = True
        response = require_auth(lambda r: None)(request)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response['Retry-After'], '5')   # TD-1441
        request.auth_unavailable = False
        self.assertEqual(require_auth(lambda r: None)(request).status_code, 401)

    def test_jwks_client_has_a_short_timeout(self):
        from halatuju.middleware import supabase_auth
        with patch.object(supabase_auth, '_jwks_client', None), \
                self.settings(SUPABASE_URL='https://x.supabase.co'):
            client = supabase_auth._get_jwks_client()
        self.assertEqual(client.timeout, supabase_auth.JWKS_FETCH_TIMEOUT)
        self.assertLess(supabase_auth.JWKS_FETCH_TIMEOUT, 30)


# TD-1441: the REAL key client, its HTTPS answer faked at urllib's lowest level (no network).
_JWKS_URL = 'https://jwks.example.invalid/auth/v1/.well-known/jwks.json'
_RESET = object()


def _ec_key():
    from cryptography.hazmat.primitives.asymmetric import ec
    return ec.generate_private_key(ec.SECP256R1())


_EC_KEY = _ec_key()


def _jwk(kid, use='sig'):
    from jwt.algorithms import ECAlgorithm
    jwk = ECAlgorithm.to_jwk(_EC_KEY.public_key(), as_dict=True)
    jwk.update(kid=kid, use=use, alg='ES256')
    return jwk


def _es256_token(kid='good-kid', key=None):
    return jwt.encode({'sub': TEST_USER_ID, 'aud': 'authenticated', 'role': 'authenticated'},
                      key or _EC_KEY, algorithm='ES256', headers={'kid': kid})


def _endpoint(*answers):
    """Patch urllib's HTTPS handler: each key fetch takes the next (status, body) answer."""
    import email.message
    import io
    import json
    import urllib.response
    queue, calls = list(answers), []

    class ResetBody(io.RawIOBase):
        def readable(self):
            return True

        def readinto(self, _buffer):
            raise ConnectionResetError(104, 'Connection reset by peer')

    def https_open(_handler, req):
        code, body = queue.pop(0)
        calls.append(code)
        if body is _RESET:
            fp = ResetBody()
        else:
            fp = io.BytesIO(body if isinstance(body, bytes) else json.dumps(body).encode())
        response = urllib.response.addinfourl(fp, email.message.Message(), req.get_full_url(), code)
        response.msg = 'OK' if code == 200 else 'Service Unavailable'
        return response
    return patch('urllib.request.HTTPSHandler.https_open', https_open), calls


def _key_client(**kwargs):
    from halatuju.middleware.supabase_auth import _SignInKeyClient
    return _SignInKeyClient(_JWKS_URL, **kwargs)


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestBrokenKeyEndpointIsAnOutage(TestCase):
    """TD-1441: every broken key-endpoint answer is a retryable 503; a bad token stays 401."""

    def _get(self, token, *answers, **client_kwargs):
        endpoint, calls = _endpoint(*answers)
        with endpoint, patch('halatuju.middleware.supabase_auth._get_jwks_client',
                             return_value=_key_client(**client_kwargs)):
            response = APIClient().get('/api/v1/profile/', HTTP_AUTHORIZATION=f'Bearer {token}')
        return response, calls

    def test_http_5xx_answers_503_with_retry_after(self):
        response, _ = self._get(_es256_token(), (503, b'upstream down'))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['detail'].code, 'auth_unavailable')
        self.assertEqual(response['Retry-After'], '5')

    def test_non_json_200_answers_503(self):
        response, _ = self._get(_es256_token(), (200, b'<html>gateway</html>'))
        self.assertEqual(response.status_code, 503)

    def test_connection_reset_while_reading_answers_503(self):
        response, _ = self._get(_es256_token(), (200, _RESET))
        self.assertEqual(response.status_code, 503)

    def test_empty_key_set_answers_503(self):
        self.assertEqual(self._get(_es256_token(), (200, {'keys': []}))[0].status_code, 503)

    def test_body_not_an_object_answers_503(self):
        self.assertEqual(self._get(_es256_token(), (200, [1, 2]))[0].status_code, 503)

    def test_no_signing_key_in_set_answers_503(self):
        response, _ = self._get(_es256_token(), (200, {'keys': [_jwk('good-kid', use='enc')]}))
        self.assertEqual(response.status_code, 503)

    def test_unknown_kid_whose_refetch_fails_answers_503(self):
        response, calls = self._get(_es256_token('new-kid'), (200, {'keys': [_jwk('good-kid')]}),
                                    (503, b''), cooldown_duration=0)
        self.assertEqual(calls, [200, 503])
        self.assertEqual(response.status_code, 503)

    def test_unknown_kid_whose_refetch_succeeds_answers_401(self):
        good_set = {'keys': [_jwk('good-kid')]}
        response, calls = self._get(_es256_token('new-kid'), (200, good_set), (200, good_set),
                                    cooldown_duration=0)
        self.assertEqual(calls, [200, 200])
        self.assertEqual(response.status_code, 401)

    def test_unknown_kid_in_cooldown_answers_401_without_refetch(self):
        response, calls = self._get(_es256_token('new-kid'), (200, {'keys': [_jwk('good-kid')]}))
        self.assertEqual(calls, [200])
        self.assertEqual(response.status_code, 401)

    def test_bad_signature_answers_401(self):
        response, _ = self._get(_es256_token(key=_ec_key()), (200, {'keys': [_jwk('good-kid')]}))
        self.assertEqual(response.status_code, 401)

    def test_malformed_token_answers_401_even_when_the_endpoint_is_down(self):
        # Good header (with a kid), payload that is not JSON: the token's own decode raises a
        # ValueError inside PyJWT, before any key fetch. It must stay 401, never 503 or 500.
        import base64
        payload = base64.urlsafe_b64encode(b'not json').rstrip(b'=').decode()
        token = _es256_token().split('.')[0] + f'.{payload}.c2ln'
        response, calls = self._get(token, (503, b''))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(calls, [])

    def test_garbage_token_answers_401(self):
        self.assertEqual(self._get('not.a-token', (503, b''))[0].status_code, 401)


class TestRealKeyClientMiddleware(TestCase):
    """TD-1441: the wrapper never loosens verification, and still accepts a good token."""

    def _run(self, token, *answers):
        from django.test import RequestFactory
        from halatuju.middleware.supabase_auth import SupabaseAuthMiddleware
        seen = {}
        endpoint, _ = _endpoint(*answers)
        request = RequestFactory().get('/', HTTP_AUTHORIZATION=f'Bearer {token}')
        with endpoint, patch('halatuju.middleware.supabase_auth._get_jwks_client',
                             return_value=_key_client()):
            SupabaseAuthMiddleware(lambda r: seen.update(
                u=r.user_id, c=r.auth_claims is not None, f=r.auth_unavailable))(request)
        return seen

    def test_good_es256_token_is_accepted(self):
        seen = self._run(_es256_token(), (200, {'keys': [_jwk('good-kid')]}))
        self.assertEqual(seen, {'u': TEST_USER_ID, 'c': True, 'f': False})

    def test_broken_answer_never_accepts_the_token(self):
        seen = self._run(_es256_token(), (200, b'not json'))
        self.assertEqual(seen, {'u': None, 'c': False, 'f': True})

    def test_production_client_is_the_wrapper(self):
        from halatuju.middleware import supabase_auth
        with patch.object(supabase_auth, '_jwks_client', None), \
                self.settings(SUPABASE_URL='https://x.supabase.co'):
            self.assertIsInstance(supabase_auth._get_jwks_client(), supabase_auth._SignInKeyClient)


def _rsa_token(kid='good-kid', alg='RS256'):
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode({'sub': TEST_USER_ID, 'aud': 'authenticated', 'role': 'authenticated'},
                      key, algorithm=alg, headers={'kid': kid})


@override_settings(ROOT_URLCONF='halatuju.urls')
class TestCraftedAlgTokenIsRefused(TestCase):
    """TD-1455: a token whose alg does not match its key is a 401, never a 500 and never accepted."""

    _GOOD_SET = {'keys': [_jwk('good-kid')]}

    def _get(self, token, *answers):
        return TestBrokenKeyEndpointIsAnOutage._get(self, token, *answers)

    def test_rs256_header_with_the_ec_kid_answers_401(self):
        response, _ = self._get(_rsa_token(), (200, self._GOOD_SET))
        self.assertEqual(response.status_code, 401)

    def test_other_asymmetric_alg_with_the_ec_kid_answers_401(self):
        response, _ = self._get(_rsa_token(alg='PS256'), (200, self._GOOD_SET))
        self.assertEqual(response.status_code, 401)

    def test_alg_mismatch_never_accepts_the_token(self):
        seen = TestRealKeyClientMiddleware._run(self, _rsa_token(), (200, self._GOOD_SET))
        self.assertEqual(seen, {'u': None, 'c': False, 'f': False})

    def test_real_es256_token_still_accepted(self):
        seen = TestRealKeyClientMiddleware._run(self, _es256_token(), (200, self._GOOD_SET))
        self.assertEqual(seen, {'u': TEST_USER_ID, 'c': True, 'f': False})

    def test_unknown_kid_still_401(self):
        response, _ = self._get(_es256_token('made-up-kid'), (200, self._GOOD_SET))
        self.assertEqual(response.status_code, 401)

    def test_key_endpoint_faults_answer_503(self):
        # An oct key with no "k" (KeyError), an alg that is a list (TypeError) and deeply nested
        # JSON (RecursionError) are broken key-endpoint answers: a retryable 503, never a 500.
        for body in ({'keys': [{'kty': 'oct', 'kid': 'good-kid'}]},
                     {'keys': [{'kty': 'EC', 'alg': ['ES256'], 'kid': 'good-kid'}]},
                     b'[' * 100000 + b']' * 100000):
            with self.subTest(body=str(body)[:40]):
                self.assertEqual(self._get(_es256_token(), (200, body))[0].status_code, 503)

    def test_unusable_answer_log_line_is_capped(self):
        from halatuju.middleware.supabase_auth import _brief_error
        line = _brief_error(ValueError('x' * 10000))
        self.assertTrue(line.startswith('ValueError: '))
        self.assertLessEqual(len(line), 260)
