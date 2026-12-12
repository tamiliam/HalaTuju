"""S6e part 1a-E (12 Dec 2026, docs/decisions.md): the scholar file's Sponsorship tab, server side.

No new route. The tab is built from the doors that already exist, each on its own gate:
  * Award tiles, last releases and Spending: the Money door (`scholars/<pk>/money/`): the scholar file's
    read (View scholars), and Spending only with the `spending` key (the key is absent otherwise);
  * Sponsors: the sponsorships list (`admin/sponsorships/`), now with `?application=<id>`, a NARROWING of
    the same rows on the same door (`sponsors.view`, the Sponsors surface's gate) inside the same org fence;
  * Thank-yous: the scholar file's thank-you door (`scholars/<pk>/graduation-messages/`), unchanged.

Pinned: (a) a seat holding every key gets each block; (b) without `spending` no spending field anywhere,
and without View scholars no money field anywhere; (c) without `sponsors.view` no sponsor identity;
(d) mentors (current, another, ended) get 404 on Money and the thank-yous and never a sponsorship row;
(e) another organisation's admin gets 404 / an empty list; (f) the mentor's file and list rows are the
same bytes after the tab's data is added; (g) Money, Contract, Letters and Activity stay 404 for a mentor.
Placeholders only: no real person's details.
"""
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship import activity, disbursement, mentoring, payments, payments_chain
from apps.scholarship.models.activity import EVENT_SUBSTATE_CHANGED
from apps.scholarship.models import (
    BursarySpendTxn, Disbursement, GraduationMessage, PaymentRun, PaymentRunItem, Sponsor, Sponsorship,
)
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_student, unique_suffix,
)
from apps.scholarship.tests.test_mentoring import _scholar, make_mentor

API = '/api/v1/admin/scholarship/scholars/'
SPONSORSHIPS = '/api/v1/admin/sponsorships/'
LOCMEM = override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
SPONSOR_NAME = 'PLACEHOLDER SPONSOR'
SPONSOR_EMAIL = 'sponsor.placeholder@example.invalid'

#: Any of these keys, at any depth, is a money fact (amount, disbursement, reference, wallet, spending).
MONEY_KEYS = {'award_amount', 'paid_to_date', 'remaining', 'releases', 'amount', 'reference', 'spending',
              'spent', 'categories', 'total', 'wallet', 'wallet_id', 'vircle_id', 'payment_credit',
              'disbursements'}
#: Any of these keys, at any depth, is a sponsor's identity.
SPONSOR_KEYS = {'sponsor', 'sponsor_id', 'sponsors', 'sponsorships'}
#: Any of these keys, at any depth, is a payment run's id or name, or a reference (owner ruling 1, 12 Dec).
RUN_KEYS = {'payment_run', 'payment_run_id', 'payment_runs', 'run', 'run_id', 'run_name', 'run_reference',
            'reference'}
#: A real-shaped run name, and the reference `payments.complete` writes from it (the production shape).
RUN_NAME = 'PR-2026-12-01'
RUN_REF = f'vircle:{RUN_NAME}'
#: A hand release's reference (`disbursement.release_tranche`), on a tranche with no label.
HAND_REF = 'HAND-PLACEHOLDER-REF'


def keys_of(value):
    """Every dict key at any depth of a decoded JSON body."""
    out = set()
    if isinstance(value, dict):
        for k, v in value.items():
            out.add(k)
            out |= keys_of(v)
    elif isinstance(value, list):
        for v in value:
            out |= keys_of(v)
    return out


