"""Org Config Sprint A — organisation-tunable values.

What matters here, in order:

1. **Blank means the platform default, live.** An organisation with no row behaves byte-identically
   to the platform before the sprint; the stored dict holds ONLY what was changed.
2. **The registry is the fence and it runs at the MODEL.** A shell caller cannot store an unknown
   key, a non-integer, or an out-of-range value.
3. **The one wired setting actually does its job**: `pool_funded_grace_days` moves the funded-card
   window PER ORGANISATION in `pool.display_pool_queryset` — including the NULL-org trap, where a
   bare `~Q(owning_organisation_id__in=…)` would silently drop NULL-org applications.
4. **The endpoint is fenced like its neighbour** (organisation derived, cross-org 404, org_admin +
   super only) and PUT is all-or-nothing.
"""
from datetime import timedelta
from unittest import mock

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses import org_config
from apps.courses.models import (
    OrganisationConfiguration, PartnerAdmin, PartnerOrganisation, StudentProfile,
)
from apps.scholarship import pool
from apps.scholarship.models import Programme, ScholarshipApplication
from apps.scholarship.tests.factories import (
    make_application, make_cohort, make_student,
)

from .test_sponsor_pool import _make_eligible_app
from apps.scholarship.tests.doc_upload import post_doc   # A2.3: upload, then the read

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
URL = '/api/v1/admin/scholarship/organisation/configuration/'
KEY = 'pool_funded_grace_days'


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


# ─── the registry and the model fence ────────────────────────────────────────

class TestRegistryFence(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='fence-org', name='Fence Org')

    def test_an_unknown_key_is_refused(self):
        with self.assertRaises(org_config.OrgConfigError) as ctx:
            org_config.validate_values({'made_up_setting': 5})
        self.assertEqual(ctx.exception.code, 'unknown_setting')

    def test_a_non_integer_is_refused_and_so_is_a_bool(self):
        # `True` IS an int in Python; without the explicit bool check it would store as 1.
        for bad in ('30', 30.5, True, None, [30]):
            with self.assertRaises(org_config.OrgConfigError, msg=repr(bad)):
                org_config.validate_values({KEY: bad})

    def test_out_of_range_is_refused_and_the_bounds_are_inclusive(self):
        spec = org_config.SETTINGS[KEY]
        for bad in (spec['min'] - 1, spec['max'] + 1, 0, -3):
            with self.assertRaises(org_config.OrgConfigError, msg=repr(bad)):
                org_config.validate_values({KEY: bad})
        org_config.validate_values({KEY: spec['min']})
        org_config.validate_values({KEY: spec['max']})

    def test_the_fence_runs_at_the_MODEL_so_a_shell_caller_cannot_go_around_it(self):
        row = OrganisationConfiguration(organisation=self.org, values={KEY: 9999})
        with self.assertRaises(org_config.OrgConfigError):
            row.save()
        self.assertFalse(OrganisationConfiguration.objects.exists())

    @override_settings(POOL_FUNDED_GRACE_HOURS=72)
    def test_the_default_delegates_to_django_settings_live(self):
        # The registry speaks DAYS; the platform value has always been HOURS. 72h → 3 days,
        # read at call time so an env change needs no deploy.
        self.assertEqual(org_config.default(KEY), 3.0)

    def test_value_falls_back_to_the_default_and_prefers_the_stored_value(self):
        self.assertEqual(org_config.value(self.org, KEY), org_config.default(KEY))
        OrganisationConfiguration.objects.create(organisation=self.org, values={KEY: 30})
        self.org.refresh_from_db()
        self.assertEqual(org_config.value(self.org, KEY), 30)
        self.assertEqual(org_config.stored(self.org, KEY), 30)

    def test_custom_values_lists_only_organisations_that_changed_the_key(self):
        other = PartnerOrganisation.objects.create(code='fence-org-2', name='Fence Org 2')
        OrganisationConfiguration.objects.create(organisation=self.org, values={KEY: 30})
        OrganisationConfiguration.objects.create(organisation=other, values={})
        self.assertEqual(org_config.custom_values(KEY), {self.org.id: 30})


# ─── the wired setting: the funded-card window, per organisation ─────────────

@override_settings(POOL_FUNDED_GRACE_HOURS=48)
class TestPerOrgFundedGraceWindow(TestCase):
    """`pool_funded_grace_days` governs how long a funded card lingers, PER ORGANISATION."""

    @classmethod
    def setUpTestData(cls):
        # ⚠ An application's `owning_organisation` copies from the COHORT's own
        # `owning_organisation` FK (the source of truth), NOT from programme.organisation —
        # so the cohorts here must carry it or every app lands org-NULL.
        from .test_sponsor_pool import fixture_programme
        fixture = fixture_programme()          # org `fixture-org`, shared with _make_eligible_app
        cls.cohort = make_cohort(
            code='oc-a', name='B40', year=2026,
            programme=fixture, owning_organisation=fixture.organisation)
        cls.other_org = PartnerOrganisation.objects.create(code='oc-other', name='Other Org')
        other_programme = Programme.objects.create(
            code='oc-other-gift', organisation=cls.other_org, name_en='Other Gift')
        cls.other_cohort = make_cohort(
            code='oc-b', name='B40 Other', year=2026,
            programme=other_programme, owning_organisation=cls.other_org)

    def _ids(self):
        return list(pool.display_pool_queryset(ScholarshipApplication)
                    .values_list('id', flat=True))

    def _fund(self, app, *, days_ago):
        app.status = 'awarded'
        app.awarded_at = timezone.now() - timedelta(days=days_ago)
        app.save(update_fields=['status', 'awarded_at'])

    def _configure(self, org_code, days):
        org = PartnerOrganisation.objects.get(code=org_code)
        row, _ = OrganisationConfiguration.objects.get_or_create(organisation=org)
        row.values = {KEY: days}
        row.save()

    def test_no_configuration_keeps_the_platform_window(self):
        fresh = _make_eligible_app(self.cohort, suffix='w1')
        stale = _make_eligible_app(self.cohort, suffix='w2')
        self._fund(fresh, days_ago=1)
        self._fund(stale, days_ago=3)
        ids = self._ids()
        self.assertIn(fresh.id, ids)
        self.assertNotIn(stale.id, ids)

    def test_a_configured_organisation_keeps_its_cards_longer(self):
        # THE SPRINT'S HEADLINE: 30 days configured → a card funded 20 days ago still shows;
        # one funded 40 days ago has genuinely lapsed.
        kept = _make_eligible_app(self.cohort, suffix='w3')
        lapsed = _make_eligible_app(self.cohort, suffix='w4')
        self._fund(kept, days_ago=20)
        self._fund(lapsed, days_ago=40)
        self._configure('fixture-org', 30)
        ids = self._ids()
        self.assertIn(kept.id, ids)
        self.assertNotIn(lapsed.id, ids)

    def test_another_organisation_stays_on_the_default(self):
        # One tenant's choice must never stretch a NEIGHBOUR's window.
        theirs = _make_eligible_app(self.other_cohort, suffix='w5')
        self._fund(theirs, days_ago=3)
        self._configure('fixture-org', 30)
        self.assertNotIn(theirs.id, self._ids())

    def test_a_null_org_application_follows_the_default_and_never_vanishes(self):
        # ⚠ THE `~Q` TRAP. SQL's `NOT (col IN (…))` is NULL-false for a NULL column, so the
        # default arm spelled as a bare negation silently drops every NULL-org application the
        # moment ANY organisation configures a window. Blank org = platform default, visibly.
        app = _make_eligible_app(self.cohort, suffix='w6')
        self._fund(app, days_ago=1)
        ScholarshipApplication.objects.filter(id=app.id).update(owning_organisation=None)
        self._configure('fixture-org', 30)
        self.assertIn(app.id, self._ids())


# ─── the endpoint ────────────────────────────────────────────────────────────

