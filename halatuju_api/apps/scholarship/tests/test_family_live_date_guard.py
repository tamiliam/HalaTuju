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
                               ('a second after the placeholder', datetime(2026, 12, 7, 16, 0, 0, tzinfo=_tz.utc))):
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
                            ('a second after the placeholder', datetime(2026, 12, 7, 0, 0, 1, tzinfo=_tz.utc))):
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


_PROD_ENV = {'DATABASE_URL': _MANAGED_URL}
_AWARE_LIVE = datetime(2026, 12, 9, 15, 59, 59, tzinfo=_tz.utc)
_AWARE_KEPT = datetime(2026, 12, 9, 3, 30, 0, tzinfo=_tz.utc)
_NAIVE_LIVE = datetime(2026, 12, 9, 15, 59, 59)
_NAIVE_KEPT = datetime(2026, 12, 9, 3, 30, 0)


def _prod_default_guard(module=_PROD):
    """The guard as production calls it: no dates passed in, so it reads the module constants."""
    return refuse_placeholder_in_production(environ=_PROD_ENV, settings_module=module)


class TestTheGuardWithPatchedModuleDates(SimpleTestCase):
    """Review round 3 (S3): the default path with real (non-placeholder) module dates."""

    def _patched(self, live_at, kept_before):
        return (mock.patch.object(family_asks, 'FAMILY_EARNERS_LIVE_AT', live_at),
                mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', kept_before))

    def test_patched_dates_in_order_start(self):
        live, kept = self._patched(_AWARE_LIVE, _AWARE_KEPT)
        with live, kept:
            self.assertIsNone(_prod_default_guard())

    def test_patched_dates_in_reverse_order_refuse(self):
        live, kept = self._patched(_AWARE_KEPT, _AWARE_LIVE)
        with live, kept:
            with self.assertRaises(ImproperlyConfigured) as caught:
                _prod_default_guard()
        self.assertIn('later than', str(caught.exception))

    def test_patched_both_naive_refuse(self):
        live, kept = self._patched(_NAIVE_LIVE, _NAIVE_KEPT)
        with live, kept:
            with self.assertRaises(ImproperlyConfigured) as caught:
                _prod_default_guard()
        self.assertIn('timezone-aware (UTC)', str(caught.exception))

    def test_patched_only_live_at_naive_refuses_not_type_error(self):
        live, kept = self._patched(_NAIVE_LIVE, _AWARE_KEPT)
        with live, kept:
            with self.assertRaises(ImproperlyConfigured) as caught:
                _prod_default_guard()
        self.assertIn('FAMILY_EARNERS_LIVE_AT', str(caught.exception))

    def test_patched_only_kept_before_naive_refuses_not_type_error(self):
        live, kept = self._patched(_AWARE_LIVE, _NAIVE_KEPT)
        with live, kept:
            with self.assertRaises(ImproperlyConfigured) as caught:
                _prod_default_guard()
        self.assertIn('FAMILY_TICKS_KEPT_BEFORE', str(caught.exception))

    def test_patched_both_aware_pass(self):
        live, kept = self._patched(_AWARE_LIVE, _AWARE_LIVE)
        with live, kept:
            self.assertIsNone(_prod_default_guard())

    def test_patched_naive_dates_are_silent_outside_production(self):
        live, kept = self._patched(_NAIVE_LIVE, _NAIVE_KEPT)
        with live, kept:
            self.assertIsNone(_prod_default_guard(_DEV))


class TestTheGuardRefusesNaiveDates(SimpleTestCase):
    """Review round 3 (S2): a date with no timezone would break every reader that compares it with an
    aware ``profile_completed_at``, so production refuses to start."""

    def _call(self, live_at, kept_before, module=_PROD):
        return refuse_placeholder_in_production(environ=_PROD_ENV, settings_module=module,
                                                live_at=live_at, kept_before=kept_before)

    def test_both_naive_refused(self):
        with self.assertRaises(ImproperlyConfigured) as caught:
            self._call(_NAIVE_LIVE, _NAIVE_KEPT)
        text = str(caught.exception)
        for part in ('timezone-aware (UTC)', 'docs/deployment.md', 'step 0'):
            self.assertIn(part, text)

    def test_only_live_at_naive_refused(self):
        with self.assertRaises(ImproperlyConfigured) as caught:
            self._call(_NAIVE_LIVE, _AWARE_KEPT)
        self.assertIn('FAMILY_EARNERS_LIVE_AT', str(caught.exception))
        self.assertIn('timezone-aware (UTC)', str(caught.exception))

    def test_only_kept_before_naive_refused(self):
        with self.assertRaises(ImproperlyConfigured) as caught:
            self._call(_AWARE_LIVE, _NAIVE_KEPT)
        self.assertIn('FAMILY_TICKS_KEPT_BEFORE', str(caught.exception))
        self.assertIn('timezone-aware (UTC)', str(caught.exception))

    def test_both_aware_pass(self):
        self.assertIsNone(self._call(_AWARE_LIVE, _AWARE_KEPT))

    def test_naive_dates_are_silent_outside_production(self):
        self.assertIsNone(self._call(_NAIVE_LIVE, _NAIVE_KEPT, module=_DEV))
        self.assertIsNone(refuse_placeholder_in_production(
            environ={}, settings_module=_PROD, live_at=_NAIVE_LIVE, kept_before=_NAIVE_KEPT))


class TestAnEqualPlaceholderIsRefused(SimpleTestCase):
    """Review round 3 (S4): the same moment typed again as a new object is still the placeholder."""

    def test_a_new_object_equal_to_the_live_at_placeholder_is_refused(self):
        again = datetime(2026, 12, 7, 15, 59, 59, tzinfo=_tz.utc)
        self.assertIsNot(again, FAMILY_EARNERS_LIVE_AT_PLACEHOLDER)
        self.assertEqual(again, FAMILY_EARNERS_LIVE_AT_PLACEHOLDER)
        with self.assertRaises(ImproperlyConfigured) as caught:
            refuse_placeholder_in_production(environ=_PROD_ENV, settings_module=_PROD,
                                             live_at=again, kept_before=_AWARE_KEPT)
        self.assertIn('FAMILY_EARNERS_LIVE_AT', str(caught.exception))
        self.assertIn('placeholder date', str(caught.exception))

    def test_a_new_object_equal_to_the_kept_before_placeholder_is_refused(self):
        again = datetime(2026, 12, 7, 0, 0, 0, tzinfo=_tz.utc)
        self.assertIsNot(again, FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER)
        self.assertEqual(again, FAMILY_TICKS_KEPT_BEFORE_PLACEHOLDER)
        with self.assertRaises(ImproperlyConfigured) as caught:
            refuse_placeholder_in_production(environ=_PROD_ENV, settings_module=_PROD,
                                             live_at=_AWARE_LIVE, kept_before=again)
        self.assertIn('FAMILY_TICKS_KEPT_BEFORE', str(caught.exception))
        self.assertIn('placeholder date', str(caught.exception))