def body(response):
    try:
        return response.json()
    except ValueError:
        return None


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
@LOCMEM
class _Base(TestCase):
    def setUp(self):
        self.app = _scholar(student=make_student(name='SCHOLAR ONE'))
        self.org = self.app.owning_organisation
        self.lead = make_admin('org_admin', owning_org=self.org)
        self.mine = make_mentor(self.org, 'Mentor A', email='mentor.a@example.invalid')
        self.other = make_mentor(self.org, 'Mentor B', email='mentor.b@example.invalid')
        self.login = mentoring._login(self.mine)
        self.other_login = mentoring._login(self.other)
        mentoring.assign(self.lead, self.app, self.mine, email_student=False)
        self.theirs = _scholar(cohort=self.app.cohort)
        mentoring.assign(self.lead, self.theirs, self.other, email_student=False)
        mail.outbox.clear()

    def add_tab_data(self, app=None):
        """Everything the Sponsorship tab shows: a sponsor funding her, three tranches (one released by a
        payment run in its production shape, one hand-scheduled and released with an empty label, one
        scheduled), spending this term and a thank-you."""
        app = app or self.app
        sponsor = Sponsor.objects.create(
            supabase_user_id=unique_suffix('s6e-sponsor'), name=SPONSOR_NAME, email=SPONSOR_EMAIL,
            phone='0100000000', source='friend', consent_at=timezone.now(), status='approved')
        sponsorship = Sponsorship.objects.create(sponsor=sponsor, application=app, amount=Decimal('2000'),
                                                 status='active', decided_at=timezone.now())
        run = PaymentRun.objects.create(
            organisation=app.owning_organisation, payment_date=date(2026, 12, 1), status='completed',
            reference=RUN_NAME if app == self.app else unique_suffix('PR-2026-12-'))   # the name is unique
        released = Disbursement.objects.create(
            application=app, sponsorship=sponsorship, amount=Decimal('500'), status='released', sequence=1,
            reference=f'vircle:{run.reference}', label='Vircle Dec 2026', scheduled_for=run.payment_date,
            released_at=timezone.now() - timedelta(days=5))
        Disbursement.objects.create(
            application=app, sponsorship=sponsorship, amount=Decimal('300'), status='released', sequence=2,
            reference=HAND_REF, label='', released_at=timezone.now() - timedelta(days=40))
        Disbursement.objects.create(application=app, sponsorship=sponsorship, amount=Decimal('500'),
                                    status='scheduled', sequence=3,
                                    scheduled_for=timezone.localdate() + timedelta(days=30))
        PaymentRunItem.objects.create(run=run, application=app, amount=Decimal('500'), disbursement=released)
        BursarySpendTxn.objects.create(
            application=app, txn_id=unique_suffix('TX'), txn_date=timezone.localdate(),
            wallet_id=app.vircle_id or 'W1', merchant='PLACEHOLDER MERCHANT', amount=Decimal('12.50'),
            duitnow_type='', entry_type='CREDIT', tx_type='SPEND', status='00', category='food',
            decided_by='', source_file='fixture.xlsx')
        GraduationMessage.objects.create(application=app, raw_text='Thank you.', status='pending')
        return sponsorship

    def tab(self, client, pk=None):
        pk = pk or self.app.id
        return {'money': client.get(f'{API}{pk}/money/'),
                'sponsors': client.get(SPONSORSHIPS, {'application': pk}),
                'thanks': client.get(f'{API}{pk}/graduation-messages/')}


class TestEveryBlock(_Base):
    """(a) a seat holding View scholars, `spending` and `sponsors.view` (the organisation admin)."""

    def test_each_block(self):
        sponsorship = self.add_tab_data()
        self.add_tab_data(self.theirs)                     # another scholar's sponsor never shows here
        got = self.tab(authed_client(self.lead))
        for name, r in got.items():
            self.assertEqual(r.status_code, 200, name)
        money = got['money'].json()
        self.assertEqual((money['award_amount'] is None, money['paid_to_date'], money['remaining'] is not None),
                         (self.app.award_amount is None, '800.00', True))
        self.assertTrue(payments_chain.may_read(self.lead))
        self.assertEqual([(d['amount'], d['reference']) for d in money['releases']],
                         [('500.00', RUN_REF), ('300.00', HAND_REF)])
        self.assertEqual([(d['amount'], d['status'], d['reference'], (d['payment_run'] or {}).get('name', ''))
                          for d in money['disbursements']],
                         [('500.00', 'released', RUN_REF, RUN_NAME), ('300.00', 'released', HAND_REF, ''),
                          ('500.00', 'scheduled', 'mock', '')])
        self.assertEqual(money['spending']['spent'], '12.50')
        rows = got['sponsors'].json()['sponsorships']
        self.assertEqual([(r['id'], r['amount'], r['sponsor']['name'], r['application']['id']) for r in rows],
                         [(sponsorship.id, '2000.00', SPONSOR_NAME, self.app.id)])
        self.assertIsNotNone(rows[0]['decided_at'])           # "since"
        self.assertEqual([m['raw_text'] for m in got['thanks'].json()['messages']], ['Thank you.'])

    def test_the_narrowing_only_narrows(self):
        """`?application=` returns exactly the unfiltered list's rows for that scholar."""
        self.add_tab_data()
        self.add_tab_data(self.theirs)
        client = authed_client(self.lead)
        every = client.get(SPONSORSHIPS).json()['sponsorships']
        one = client.get(SPONSORSHIPS, {'application': self.app.id}).json()['sponsorships']
        self.assertEqual(one, [r for r in every if r['application']['id'] == self.app.id])

    def test_bad_application_is_400(self):
        client = authed_client(self.lead)
        for bad in ('x', '-1', '1.5', '²', '1' * 12, ''):
            with self.subTest(value=bad):
                r = client.get(SPONSORSHIPS, {'application': bad})
                self.assertEqual((r.status_code, r.json()['code']), (400, 'bad_application'))

    def test_nobody_funds_her_is_an_empty_list(self):
        r = authed_client(self.lead).get(SPONSORSHIPS, {'application': self.app.id})
        self.assertEqual((r.status_code, r.json()), (200, {'sponsorships': []}))

    def test_the_narrowing_never_says_whether_a_scholar_exists(self):
        """Wipe Guard: another organisation's real, funded scholar; an id that exists nowhere; and her own
        organisation's scholar nobody funds give the SAME answer, code and body."""
        elsewhere = _scholar()
        self.assertNotEqual(elsewhere.owning_organisation_id, self.org.id)
        self.add_tab_data(elsewhere)
        nowhere = max(elsewhere.id, self.app.id, self.theirs.id) + 1000
        client = authed_client(self.lead)
        answers = [(r.status_code, r.content) for r in
                   (client.get(SPONSORSHIPS, {'application': pk}) for pk in (elsewhere.id, nowhere, self.app.id))]
        self.assertEqual(answers, [(200, b'{"sponsorships":[]}')] * 3)


