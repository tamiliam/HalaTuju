"""Family list P2, review round 2 (fix 3): production cannot start while ``FAMILY_EARNERS_LIVE_AT`` is
still the placeholder (``family_asks.refuse_placeholder_in_production``, called from
``ScholarshipConfig.ready()``).

Production is the production settings module AND a managed database (``DATABASE_URL`` that is not
SQLite, or ``DB_HOST``), never ``not DEBUG``. Tests, local dev, CI and the image build's throw-away
SQLite URL are not production. No real secrets: the values below are made up."""
import ast
import inspect
from datetime import datetime, timezone as _tz
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from apps.scholarship import family_asks
from apps.scholarship.apps import ScholarshipConfig
from apps.scholarship.family_asks import (
    FAMILY_EARNERS_LIVE_AT_PLACEHOLDER, FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER,
    refuse_placeholder_in_production)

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


def _as_written(name):
    """The value ``family_asks`` assigns to ``name`` in its source (the suite pins the module values,
    so the source is the only place the real ones can be read)."""
    tree = ast.parse(inspect.getsource(family_asks))
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name):
            value = node.value
            if isinstance(value, ast.Name):                       # still a placeholder
                return {'FAMILY_EARNERS_LIVE_AT_PLACEHOLDER': FAMILY_EARNERS_LIVE_AT_PLACEHOLDER,
                        'FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER': FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER
                        }[value.id]
            # A literal datetime(y, m, d, ...[, tzinfo=_tz.utc]) written at deploy step 0.
            assert isinstance(value, ast.Call) and getattr(value.func, 'id', '') == 'datetime', name
            assert [ast.unparse(k.value) for k in value.keywords] == ['_tz.utc'], name   # UTC, as written
            return datetime(*[ast.literal_eval(a) for a in value.args], tzinfo=_tz.utc)
    raise AssertionError(f'family_asks assigns no {name}')


class TestTheOldTicksCutOffGuard(SimpleTestCase):
    """Owner ruling "old b" (8 Dec 2026): production cannot start while ``FAMILY_TICKS_KEPT_BEFORE``
    is still its placeholder either."""
    _LIVE = datetime(2026, 12, 9, 15, 59, 59, tzinfo=_tz.utc)

    def _guard(self, environ, module, kept_before=FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER):
        return refuse_placeholder_in_production(environ=environ, settings_module=module,
                                                live_at=self._LIVE, kept_before=kept_before)

    def test_production_with_the_placeholder_refuses_to_start(self):
        for label, environ in (('database url', {'DATABASE_URL': _MANAGED_URL}),
                               ('db host', {'DB_HOST': 'db.example.invalid', 'DB_PASSWORD': 'made-up-pass'})):
            with self.subTest(production=label):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    self._guard(environ, _PROD)
                text = str(caught.exception)
                for part in ('FAMILY_TICKS_KEPT_BEFORE', 'release is cut', 'never the end of the day',
                             'docs/deployment.md', 'step 0'):
                    self.assertIn(part, text)
                for secret in ('made-up-pass', 'made-up-user', 'example.invalid'):
                    self.assertNotIn(secret, text)

    def test_production_with_a_real_cut_off_starts(self):
        for label, kept in (('the cut moment', datetime(2026, 12, 9, 3, 30, 0, tzinfo=_tz.utc)),
                            ('the same moment, written anew', datetime(2026, 12, 7, 0, 0, 0, tzinfo=_tz.utc))):
            with self.subTest(date=label):
                self.assertIsNone(self._guard({'DATABASE_URL': _MANAGED_URL}, _PROD, kept))

    def test_not_production_with_the_placeholder_is_silent(self):
        for environ, module in (({'DATABASE_URL': _MANAGED_URL}, _DEV),
                                ({'DATABASE_URL': 'sqlite:///tmp/db.sqlite3'}, _PROD), ({}, _PROD)):
            with self.subTest(module=module, environ=sorted(environ)):
                self.assertIsNone(self._guard(environ, module))

    def test_the_go_live_placeholder_is_still_checked_first(self):
        with self.assertRaises(ImproperlyConfigured) as caught:
            refuse_placeholder_in_production(environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_PROD,
                                             live_at=FAMILY_EARNERS_LIVE_AT_PLACEHOLDER,
                                             kept_before=FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER)
        self.assertIn('FAMILY_EARNERS_LIVE_AT', str(caught.exception))

    def test_the_cut_off_is_not_later_than_go_live(self):
        """A pin: as written in the source (placeholders today, real literals after step 0), the
        cut-off is never after the go-live moment; nor are the placeholders."""
        self.assertLessEqual(FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER, FAMILY_EARNERS_LIVE_AT_PLACEHOLDER)
        self.assertLessEqual(_as_written('FAMILY_TICKS_KEPT_BEFORE'), _as_written('FAMILY_EARNERS_LIVE_AT'))


class TestTheGuardWithItsDefaults(SimpleTestCase):
    """Review round 2 of "old b" (SHOULD-FIX 4): the guard as production calls it, with no dates
    passed in, reads the module values. The suite pins those (conftest), so the test sets them back
    to the values the source assigns."""

    def _as_in_the_source(self):
        return (mock.patch.object(family_asks, 'FAMILY_EARNERS_LIVE_AT', _as_written('FAMILY_EARNERS_LIVE_AT')),
                mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', _as_written('FAMILY_TICKS_KEPT_BEFORE')))

    def test_the_default_path_reads_the_source_values(self):
        live, kept = self._as_in_the_source()
        with live, kept:
            placeholders = (family_asks.FAMILY_EARNERS_LIVE_AT is FAMILY_EARNERS_LIVE_AT_PLACEHOLDER
                            or family_asks.FAMILY_TICKS_KEPT_BEFORE is FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER)
            if placeholders:            # today: the source still holds a placeholder
                with self.assertRaises(ImproperlyConfigured) as caught:
                    refuse_placeholder_in_production(environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_PROD)
                self.assertIn('placeholder date', str(caught.exception))
            else:                       # after deploy step 0: real dates, in order
                self.assertIsNone(refuse_placeholder_in_production(
                    environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_PROD))
            self.assertIsNone(refuse_placeholder_in_production(
                environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_DEV))

    def test_a_cut_off_later_than_go_live_refuses_to_start(self):
        live = datetime(2026, 12, 9, 15, 59, 59, tzinfo=_tz.utc)
        for label, kept in (('a second later', datetime(2026, 12, 9, 16, 0, 0, tzinfo=_tz.utc)),
                            ('a day later', datetime(2026, 12, 10, 3, 0, 0, tzinfo=_tz.utc))):
            with self.subTest(cut_off=label):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    refuse_placeholder_in_production(environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_PROD,
                                                     live_at=live, kept_before=kept)
                text = str(caught.exception)
                for part in ('FAMILY_TICKS_KEPT_BEFORE', 'FAMILY_EARNERS_LIVE_AT', 'docs/deployment.md', 'step 0'):
                    self.assertIn(part, text)
        self.assertIsNone(refuse_placeholder_in_production(
            environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_PROD, live_at=live, kept_before=live))

    def test_the_order_check_is_silent_outside_production(self):
        self.assertIsNone(refuse_placeholder_in_production(
            environ={'DATABASE_URL': _MANAGED_URL}, settings_module=_DEV,
            live_at=datetime(2026, 12, 9, tzinfo=_tz.utc), kept_before=datetime(2026, 12, 10, tzinfo=_tz.utc)))
