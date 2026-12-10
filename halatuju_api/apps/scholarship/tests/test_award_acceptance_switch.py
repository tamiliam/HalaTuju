"""TD-NEW award-decline-after-paid-unguarded: the AWARD_ACCEPTANCE_ENABLED switch is enforced on the server.

While the switch is off (its default, and live), the student's award ACCEPT and DECLINE are both
refused: by the award POST (403, ``award_acceptance_disabled`` in ``error`` and ``code``, the shape of
the award views' other switched-off refusals, ``bursary_disabled``) and again inside
``respond_to_award`` (``SponsorshipError('award_acceptance_disabled')``), so no caller can get round
it. A refusal writes nothing: the sponsorship row, the case status, the pool, the sponsor's balance,
the consents and the mail outbox are all as they were. With the switch on, accept and decline work as
before. The suite runs with the switch ON (``conftest._award_acceptance_on``); these tests turn it off.
The guard ``test_award_acceptance_live_default_is_off`` proves the REAL default (``settings/base.py``,
read with the env var removed) is OFF, so the suite's fixture can never hide a flipped default.

Synthetic data only (helpers from ``test_sponsorship``).
"""
import ast
import importlib.util
import os
from decimal import Decimal
from pathlib import Path

from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.scholarship import pool
from apps.scholarship import sponsorship as svc
from apps.scholarship.models import Consent, Donation, ScholarshipCohort, Sponsorship
from apps.scholarship.tests.test_sponsorship import (
    TEST_JWT_SECRET, _fundable_app, _gift, _sponsor, _token,
)

URL = '/api/v1/scholarship/award/'
CODE = 'award_acceptance_disabled'


class _OfferedAward(TestCase):
    """One case with an open ('offered') sponsorship, funded by a sponsor with exactly the award."""

    @classmethod
    def setUpTestData(cls):
        cls.cohort = ScholarshipCohort.objects.create(code='c', name='B40', year=2026, programme=_gift())

    def setUp(self):
        self.sponsor = _sponsor()
        Donation.objects.create(sponsor=self.sponsor, amount=Decimal('3000'), programme=_gift())
        self.app = _fundable_app(self.cohort)
        self.sp = svc.fund_student(self.sponsor, self.app)
        self.app.refresh_from_db()
        mail.outbox = []
        self.before = self._snapshot()

    def _snapshot(self):
        sp = Sponsorship.objects.get(pk=self.sp.pk)
        app = type(self.app).objects.get(pk=self.app.pk)
        return {
            'sp_status': sp.status, 'sp_decided_at': sp.decided_at, 'sp_updated_at': sp.updated_at,
            'sp_consent': sp.consent_id, 'sp_accept_deadline': sp.accept_deadline,
            'app_status': app.status, 'app_award_due_at': app.award_due_at,
            'in_pool': pool.is_pool_eligible(app),
            'balance': svc.sponsor_balance(self.sponsor, _gift()),
            'sponsorships': Sponsorship.objects.count(),
            'consents': Consent.objects.filter(application=app).count(),
        }

    def assert_nothing_written(self):
        self.assertEqual(self._snapshot(), self.before)
        self.assertEqual(mail.outbox, [])


@override_settings(AWARD_ACCEPTANCE_ENABLED=False)
class TestRespondToAwardRefusedWhileOff(_OfferedAward):
    def test_the_offer_is_open_before_the_call(self):
        self.assertEqual(self.before['sp_status'], 'offered')
        self.assertEqual(self.before['app_status'], 'awarded')
        self.assertFalse(self.before['in_pool'])

    def test_accept_is_refused_and_writes_nothing(self):
        with self.assertRaises(svc.SponsorshipError) as e:
            svc.respond_to_award(self.app, action='accept')
        self.assertEqual(e.exception.code, CODE)
        self.assert_nothing_written()

    def test_decline_is_refused_and_writes_nothing(self):
        with self.assertRaises(svc.SponsorshipError) as e:
            svc.respond_to_award(self.app, action='decline')
        self.assertEqual(e.exception.code, CODE)
        self.assert_nothing_written()


@override_settings(AWARD_ACCEPTANCE_ENABLED=False, ROOT_URLCONF='halatuju.urls',
                   SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestAwardPostRefusedWhileOff(_OfferedAward):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        uid = self.app.profile.supabase_user_id
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid, "x@x.com")}')

    def _post(self, action):
        return self.client.post(URL, {'action': action}, format='json')

    def test_accept_is_refused_and_writes_nothing(self):
        r = self._post('accept')
        self.assertEqual(r.status_code, 403, r.content)
        self.assertEqual(r.json(), {'error': CODE, 'code': CODE})
        self.assert_nothing_written()

    def test_decline_is_refused_and_writes_nothing(self):
        r = self._post('decline')
        self.assertEqual(r.status_code, 403, r.content)
        self.assertEqual(r.json(), {'error': CODE, 'code': CODE})
        self.assert_nothing_written()

    def test_the_service_refusal_gives_the_same_answer(self):
        """A switch turned off between the view's check and the service: the same 403, nothing written."""
        from unittest import mock
        with mock.patch('apps.scholarship.sponsorship.acceptance.award_acceptance_enabled',
                        side_effect=[True, False]):
            r = self._post('decline')
        self.assertEqual(r.status_code, 403, r.content)
        self.assertEqual(r.json(), {'error': CODE, 'code': CODE})
        self.assert_nothing_written()

    def test_the_award_screen_still_reads(self):
        r = self.client.get(URL)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIs(r.json()['acceptance_enabled'], False)
        self.assertIsNotNone(r.json()['offer'])