class TestDisbursementsSplit(_Base):
    """Owner ruling 1 (12 Dec 2026): every tranche's date, amount and status for a View-scholars reader;
    the payment run and the reference only with the payment runs read (`payments_chain.may_read`)."""

    def test_view_scholars_without_the_payment_runs_read(self):
        self.add_tab_data()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars'])
        self.assertFalse(payments_chain.may_read(seat))
        r = authed_client(seat).get(f'{API}{self.app.id}/money/')
        self.assertEqual(r.status_code, 200)
        money = r.json()
        self.assertEqual(money['disbursements'], [
            {'date': (timezone.localdate() - timedelta(days=5)).isoformat(), 'amount': '500.00', 'status': 'released'},
            {'date': (timezone.localdate() - timedelta(days=40)).isoformat(), 'amount': '300.00',
             'status': 'released'},
            {'date': (timezone.localdate() + timedelta(days=30)).isoformat(), 'amount': '500.00',
             'status': 'scheduled'}])
        self.assertEqual([d['amount'] for d in money['releases']], ['500.00', '300.00'])
        self.assertFalse(keys_of(money) & RUN_KEYS)            # the whole door, the last releases too
        for secret in (RUN_NAME, HAND_REF, 'vircle:'):
            self.assertNotIn(secret.encode(), r.content)

    def test_both_keys_get_the_run_and_the_reference(self):
        self.add_tab_data()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars', 'payments_check'])
        self.assertTrue(payments_chain.may_read(seat))
        money = authed_client(seat).get(f'{API}{self.app.id}/money/').json()
        first = money['disbursements'][0]
        self.assertEqual((first['reference'], first['payment_run']['name']), (RUN_REF, RUN_NAME))
        self.assertIsInstance(first['payment_run']['id'], int)
        self.assertEqual([d['reference'] for d in money['releases']], [RUN_REF, HAND_REF])

    def test_mentor_and_other_organisation_get_404(self):
        self.add_tab_data()
        outsider = make_admin('org_admin', owning_org=_scholar().owning_organisation)
        for who in (self.login, outsider):
            r = authed_client(who).get(f'{API}{self.app.id}/money/')
            self.assertEqual(r.status_code, 404)
            self.assertFalse(keys_of(body(r)) & (MONEY_KEYS | RUN_KEYS))


class TestWithoutTheMoneyKeys(_Base):
    """(b) No spending field without `spending`; no money field at all without View scholars."""

    def test_without_spending(self):
        self.add_tab_data()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars'])
        self.assertFalse(seat.has_perm('spending'))
        r = authed_client(seat).get(f'{API}{self.app.id}/money/')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(keys_of(r.json()) & {'spending', 'spent', 'categories', 'total'})

    def test_without_view_scholars(self):
        """The scholar file's doors (Money, thank-yous) refuse and carry no money field. The Sponsors block is
        not asserted here: it is the sponsorships list's own door (`sponsors.view`), which serves a
        sponsorship's amount today to any holder of that key, with or without View scholars (unchanged)."""
        self.add_tab_data()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['review', 'see_all'])
        got = self.tab(authed_client(seat))
        for name in ('money', 'thanks'):
            r = got[name]
            with self.subTest(block=name):
                self.assertEqual(r.status_code, 403)
                self.assertFalse(keys_of(body(r)) & MONEY_KEYS)
                self.assertNotIn(b'500', r.content)


