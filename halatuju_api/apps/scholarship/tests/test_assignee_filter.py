"""Reviewer Fix B (2026-12-02): the Applications list's "Assigned to" filter is its OWN list.

`assignable-admins/?for=filter[&programme=<gift code>]` serves two groups: the CURRENT reviewers who
may work the gift (membership, then gift, then role, active, signed in) and the PAST holders of its
cases (labelled when never signed in). The plain reply — the per-case assign picker (no QC picker reads
it) — is pinned field for field and must not move. Synthetic "ZZ" names and example.test only.
"""
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
    make_working_admin,
)

ASSIGNABLE = '/api/v1/admin/scholarship/assignable-admins/'
FILTER = ASSIGNABLE + '?for=filter'


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class AssigneeFilterTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org = make_org(code='zz-filter-a')
        cls.other_org = make_org(code='zz-filter-b')
        cls.gift_1 = make_programme(organisation=cls.org, code='zz-gift-1')
        cls.gift_2 = make_programme(organisation=cls.org, code='zz-gift-2')
        cls.other_gift = make_programme(organisation=cls.other_org, code='zz-gift-b')

        def person(role, name, org=None, **kw):
            return make_working_admin(role, owning_org=org or cls.org, name=name,
                                      email=f'{name.lower().replace(" ", ".")}@example.test', **kw)

        cls.lead = person('org_admin', 'ZZ Lead')
        cls.every_gift = person('reviewer', 'ZZ Every Gift')                    # no gift rows = every gift
        cls.gift_2_only = person('reviewer', 'ZZ Gift Two', gifts=[cls.gift_2])
        cls.qc = person('qc', 'ZZ Quality')
        cls.paused = person('reviewer', 'ZZ Paused', paused_at=timezone.now())
        cls.see_all_admin = person('admin', 'ZZ Admin Role')                    # reads all, reviews nothing
        cls.archived = person('reviewer', 'ZZ Archived', archived_at=timezone.now())
        cls.revoked = person('reviewer', 'ZZ Revoked', is_active=False)
        cls.pending = make_admin('reviewer', owning_org=cls.org, name='ZZ Pending',
                                 email='zz.pending@example.test', first_seen_at=None)                # never signed in
        cls.outsider = person('reviewer', 'ZZ Outsider', org=cls.other_org)
        cls.super = make_working_admin(super_admin=True, name='ZZ Super', email='zz.super@example.test')

        cls.cohort_1 = cohort_1 = make_cohort(programme=cls.gift_1)
        cohort_2 = make_cohort(programme=cls.gift_2)
        cls.case_pending = make_application('assigned', reviewer=cls.pending, cohort=cohort_1)
        cls.case_revoked = make_application('assigned', reviewer=cls.revoked, cohort=cohort_2)
        cls.case_current = make_application('assigned', reviewer=cls.every_gift, cohort=cohort_1)
        # A case of org A held by a person of org B (a moved person): never named to org A.
        cls.case_cross = make_application('assigned', reviewer=cls.outsider, cohort=cohort_1)
        make_application('assigned', reviewer=cls.outsider, cohort=make_cohort(programme=cls.other_gift))

    def get(self, admin, path):
        r = authed_client(admin).get(path)
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()

    def groups(self, admin, gift=None):
        body = self.get(admin, FILTER + (f'&programme={gift.code}' if gift else ''))
        self.assertEqual(set(body), {'reviewers', 'past_assignees'})
        return [r['id'] for r in body['reviewers']], {p['id']: p for p in body['past_assignees']}

    # ── group (a): current reviewers ───────────────────────────────────────────────────────────
    def test_a_gift_lists_the_reviewers_who_cover_it_and_nobody_else(self):
        reviewers, _ = self.groups(self.lead, self.gift_1)
        self.assertEqual(reviewers, [self.every_gift.pk, self.paused.pk, self.qc.pk])   # by name

    def test_a_reviewer_tagged_to_one_gift_shows_for_that_gift_only(self):
        self.assertIn(self.gift_2_only.pk, self.groups(self.lead, self.gift_2)[0])
        self.assertNotIn(self.gift_2_only.pk, self.groups(self.lead, self.gift_1)[0])

    def test_no_gift_is_the_union_over_the_callers_gifts(self):
        reviewers, _ = self.groups(self.lead)
        self.assertEqual(set(reviewers), {self.every_gift.pk, self.gift_2_only.pk, self.qc.pk, self.paused.pk})

    def test_the_lead_an_admin_role_a_super_pending_archived_and_revoked_are_never_current(self):
        for gift in (None, self.gift_1, self.gift_2):
            reviewers = set(self.groups(self.lead, gift)[0])
            for left_out in (self.lead, self.see_all_admin, self.super, self.pending, self.archived,
                             self.revoked, self.outsider):
                self.assertNotIn(left_out.pk, reviewers, (gift, left_out.name))

    def test_an_org_admin_who_joined_reviewers_is_current(self):
        """S6b, owner Q8: a key alone never seats anyone. The organisation admin holding `review` is NOT
        current until they JOIN Reviewers (the Add, `staff_tables_admin.change`); then they are."""
        from apps.scholarship import staff_tables_admin as sta
        joined = make_working_admin('org_admin', owning_org=self.org, name='ZZ Lead Reviews',
                                    email='zz.lead.reviews@example.test')
        joined.permissions = list(joined.permissions or []) + ['review']
        joined.save(update_fields=['permissions'])
        self.assertNotIn(joined.pk, self.groups(self.lead, self.gift_1)[0])   # the key alone: not seated
        sta.change(joined.pk, sta.REVIEWERS, 'add', by=joined)   # the lead adds themselves (T2 ruling 5)
        self.assertIn(joined.pk, self.groups(self.lead, self.gift_1)[0])

    # ── group (b): past holders ────────────────────────────────────────────────────────────────
    def test_a_pending_holder_is_a_past_reviewer_labelled_not_signed_in(self):
        _, past = self.groups(self.lead, self.gift_1)
        self.assertEqual(past[self.pending.pk], {'id': self.pending.pk, 'name': 'ZZ Pending', 'signed_in': False})

    def test_past_holders_follow_the_chosen_gift(self):
        self.assertEqual(set(self.groups(self.lead, self.gift_1)[1]), {self.pending.pk})
        self.assertEqual(self.groups(self.lead, self.gift_2)[1],
                         {self.revoked.pk: {'id': self.revoked.pk, 'name': 'ZZ Revoked', 'signed_in': True}})
        self.assertEqual(set(self.groups(self.lead)[1]), {self.pending.pk, self.revoked.pk})

    def test_a_current_reviewer_who_holds_a_case_is_listed_once_as_current(self):
        reviewers, past = self.groups(self.lead, self.gift_1)
        self.assertIn(self.every_gift.pk, reviewers)
        self.assertNotIn(self.every_gift.pk, past)

    def test_filtering_by_a_past_holder_returns_their_case(self):
        rows = self.get(self.lead, f'/api/v1/admin/scholarship/applications/?assigned={self.pending.pk}'
                                   f'&programme={self.gift_1.code}')['applications']
        self.assertEqual([a['id'] for a in rows], [self.case_pending.pk])

    # ── the fence ──────────────────────────────────────────────────────────────────────────────
    def test_nobody_from_another_organisation_is_ever_named(self):
        for gift in (None, self.gift_1, self.gift_2):
            reviewers, past = self.groups(self.lead, gift)
            self.assertNotIn(self.outsider.pk, reviewers)
            self.assertNotIn(self.outsider.pk, past)   # not even as the holder of an org-A case

    def test_another_tenants_gift_and_an_unknown_gift_are_404(self):
        client = authed_client(self.lead)
        for code in (self.other_gift.code, 'zz-no-such-gift'):
            r = client.get(f'{FILTER}&programme={code}')
            self.assertEqual(r.status_code, 404, code)
            self.assertNotIn('ZZ', r.content.decode())

    def test_an_unknown_purpose_is_400(self):
        r = authed_client(self.lead).get(ASSIGNABLE + '?for=assign')
        self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_purpose'))

    def test_more_than_one_purpose_is_400_in_any_order(self):
        client = authed_client(self.lead)
        for query in ('for=x&for=filter', 'for=filter&for=x', 'for=filter&for=filter'):
            r = client.get(f'{ASSIGNABLE}?{query}')
            self.assertEqual((r.status_code, r.json()['code']), (400, 'unknown_purpose'), query)

    def test_an_empty_purpose_is_the_plain_reply(self):
        client = authed_client(self.lead)
        plain, empty = client.get(ASSIGNABLE), client.get(ASSIGNABLE + '?for=')
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json(), plain.json())

    def test_a_super_sees_each_gifts_own_organisation(self):
        reviewers, past = self.groups(self.super, self.other_gift)
        self.assertEqual(reviewers, [self.outsider.pk])
        self.assertEqual(past, {})                              # the outsider is current, so not past
        everyone = set(self.groups(self.super)[0])
        self.assertTrue({self.outsider.pk, self.every_gift.pk, self.qc.pk} <= everyone)

    def test_anyone_signed_out_is_refused(self):
        self.assertIn(self.client.get(FILTER).status_code, (401, 403))

    def test_an_archived_holder_stays_a_past_reviewer(self):
        """The census's KEEPS for `past_holders`: an archived holder's old case stays findable by them."""
        make_application('assigned', reviewer=self.archived, cohort=self.cohort_1)
        _, past = self.groups(self.lead, self.gift_1)
        self.assertEqual(past[self.archived.pk], {'id': self.archived.pk, 'name': 'ZZ Archived', 'signed_in': True})

    # ── review F1: the Applications list's OWN fence (`_case_list_fence`) ─────────────────────────
    LIST = '/api/v1/admin/scholarship/applications/'
    REFUSAL = {'error': 'Your admin role cannot perform this action.'}

    def test_partner_and_finance_get_the_lists_own_refusal(self):
        partner = make_working_admin('partner', org=self.org, owning_org=self.org, name='ZZ Partner',
                                     email='zz.partner@example.test')
        finance = make_working_admin('finance', owning_org=self.org, name='ZZ Finance',
                                     email='zz.finance@example.test')
        for who in (partner, finance):
            client = authed_client(who)
            listed = client.get(self.LIST)
            self.assertEqual((listed.status_code, listed.json()), (403, self.REFUSAL), who.role)
            for path in (FILTER, f'{FILTER}&programme={self.gift_1.code}', f'{FILTER}&programme=zz-no-such-gift'):
                r = client.get(path)
                self.assertEqual((r.status_code, r.json()), (403, self.REFUSAL), (who.role, path))

    def test_an_assigned_reviewer_gets_past_holders_of_their_own_cases_only(self):
        # every_gift holds case_current; the same organisation's case_pending (pending) and
        # case_revoked (revoked) are held by others, and the list never shows them to every_gift.
        for gift in (None, self.gift_1, self.gift_2):
            reviewers, past = self.groups(self.every_gift, gift)
            self.assertEqual(reviewers, self.groups(self.lead, gift)[0], gift)   # a staff list: unchanged
            self.assertEqual(past, {}, gift)      # their one case's holder is themselves, current
        # gift_2_only holds a gift-1 case: for gift 1 they are its past holder, and still nobody else is.
        make_application('assigned', reviewer=self.gift_2_only, cohort=self.cohort_1)
        _, past = self.groups(self.gift_2_only, self.gift_1)
        self.assertEqual(past, {self.gift_2_only.pk: {'id': self.gift_2_only.pk, 'name': 'ZZ Gift Two',
                                                      'signed_in': True}})
        self.assertIn(self.pending.pk, self.groups(self.lead, self.gift_1)[1])   # there to be left out

    def test_org_admin_qc_and_super_are_unchanged(self):
        for who in (self.lead, self.qc, self.super):
            self.assertEqual(self.groups(who, self.gift_1),
                             ([self.every_gift.pk, self.paused.pk, self.qc.pk], {self.pending.pk: {
                                 'id': self.pending.pk, 'name': 'ZZ Pending', 'signed_in': False}}), who.name)
            self.assertEqual(set(self.groups(who)[1]), {self.pending.pk, self.revoked.pk}, who.name)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ThePickersAreUnchangedTest(TestCase):
    """The plain reply (the per-case assign picker; no QC picker reads it) PINNED field for field. This
    class passes unchanged on the commit before Fix B (b8dc94cf4) and after it."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org(code='zz-pin-a')
        gift = make_programme(organisation=cls.org, code='zz-pin-gift')

        def person(role, name, **kw):
            return make_working_admin(role, owning_org=cls.org, name=name,
                                      email=f'{name.lower().replace(" ", ".")}@example.test', **kw)

        cls.lead = person('org_admin', 'ZZ Pin Lead')
        cls.rv = person('reviewer', 'ZZ Pin Reviewer')
        cls.tagged = person('reviewer', 'ZZ Pin Tagged', gifts=[gift])
        cls.qc = person('qc', 'ZZ Pin Quality')
        cls.paused = person('reviewer', 'ZZ Pin Paused', paused_at=timezone.now())
        cls.admin_role = person('admin', 'ZZ Pin Admin')
        cls.revoked = person('reviewer', 'ZZ Pin Revoked', is_active=False)
        cls.pending = make_admin('reviewer', owning_org=cls.org, name='ZZ Pin Pending',
                                 email='zz.pin.pending@example.test', first_seen_at=None)
        cohort = make_cohort(programme=gift)
        cls.case = make_application('assigned', reviewer=cls.pending, cohort=cohort)
        make_application('assigned', reviewer=cls.revoked, cohort=cohort)
        cls.gift = {'id': gift.pk, 'code': 'zz-pin-gift', 'name': gift.name_en}

    def row(self, who, role, *, assignable, paused=False, gifts=()):
        return {'id': who.pk, 'name': who.name, 'email': who.email, 'role': role, 'languages': [],
                'other_language': '', 'paused': paused, 'assignable': assignable, 'gifts': list(gifts),
                'corrections': 0}

    def expected(self):
        return {
            'admins': [   # by name; the caller is listed but never assignable to themselves
                self.row(self.admin_role, 'admin', assignable=False),
                self.row(self.lead, 'org_admin', assignable=False),
                self.row(self.paused, 'reviewer', assignable=True, paused=True),
                self.row(self.qc, 'qc', assignable=True),
                self.row(self.rv, 'reviewer', assignable=True),
                self.row(self.tagged, 'reviewer', assignable=True, gifts=[self.gift]),
            ],
            'past_assignees': [{'id': self.pending.pk, 'name': 'ZZ Pin Pending'},
                               {'id': self.revoked.pk, 'name': 'ZZ Pin Revoked'}],
        }

    def test_the_plain_reply_is_pinned(self):
        r = authed_client(self.lead).get(ASSIGNABLE)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json(), self.expected())

    def test_the_per_case_reply_is_pinned(self):
        r = authed_client(self.lead).get(f'{ASSIGNABLE}?application={self.case.pk}')
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json(), self.expected())


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class ThePickersAreUnchangedAcrossTwoOrganisationsTest(TestCase):
    """Review L3: the plain reply PINNED for a super (org-less) over staff of TWO organisations, so the
    `assignable` flag varies — by kind of account, and by case with `?application=`. Full JSON, in order."""

    @classmethod
    def setUpTestData(cls):
        org_a, org_b = make_org(code='zz-two-a'), make_org(code='zz-two-b')

        def person(role, name, org):
            return make_working_admin(role, owning_org=org, name=name,
                                      email=f'{name.lower().replace(" ", ".")}@example.test')

        cls.a_lead = person('org_admin', 'ZZ Two A Lead', org_a)
        cls.a_rv = person('reviewer', 'ZZ Two A Reviewer', org_a)
        cls.b_qc = person('qc', 'ZZ Two B Quality', org_b)
        cls.b_rv = person('reviewer', 'ZZ Two B Reviewer', org_b)
        cls.super = make_working_admin(super_admin=True, name='ZZ Two Super', email='zz.two.super@example.test')
        cls.case_a = make_application('assigned', reviewer=cls.a_rv,
                                      cohort=make_cohort(programme=make_programme(organisation=org_a, code='zz-two-ga')))
        make_application('assigned', reviewer=cls.b_rv,
                         cohort=make_cohort(programme=make_programme(organisation=org_b, code='zz-two-gb')))

    def row(self, who, role, assignable):
        return {'id': who.pk, 'name': who.name, 'email': who.email, 'role': role, 'languages': [],
                'other_language': '', 'paused': False, 'assignable': assignable, 'gifts': [], 'corrections': 0}

    def reply(self, path):
        r = authed_client(self.super).get(path)
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()

    def test_the_plain_reply_is_pinned(self):
        self.assertEqual(self.reply(ASSIGNABLE), {
            'admins': [   # by name; an organisation admin is not on Reviewers, and nobody is given their own
                self.row(self.a_lead, 'org_admin', False),
                self.row(self.a_rv, 'reviewer', True),
                self.row(self.b_qc, 'qc', True),
                self.row(self.b_rv, 'reviewer', True),
                self.row(self.super, 'super', False),
            ],
            'past_assignees': [{'id': self.a_rv.pk, 'name': 'ZZ Two A Reviewer'},
                               {'id': self.b_rv.pk, 'name': 'ZZ Two B Reviewer'}],
        })

    def test_the_per_case_reply_is_pinned(self):
        self.assertEqual(self.reply(f'{ASSIGNABLE}?application={self.case_a.pk}'), {
            'admins': [   # organisation B's people stay LISTED (bug #66), not assignable to an A case
                self.row(self.a_lead, 'org_admin', False),
                self.row(self.a_rv, 'reviewer', True),
                self.row(self.b_qc, 'qc', False),
                self.row(self.b_rv, 'reviewer', False),
                self.row(self.super, 'super', False),
            ],
            'past_assignees': [{'id': self.a_rv.pk, 'name': 'ZZ Two A Reviewer'},
                               {'id': self.b_rv.pk, 'name': 'ZZ Two B Reviewer'}],
        })