@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   POOL_FUNDED_GRACE_HOURS=48)
class TestOrganisationConfigurationEndpoint(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Two tenants (each qualifies via an ACTIVE org_admin — the `tenants()` rule) plus a
        # referral organisation that must never surface here.
        cls.org_a = PartnerOrganisation.objects.create(code='alpha', name='Alpha Foundation')
        cls.org_b = PartnerOrganisation.objects.create(code='beta', name='Beta Trust')
        cls.referral = PartnerOrganisation.objects.create(code='a-school', name='A School')

        cls.oa_a = PartnerAdmin.objects.create(
            supabase_user_id='oa-a', role='org_admin', is_active=True,
            owning_organisation=cls.org_a, name='OrgAdmin A', email='oaa@x.com', first_seen_at=timezone.now())
        cls.oa_b = PartnerAdmin.objects.create(
            supabase_user_id='oa-b', role='org_admin', is_active=True,
            owning_organisation=cls.org_b, name='OrgAdmin B', email='oab@x.com', first_seen_at=timezone.now())
        cls.reviewer = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rev-a', role='reviewer', is_active=True,
            owning_organisation=cls.org_a, name='Reviewer A', email='reva@x.com')
        cls.superadmin = PartnerAdmin.objects.create(
            supabase_user_id='super-uid', role='super', is_active=True,
            name='Super', email='super@x.com')

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def _row(self, body):
        return next(r for r in body['settings'] if r['key'] == KEY)

    # ── reading ──────────────────────────────────────────────────────────────
    def test_an_org_admin_reads_the_registry_at_the_default(self):
        self._auth('oa-a')
        body = self.client.get(URL).json()
        self.assertEqual(body['organisation'], {'code': 'alpha', 'name': 'Alpha Foundation'})
        row = self._row(body)
        # None = "following the platform default" — the value is NEVER a copied default.
        self.assertIsNone(row['value'])
        self.assertEqual(row['default'], 2.0)
        self.assertEqual(row['unit'], 'days')
        self.assertEqual((row['min'], row['max']), (1, 90))
        self.assertEqual(row['group'], 'sponsor_page')

    def test_the_payload_shape_is_exactly_organisation_plus_settings(self):
        self._auth('oa-a')
        body = self.client.get(URL).json()
        # S4a: `warnings` (the contract guard) joined the payload, `decimals` the row (a CGPA: 2).
        self.assertEqual(set(body), {'organisation', 'settings', 'warnings'})
        # `allowed` joined the row in Sprint D and is None for every setting whose vocabulary
        # is a range — the field is always PRESENT so the browser never has to guess.
        self.assertEqual(
            set(self._row(body)),
            {'key', 'group', 'unit', 'min', 'max', 'value', 'default', 'allowed', 'decimals'})
        self.assertIsNone(self._row(body)['allowed'])
        step = next(s for s in body['settings'] if s['key'] == 'interview_slot_step_min')
        self.assertEqual(step['allowed'], [5, 10, 15, 20, 30, 60])

    # ── writing ──────────────────────────────────────────────────────────────
    def test_a_valid_value_is_stored_and_only_that_key_is_stored(self):
        self._auth('oa-a')
        r = self.client.put(URL, {'values': {KEY: 30}}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._row(r.json())['value'], 30)
        row = OrganisationConfiguration.objects.get(organisation=self.org_a)
        # ONLY the changed key — never a snapshot of the defaults (a copied default rots).
        self.assertEqual(row.values, {KEY: 30})
        self.assertEqual(row.updated_by_email, 'oaa@x.com')

    def test_null_clears_back_to_the_platform_default(self):
        self._auth('oa-a')
        self.client.put(URL, {'values': {KEY: 30}}, format='json')
        r = self.client.put(URL, {'values': {KEY: None}}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self._row(r.json())['value'])
        self.assertEqual(
            OrganisationConfiguration.objects.get(organisation=self.org_a).values, {})

    def test_out_of_range_is_refused_and_NOTHING_is_stored(self):
        self._auth('oa-a')
        r = self.client.put(URL, {'values': {KEY: 365}}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'out_of_range')
        self.assertEqual(r.json()['key'], KEY)
        self.assertFalse(OrganisationConfiguration.objects.exists())

    def test_a_non_integer_is_refused(self):
        self._auth('oa-a')
        for bad in ('30', 30.5, True):
            r = self.client.put(URL, {'values': {KEY: bad}}, format='json')
            self.assertEqual(r.status_code, 400, msg=repr(bad))
            self.assertEqual(r.json()['code'], 'bad_value')

    def test_an_unknown_setting_is_404(self):
        self._auth('oa-a')
        for value in (5, None):
            r = self.client.put(URL, {'values': {'made_up': value}}, format='json')
            self.assertEqual(r.status_code, 404, msg=repr(value))
            self.assertEqual(r.json()['code'], 'unknown_setting')
        self.assertFalse(OrganisationConfiguration.objects.exists())

    def test_a_refusal_never_disturbs_a_value_already_saved(self):
        # All-or-nothing: the refused write leaves the stored 30 exactly as it was.
        self._auth('oa-a')
        self.client.put(URL, {'values': {KEY: 30}}, format='json')
        self.client.put(URL, {'values': {KEY: 365}}, format='json')
        self.assertEqual(
            OrganisationConfiguration.objects.get(organisation=self.org_a).values, {KEY: 30})

    # ── the fence ────────────────────────────────────────────────────────────
    def test_a_reviewer_may_not_read_or_write(self):
        self._auth('rev-a')
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertEqual(
            self.client.put(URL, {'values': {KEY: 30}}, format='json').status_code, 403)

    def test_cross_org_is_404_never_403(self):
        self._auth('oa-a')
        self.assertEqual(self.client.get(f'{URL}?org=beta').status_code, 404)
        # A referral organisation is NOT a tenant and must read as not-found too.
        self.assertEqual(self.client.get(f'{URL}?org=a-school').status_code, 404)

    def test_a_super_must_name_the_organisation_when_two_exist(self):
        self._auth('super-uid')
        r = self.client.get(URL)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'organisation_required')
        # Subset, not equality: migration 0119 seeds a BrightPath tenant into the test DB, so
        # the full list carries more than the two this test created.
        self.assertLessEqual({'alpha', 'beta'}, set(r.json()['organisations']))
        self.assertNotIn('a-school', r.json()['organisations'])
        ok = self.client.get(f'{URL}?org=beta')
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()['organisation']['code'], 'beta')

    def test_each_organisation_holds_its_own_row(self):
        self._auth('oa-a')
        self.client.put(URL, {'values': {KEY: 30}}, format='json')
        self._auth('oa-b')
        body = self.client.get(URL).json()
        self.assertIsNone(self._row(body)['value'])

    # ── end to end: the tab's write reaches the sponsor page ─────────────────
    def test_the_saved_window_reaches_the_display_pool(self):
        # Wire a programme + cohort under alpha, fund a student 20 days ago, then set 30 days
        # through the ENDPOINT — the card must come back into the display pool.
        programme = Programme.objects.create(
            code='alpha-gift', organisation=self.org_a, name_en='Alpha Gift')
        cohort = make_cohort(
            code='alpha-2026', name='Alpha 2026', year=2026,
            programme=programme, owning_organisation=self.org_a)
        app = _make_eligible_app(cohort, suffix='e2e')
        app.status = 'awarded'
        app.awarded_at = timezone.now() - timedelta(days=20)
        app.save(update_fields=['status', 'awarded_at'])

        ids = list(pool.display_pool_queryset(ScholarshipApplication)
                   .values_list('id', flat=True))
        self.assertNotIn(app.id, ids)

        self._auth('oa-a')
        r = self.client.put(URL, {'values': {KEY: 30}}, format='json')
        self.assertEqual(r.status_code, 200)

        ids = list(pool.display_pool_queryset(ScholarshipApplication)
                   .values_list('id', flat=True))
        self.assertIn(app.id, ids)


