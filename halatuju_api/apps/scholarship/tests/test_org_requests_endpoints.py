"""Requests space — admin endpoint tests (Sprint 15, Phase 2).

Two-org isolation + cross-org 404s, REAL 403s for the wrong roles on list/detail/one write, the
flag-off dark ship (404 on EVERY route), and the exact-key ORG-payload snapshot proving the AI
draft (ai_*) + triage never leak to an org. The AI seam is never called live (no GEMINI_API_KEY
in the test settings → the create auto-run swallows a ContractsError).
"""
from unittest import mock

import jwt
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.courses.models import PartnerAdmin, PartnerOrganisation
from apps.scholarship.models import OrgRequest

TEST_JWT_SECRET = 'test-supabase-jwt-secret'
BASE = '/api/v1/admin/scholarship/requests/'


def _leaf_values(obj):
    """Every scalar inside a JSON payload, at any depth — so a test can ask whether a VALUE was
    served without matching a substring of some other value (TD-307)."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _leaf_values(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _leaf_values(v)
    else:
        yield obj


def _token(uid):
    return jwt.encode({'sub': uid, 'aud': 'authenticated', 'role': 'authenticated'},
                      TEST_JWT_SECRET, algorithm='HS256')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   REQUESTS_ENABLED=True)
class _Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org_a = PartnerOrganisation.objects.create(code='req-a', name='Org A')
        cls.org_b = PartnerOrganisation.objects.create(code='req-b', name='Org B')
        cls.oa_a = PartnerAdmin.objects.create(
            supabase_user_id='oa-a', role='org_admin', is_active=True,
            owning_organisation=cls.org_a, name='OrgAdmin A', email='oaa@x.com', first_seen_at=timezone.now())
        cls.oa_b = PartnerAdmin.objects.create(
            supabase_user_id='oa-b', role='org_admin', is_active=True,
            owning_organisation=cls.org_b, name='OrgAdmin B', email='oab@x.com', first_seen_at=timezone.now())
        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='sup', role='super', is_active=True,
            name='Super', email='sup@x.com')
        # Every other B40 role, bound to org A — all must be refused (403) on the requests surface.
        for role in ('admin', 'reviewer', 'qc', 'finance'):
            PartnerAdmin.objects.create(
                supabase_user_id=f'{role}-a', role=role, is_active=True,
                owning_organisation=cls.org_a, name=role, email=f'{role}@x.com', first_seen_at=timezone.now())
        PartnerAdmin.objects.create(
            supabase_user_id='partner-a', role='partner', is_active=True,
            org=cls.org_a, name='partner', email='partner@x.com')

        cls.req_a = OrgRequest.objects.create(
            organisation=cls.org_a, submitted_by=cls.oa_a, kind='feature',
            title='A feature', description='org A wants a page')
        cls.req_b = OrgRequest.objects.create(
            organisation=cls.org_b, submitted_by=cls.oa_b, kind='bug',
            title='B bug', description='org B hit a crash')

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')


class TestOrgIsolation(_Base):
    def test_list_scoped_to_own_org(self):
        self._auth('oa-a')
        ids = {r['id'] for r in self.client.get(BASE).json()['requests']}
        self.assertEqual(ids, {self.req_a.id})

    def test_super_sees_all(self):
        self._auth('sup')
        ids = {r['id'] for r in self.client.get(BASE).json()['requests']}
        self.assertEqual(ids, {self.req_a.id, self.req_b.id})

    def test_cross_org_detail_404(self):
        self._auth('oa-a')
        self.assertEqual(self.client.get(f'{BASE}{self.req_b.id}/').status_code, 404)

    def test_cross_org_write_404(self):
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_b.id}/defer/', {}, format='json')
        self.assertEqual(r.status_code, 404)

    def test_own_org_detail_200(self):
        self._auth('oa-a')
        self.assertEqual(self.client.get(f'{BASE}{self.req_a.id}/').status_code, 200)


class TestRoleDenials(_Base):
    """admin / reviewer / qc / partner / finance are REAL 403s on list + detail + one write."""
    DENIED = ('admin-a', 'reviewer-a', 'qc-a', 'partner-a', 'finance-a')

    def test_list_403(self):
        for uid in self.DENIED:
            self._auth(uid)
            self.assertEqual(self.client.get(BASE).status_code, 403, uid)

    def test_detail_403(self):
        for uid in self.DENIED:
            self._auth(uid)
            self.assertEqual(self.client.get(f'{BASE}{self.req_a.id}/').status_code, 403, uid)

    def test_write_403(self):
        for uid in self.DENIED:
            self._auth(uid)
            r = self.client.post(f'{BASE}{self.req_a.id}/defer/', {}, format='json')
            self.assertEqual(r.status_code, 403, uid)

    def test_super_side_denied_to_org_admin(self):
        # The owner actions are super-only: an org_admin is 403 on triage/quote/etc.
        self._auth('oa-a')
        for verb in ('triage', 'quote', 'schedule', 'done', 'ai-rerun'):
            r = self.client.post(f'{BASE}{self.req_a.id}/{verb}/', {}, format='json')
            self.assertEqual(r.status_code, 403, verb)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   REQUESTS_ENABLED=False)
class TestFlagOff(TestCase):
    """Dark ship: every route 404s while REQUESTS_ENABLED is off — even for a super."""
    @classmethod
    def setUpTestData(cls):
        cls.org = PartnerOrganisation.objects.create(code='req-off', name='Off')
        cls.oa = PartnerAdmin.objects.create(
            supabase_user_id='oa-off', role='org_admin', is_active=True,
            owning_organisation=cls.org, name='OA', email='oa@off.com', first_seen_at=timezone.now())
        cls.super = PartnerAdmin.objects.create(
            supabase_user_id='sup-off', role='super', is_active=True,
            name='S', email='s@off.com')
        cls.req = OrgRequest.objects.create(
            organisation=cls.org, submitted_by=cls.oa, kind='feature',
            title='t', description='d')

    def setUp(self):
        self.client = APIClient()

    def _auth(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token(uid)}')

    def test_every_route_404(self):
        pk = self.req.id
        gets = [BASE, f'{BASE}count/', f'{BASE}{pk}/']
        posts = [BASE, f'{BASE}{pk}/answer/', f'{BASE}{pk}/approve/', f'{BASE}{pk}/defer/',
                 f'{BASE}{pk}/modify/', f'{BASE}{pk}/decline/', f'{BASE}{pk}/triage/',
                 f'{BASE}{pk}/quote/', f'{BASE}{pk}/requote/', f'{BASE}{pk}/schedule/',
                 f'{BASE}{pk}/analysis/', f'{BASE}{pk}/analysis/1/approve/',
                 f'{BASE}{pk}/done/', f'{BASE}{pk}/ai-rerun/']
        for uid in ('oa-off', 'sup-off'):
            self._auth(uid)
            for url in gets:
                self.assertEqual(self.client.get(url).status_code, 404, f'{uid} GET {url}')
            for url in posts:
                self.assertEqual(self.client.post(url, {}, format='json').status_code, 404,
                                 f'{uid} POST {url}')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestDarkByDefault(TestCase):
    """Dark-ship proof: with NO REQUESTS_ENABLED override the feature is off by the settings
    default, so a super still 404s on the list. This is the zero-config production state — the
    coordinator flips the flag only after prod smoke + owner copy review."""
    def setUp(self):
        self.client = APIClient()

    def test_default_is_dark(self):
        from django.conf import settings
        self.assertFalse(getattr(settings, 'REQUESTS_ENABLED', False))
        PartnerAdmin.objects.create(
            supabase_user_id='dbd-su', role='super', is_active=True,
            name='S', email='s@dbd.com')
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {_token("dbd-su")}')
        self.assertEqual(self.client.get(BASE).status_code, 404)


class TestOrgPayloadAllowlist(_Base):
    """The exact ORG-facing key set. A snapshot, so a new field becomes a deliberate decision
    rather than a quiet widening — and so a REMOVAL has to be made twice as well.

    ⚠ The invariant is no longer "no `ai_*` at all". Per TD-202 (owner, 2026-07-30) the reviewer's
    REASONING is sent and its HOURS are not, so the three `ai_draft_*` fields split three ways;
    `test_the_ai_split_is_exact` below is the one that states the rule.
    """
    ORG_KEYS = {
        'id', 'kind', 'title', 'description', 'component', 'urgency', 'steps_to_reproduce',
        # 'clarifications' RETIRED 2026-07-31 (TD-201) in favour of 'comments' — a table with an
        # author and a VISIBILITY, which a JSON list of {question, answer} pairs could not carry.
        # The org payload gets SHARED comments only; that row filter lives in
        # org_requests.comments_for, because an allowlist guards FIELDS and this leak would be a ROW.
        'status', 'comments',
        # ADDED 2026-07-30 (TD-202): the reviewer's reasoning + which model wrote it. Its HOURS
        # stay out — an unreliable number presented as the basis of a price is worse than none.
        'ai_draft_note', 'ai_draft_model', 'ai_draft_at',
        # 'quote_margin_pct' REMOVED 2026-07-30 (owner: "do not mention the margin"). Dropped from
        # the payload rather than hidden in the UI — this snapshot failing is the allowlist doing
        # its job, and the removal is the deliberate change it asked us to confirm.
        'quote_hours', 'quote_note', 'quoted_at', 'approved_at',
        'scheduled_for', 'decline_reason', 'created_at', 'updated_at', 'submitted_by_name',
        'attachments',
    }

    def test_org_detail_exact_key_set(self):
        # Give the request an AI draft + triage so a leak would actually show up.
        self.req_a.ai_draft_kind = 'feature'
        self.req_a.ai_draft_hours = 9
        self.req_a.ai_draft_note = 'secret estimate'
        self.req_a.triaged_kind = 'bug'
        self.req_a.triage_note = 'owner-only note'
        self.req_a.save()
        self._auth('oa-a')
        body = self.client.get(f'{BASE}{self.req_a.id}/').json()
        self.assertEqual(set(body), self.ORG_KEYS)

    def test_the_ai_split_is_exact(self):
        """TD-202: the reasoning goes to the org, the hours and the owner's triage do not.

        The gap this closed: the owner filed request #4 as an org_admin and saw silence. The
        reviewer had answered in 21 seconds with an accurate reading of the bug — into a room the
        requester was not in. So "share the reasoning" is the fix; "share the estimate" is not,
        because the model has no codebase context and has been wrong by a factor of six.
        """
        self.req_a.ai_draft_note = 'reasoning the org SHOULD read'
        self.req_a.ai_draft_hours = 9
        self.req_a.ai_draft_kind = 'feature'
        self.req_a.ai_draft_lane = 'sprint'
        self.req_a.triaged_kind = 'bug'
        self.req_a.lane = 'small_change'
        self.req_a.triage_note = 'owner-only note'
        self.req_a.save()
        self._auth('oa-a')
        body = self.client.get(f'{BASE}{self.req_a.id}/').json()

        # SENT — the justification for the price.
        self.assertEqual(body['ai_draft_note'], 'reasoning the org SHOULD read')

        # WITHHELD — each for its own reason, all three stated in the serializer docstring.
        for banned in ('ai_draft_hours', 'ai_draft_kind', 'ai_draft_lane',
                       'triaged_kind', 'lane', 'triage_note'):
            self.assertNotIn(banned, body, banned)

        # And not smuggled in as a VALUE either — the number and the private note are the two
        # things whose absence actually matters. ⚠ TD-307 (2026-10-01): this used to search the
        # whole payload TEXT for '9.0', and a timestamp such as '…T09:50:19.008447+08:00' contains
        # it, so the test failed on a clock. Values are compared as values, not as a substring.
        values = list(_leaf_values(body))
        self.assertNotIn('owner-only note', values)
        self.assertNotIn(9.0, [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)])
        self.assertNotIn('9.0', [v for v in values if isinstance(v, str)])
        self.assertNotIn('9', [v for v in values if isinstance(v, str)])

    def test_super_sees_owner_payload(self):
        self._auth('sup')
        body = self.client.get(f'{BASE}{self.req_a.id}/').json()
        self.assertIn('ai_draft_hours', body)
        self.assertIn('organisation_name', body)


class TestOneLabelForBothViews(_Base):
    """⚠ **THE TAG DECIDES WHETHER THEY ARE CHARGED, so both views must read the same word.**

    The owner read BrightPath's own screen on 2026-10-29: request 14, filed a bug, triaged a
    FEATURE and billed RM46 in August, still said "Bug report" to them while the super's screen
    said "Feature". Both pages run the same `effectiveKind` (`triaged_kind || kind`); only the
    DATA differed, because the org payload withheld the triage as "the owner's private judgement"
    — a 2026-07-30 ruling made when triage was internal routing and billing did not exist.

    Nine live requests differ between filed and final (7 bug→feature, 2 feature→bug), and a
    customer who follows `(REQ-14)` off an invoice must land on something labelled the way it was
    charged.
    """

    def org_kind(self, req):
        self._auth('oa-a')
        return self.client.get(f'{BASE}{req.id}/').json()['kind']

    def super_effective_kind(self, req):
        self._auth('sup')
        body = self.client.get(f'{BASE}{req.id}/').json()
        return body['triaged_kind'] or body['kind']          # what the super's screen computes

    def test_a_bug_triaged_into_a_feature_reads_feature_to_the_organisation(self):
        """Request 14's exact shape — the one that was billed while reading "Bug report"."""
        self.req_a.kind = 'bug'
        self.req_a.triaged_kind = 'feature'
        self.req_a.save()
        self.assertEqual(self.org_kind(self.req_a), 'feature')

    def test_a_feature_triaged_into_a_bug_reads_bug_to_the_organisation(self):
        """The other direction (requests 36 and 49): now free, and it must not still say
        "Feature" or they will expect a charge that never comes."""
        self.req_a.kind = 'feature'
        self.req_a.triaged_kind = 'bug'
        self.req_a.save()
        self.assertEqual(self.org_kind(self.req_a), 'bug')

    def test_the_two_views_agree_in_every_combination(self):
        for filed, triaged in (('bug', 'feature'), ('feature', 'bug'),
                               ('bug', 'bug'), ('feature', 'feature'), ('feature', '')):
            with self.subTest(filed=filed, triaged=triaged):
                self.req_a.kind = filed
                self.req_a.triaged_kind = triaged
                self.req_a.save()
                self.assertEqual(self.org_kind(self.req_a),
                                 self.super_effective_kind(self.req_a))

    def test_before_triage_the_organisation_still_sees_what_it_filed(self):
        self.req_a.kind = 'bug'
        self.req_a.triaged_kind = ''
        self.req_a.save()
        self.assertEqual(self.org_kind(self.req_a), 'bug')

    def test_the_change_itself_is_not_shown_and_adds_no_key(self):
        """⚠ Owner, 2026-10-29: *"They don't have to see the details of the label change. It
        should simply say the final label."* So the triage REPLACES `kind` rather than arriving
        beside it — which is also why the allowlist's exact key set does not move, and why the
        screen's `filedKindDiffers()` stays false with no special case."""
        self.req_a.kind = 'bug'
        self.req_a.triaged_kind = 'feature'
        self.req_a.triage_note = 'owner-only note'
        self.req_a.lane = 'small_change'
        self.req_a.save()
        self._auth('oa-a')
        body = self.client.get(f'{BASE}{self.req_a.id}/').json()
        self.assertEqual(set(body), TestOrgPayloadAllowlist.ORG_KEYS)
        for still_private in ('triaged_kind', 'lane', 'triage_note'):
            self.assertNotIn(still_private, body, still_private)
        self.assertNotIn('owner-only note', list(_leaf_values(body)))

    def test_the_list_agrees_with_the_detail(self):
        """The invoice links to the detail, but the organisation reads the LIST first — two
        labels for one request on two of its own screens is the same fault again."""
        self.req_a.kind = 'bug'
        self.req_a.triaged_kind = 'feature'
        self.req_a.save()
        self._auth('oa-a')
        rows = self.client.get(BASE).json()['requests']
        row = next(r for r in rows if r['id'] == self.req_a.id)
        self.assertEqual(row['kind'], 'feature')