class TestWithoutTheSponsorKey(_Base):
    """(c) Without `sponsors.view`, no sponsor identity anywhere on the tab."""

    def test_no_sponsor_identity(self):
        """No live seat shape holds View scholars without `sponsors.view` (an admin key at the Admins table
        reaches the organisation read pages, owner ruling 3 Nov 2026), so the Sponsors door's own predicate
        is shut here to pin what the tab shows when it is closed."""
        self.add_tab_data()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars', 'spending'])
        with mock.patch('apps.scholarship.surface_gates.may_read_sponsors', return_value=False):
            got = self.tab(authed_client(seat))
        self.assertEqual({k: r.status_code for k, r in got.items()},
                         {'money': 200, 'sponsors': 403, 'thanks': 200})
        for name, r in got.items():
            with self.subTest(block=name):
                self.assertFalse(keys_of(body(r)) & SPONSOR_KEYS)
                self.assertNotIn(SPONSOR_NAME.encode(), r.content)
                self.assertNotIn(SPONSOR_EMAIL.encode(), r.content)


class TestMentors(_Base):
    """(d) A mentor never reads the tab: 404 on the file's doors; the sponsorships list refuses a mentor login
    (its existing answer, 403) and never serves a row."""

    def assert_shut(self, login, pk):
        got = self.tab(authed_client(login), pk)
        self.assertEqual(got['money'].status_code, 404)
        self.assertEqual(got['thanks'].status_code, 404)
        self.assertIn(got['sponsors'].status_code, (403, 404))
        for name, r in got.items():
            with self.subTest(block=name):
                self.assertFalse(keys_of(body(r)) & (MONEY_KEYS | SPONSOR_KEYS))

    def test_own_current_scholar(self):
        self.add_tab_data()
        self.assert_shut(self.login, self.app.id)

    def test_another_mentor(self):
        self.add_tab_data()
        self.assert_shut(self.other_login, self.app.id)

    def test_ended_mentor(self):
        self.add_tab_data()
        mentoring.end(self.lead, self.app)
        self.assert_shut(self.login, self.app.id)


class TestOtherOrganisation(_Base):
    """(e) Another organisation's admin: the file's doors 404, the narrowed list is empty (never a row)."""

    def test_other_org_admin(self):
        self.add_tab_data()
        outsider_app = _scholar()
        outsider = make_admin('org_admin', owning_org=outsider_app.owning_organisation)
        self.assertNotEqual(outsider_app.owning_organisation_id, self.org.id)
        got = self.tab(authed_client(outsider))
        self.assertEqual(got['money'].status_code, 404)
        self.assertEqual(got['thanks'].status_code, 404)
        self.assertEqual((got['sponsors'].status_code, got['sponsors'].json()), (200, {'sponsorships': []}))


class TestMentorFileUnchanged(_Base):
    """(f) The mentor's file and list rows are byte-for-byte the same once the tab's data exists."""

    def test_same_bytes(self):
        client = authed_client(self.login)
        before = (client.get(f'{API}{self.app.id}/').content, client.get(API).content,
                  client.get(API, {'sort': '-due'}).content)
        self.add_tab_data()
        after = (client.get(f'{API}{self.app.id}/').content, client.get(API).content,
                 client.get(API, {'sort': '-due'}).content)
        self.assertEqual(before, after)
        for content in after:
            self.assertNotIn(SPONSOR_NAME.encode(), content)
            self.assertNotIn(RUN_NAME.encode(), content)


class TestHiddenTabsStayHidden(_Base):
    """(g) Money, Contract, Letters and Activity are still 404 for the scholar's own mentor."""

    def test_hidden(self):
        client = authed_client(self.login)
        for tab in ('money', 'contract', 'letters', 'activity'):
            with self.subTest(tab=tab):
                self.assertEqual(client.get(f'{API}{self.app.id}/{tab}/').status_code, 404)


class TestReleaseLabels(_Base):
    """Round 1 (F3): a release with an empty or blank label shows its release date; never the reference."""

    def test_empty_and_blank_label_fall_back_to_the_release_date(self):
        self.add_tab_data()
        hand = Disbursement.objects.get(application=self.app, reference=HAND_REF)
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars'])
        for label in ('', '   '):
            hand.label = label
            hand.save(update_fields=['label'])
            for who in (seat, self.lead):
                with self.subTest(label=label, runs_read=payments_chain.may_read(who)):
                    releases = authed_client(who).get(f'{API}{self.app.id}/money/').json()['releases']
                    self.assertEqual([d['label'] for d in releases],
                                     ['Vircle Dec 2026', (timezone.localdate() - timedelta(days=40)).isoformat()])
                    self.assertEqual(releases[1]['label'], releases[1]['released_on'])