# ═══ Sprint B — student comms + the deferred sponsor-email card cap ══════════


class TestSprintBRegistry(TestCase):
    """The five Sprint B keys exist, and every default DELEGATES to the platform's live home."""

    SPRINT_B = {
        'sponsor_email_max_cards': ('sponsor_page', 'cards'),
        'query_email_delay_hours': ('student_comms', 'hours'),
        'nudge_auto_delay_minutes': ('student_comms', 'minutes'),
        'nudge_cooldown_hours': ('student_comms', 'hours'),
        'max_clarify_open': ('student_comms', 'questions'),
    }

    def test_every_key_is_registered_with_its_group_and_unit(self):
        for key, (group, unit) in self.SPRINT_B.items():
            spec = org_config.SETTINGS[key]
            self.assertEqual((spec['group'], spec['unit']), (group, unit), key)
            # The full spec shape the endpoint payload builder relies on, for EVERY key.
            self.assertEqual(set(spec), {'group', 'unit', 'min', 'max', 'default'})

    @override_settings(SPONSOR_EMAIL_MAX_CARDS=7, NUDGE_AUTO_DELAY_MINUTES=45,
                       NUDGE_COOLDOWN_HOURS=6)
    def test_defaults_delegate_to_the_live_platform_homes(self):
        # Settings-backed defaults follow an env change with no deploy…
        self.assertEqual(org_config.default('sponsor_email_max_cards'), 7)
        self.assertEqual(org_config.default('nudge_auto_delay_minutes'), 45)
        self.assertEqual(org_config.default('nudge_cooldown_hours'), 6)
        # …and constant-backed defaults read the module constant, the one platform home.
        from apps.scholarship.check2_queries import MAX_CLARIFY
        from apps.scholarship.services import QUERY_EMAIL_DELAY_HOURS
        self.assertEqual(org_config.default('query_email_delay_hours'), QUERY_EMAIL_DELAY_HOURS)
        self.assertEqual(org_config.default('max_clarify_open'), MAX_CLARIFY)


def _org_cohort(code, org):
    """A cohort carrying `owning_organisation` (the source the application copies from)."""
    programme = None
    if org is not None:
        programme = Programme.objects.create(
            code=f'{code}-gift', organisation=org, name_en=f'{code} Gift')
    return make_cohort(
        code=code, name=f'B40 {code}', year=2026,
        programme=programme, owning_organisation=org)


def _configure(org, key, value):
    row, _ = OrganisationConfiguration.objects.get_or_create(organisation=org)
    row.values = {**(row.values or {}), key: value}
    row.save()
    org.refresh_from_db()


class TestPerOrgClarifyCap(TestCase):
    """`max_clarify_open` narrows (or widens) the Check-2 clarify cap PER ORGANISATION."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='cc-org', name='Clarify Org')
        cls.cohort = _org_cohort('cc-a', cls.org)
        cls.null_cohort = _org_cohort('cc-null', None)

    def _gappy_app(self, cohort, suffix):
        # The test_check2_queries "force all four gaps" shape: no course pick, legacy-only
        # siblings, no funding device tick → more clarify-able gaps than any cap here.
        from apps.courses.models import StudentProfile
        from apps.scholarship.models import ApplicantDocument
        profile = make_student(
            supabase_user_id=f'occ-{suffix}', name='Priya Devi', nric='030303-14-1234',
            household_income=1200, household_size=3)
        app = make_application(
            'profile_complete', cohort=cohort, student=profile,
            profile_completed_at=timezone.now(),
            aspirations='I want to teach.', field_of_study='',
            siblings_in_tertiary=None, siblings_studying_count=2,
            chosen_pathway='stpm', pathway_certainty='sure',
            father_occupation='gov', mother_occupation='homemaker')
        ApplicantDocument.objects.create(
            application=app, doc_type='salary_slip', household_member='father',
            storage_path='x/slip')
        return app

    def _open_clarifies(self, app):
        return app.resolution_items.filter(source='check2', kind='clarify',
                                           status='open').count()

    def test_a_configured_cap_narrows_the_sync_and_feeds_the_overflow_note(self):
        from apps.scholarship.check2_queries import clarify_overflow_count, sync_check2_queries
        app = self._gappy_app(self.cohort, 'k1')
        _configure(self.org, 'max_clarify_open', 1)
        sync_check2_queries(app)
        self.assertEqual(self._open_clarifies(app), 1)
        # The crowded-out gaps surface to the officer against the SAME per-org cap.
        self.assertGreater(clarify_overflow_count(app), 0)

    def test_a_null_org_application_keeps_the_platform_cap(self):
        # One tenant's cap must never ration a NULL-org (or neighbouring) application.
        from apps.scholarship.check2_queries import MAX_CLARIFY, sync_check2_queries
        _configure(self.org, 'max_clarify_open', 1)
        other = self._gappy_app(self.null_cohort, 'k2')
        sync_check2_queries(other)
        self.assertEqual(self._open_clarifies(other), MAX_CLARIFY)


class TestPerOrgNudgeDelays(TestCase):
    """`nudge_auto_delay_minutes` + `nudge_cooldown_hours` govern the nudge PER ORGANISATION."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='nn-org', name='Nudge Org')
        cls.cohort = _org_cohort('nn-a', cls.org)
        cls.null_cohort = _org_cohort('nn-null', None)

    def setUp(self):
        from unittest import mock
        p = mock.patch('apps.scholarship.nudge._has_blockers', return_value=False)
        p.start(); self.addCleanup(p.stop)

    def _consented_app(self, cohort, suffix, *, minutes_ago):
        from apps.courses.models import StudentProfile
        from apps.scholarship.models import Consent
        profile = make_student(supabase_user_id=f'onn-{suffix}', name='Janu')
        app = make_application(
            'shortlisted', cohort=cohort, student=profile, notify_email='stu@x.com')
        c = Consent.objects.create(application=app, version='t', granted_by='guardian',
                                   guardian_name='Parent', is_active=True)
        Consent.objects.filter(pk=c.pk).update(
            granted_at=timezone.now() - timedelta(minutes=minutes_ago))
        return app

    def test_nudge_state_reports_the_organisation_s_auto_due_time(self):
        from datetime import datetime
        from apps.scholarship import nudge as nudge_mod
        _configure(self.org, 'nudge_auto_delay_minutes', 60)
        app = self._consented_app(self.cohort, 'd1', minutes_ago=5)
        st = nudge_mod.nudge_state(app)
        due = datetime.fromisoformat(st['available_at'])
        granted = app.consents.get().granted_at
        self.assertAlmostEqual((due - granted).total_seconds(), 3600, delta=5)

    def test_the_cooldown_follows_the_organisation(self):
        from apps.scholarship import nudge as nudge_mod
        # 12h is the floor since org-timing Sprint 1 narrowed the range (was 1h here).
        _configure(self.org, 'nudge_cooldown_hours', 12)
        app = self._consented_app(self.cohort, 'd2', minutes_ago=300)
        app.nudge_sent_at = timezone.now() - timedelta(hours=13)
        app.save(update_fields=['nudge_sent_at'])
        self.assertTrue(nudge_mod.nudge_state(app)['available'])       # 13h > the org's 12h
        other = self._consented_app(self.null_cohort, 'd3', minutes_ago=300)
        other.nudge_sent_at = timezone.now() - timedelta(hours=13)
        other.save(update_fields=['nudge_sent_at'])
        self.assertFalse(nudge_mod.nudge_state(other)['available'])    # platform 24h holds

    def test_the_auto_sweep_honours_each_organisation_and_the_null_org_trap(self):
        # Configured org waits 60 min (the ceiling since org-timing Sprint 1; was 120); the
        # platform default (30) sweeps everyone else — INCLUDING a NULL-org application (the
        # `~Q(in) | Q(isnull)` spelling, pinned).
        from apps.scholarship import nudge as nudge_mod
        _configure(self.org, 'nudge_auto_delay_minutes', 60)
        waiting = self._consented_app(self.cohort, 's1', minutes_ago=45)
        nullorg = self._consented_app(self.null_cohort, 's2', minutes_ago=45)
        nudge_mod.send_application_nudges()
        waiting.refresh_from_db(); nullorg.refresh_from_db()
        self.assertIsNone(waiting.nudge_sent_at)       # the org's 60-min delay holds
        self.assertIsNotNone(nullorg.nudge_sent_at)    # NULL org = platform default, never dropped


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class TestPerOrgQueryEmailDelay(TestCase):
    """`query_email_delay_hours` holds the "a few questions" email PER ORGANISATION."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='qq-org', name='Query Org')
        cls.cohort = _org_cohort('qq-a', cls.org)
        cls.null_cohort = _org_cohort('qq-null', None)

    def _submitted_app(self, cohort, suffix, *, hours_ago):
        # The gappy shape guarantees ≥1 open clarify, so the sweep has something to announce.
        from apps.courses.models import StudentProfile
        profile = make_student(
            supabase_user_id=f'oqq-{suffix}', name='Priya Devi',
            household_income=1200, household_size=3)
        return make_application(
            'profile_complete', cohort=cohort, student=profile,
            notify_email='stu@x.com',
            profile_completed_at=timezone.now() - timedelta(hours=hours_ago),
            aspirations='I want to teach.', field_of_study='',
            siblings_in_tertiary=0, siblings_in_school=0,
            chosen_pathway='stpm', pathway_certainty='sure',
            father_occupation='gov', mother_occupation='homemaker')

    def test_the_sweep_honours_each_organisation_and_the_null_org_trap(self):
        from apps.scholarship import services
        _configure(self.org, 'query_email_delay_hours', 6)   # the ceiling since org-timing S1 (was 8)
        held = self._submitted_app(self.cohort, 'q1', hours_ago=3)     # 3h < the org's 6h
        due = self._submitted_app(self.null_cohort, 'q2', hours_ago=3)  # 3h > the platform 2h
        services.send_due_query_emails()
        held.refresh_from_db(); due.refresh_from_db()
        self.assertIsNone(held.query_raised_notified_at)
        self.assertIsNotNone(due.query_raised_notified_at)             # NULL org never dropped
        # Once the org's own delay HAS passed, the held student is announced too.
        ScholarshipApplication.objects.filter(pk=held.pk).update(
            profile_completed_at=timezone.now() - timedelta(hours=9))
        held.refresh_from_db()
        services.send_due_query_emails()
        held.refresh_from_db()
        self.assertIsNotNone(held.query_raised_notified_at)


class TestPerOrgSponsorEmailCap(TestCase):
    """`sponsor_email_max_cards` — ONE value drives BOTH sponsor-email render sites."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='sc-org', name='Cap Org')

    @staticmethod
    def _cards(n):
        return [{'id': i, 'ref': f'S-{i:06d}', 'course': 'Course', 'amount': '3000'}
                for i in range(n)]

    def test_the_template_block_caps_per_organisation_and_says_so(self):
        from apps.scholarship import sponsor_comms
        _configure(self.org, 'sponsor_email_max_cards', 2)
        _html, text = sponsor_comms.student_cards_blocks(self._cards(5), organisation=self.org)
        self.assertIn('and 3 more', text)
        # No organisation in hand → the platform default (5) — nothing dropped here.
        _html, text = sponsor_comms.student_cards_blocks(self._cards(5))
        self.assertNotIn('more waiting', text)

    def test_the_pre_template_sender_caps_per_organisation(self):
        from django.core import mail
        from apps.scholarship.emails import send_sponsor_new_student_email
        _configure(self.org, 'sponsor_email_max_cards', 2)
        send_sponsor_new_student_email('s@x.com', self._cards(4), lang='en',
                                       organisation=self.org)
        body = mail.outbox[-1].body
        self.assertIn('S-000001', body)
        self.assertNotIn('S-000002', body)     # the third card is beyond the org's cap of 2

    def test_the_batch_organisation_is_derived_only_when_it_is_sole(self):
        from apps.scholarship.sponsor_notifications import _sole_batch_organisation

        class _App:
            def __init__(self, org):
                self.owning_organisation = org
                self.owning_organisation_id = getattr(org, 'id', None)

        other = PartnerOrganisation.objects.create(code='sc-org-2', name='Cap Org 2')
        self.assertEqual(_sole_batch_organisation([_App(self.org), _App(self.org)]), self.org)
        self.assertIsNone(_sole_batch_organisation([_App(self.org), _App(other)]))
        # A NULL-org application makes the batch UNKNOWN, never "the other apps' org".
        self.assertIsNone(_sole_batch_organisation([_App(self.org), _App(None)]))