@override_settings(AWARD_ACCEPTANCE_ENABLED=True, AWARD_COOLOFF_DAYS=0, ROOT_URLCONF='halatuju.urls',
                   SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestSwitchOnUnchanged(_OfferedAward):
    def setUp(self):
        super().setUp()
        self.client = APIClient()
        uid = self.app.profile.supabase_user_id
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid, "x@x.com")}')

    def test_accept_via_the_api(self):
        r = self.client.post(URL, {'action': 'accept'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['status'], 'active')
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'active')

    def test_decline_via_the_api(self):
        r = self.client.post(URL, {'action': 'decline'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['status'], 'lapsed')
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, 'recommended')
        self.assertEqual(svc.sponsor_balance(self.sponsor, _gift()), Decimal('3000'))

    def test_direct_accept_and_decline(self):
        sp = svc.respond_to_award(self.app, action='accept')
        self.assertEqual(sp.status, 'active')
        other = _fundable_app(self.cohort, suffix='2')
        sponsor2 = _sponsor(uid='spon-2')
        Donation.objects.create(sponsor=sponsor2, amount=Decimal('3000'), programme=_gift())
        svc.fund_student(sponsor2, other)
        self.assertEqual(svc.respond_to_award(other, action='decline').status, 'lapsed')


# --- The live default is OFF (lead ruling: the suite's session fixture turns it ON, so prove the real one) ---

SETTINGS_DIR = Path(__file__).resolve().parents[3] / 'halatuju' / 'settings'
SWITCH = 'AWARD_ACCEPTANCE_ENABLED'


def _names_in(target):
    """Every plain name a (possibly tuple or list) assignment target binds."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [n for elt in target.elts for n in _names_in(elt)]
    return []


def _assigns_switch(path):
    """True when one settings file assigns ``AWARD_ACCEPTANCE_ENABLED`` anywhere.

    It walks the whole file (inside ``if``/``try``/``with`` blocks too) and counts plain, typed and
    augmented assignments, plus any mention of the name as a string (``globals()['...']``, setattr)."""
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(SWITCH in _names_in(t) for t in node.targets):
            return True
        if isinstance(node, (ast.AnnAssign, ast.AugAssign)) and SWITCH in _names_in(node.target):
            return True
        if isinstance(node, ast.Constant) and node.value == SWITCH:
            return True
    return False


def test_award_acceptance_live_default_is_off(monkeypatch):
    """The guard: ``settings/base.py`` itself, loaded fresh with the env var REMOVED, sets the switch False.

    It reads a fresh copy of base.py (a throwaway module, never ``django.conf.settings``, where the
    suite's fixture turns the switch on), with ``AWARD_ACCEPTANCE_ENABLED`` deleted from this process's
    env, so a machine that sets it can neither pass nor fail this test. Fails if anyone flips the
    default to on (``'1'`` as the fallback, ``= True``, or a truthy list that accepts the empty string)."""
    monkeypatch.delenv(SWITCH, raising=False)
    spec = importlib.util.spec_from_file_location('_award_default_probe_base', SETTINGS_DIR / 'base.py')
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    assert fresh.AWARD_ACCEPTANCE_ENABLED is False
    # Every other settings layer takes base.py's value unchanged: none may set the switch itself.
    assert _assigns_switch(SETTINGS_DIR / 'base.py')
    others = sorted(p for p in SETTINGS_DIR.glob('*.py') if p.name != 'base.py')
    assert others, 'no other settings files found; the path is wrong'
    for path in others:
        assert not _assigns_switch(path), f'settings/{path.name} sets {SWITCH}'


def test_suite_fixture_saw_the_switch_off(_award_acceptance_on):
    """The value the settings held before ``conftest._award_acceptance_on`` turned the switch on.

    It is the real loaded setting, so it follows this machine's env. With no truthy env value (the
    live default, and every CI and dev run) it must be False. If a machine sets the env var on, the
    loaded value must be exactly that env's True: the test still runs and still asserts, and the source
    guard above stays the proof of the default. No skip (test_code_standards forbids skip markers)."""
    env_on = os.environ.get(SWITCH, '').lower() in ('1', 'true', 'yes')
    assert _award_acceptance_on is env_on
