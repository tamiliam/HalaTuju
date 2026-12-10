"""Project-wide pytest fixtures.

Test isolation for rate-limiting: the global anon throttle (added 2026-06)
keeps a sliding-window count in the cache. Without resetting it between tests,
the many anonymous API calls the suite makes — all from 127.0.0.1, one bucket —
could accumulate past the limit and cause spurious 429s in unrelated tests.
Clearing the cache before each test keeps throttle state per-test.
"""
import pytest
from django.core.cache import cache


def pytest_addoption(parser):
    parser.addoption('--unpinned-cross-check', action='store_true', default=False,
                     help='run although pypdf / pypdfium2 / Python differ from production (a deliberate '
                          'cross-check on another version, NEVER a gate run); off by default')


def pytest_configure(config):
    """The session stops before any test unless it runs on what production installs: the pypdf and
    pypdfium2 of requirements.lock, on the Dockerfile's Python (`apps/scholarship/tests/_install_pins`)."""
    from apps.scholarship.tests._install_pins import enforce
    enforce(config)


@pytest.fixture(autouse=True)
def _reset_cache_between_tests():
    cache.clear()
    # S-visible: a PDF's text-layer read is memoised per bytes in-process; a test that mocks pypdf or the
    # walk must not be answered from an earlier test's read of the same bytes.
    from apps.scholarship.pdf_pages import _layer_memo_clear
    _layer_memo_clear()
    yield


#: TD-403 (owner ruling 2026-10-26): an STR counts only if it is from THIS year — today, or the year a
#: submitted case was submitted (`income_engine.str_route.str_this_year`). The suite's STR fixtures
#: and the factories' submission stamps are dated by the real clock / 2026, so
#: the clock is pinned to that year for every test — otherwise the whole suite (and the Cloud Build
#: deploy gate) would turn red at Malaysian midnight on 1 January 2027. A test that exercises the
#: real clock asks for `real_str_clock` and freezes `timezone.now` itself.
STR_TEST_YEAR = 2026


@pytest.fixture
def real_str_clock():
    """Opt out of the STR-year pin: `str_this_year` reads the (frozen) clock for real."""
    yield


@pytest.fixture(autouse=True)
def _str_year_pinned(request, monkeypatch):
    if 'real_str_clock' not in request.fixturenames:
        from apps.scholarship.income_engine import str_route
        monkeypatch.setattr(str_route, 'str_this_year', lambda application=None: STR_TEST_YEAR)
    yield


#: Family list P2 (review round 1): `family_asks.FAMILY_EARNERS_LIVE_AT` is set to the end of the train
#: day, so until that moment passes a case the suite submits "now" (or a few days ago) would read as an
#: OLD case, and whether a new family ask clears the notify stamp would hang on the clock. Pinned far in
#: the past for every test, so every case is a new case, exactly as before the change. The tests of the
#: rule set the constant themselves (`test_family_quiet_asks.py`); none relies on its real value.
@pytest.fixture(autouse=True)
def _family_live_at_pinned(monkeypatch):
    from datetime import datetime, timezone as _tz
    from apps.scholarship import family_asks
    monkeypatch.setattr(family_asks, 'FAMILY_EARNERS_LIVE_AT', datetime(2000, 1, 1, tzinfo=_tz.utc))
    # Owner ruling "old b" (8 Dec 2026): the same for the cut-off before which an old case keeps its
    # ticks for a retired or unable member, so every case the suite submits is a new case (a row past
    # the draft statuses with no `profile_completed_at` is a legacy row and stays old). The tests of
    # the rule set it themselves (`test_family_old_ticks_kept.py`).
    monkeypatch.setattr(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', datetime(2000, 1, 1, tzinfo=_tz.utc))
    yield


#: TD-NEW award-decline-after-paid-unguarded. TEST-ONLY: THE LIVE DEFAULT IS OFF.
#: Why this exists: `respond_to_award` and the award POST refuse accept and decline while
#: AWARD_ACCEPTANCE_ENABLED is off. About 19 test files walk the switched-ON accept/decline flow (too many
#: for per-file fixtures), so the switch is ON for every test, exactly as those tests behaved before.
#: This does NOT mean the switch is on anywhere real: `halatuju/settings/base.py` defaults it to OFF and
#: live runs with it OFF. The guard is `test_award_acceptance_live_default_is_off`
#: (`apps/scholarship/tests/test_award_acceptance_switch.py`): it loads a fresh copy of base.py with the
#: env var removed and fails if anyone flips the default to on. This fixture yields the value the
#: settings held BEFORE it turned the switch on (`test_suite_fixture_saw_the_switch_off` reads it).
#: RULE: any test of OFF behaviour must set OFF itself (`override_settings(AWARD_ACCEPTANCE_ENABLED=False)`);
#: never rely on the default inside the suite.
#: Session scope, so it is already on when a TestCase's setUpTestData accepts an award.
@pytest.fixture(autouse=True, scope='session')
def _award_acceptance_on():
    from django.conf import settings
    from django.test import override_settings
    real_value = getattr(settings, 'AWARD_ACCEPTANCE_ENABLED', False)
    with override_settings(AWARD_ACCEPTANCE_ENABLED=True):
        yield real_value


@pytest.fixture(autouse=True, scope='session')
def _s6b_fixture_rows_are_joined():
    """S6b: the Admins and Reviewers tables read STORED membership. A labelled team row a fixture CREATES
    (`PartnerAdmin.objects.create(role='reviewer', ...)`) is made in its production shape after the D1
    seed: joined to the roles its label and keys gave (`factories.seed_joined`). The real invite path
    writes a BARE account (`member`), which seeds nothing; `factories.unjoined()` opts a fixture out."""
    from django.db.models.signals import post_save
    from apps.courses.models import PartnerAdmin
    from apps.scholarship.tests import factories
    post_save.connect(factories.seed_joined, sender=PartnerAdmin, dispatch_uid='s6b-fixture-seed')
    yield
    post_save.disconnect(sender=PartnerAdmin, dispatch_uid='s6b-fixture-seed')