# ─── Sprint C: reviewers & staff ─────────────────────────────────────────────

class TestSprintCRegistry(TestCase):
    """The five Sprint C keys exist, and every default DELEGATES to the platform's live home."""

    SPRINT_C = ('review_sla_days', 'review_nudge_soon_days', 'review_escalate_grace_days',
                'temp_password_ttl_days', 'admin_dormant_days')

    def test_every_key_is_registered_with_its_group_and_unit(self):
        for key in self.SPRINT_C:
            spec = org_config.SETTINGS[key]
            self.assertEqual((spec['group'], spec['unit']), ('reviewers_staff', 'days'), key)
            self.assertEqual(set(spec), {'group', 'unit', 'min', 'max', 'default'})

    @override_settings(REVIEW_SLA_DAYS=12, REVIEW_NUDGE_SOON_DAYS=3,
                       REVIEW_ESCALATE_GRACE_DAYS=5, PARTNER_TEMP_PASSWORD_TTL_DAYS=9,
                       ADMIN_DORMANT_DAYS=120)
    def test_defaults_delegate_to_the_live_platform_settings(self):
        self.assertEqual(org_config.default('review_sla_days'), 12)
        self.assertEqual(org_config.default('review_nudge_soon_days'), 3)
        self.assertEqual(org_config.default('review_escalate_grace_days'), 5)
        self.assertEqual(org_config.default('temp_password_ttl_days'), 9)
        self.assertEqual(org_config.default('admin_dormant_days'), 120)


