"""Family list P2, review round 2 (fix 3): production cannot start while ``FAMILY_EARNERS_LIVE_AT`` is
still the placeholder (``family_asks.refuse_placeholder_in_production``, called from
``ScholarshipConfig.ready()``).

Production is the production settings module AND a managed database (``DATABASE_URL`` that is not
SQLite, or ``DB_HOST``), never ``not DEBUG``. Tests, local dev, CI and the image build's throw-away
SQLite URL are not production. No real secrets: the values below are made up."""
import inspect
from datetime import datetime, timezone as _tz

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from apps.scholarship import family_asks
from apps.scholarship.apps import ScholarshipConfig
from apps.scholarship.family_asks import FAMILY_EARNERS_LIVE_AT_PLACEHOLDER, refuse_placeholder_in_production

_PROD = 'halatuju.settings.production'
_DEV = 'halatuju.settings.development'
_MANAGED_URL = 'postgres://made-up-user:made-up-pass@db.example.invalid:5432/postgres'


def _guard(environ, module, live_at=FAMILY_EARNERS_LIVE_AT_PLACEHOLDER):
    return refuse_placeholder_in_production(environ=environ, settings_module=module, live_at=live_at)


class TestTheGoLiveDateGuard(SimpleTestCase):
    def test_production_with_the_placeholder_refuses_to_start(self):
        for label, environ in (('database url', {'DATABASE_URL': _MANAGED_URL}),
                               ('db host', {'DB_HOST': 'db.example.invalid', 'DB_PASSWORD': 'made-up-pass'})):
            with self.subTest(production=label):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    _guard(environ, _PROD)
                text = str(caught.exception)
                self.assertIn('FAMILY_EARNERS_LIVE_AT', text)
                self.assertIn('docs/deployment.md', text)
                self.assertIn('step 0', text)
                for secret in ('made-up-pass', 'made-up-user', 'example.invalid'):
                    self.assertNotIn(secret, text)

    def test_production_with_a_real_date_starts(self):
        for label, live_at in (('another day', datetime(2026, 12, 9, 15, 59, 59, tzinfo=_tz.utc)),
                               ('the same moment, written anew', datetime(2026, 12, 7, 15, 59, 59, tzinfo=_tz.utc))):
            with self.subTest(date=label):
                self.assertIsNone(_guard({'DATABASE_URL': _MANAGED_URL}, _PROD, live_at))

    def test_not_production_with_the_placeholder_is_silent(self):
        rows = (
            ('local dev on a managed database', {'DATABASE_URL': _MANAGED_URL}, _DEV),
            ('the image build (production settings, throw-away SQLite)',
             {'DATABASE_URL': 'sqlite:///tmp/db.sqlite3'}, _PROD),
            ('CI (production settings, no database)', {}, _PROD),
            ('tests (development settings, no database)', {}, _DEV),
        )
        for label, environ, module in rows:
            with self.subTest(case=label):
                self.assertIsNone(_guard(environ, module))

    def test_the_test_run_itself_is_not_production(self):
        """The default reads the live settings module (development here) and the module value."""
        self.assertIsNone(refuse_placeholder_in_production(environ={'DATABASE_URL': _MANAGED_URL}))
        self.assertIsNone(refuse_placeholder_in_production(
            environ={'DATABASE_URL': _MANAGED_URL}, live_at=FAMILY_EARNERS_LIVE_AT_PLACEHOLDER))

    def test_ready_calls_the_guard(self):
        self.assertIn('refuse_placeholder_in_production()', inspect.getsource(ScholarshipConfig.ready))
        self.assertTrue(callable(family_asks.refuse_placeholder_in_production))