class TestHappyPath(_Base):
    def test_create_scoped_to_caller_org(self):
        self._auth('oa-a')
        r = self.client.post(BASE, {'kind': 'bug', 'title': 'New', 'description': 'broken'},
                             format='json')
        self.assertEqual(r.status_code, 201)
        created = OrgRequest.objects.get(id=r.json()['id'])
        self.assertEqual(created.organisation_id, self.org_a.id)
        self.assertEqual(created.submitted_by_id, self.oa_a.id)

    def test_super_create_needs_org_id(self):
        self._auth('sup')
        r = self.client.post(BASE, {'kind': 'bug', 'title': 'x', 'description': 'y'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'org_required')

    def test_owner_flow_triage_quote_accept(self):
        self._auth('sup')
        pk = self.req_a.id
        self.assertEqual(self.client.post(
            f'{BASE}{pk}/triage/', {'triaged_kind': 'feature', 'lane': 'sprint'},
            format='json').status_code, 200)
        # TD-204: a quote needs an approved analysis citing files behind it. Staged and
        # approved over the wire here, so this case also covers the two new endpoints.
        self.assertEqual(self.client.post(
            f'{BASE}{pk}/analysis/',
            {'body': 'Reuses the existing engine.', 'estimated_hours': '4.0',
             'cited_files': ['apps/scholarship/org_requests.py']},
            format='json').status_code, 200)
        aid = self.client.get(f'{BASE}{pk}/').json()['analyses'][0]['id']
        self.assertEqual(self.client.post(
            f'{BASE}{pk}/analysis/{aid}/approve/', {}, format='json').status_code, 200)
        self.assertEqual(self.client.post(
            f'{BASE}{pk}/quote/', {'hours': 10, 'note': 'a page'}, format='json').status_code, 200)
        # org_admin accepts
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{pk}/approve/', {}, format='json')
        self.assertEqual(r.status_code, 200)
        self.req_a.refresh_from_db()
        self.assertEqual(self.req_a.status, 'approved')

    def test_quote_bug_is_free_400(self):
        self._auth('sup')
        pk = self.req_b.id if False else self.req_a.id
        self.client.post(f'{BASE}{pk}/triage/', {'triaged_kind': 'bug', 'lane': 'small_change'},
                         format='json')
        r = self.client.post(f'{BASE}{pk}/quote/', {'hours': 3}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'], 'bug_is_free')

    def test_count_super_global_submitted(self):
        self._auth('sup')
        self.assertEqual(self.client.get(f'{BASE}count/').json()['count'], 2)  # both submitted

    # ── TD-205: the badge also counts a request stuck WAITING FOR AN ANALYSIS ────────────
    def _count(self):
        return self.client.get(f'{BASE}count/').json()['count']

    def test_a_triaged_FEATURE_with_no_analysis_still_counts(self):
        # It cannot be quoted at all until an analysis is approved (`analysis_required`), so it is
        # stuck by construction — and before TD-205 nothing anywhere said so. Requests #5–#8 sat
        # unnoticed on production for two days, which is what made this real rather than theoretical.
        self._auth('sup')
        self.client.post(f'{BASE}{self.req_a.id}/triage/',
                         {'triaged_kind': 'feature', 'lane': 'sprint'}, format='json')
        self.assertEqual(self._count(), 2, 'still waiting on us, just at a later step')

    def test_an_APPROVED_analysis_clears_it(self):
        self._auth('sup')
        self.client.post(f'{BASE}{self.req_a.id}/triage/',
                         {'triaged_kind': 'feature', 'lane': 'sprint'}, format='json')
        r = self.client.post(f'{BASE}{self.req_a.id}/analysis/',
                             {'body': 'It reuses the existing engine.',
                              'cited_files': ['apps/scholarship/org_requests.py']}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self._count(), 2, 'a DRAFT is not an answer — still waiting')
        aid = self.req_a.analyses.get().id
        self.client.post(f'{BASE}{self.req_a.id}/analysis/{aid}/approve/', {}, format='json')
        self.assertEqual(self._count(), 1, 'approved and posted — no longer waiting on us')

    def test_a_triaged_BUG_does_NOT_count(self):
        # A bug is free and schedulable straight from triage, so it waits on a DECISION, not on an
        # analysis. Counting it would make the badge mean "requests that exist".
        self._auth('sup')
        self.client.post(f'{BASE}{self.req_a.id}/triage/',
                         {'triaged_kind': 'bug', 'lane': 'small_change'}, format='json')
        self.assertEqual(self._count(), 1)

    def test_a_SUPERSEDED_analysis_does_not_clear_it(self):
        # `modify()` supersedes: the description the analysis was written against no longer exists,
        # so the request is waiting on us again and the badge must say so.
        self._auth('sup')
        self.client.post(f'{BASE}{self.req_a.id}/triage/',
                         {'triaged_kind': 'feature', 'lane': 'sprint'}, format='json')
        self.client.post(f'{BASE}{self.req_a.id}/analysis/',
                         {'body': 'b', 'cited_files': ['apps/scholarship/org_requests.py']},
                         format='json')
        aid = self.req_a.analyses.get().id
        self.client.post(f'{BASE}{self.req_a.id}/analysis/{aid}/approve/', {}, format='json')
        self.assertEqual(self._count(), 1)
        self.req_a.analyses.update(superseded_at=timezone.now())
        self.assertEqual(self._count(), 2, 'superseded is not approved')

    def test_a_draft_ALONGSIDE_an_approved_one_does_not_resurrect_the_badge(self):
        # The shape most likely to break this query later: one approved analysis and one draft on
        # the same request. Any rewrite that asks "is there an analysis that ISN'T approved?"
        # instead of "is there no approved one?" counts this request and the badge then lies about
        # work already done. (A single multi-condition `.exclude()` also passes — that was checked
        # rather than assumed — but chained `.exclude(a).exclude(b)` would not.)
        self._auth('sup')
        self.client.post(f'{BASE}{self.req_a.id}/triage/',
                         {'triaged_kind': 'feature', 'lane': 'sprint'}, format='json')
        for body in ('first', 'second'):
            self.client.post(f'{BASE}{self.req_a.id}/analysis/',
                             {'body': body, 'cited_files': ['apps/scholarship/org_requests.py']},
                             format='json')
        first = self.req_a.analyses.order_by('id').first()
        self.client.post(f'{BASE}{self.req_a.id}/analysis/{first.id}/approve/', {}, format='json')
        self.assertEqual(self.req_a.analyses.count(), 2)
        self.assertEqual(self._count(), 1, 'one approved is enough, whatever else is lying around')

    def test_count_org_admin_scoped(self):
        # org A has one submitted (no attention item yet) → 0; make it quoted → 1.
        self._auth('oa-a')
        self.assertEqual(self.client.get(f'{BASE}count/').json()['count'], 0)
        self.req_a.status = 'quoted'
        self.req_a.save()
        self.assertEqual(self.client.get(f'{BASE}count/').json()['count'], 1)

    def test_ai_rerun_503_when_unconfigured(self):
        # No GEMINI_API_KEY in test settings → the seam raises → mapped to 503, never a 500.
        self._auth('sup')
        r = self.client.post(f'{BASE}{self.req_a.id}/ai-rerun/', {}, format='json')
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()['code'], 'triage_ai_unconfigured')


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   REQUESTS_ENABLED=True)
class TestAnsweringThroughTheEndpoint(_Base):
    """BrightPath request #15 — answering, sent the way a person sends it.

    ⚠ THIS FILE ALREADY TESTED THE `/answer/` ROUTE AND STILL MISSED AN 18-DAY OUTAGE. It listed
    the URL in the dark-ship 404 sweep and in the role fence, so the route was 'covered' — but
    nothing ever POSTed a real answer with the flag on and the right role. The service had its own
    tests and passed them; the view called it with a parameter the service had dropped on
    2026-07-31 (`index`, renamed to `comment_id`), so every real answer raised TypeError and 500-ed
    while every test stayed green. **A gap between two well-tested halves is invisible to tests of
    either half.**

    So these cases deliberately go through the URL, as an org_admin, with the flag on, and assert
    what came out the far end — not merely that the door was locked to the wrong people.
    """

    def _ask(self, req, body='Which dashboard?'):
        from apps.scholarship import org_requests
        return org_requests.post_comment(
            req, None, body, author_kind=org_requests.AUTHOR_AI, awaiting_reply=True)

    def test_an_answer_SAVES(self):
        # The whole bug in one assertion: it used to 500 here.
        self._ask(self.req_a)
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_a.id}/answer/',
                             {'answer': 'The monthly one.'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('The monthly one.', [c.body for c in self.req_a.comments.all()])

    def test_the_answer_is_ATTRIBUTED_to_whoever_sent_it(self):
        # `admin` was not passed either, so a saved answer would have been authored by nobody —
        # a second defect hiding behind the first, and invisible until the first was fixed.
        self._ask(self.req_a)
        self._auth('oa-a')
        self.client.post(f'{BASE}{self.req_a.id}/answer/', {'answer': 'Mine.'}, format='json')
        saved = self.req_a.comments.get(body='Mine.')
        self.assertEqual(saved.author_admin, self.oa_a)
        self.assertEqual(saved.author_kind, 'org')

    def test_it_SETTLES_the_question_it_answered(self):
        q = self._ask(self.req_a)
        self._auth('oa-a')
        self.client.post(f'{BASE}{self.req_a.id}/answer/', {'answer': 'Done.'}, format='json')
        q.refresh_from_db()
        self.assertFalse(q.awaiting_reply)
        self.assertIsNotNone(q.replied_at)

    def test_naming_a_question_stamps_THAT_one_and_the_reply_still_settles_the_rest(self):
        """⚠ `comment_id` CHOOSES WHAT THE ANSWER IS AGAINST — it does NOT ration what closes.

        Both rules are deliberate and they meet here. `answer_clarification` stamps the question
        you named; `_settle_open_questions` then clears every question standing before your reply,
        because `awaiting_reply` means "the ball is in the requester's court" and once they have
        spoken that is false for all of them (owner, 2026-07-31).

        So passing `comment_id` does not leave older questions hanging, and a reader should not
        expect it to. It is recorded here because the natural assumption is the opposite, and a
        future change that "fixed" one of these two rules would silently break the other.
        """
        first = self._ask(self.req_a, 'First question?')
        third = self._ask(self.req_a, 'Third question?')
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_a.id}/answer/',
                             {'answer': 'Answering the third.', 'comment_id': third.id},
                             format='json')
        self.assertEqual(r.status_code, 200, r.content)
        first.refresh_from_db()
        third.refresh_from_db()
        self.assertFalse(third.awaiting_reply, 'the named question is settled')
        self.assertFalse(first.awaiting_reply,
                         'and so is the earlier one — the requester has spoken')

    def test_no_named_question_still_answers_the_oldest(self):
        # The frontend's single reply box sends no id, which is the common case and must keep
        # working exactly as it reads: the oldest open question is the one being answered.
        first = self._ask(self.req_a, 'First question?')
        self._ask(self.req_a, 'Second question?')
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_a.id}/answer/', {'answer': 'Any.'}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        first.refresh_from_db()
        self.assertFalse(first.awaiting_reply)

    def test_a_nonsense_comment_id_is_REFUSED_not_a_500(self):
        # It must not fall through to the oldest either: answering a different question than the
        # one named, while reporting success, is worse than refusing.
        first = self._ask(self.req_a, 'First question?')
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_a.id}/answer/',
                             {'answer': 'x', 'comment_id': 'not-an-id'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('error'), 'not_answerable')
        first.refresh_from_db()
        self.assertTrue(first.awaiting_reply)

    def test_answering_with_nothing_open_is_refused(self):
        self._auth('oa-a')
        r = self.client.post(f'{BASE}{self.req_a.id}/answer/',
                             {'answer': 'nobody asked'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json().get('error'), 'not_answerable')