@override_settings(REVIEW_NUDGES_ENABLED=True)
class TestPerOrgReviewClocks(TestCase):
    """`review_sla_days` / `review_nudge_soon_days` / `review_escalate_grace_days` — the three
    verdict clocks are computed PER ORGANISATION, and the three read sites (the nudge sweep, the
    assignment email, the interview reminder) all state the SAME due date."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='rc-org', name='Review Org')
        cls.cohort = _org_cohort('rc-a', cls.org)
        cls.null_cohort = _org_cohort('rc-null', None)
        cls.reviewer = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rc-rev', role='reviewer', is_active=True,
            owning_organisation=cls.org, name='Reviewer RC', email='rc-rev@x.com')

    def _assigned_app(self, cohort, suffix, *, days_ago):
        from apps.courses.models import StudentProfile
        profile = make_student(supabase_user_id=f'orc-{suffix}', name='Kavi')
        app = make_application(
            'profile_complete', cohort=cohort, student=profile,
            notify_email='stu@x.com', assigned_to=self.reviewer)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            assigned_at=timezone.now() - timedelta(days=days_ago))
        app.refresh_from_db()
        return app

    def _run(self):
        from django.core.management import call_command
        call_command('send_review_nudges')

    def test_the_sweep_uses_the_organisations_sla_and_grace(self):
        # Org: due at day 7, escalate at day 9 → an app assigned 9 days ago is overdue AND
        # escalated. NULL org: platform SLA 10 → the same age is not even due yet. (Both values
        # are the floors since org-timing Sprint 1 narrowed the ranges; were 5 and 1, at day 8.)
        _configure(self.org, 'review_sla_days', 7)
        _configure(self.org, 'review_escalate_grace_days', 2)
        ours = self._assigned_app(self.cohort, 'a1', days_ago=9)
        theirs = self._assigned_app(self.null_cohort, 'a2', days_ago=9)
        self._run()
        ours.refresh_from_db(); theirs.refresh_from_db()
        self.assertIsNotNone(ours.review_nudged_overdue_at)
        self.assertIsNotNone(ours.review_escalated_at)
        self.assertIsNone(theirs.review_nudged_overdue_at)   # platform clock, untouched
        self.assertIsNone(theirs.review_escalated_at)

    def test_the_soon_window_follows_the_organisation(self):
        # Org SLA 7, soon window 2 → an app assigned 6 days ago is due in 1 day → "due soon".
        # NULL org at the same age: due in 4 days on the platform's 10 → silence. (SLA 7 is the
        # floor since org-timing Sprint 1; was 5 at day 4.)
        _configure(self.org, 'review_sla_days', 7)
        soon = self._assigned_app(self.cohort, 'b1', days_ago=6)
        quiet = self._assigned_app(self.null_cohort, 'b2', days_ago=6)
        self._run()
        soon.refresh_from_db(); quiet.refresh_from_db()
        self.assertIsNotNone(soon.review_nudged_soon_at)
        self.assertIsNone(quiet.review_nudged_soon_at)

    def test_the_assignment_email_states_the_organisations_review_by_date(self):
        from unittest import mock
        from apps.scholarship import services
        _configure(self.org, 'review_sla_days', 7)   # the floor since org-timing S1 (was 5)
        app = self._assigned_app(self.cohort, 'c1', days_ago=0)
        other = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='rc-rev2', role='reviewer', is_active=True,
            owning_organisation=self.org, name='Reviewer Two', email='rc-rev2@x.com')
        superadmin = PartnerAdmin.objects.create(
            supabase_user_id='rc-super', role='super', is_active=True,
            name='Super', email='rc-super@x.com')
        from apps.scholarship import assign_notify
        with mock.patch('apps.scholarship.emails.send_reviewer_assigned_email') as sent:
            services.assign_reviewer(app, reviewer=other, by_admin=superadmin)
            assign_notify.send_pending()   # A2.3: the assign-emails cron sends it
        expected = (timezone.now() + timedelta(days=7)).date().strftime('%d %b %Y')
        self.assertEqual(sent.call_args.kwargs['review_by'], expected)

    @override_settings(INTERVIEW_SCHEDULING_ENABLED=True)
    def test_the_interview_reminder_names_the_same_due_date(self):
        from unittest import mock
        from django.core.management import call_command
        _configure(self.org, 'review_sla_days', 7)   # the floor since org-timing S1 (was 5)
        app = self._assigned_app(self.cohort, 'd1', days_ago=1)
        now = timezone.now()
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            interview_status='booked', interview_start=now + timedelta(minutes=30),
            interview_booked_at=now - timedelta(hours=3))
        with mock.patch('apps.scholarship.emails.send_interview_reminder_email'), \
                mock.patch('apps.scholarship.emails'
                           '.send_reviewer_interview_reminder_email') as rev:
            call_command('send_interview_reminders')
        app.refresh_from_db()
        expected = (app.assigned_at + timedelta(days=7)).date().strftime('%d %b %Y')
        self.assertEqual(rev.call_args.kwargs['verdict_due'], expected)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestPerOrgStaffClocks(TestCase):
    """`temp_password_ttl_days` + `admin_dormant_days` — the staff clocks, per organisation.

    ⚠ ONE TTL, several readers: the invitation's own expiry, the rotate-dead cron and the login
    gate (which reads the number SERVED on the role payload) must all move together when an
    organisation tunes it — a screen saying "still valid" about a password the cron already
    rotated dead is the exact drift the shared derivation exists to prevent."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='sc-org', name='Staff Org')
        cls.oa = PartnerAdmin.objects.create(
            supabase_user_id='sc-oa', role='org_admin', is_active=True,
            owning_organisation=cls.org, name='OrgAdmin SC', email='sc-oa@x.com', first_seen_at=timezone.now())
        cls.rev = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='sc-rev', role='reviewer', is_active=True,
            owning_organisation=cls.org, name='Reviewer SC', email='sc-rev@x.com')

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def test_a_staff_invitations_expiry_follows_the_organisations_ttl(self):
        from apps.scholarship import invitations
        _configure(self.org, 'temp_password_ttl_days', 3)
        inv = invitations.create_or_refresh(
            audience='staff', email='new@x.com', name='New', role='reviewer',
            organisation=self.org)
        self.assertAlmostEqual(
            (inv.expires_at - timezone.now()).total_seconds(), 3 * 86400, delta=10)
        # No organisation → the platform's 7 days, untouched.
        bare = invitations.create_or_refresh(
            audience='staff', email='bare@x.com', name='Bare', role='reviewer',
            organisation=None)
        self.assertAlmostEqual(
            (bare.expires_at - timezone.now()).total_seconds(), 7 * 86400, delta=10)

    def test_the_role_payload_serves_the_callers_resolved_ttl(self):
        _configure(self.org, 'temp_password_ttl_days', 3)
        self._auth('sc-rev')
        body = self.client.get('/api/v1/admin/role/').json()
        self.assertEqual(body['temp_password_ttl_days'], 3)

    def test_the_staff_list_serves_dormant_days_per_row(self):
        _configure(self.org, 'admin_dormant_days', 30)
        self._auth('sc-oa')
        body = self.client.get('/api/v1/admin/admins/').json()
        rows = {r['email']: r for r in body['admins']}
        self.assertEqual(rows['sc-rev@x.com']['dormant_days'], 30)

    @override_settings(SUPABASE_URL='https://sb.test', SUPABASE_SERVICE_ROLE_KEY='sk')
    def test_the_expiry_cron_rotates_on_the_organisations_clock(self):
        # Org TTL 1 day: a 3-day-old unchanged temp password rotates (both sc-org accounts).
        # The SAME age under the platform's 7 days (a NULL-org admin) is left alone.
        from unittest import mock
        from django.core.management import call_command
        _configure(self.org, 'temp_password_ttl_days', 1)
        PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='sc-null', role='reviewer', is_active=True,
            owning_organisation=None, name='Platform Rev', email='sc-null@x.com')
        issued = (timezone.now() - timedelta(days=3)).isoformat()
        meta = {'must_change_password': True, 'temp_password_issued_at': issued}
        # TD-322: the flag's home is app_metadata (the user_metadata branch ends 2026-11-01).
        get = mock.Mock(status_code=200, json=lambda: {'app_metadata': dict(meta)})
        put = mock.Mock(status_code=200)
        with mock.patch('apps.courses.management.commands.expire_temp_passwords'
                        '.http_requests.get', return_value=get), \
                mock.patch('apps.courses.management.commands.expire_temp_passwords'
                           '.http_requests.put', return_value=put) as put_call:
            call_command('expire_temp_passwords')
        rotated_urls = [c.args[0] for c in put_call.call_args_list]
        self.assertEqual(len(rotated_urls), 2)
        self.assertTrue(any('sc-oa' in u for u in rotated_urls))
        self.assertTrue(any('sc-rev' in u for u in rotated_urls))
        self.assertFalse(any('sc-null' in u for u in rotated_urls))


