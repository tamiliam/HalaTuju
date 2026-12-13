"""TD-965 Phase A3 (owner rulings, 12 Dec 2026): every page is No access / View / View and change, and a page's
actions answer to that page's own permission, split per endpoint on the server.

(a) Spending: every GET asks `spending.view` (`surface_gates.spending_door`, door `spending_read`), every write
    (correct a category, flag / note / clear a shop) `spending.edit` (`spending_write`). The old key `spending`
    stays the stored form of "View and change" (`ALIASES`: both), so everyone who held it keeps flagging with
    no data step; View alone is `spending.view`, stored by itself (`VIEW_ALONE`), and a ticked `spending.edit`
    is stored as `spending` (`EDIT_ALIAS_OLD`).
(b) Organisation Settings and Programme Settings: a GET asks `settings.view` / `programmes.view`, a write the
    page's Change (which implies its View, so nobody who reads today loses the read).
(c) A2 carry-overs: a Team Change holder cannot turn OFF a Mentor switch that is not on for them, and the served
    switches box says so (`locked`, `may_change`).
Each door both ways: the right key passes; another key alone is refused (403); another organisation's object
404; no key 403.
"""
from urllib.parse import urlencode

from django.test import TestCase, override_settings

from apps.courses import staff_permissions as sp
from apps.courses import staff_permissions_v2 as v2
from apps.courses.models import PartnerAdmin
from apps.scholarship import surface_gates
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client, make_admin, make_org, make_programme
from apps.scholarship.tests.test_mentoring import make_mentor

SPENDING = '/api/v1/admin/scholarship/spending/'
CATEGORY = SPENDING + 'category/'
FLAG = SPENDING + 'flag/'
ORG_CONFIG = '/api/v1/admin/scholarship/organisation/configuration/'
PROGRAMMES = '/api/v1/admin/scholarship/programmes/'
MENTORS = '/api/v1/admin/mentors/'
LAYOUT = '/api/v1/admin/scholarship/organisation/overview-layout/'


def _stored(a):
    return list(PartnerAdmin.objects.get(pk=a.pk).permissions or [])


def _set(by, who, keys):
    r = authed_client(by).patch(f'/api/v1/admin/admins/{who.pk}/permissions/',
                                {'permissions': list(keys), 'v2': True}, format='json')
    assert r.status_code == 200, r.content[:300]