class TestActivityRunName(_Base):
    """Round 1 (F1), owner ruling 1: the Activity tab's `payment_released` rows carry the run's name
    (`meta.run`, from `payments.complete`) and a hand release's `meta.reference`; both go only to a reader
    holding the payment runs read (`payments_chain.may_read`), the Money door's rule."""

    def release_both_ways(self):
        run = PaymentRun.objects.create(organisation=self.org, payment_date=date(2026, 12, 1),
                                        status='signed', reference=RUN_NAME)
        PaymentRunItem.objects.create(run=run, application=self.app, amount=Decimal('500'))
        with mock.patch('apps.scholarship.sheets.write_payment_csv', return_value=None):
            payments.complete(run)
        tranche = disbursement.schedule_tranche(self.app, amount='300')
        disbursement.release_tranche(tranche, by_email='officer@example.invalid', reference=HAND_REF)

    def activity(self, seat):
        r = authed_client(seat).get(f'{API}{self.app.id}/activity/')
        self.assertEqual(r.status_code, 200)
        released = [e for e in r.json()['results'] if e['event'] == 'payment_released']
        self.assertEqual(sorted(e['meta']['amount'] for e in released), ['300.00', '500.00'])
        return r, released

    def test_view_scholars_alone_gets_no_run_or_reference(self):
        self.release_both_ways()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars'])
        self.assertFalse(payments_chain.may_read(seat))
        r, _ = self.activity(seat)
        self.assertFalse(keys_of(r.json()) & {'run', 'reference'})
        for secret in (RUN_NAME, HAND_REF):
            self.assertNotIn(secret.encode(), r.content)

    def test_both_keys_get_them(self):
        self.release_both_ways()
        seat = make_admin('reviewer', owning_org=self.org, permissions=['scholars', 'payments_check'])
        self.assertTrue(payments_chain.may_read(seat))
        _, released = self.activity(seat)
        self.assertEqual(sorted((e['meta'].get('run', ''), e['meta'].get('reference', '')) for e in released),
                         [('', HAND_REF), (RUN_NAME, '')])

    def test_an_on_hold_row_hides_the_runs_it_left(self):
        """Round 2: `substate_changed` carries `excluded_from_runs` ([{run: <run name>, ...}],
        `maintenance.set_substate`); it goes the way of `run` and `reference`."""
        activity.log_event(self.app, EVENT_SUBSTATE_CHANGED, internal=True,
                           meta={'old': 'on_track', 'new': 'on_hold',
                                 'excluded_from_runs': [{'run': RUN_NAME, 'signatures_cleared': True}]})
        for perms, sees in ((['scholars'], False), (['scholars', 'payments_check'], True)):
            seat = make_admin('reviewer', owning_org=self.org, permissions=perms)
            r = authed_client(seat).get(f'{API}{self.app.id}/activity/')
            self.assertEqual(r.status_code, 200)
            row, = [e for e in r.json()['results'] if e['event'] == EVENT_SUBSTATE_CHANGED]
            self.assertEqual((row['meta']['old'], row['meta']['new']), ('on_track', 'on_hold'))
            self.assertEqual('excluded_from_runs' in row['meta'], sees)
            self.assertEqual(RUN_NAME.encode() in r.content, sees)


class TestNarrowingWithoutAnOrganisation(_Base):
    """`?application=` for a super and an organisation-less seat, as the list itself answers them: a super is
    global (the unfiltered list's rows for that scholar); a non-super with no organisation gets an empty list."""

    def test_super_stays_global(self):
        self.add_tab_data()
        self.add_tab_data(self.theirs)
        client = authed_client(make_admin('super', super_admin=True))
        every = client.get(SPONSORSHIPS).json()['sponsorships']
        one = client.get(SPONSORSHIPS, {'application': self.app.id}).json()['sponsorships']
        self.assertEqual(len(one), 1)
        self.assertEqual(one, [r for r in every if r['application']['id'] == self.app.id])

    def test_organisation_less_seat_gets_an_empty_list(self):
        self.add_tab_data()
        seat = make_admin('org_admin')
        self.assertIsNone(seat.owning_organisation_id)
        r = authed_client(seat).get(SPONSORSHIPS, {'application': self.app.id})
        self.assertEqual((r.status_code, r.json()), (200, {'sponsorships': []}))