class TestSprintDRegistry(TestCase):
    """The six Sprint D keys exist, every default DELEGATES to the platform's live home, and the
    two ENGINE additions this sprint needed hold: a listed vocabulary, and a cross-field rule."""

    SPRINT_D = {
        'interview_duration_min': 'minutes',
        'interview_window_start_min': 'time_of_day',
        'interview_window_end_min': 'time_of_day',
        'interview_slot_step_min': 'minutes',
        'interview_min_lead_hours': 'hours',
        'interview_reschedule_cutoff_hours': 'hours',
    }

    def test_every_key_is_registered_with_its_group_and_unit(self):
        for key, unit in self.SPRINT_D.items():
            spec = org_config.SETTINGS[key]
            self.assertEqual((spec['group'], spec['unit']), ('interviews', unit), key)
            # `allowed` is OPTIONAL — everything else is the shape the payload builder relies on.
            self.assertEqual(set(spec) - {'allowed'},
                             {'group', 'unit', 'min', 'max', 'default'}, key)

    @override_settings(INTERVIEW_DURATION_MIN=25, INTERVIEW_RESCHEDULE_CUTOFF_HOURS=6)
    def test_defaults_delegate_to_the_live_platform_homes(self):
        # Settings-backed defaults follow an env change with no deploy…
        self.assertEqual(org_config.default('interview_duration_min'), 25)
        self.assertEqual(org_config.default('interview_reschedule_cutoff_hours'), 6)
        # …and the grid's defaults read `scheduling`'s module constants, the one platform home.
        from apps.scholarship import scheduling
        self.assertEqual(org_config.default('interview_window_start_min'),
                         scheduling.SLOT_WINDOW_START_MIN)
        self.assertEqual(org_config.default('interview_window_end_min'),
                         scheduling.SLOT_WINDOW_END_MIN)
        self.assertEqual(org_config.default('interview_slot_step_min'), scheduling.SLOT_STEP_MIN)
        self.assertEqual(org_config.default('interview_min_lead_hours'),
                         scheduling.SLOT_MIN_LEAD_HOURS)

    def test_a_step_that_does_not_divide_an_hour_is_refused(self):
        # 45 is inside min/max and still a lie: `slot_in_window` reads `minute % step`, which
        # cannot describe a 45-minute grid across an hour boundary.
        with self.assertRaises(org_config.OrgConfigError) as caught:
            org_config.validate_values({'interview_slot_step_min': 45})
        self.assertEqual(caught.exception.code, 'not_allowed')
        org_config.validate_values({'interview_slot_step_min': 30})

    def test_a_window_that_closes_before_it_opens_is_refused(self):
        with self.assertRaises(org_config.OrgConfigError) as caught:
            org_config.validate_values({'interview_window_start_min': 18 * 60,
                                        'interview_window_end_min': 9 * 60})
        self.assertEqual((caught.exception.code, caught.exception.key),
                         ('window_inverted', 'interview_window_end_min'))
        # …and the rule resolves the ABSENT side from the platform default, so storing one end
        # alone cannot invert the pair either (closing at 07:00 against a 08:00 default open).
        with self.assertRaises(org_config.OrgConfigError):
            org_config.validate_values({'interview_window_end_min': 7 * 60})
        org_config.validate_values({'interview_window_end_min': 20 * 60})

    def test_the_model_fence_refuses_an_inverted_window_too(self):
        # The endpoint is not the fence — a shell caller meets the same rule (the Sprint A rule).
        org = PartnerOrganisation.objects.create(code='sd-fence', name='Fence Org')
        row = OrganisationConfiguration(organisation=org, values={
            'interview_window_start_min': 20 * 60, 'interview_window_end_min': 10 * 60})
        with self.assertRaises(org_config.OrgConfigError):
            row.save()


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestPerOrgInterviewRules(TestCase):
    """The interview grid, the notice and the cutoff resolve PER APPLICATION, and the browser is
    SERVED the resolved numbers rather than keeping its own copy of them."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='sd-org', name='Interview Org')
        cls.cohort = _org_cohort('sd-a', cls.org)
        cls.null_cohort = _org_cohort('sd-null', None)
        cls.reviewer = PartnerAdmin.objects.create(
            first_seen_at=timezone.now(), supabase_user_id='sd-rev', role='reviewer', is_active=True,
            owning_organisation=cls.org, name='Reviewer SD', email='sd-rev@x.com')

    def _app(self, cohort, suffix):
        from apps.courses.models import StudentProfile
        profile = make_student(supabase_user_id=f'osd-{suffix}', name='Kavi')
        return make_application(
            'profile_complete', cohort=cohort, student=profile,
            notify_email='stu@x.com', assigned_to=self.reviewer)

    @staticmethod
    def _myt(day, hour, minute=0):
        from zoneinfo import ZoneInfo
        from datetime import datetime
        return datetime(2026, 10, day, hour, minute, tzinfo=ZoneInfo('Asia/Kuala_Lumpur'))

    def test_the_window_and_step_are_the_organisations(self):
        from apps.scholarship import scheduling
        _configure(self.org, 'interview_window_start_min', 10 * 60)
        _configure(self.org, 'interview_window_end_min', 16 * 60)
        _configure(self.org, 'interview_slot_step_min', 60)
        nine = self._myt(6, 9)
        ten_thirty = self._myt(6, 10, 30)
        eleven = self._myt(6, 11)
        # Ours: 09:00 is before the window, 10:30 is off the hourly step, 11:00 is good.
        self.assertFalse(scheduling.slot_in_window(nine, self.org))
        self.assertFalse(scheduling.slot_in_window(ten_thirty, self.org))
        self.assertTrue(scheduling.slot_in_window(eleven, self.org))
        # A tenant that tuned nothing keeps the platform grid, where all three are fine.
        for dt in (nine, ten_thirty, eleven):
            self.assertTrue(scheduling.slot_in_window(dt, None), dt)

    def test_the_minimum_notice_is_the_organisations(self):
        from apps.scholarship import scheduling
        _configure(self.org, 'interview_min_lead_hours', 48)
        now = timezone.now()
        in_30h = now + timedelta(hours=30)
        self.assertFalse(scheduling.meets_min_lead(in_30h, now, self.org))
        self.assertTrue(scheduling.meets_min_lead(in_30h, now, None))   # platform 24h

    def test_proposed_slots_carry_the_organisations_interview_length(self):
        from apps.scholarship import scheduling
        _configure(self.org, 'interview_duration_min', 60)
        app = self._app(self.cohort, 'd1')
        starts = [timezone.now() + timedelta(days=n) for n in (3, 4, 5)]
        created = scheduling.propose_slots(app, reviewer=self.reviewer, starts=starts)
        self.assertEqual({s.duration_min for s in created}, {60})
        # The platform default (30) still applies to a tenant that tuned nothing. Different
        # times — the same reviewer already HOLDS the three above (`reviewer_conflict`).
        other = self._app(self.null_cohort, 'd2')
        later = [timezone.now() + timedelta(days=n) for n in (10, 11, 12)]
        created = scheduling.propose_slots(other, reviewer=self.reviewer, starts=later)
        self.assertEqual({s.duration_min for s in created}, {30})

    def test_the_payload_serves_the_grid_the_picker_must_not_mirror(self):
        from apps.scholarship.serializers_admin import interview_schedule_payload
        _configure(self.org, 'interview_window_start_min', 10 * 60)
        _configure(self.org, 'interview_window_end_min', 16 * 60)
        _configure(self.org, 'interview_slot_step_min', 15)
        _configure(self.org, 'interview_min_lead_hours', 48)
        # 6 = the floor since org-timing Sprint 1 narrowed the range (was 3).
        _configure(self.org, 'interview_reschedule_cutoff_hours', 6)
        _configure(self.org, 'interview_duration_min', 60)
        payload = interview_schedule_payload(self._app(self.cohort, 'd3'))
        self.assertEqual(
            {k: payload[k] for k in ('slot_window_start_min', 'slot_window_end_min',
                                     'slot_step_min', 'slot_min_lead_hours',
                                     'reschedule_cutoff_hours', 'interview_duration_min')},
            {'slot_window_start_min': 600, 'slot_window_end_min': 960, 'slot_step_min': 15,
             'slot_min_lead_hours': 48, 'reschedule_cutoff_hours': 6,
             'interview_duration_min': 60})
        # The student's payload is the SAME seam — one serve, both screens.
        platform = interview_schedule_payload(self._app(self.null_cohort, 'd4'))
        self.assertEqual(platform['slot_window_start_min'], 8 * 60)
        self.assertEqual(platform['slot_step_min'], 30)

    def test_the_cutoff_the_email_promises_is_the_cutoff_the_service_enforces(self):
        """One number, two surfaces: `_cutoff_ok` refuses on it and the booked email prints it."""
        from apps.scholarship import emails, scheduling
        # 23h, inside the range org-timing Sprint 1 set (6–24) and under the 24h earliest-slot
        # default (rule R5) — was 48h with a start 30h away.
        _configure(self.org, 'interview_reschedule_cutoff_hours', 23)
        start = timezone.now() + timedelta(hours=18)
        self.assertFalse(scheduling._cutoff_ok(start, timezone.now(), self.org))
        self.assertTrue(scheduling._cutoff_ok(start, timezone.now(), None))   # platform 12h
        sent = {}
        # ⚠ `emails` is a PACKAGE (code health H16): `_send_html` is an attribute of the module
        # that READS it, so patching the re-export shell would rebind a name nothing calls and a
        # real email would go out with this test asserting nothing.
        with mock.patch.object(emails.interview_mail, '_send_html',
                               side_effect=lambda *a, **k: sent.update(html=a[2]) or True):
            emails.send_interview_booked_email(
                'stu@x.com', student_name='Kavi', reviewer_name='Bala', start=start,
                english_only=True, duration_min=30, reschedule_cutoff_hours=23)
        self.assertIn('23', sent.get('html', ''))

    def test_the_propose_endpoint_refuses_outside_the_organisations_window(self):
        from django.test import override_settings as _os
        _configure(self.org, 'interview_window_end_min', 16 * 60)
        app = self._app(self.cohort, 'd5')
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("sd-rev")}')
        url = f'/api/v1/admin/scholarship/applications/{app.id}/interview-slots/'
        late = (timezone.localtime(timezone.now()) + timedelta(days=7)).strftime('%Y-%m-%dT20:00')
        with _os(INTERVIEW_SCHEDULING_ENABLED=True):
            refused = client.post(url, {'slots': [late]}, format='json')
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(refused.json()['code'], 'invalid_slot_time')


class TestSprintERegistry(TestCase):
    """The four Sprint E keys exist, every default DELEGATES to the platform's live home, and the
    MB↔bytes conversion lives in exactly one place."""

    SPRINT_E = {
        'max_doc_size_mb': 'megabytes',
        'max_docs_per_application': 'documents',
        'max_other_docs': 'documents',
        'doc_stage_max_attempts': 'attempts',
    }

    def test_every_key_is_registered_with_its_group_and_unit(self):
        for key, unit in self.SPRINT_E.items():
            spec = org_config.SETTINGS[key]
            self.assertEqual((spec['group'], spec['unit']), ('documents', unit), key)
            self.assertEqual(set(spec) - {'allowed'},
                             {'group', 'unit', 'min', 'max', 'default'}, key)

    @override_settings(MAX_DOC_SIZE_BYTES=12 * 1024 * 1024, MAX_DOCS_PER_APPLICATION=60,
                       MAX_OTHER_DOCS=4, DOC_STAGE_MAX_ATTEMPTS=5)
    def test_defaults_delegate_to_the_live_platform_homes(self):
        self.assertEqual(org_config.default('max_doc_size_mb'), 12)
        self.assertEqual(org_config.default('max_docs_per_application'), 60)
        self.assertEqual(org_config.default('max_other_docs'), 4)
        self.assertEqual(org_config.default('doc_stage_max_attempts'), 5)

    @override_settings(MAX_DOC_SIZE_BYTES=int(8.7 * 1024 * 1024))
    def test_a_platform_size_that_is_not_whole_megabytes_rounds_DOWN(self):
        # The number on screen must never promise more than the server accepts.
        self.assertEqual(org_config.default('max_doc_size_mb'), 8)

    def test_the_megabyte_to_byte_conversion_has_exactly_one_home(self):
        org = PartnerOrganisation.objects.create(code='se-mb', name='MB Org')
        _configure(org, 'max_doc_size_mb', 20)
        self.assertEqual(org_config.max_doc_size_bytes(org), 20 * 1024 * 1024)
        # A tenant that tuned nothing keeps the platform's 8 MB, converted the same way.
        self.assertEqual(org_config.max_doc_size_bytes(None), 8 * 1024 * 1024)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestPerOrgDocumentLimits(TestCase):
    """The three upload caps and the re-upload circuit-breaker resolve PER APPLICATION, and the
    student's uploader is SERVED the numbers rather than keeping its own copy."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='se-org', name='Docs Org')
        cls.cohort = _org_cohort('se-a', cls.org)
        cls.null_cohort = _org_cohort('se-null', None)

    def _app(self, cohort, uid):
        from apps.courses.models import StudentProfile
        # ⚠ An NRIC is required or `SupabaseAuthMiddleware` refuses every student route with
        # 403 `nric_required` before the view is reached.
        profile = make_student(
            supabase_user_id=uid, name='Kavi', nric=f'0501{uid[-6:]:>06}'[:12])
        return make_application(
            'shortlisted', cohort=cohort, student=profile, notify_email='stu@x.com')

    def _client(self, uid):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')
        return c

    def test_the_list_serves_the_organisations_limits(self):
        _configure(self.org, 'max_doc_size_mb', 20)
        _configure(self.org, 'max_docs_per_application', 12)
        _configure(self.org, 'max_other_docs', 2)
        self._app(self.cohort, 'se-stu')
        body = self._client('se-stu').get('/api/v1/scholarship/documents/').json()
        self.assertEqual(body['limits'], {'max_doc_size_mb': 20,
                                          'max_docs_per_application': 12,
                                          'max_other_docs': 2})
        # A tenant that tuned nothing is served the platform defaults, not a blank.
        self._app(self.null_cohort, 'se-null-stu')
        plain = self._client('se-null-stu').get('/api/v1/scholarship/documents/').json()
        self.assertEqual(plain['limits'],
                         {'max_doc_size_mb': 8, 'max_docs_per_application': 40,
                          'max_other_docs': 10})

    def test_the_size_refusal_uses_the_organisations_cap_and_reports_it(self):
        _configure(self.org, 'max_doc_size_mb', 2)
        self._app(self.cohort, 'se-size')
        r = post_doc(self._client('se-size'), {
            'doc_type': 'ic', 'storage_path': 'b40/se/ic.jpg', 'original_filename': 'ic.jpg',
            'content_type': 'image/jpeg', 'size': 3 * 1024 * 1024}, format='json')
        self.assertEqual(r.status_code, 400)
        body = r.json()
        self.assertEqual(body['error'], 'file_too_large')
        # The refusal names the SAME number the uploader was served — the message the student
        # reads is built from this, so a mismatch here is a contradiction on screen.
        self.assertEqual(body['max_mb'], 2)

    def test_the_other_and_total_caps_are_the_organisations(self):
        from apps.scholarship.models import ApplicantDocument
        _configure(self.org, 'max_other_docs', 1)
        _configure(self.org, 'max_docs_per_application', 5)
        app = self._app(self.cohort, 'se-caps')
        ApplicantDocument.objects.create(
            application=app, doc_type='other', storage_path='b40/se/o1.jpg',
            original_filename='o1.jpg', content_type='image/jpeg', size=10, request_code='r1')
        client = self._client('se-caps')
        refused = post_doc(client, {
            'doc_type': 'other', 'storage_path': 'b40/se/o2.jpg', 'original_filename': 'o2.jpg',
            'content_type': 'image/jpeg', 'size': 10, 'request_code': 'r2'}, format='json')
        self.assertEqual((refused.status_code, refused.json()['error'], refused.json()['max']),
                         (400, 'other_doc_limit_reached', 1))
        # Fill the total (5 live docs), so the next NEW slot is refused on the total cap.
        for n, dt in enumerate(('ic', 'bc', 'epf', 'salary_slip')):
            ApplicantDocument.objects.create(
                application=app, doc_type=dt, storage_path=f'b40/se/{dt}.jpg',
                original_filename=f'{dt}.jpg', content_type='image/jpeg', size=10)
        full = post_doc(client, {
            'doc_type': 'parent_ic', 'storage_path': 'b40/se/pic.jpg',
            'original_filename': 'pic.jpg', 'content_type': 'image/jpeg', 'size': 10},
            format='json')
        self.assertEqual((full.status_code, full.json()['error'], full.json()['max']),
                         (400, 'doc_limit_reached', 5))

    def test_the_reupload_breaker_trips_on_the_organisations_count(self):
        from apps.scholarship.models import ApplicantDocument, ResolutionItem
        from apps.scholarship.views import _stage_attempts_exhausted
        from django.conf import settings as django_settings
        _configure(self.org, 'doc_stage_max_attempts', 2)
        app = self._app(self.cohort, 'se-breaker')
        doc = ApplicantDocument.objects.create(
            application=app, doc_type='ic', storage_path='b40/se/ic2.jpg',
            original_filename='ic.jpg', content_type='image/jpeg', size=10)
        ResolutionItem.objects.create(
            application=app, code='ic_unreadable', status='open', params={'attempts': 1})
        # Org says 2: this (the 2nd) failure is the last one we ask about.
        self.assertTrue(_stage_attempts_exhausted(app, doc, django_settings))
        # The platform's 3 would still be looping at this point — proving the read is per-org.
        other = self._app(self.null_cohort, 'se-breaker-null')
        other_doc = ApplicantDocument.objects.create(
            application=other, doc_type='ic', storage_path='b40/se/ic3.jpg',
            original_filename='ic.jpg', content_type='image/jpeg', size=10)
        ResolutionItem.objects.create(
            application=other, code='ic_unreadable', status='open', params={'attempts': 1})
        self.assertFalse(_stage_attempts_exhausted(other, other_doc, django_settings))