def _fresh(a):
    return PartnerAdmin.objects.get(pk=a.pk)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class _People(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.org, cls.other_org = make_org(), make_org()
        cls.gift, cls.other_gift = make_programme(cls.org), make_programme(cls.other_org)
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.other_lead = make_admin('org_admin', owning_org=cls.other_org)
        cls.preset_admin = make_admin('admin', owning_org=cls.org)      # the admin preset (NULL: holds `spending`)
        cls.viewer = make_admin('reviewer', owning_org=cls.org)         # + the page's View
        cls.changer = make_admin('reviewer', owning_org=cls.org)        # + the page's Change
        cls.other = make_admin('reviewer', owning_org=cls.org)          # + another page's key
        cls.plain = make_admin('reviewer', owning_org=cls.org)
        cls.other_viewer = make_admin('reviewer', owning_org=cls.other_org)


class SpendingSplit(_People):
    def setUp(self):
        _set(self.lead, self.viewer, ['review', 'spending.view'])
        _set(self.lead, self.changer, ['review', 'spending.edit'])
        _set(self.lead, self.other, ['review', 'payments.view'])
        _set(self.other_lead, self.other_viewer, ['review', 'spending.view'])

    def get(self, who, url=SPENDING, **q):
        return authed_client(who).get(url, {'programme': self.gift.code, **q})

    def post(self, who, url, body):
        return authed_client(who).post(f'{url}?programme={self.gift.code}', body, format='json')

    def test_the_editor_stores_view_alone_and_change_as_the_old_key(self):
        self.assertIn('spending.view', _stored(self.viewer))
        self.assertNotIn('spending', _stored(self.viewer))
        self.assertIn('spending', _stored(self.changer))
        self.assertFalse({'spending.view', 'spending.edit'} & set(_stored(self.changer)))
        self.assertEqual(set(v2.effective_v2(_fresh(self.viewer))) & {'spending.view', 'spending.edit'},
                         {'spending.view'})
        self.assertTrue({'spending.view', 'spending.edit'} <= set(v2.effective_v2(_fresh(self.changer))))

    def test_reads_ask_spending_view(self):
        for who, code in ((self.viewer, 200), (self.changer, 200), (self.preset_admin, 200), (self.lead, 200),
                          (self.other, 403), (self.plain, 403)):
            with self.subTest(who=who.pk):
                self.assertEqual(self.get(who).status_code, code)
                self.assertEqual(self.get(who, FLAG, merchant='SHOP').status_code, code)

    def test_another_organisation_is_refused(self):
        self.assertEqual(self.get(self.other_viewer).status_code, 404)

    def test_writes_ask_spending_edit(self):
        """View alone is refused (403); the Change passes the door (then 400 on the made-up shop, never 403)."""
        bodies = ((CATEGORY, {'merchant': 'NO SUCH SHOP', 'category': 'food'}),
                  (FLAG, {'merchant': 'NO SUCH SHOP', 'action': 'open', 'note': 'why'}))
        for url, body in bodies:
            for who, refused in ((self.viewer, True), (self.other, True), (self.plain, True),
                                 (self.changer, False), (self.preset_admin, False), (self.lead, False)):
                with self.subTest(url=url, who=who.pk):
                    code = self.post(who, url, body).status_code
                    self.assertEqual(code == 403, refused, code)

    def test_the_scholar_file_spending_link_reads_the_view(self):
        self.assertTrue(surface_gates.may_read_spending(_fresh(self.viewer)))
        self.assertFalse(surface_gates.may_read_spending(_fresh(self.other)))

    def test_nobody_who_held_spending_loses_either_door(self):
        """No data step: the old key keeps meaning both (`ALIASES`), on the admin preset and an org admin."""
        self.assertIn('spending', sp.resolve(_fresh(self.preset_admin)))   # the admin preset's old key
        for who in (self.preset_admin, self.lead, self.changer):
            for method in ('GET', 'POST'):
                with self.subTest(who=who.pk, method=method):
                    self.assertTrue(surface_gates.spending_door(_fresh(who), method))
        self.assertEqual(v2.ALIASES['spending'], ('spending.view', 'spending.edit'))

    def test_the_spending_change_is_offered_and_view_alone_is_grantable(self):
        self.assertIsNone(v2.refusal_reason('spending.edit'))
        self.assertIsNone(v2.refusal_reason('spending.view'))
        self.assertIn('spending.view', v2.GRANTABLE_V2)
        self.assertNotIn('spending.edit', v2.GRANTABLE_V2)       # stored as `spending`, never its v2 spelling


class SettingsReads(_People):
    def setUp(self):
        _set(self.lead, self.viewer, ['review', 'settings.view', 'programmes.view'])
        _set(self.lead, self.changer, ['review', 'settings.edit', 'programmes.edit'])
        _set(self.lead, self.other, ['review', 'contracts.view'])
        _set(self.other_lead, self.other_viewer, ['review', 'settings.view', 'programmes.view'])

    def test_organisation_settings_get_asks_settings_view(self):
        for who, code in ((self.viewer, 200), (self.changer, 200), (self.lead, 200), (self.other, 403),
                          (self.plain, 403)):
            with self.subTest(who=who.pk):
                self.assertEqual(authed_client(who).get(ORG_CONFIG, {'org': self.org.code}).status_code,
                                 code)
        self.assertEqual(authed_client(self.other_viewer).get(ORG_CONFIG, {'org': self.org.code})
                         .status_code, 404)

    def test_organisation_settings_write_asks_settings_edit(self):
        r = authed_client(self.viewer).put(f'{ORG_CONFIG}?org={self.org.code}', {}, format='json')
        self.assertEqual(r.status_code, 403)
        r = authed_client(self.changer).put(f'{ORG_CONFIG}?org={self.org.code}', {}, format='json')
        self.assertNotEqual(r.status_code, 403)

    def test_programme_settings_get_asks_programmes_view(self):
        years = f'{PROGRAMMES}{self.gift.pk}/years/'
        for who, code in ((self.viewer, 200), (self.changer, 200), (self.lead, 200), (self.other, 403),
                          (self.plain, 403)):
            with self.subTest(who=who.pk):
                self.assertEqual(authed_client(who).get(PROGRAMMES).status_code, code)
                self.assertEqual(authed_client(who).get(years).status_code, code)
        self.assertEqual(authed_client(self.other_viewer).get(years).status_code, 404)

    def test_programme_settings_write_asks_programmes_edit(self):
        body = {'code': 'a3-new-gift', 'name_en': 'A3 gift'}
        self.assertEqual(authed_client(self.viewer).post(PROGRAMMES, body, format='json').status_code, 403)
        self.assertNotEqual(authed_client(self.changer).post(PROGRAMMES, body, format='json').status_code, 403)

    def test_a_change_implies_its_view(self):
        held = set(v2.effective_v2(_fresh(self.changer)))
        self.assertTrue({'settings.view', 'programmes.view'} <= held)


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class MentorSwitchesCapped(TestCase):
    """A2 carry-overs: the removal cap on the Mentor switches, both on the write and on the served box."""

    @classmethod
    def setUpTestData(cls):
        cls.org = make_org()
        cls.lead = make_admin('org_admin', owning_org=cls.org)
        cls.editor = make_admin('admin', owning_org=cls.org)            # + team.edit, not on Mentors

    def setUp(self):
        _set(self.lead, self.editor, [*(_stored(self.editor) or sp.PRESETS['admin']), 'team.edit'])
        self.mentor = make_mentor(self.org, 'A3 Switch Mentor', email='a3-switch@example.test')
        self.login = PartnerAdmin.objects.get(mentor=self.mentor)
        self.url = f'{MENTORS}{self.mentor.pk}/switches/'
        r = authed_client(self.lead).patch(self.url, {'mentor_switches': [sp.MENTOR_ASSIGNED]}, format='json')
        assert r.status_code == 200, r.content[:300]

    def test_a_team_change_holder_cannot_turn_off_a_switch_they_do_not_hold(self):
        before = sp.mentor_switches_on_record(_fresh(self.login))
        self.assertIn(sp.MENTOR_ASSIGNED, before)
        r = authed_client(self.editor).patch(self.url, {'mentor_switches': []}, format='json')
        self.assertEqual((r.status_code, r.json()['code']), (403, 'not_held'), r.content[:300])
        self.assertEqual(sp.mentor_switches_on_record(_fresh(self.login)), before)
        r = authed_client(self.lead).patch(self.url, {'mentor_switches': [], 'dry_run': True}, format='json')
        self.assertEqual(r.status_code, 200, r.content[:300])

    def test_the_box_serves_the_cap(self):
        box = authed_client(self.editor).get(f'{MENTORS}{self.mentor.pk}/').json()['switches']
        self.assertEqual(set(box['locked']), set(sp.MENTOR_KEYS))
        self.assertFalse(box['may_change'])
        box = authed_client(self.lead).get(f'{MENTORS}{self.mentor.pk}/').json()['switches']
        self.assertEqual(box['locked'], [])
        self.assertTrue(box['may_change'])


class OverviewLayoutOnSettings(_People):
    """The Overview's Customise (`AdminOverviewLayoutView`) on `settings_door`: a GET asks `settings.view`, a PUT or
    DELETE `settings.edit`. The programme Overview's Customise is the SAME endpoint with `?programme=<gift code>` (no
    endpoint of its own), on the same door; its DELETE is "Use the organisation layout"."""

    def setUp(self):
        _set(self.lead, self.viewer, ['review', 'settings.view'])
        _set(self.lead, self.changer, ['review', 'settings.edit'])
        _set(self.lead, self.other, ['review', 'programmes.edit'])
        _set(self.other_lead, self.other_viewer, ['review', 'settings.edit'])
        self.sections = authed_client(self.lead).get(LAYOUT, {'org': self.org.code}).json()['sections']

    def scopes(self):
        return ({'org': self.org.code}, {'programme': self.gift.code})

    def put(self, who, q):
        return authed_client(who).put(f'{LAYOUT}?{urlencode(q)}', {'sections': self.sections}, format='json')

    def delete(self, who):
        return authed_client(who).delete(f'{LAYOUT}?programme={self.gift.code}')

    def test_settings_view_reads_and_cannot_write(self):
        for q in self.scopes():
            with self.subTest(q=q):
                self.assertEqual(authed_client(self.viewer).get(LAYOUT, q).status_code, 200)
                self.assertEqual(self.put(self.viewer, q).status_code, 403)
        self.assertEqual(self.delete(self.viewer).status_code, 403)

    def test_settings_change_writes(self):
        for q in self.scopes():
            with self.subTest(q=q):
                r = self.put(self.changer, q)
                self.assertEqual(r.status_code, 200, r.content[:300])
        r = self.delete(self.changer)
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(r.json()['source'], 'organisation')

    def test_another_key_or_none_is_refused(self):
        for who in (self.other, self.plain):
            for q in self.scopes():
                with self.subTest(who=who.pk, q=q):
                    self.assertEqual(authed_client(who).get(LAYOUT, q).status_code, 403)
                    self.assertEqual(self.put(who, q).status_code, 403)
            self.assertEqual(self.delete(who).status_code, 403)

    def test_another_organisation_is_refused(self):
        for q in self.scopes():
            with self.subTest(q=q):
                self.assertEqual(authed_client(self.other_viewer).get(LAYOUT, q).status_code, 404)
                self.assertEqual(self.put(self.other_viewer, q).status_code, 404)
        self.assertEqual(self.delete(self.other_viewer).status_code, 404)