class TestSprintFRegistry(TestCase):
    """The two Sprint F keys exist and delegate — and the SIGNATORY is deliberately absent."""

    SPRINT_F = ('sign_accept_deadline_days', 'sign_reminder_days')

    def test_every_key_is_registered_with_its_group_and_unit(self):
        for key in self.SPRINT_F:
            spec = org_config.SETTINGS[key]
            self.assertEqual((spec['group'], spec['unit']), ('agreements', 'days'), key)
            self.assertEqual(set(spec) - {'allowed'},
                             {'group', 'unit', 'min', 'max', 'default'}, key)

    @override_settings(SIGN_ACCEPT_DEADLINE_DAYS=45, BURSARY_SIGN_REMINDER_DAYS=7)
    def test_defaults_delegate_to_the_live_platform_homes(self):
        self.assertEqual(org_config.default('sign_accept_deadline_days'), 45)
        self.assertEqual(org_config.default('sign_reminder_days'), 7)

    def test_the_foundation_signatory_is_NOT_a_tab_setting(self):
        """⚠ A GUARD, NOT A COINCIDENCE. The signatory lives on `ContractTemplate`
        (`counterparty_*`), which is already per organisation and is what prints on the
        agreement. A key here would be a SECOND home for the same fact — and the tab would
        quietly disagree with the signed PDF. The roadmap's Sprint F line asked for exactly
        this and was out of date; if someone re-reads it and adds the key, this fails."""
        for forbidden in ('foundation_signatory_name', 'foundation_signatory_title',
                          'foundation_signatory_nric', 'foundation_notify_email'):
            self.assertNotIn(forbidden, org_config.SETTINGS)

    def test_the_dead_signatory_settings_are_gone(self):
        """They were read by nothing after Sprint 5 moved the party onto the template. Left in
        place they read as the way to correct a name on an agreement, which they were not."""
        from django.conf import settings as django_settings
        for dead in ('FOUNDATION_SIGNATORY_NAME', 'FOUNDATION_SIGNATORY_TITLE',
                     'FOUNDATION_SIGNATORY_NRIC'):
            self.assertFalse(hasattr(django_settings, dead), dead)


class TestPerOrgAgreementClocks(TestCase):
    """`sign_accept_deadline_days` and `sign_reminder_days` resolve PER APPLICATION."""

    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='sf-org', name='Agreement Org')
        cls.cohort = _org_cohort('sf-a', cls.org)
        cls.null_cohort = _org_cohort('sf-null', None)

    def _app(self, cohort, uid):
        from apps.courses.models import StudentProfile
        profile = make_student(supabase_user_id=uid, name='Kavi')
        return make_application(
            'awarded', cohort=cohort, student=profile, notify_email='stu@x.com')

    def _offer(self, app):
        from apps.scholarship.models import Sponsor, Sponsorship
        sponsor = Sponsor.objects.create(
            supabase_user_id=f'sf-spon-{app.id}', name='Jane Sponsor',
            email=f'jane{app.id}@sponsor.example', phone='0123', source='friend',
            consent_at=timezone.now(), status='approved')
        return Sponsorship.objects.create(
            application=app, sponsor=sponsor, status='offered',
            offered_at=timezone.now(), amount=5000)

    def test_the_accept_clock_arms_on_the_organisations_window(self):
        from apps.scholarship import sponsorship
        _configure(self.org, 'sign_accept_deadline_days', 14)   # the floor since org-timing S1 (was 7)
        app = self._app(self.cohort, 'sf-a1')
        self._offer(app)
        now = timezone.now()
        deadline = sponsorship.arm_sign_deadline(app, now=now)
        self.assertEqual((deadline - now).days, 14)
        # A tenant that tuned nothing keeps the platform's 30.
        other = self._app(self.null_cohort, 'sf-a2')
        self._offer(other)
        self.assertEqual((sponsorship.arm_sign_deadline(other, now=now) - now).days, 30)

    @override_settings(BURSARY_AGREEMENT_ENABLED=True)
    def test_the_signing_reminder_interval_is_resolved_per_application(self):
        """⚠ THE INTERVAL USED TO BE HOISTED ABOVE THE LOOP. One sweep spans every tenant, so a
        single interval would apply one organisation's cadence to all of them. Here the tuned
        org (2 days — the floor since org-timing Sprint 1; was 1) is due for a nudge and the
        platform org (3 days) is not, in the SAME run."""
        from unittest import mock
        from datetime import timedelta
        from apps.scholarship import bursary
        from apps.scholarship.models import BursaryAgreement
        _configure(self.org, 'sign_reminder_days', 2)
        signed = timezone.now() - timedelta(days=2, hours=12)
        for cohort, uid in ((self.cohort, 'sf-r1'), (self.null_cohort, 'sf-r2')):
            app = self._app(cohort, uid)
            ag = BursaryAgreement.objects.create(application=app)
            BursaryAgreement.objects.filter(pk=ag.pk).update(guarantor_signed_at=signed)
        # `emails` is imported INSIDE the sweep, so patch the module itself — `bursary.emails`
        # is not an attribute of `bursary`.
        from apps.scholarship import emails as scholarship_emails
        with mock.patch.object(scholarship_emails, 'send_countersign_pending_email',
                               return_value=True), \
                mock.patch.object(bursary, 'foundation_notify_emails',
                                  return_value=['ops@x.com']):
            summary = bursary.send_signing_reminders()
        # Only the org whose cadence is 2 days has come due at 2.5 days old.
        self.assertEqual(summary['countersign'], 1)
        nudged = set(BursaryAgreement.objects
                     .filter(countersign_reminded_at__isnull=False)
                     .values_list('application__profile_id', flat=True))
        self.assertEqual(nudged, {'sf-r1'})
