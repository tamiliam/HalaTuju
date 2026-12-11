"""The seeded world for the role-by-endpoint access matrix (`test_access_matrix.py`).

Not collected (no `test_` prefix). Two organisations, every caller the API knows, and one of each
object a URL can name, all on dummy data (`@example.test`, the factory's fake NRICs).

  ORGANISATION A  — the target. Student A holds an ACTIVE scholarship in it: an approved sponsor
                    funds it, a tranche is scheduled, a payment run and a credit name it, a bank
                    account, a document, a letter, a result, a referee and a resolution item are
                    hers. Every staff role of the organisation sits beside it.
  ORGANISATION B  — the neighbour. Its org admin (the strongest non-super tier) is the
                    cross-tenant caller: an org-A object must be refused to it.
  STUDENT B       — a second scholar in organisation A, with her own AWARDED case and an OFFERED
                    sponsorship from sponsor A, so the award, comprehension and guarantor-phone
                    routes answer her (their rightful caller), and a refusal of student A's
                    objects to her is a real cross-owner refusal, not "no account".
  SPONSOR B       — an approved sponsor who funds nobody: the cross-owner sponsor.

Also seeded so money and identity paths are reached, not state-refused: a signed bursary agreement
(with a contract template) for the witness and countersign routes, admin A holding
`award_withdraw_request` for the withdrawal-request route (on `app_w`), a draft sponsor-terms
version, and `BODIES` built from the world (real sponsor, programme, amount and date) so the
cross-organisation body checks on credits, payment runs, invites and team changes are reached.

⚠ THE URL KWARGS ARE FILLED FROM `OBJECT_IDS`, MOST SPECIFIC ROUTE PREFIX FIRST. A route whose id
names an object that is not built here falls back to student A's application id, and the manifest
records it as `object: null` — the gate is still swept, but the cross-tenant claim is not made.
"""
import base64
import datetime
import hashlib
import hmac
import json
import re
from decimal import Decimal

from django.utils import timezone

from apps.scholarship.tests.factories import (
    authed_client, make_admin, make_application, make_cohort, make_org, make_programme,
    make_shortlistable_student, make_source,
)

#: Every caller that carries a Supabase JWT, plus the anonymous one. The order is the column order
#: of the manifest's role lists, so a reviewer reads them the same way every time.
JWT_ROLES = (
    'super',            # platform super: global, no organisation
    'org_admin_a',      # organisation A lead tier (see_all, scholars, qc, spending, manage_team, ...)
    'admin_a',          # organisation A `admin` preset after 0101 (see_all, scholars, spending, payments_prepare,
                        # scholars.approve)
    'qc_a',             # organisation A `qc` preset (see_all, qc)
    'reviewer_a',       # organisation A reviewer ASSIGNED to student A's case
    'reviewer_a2',      # organisation A reviewer with NO assignment (the assignment fence)
    'finance_a',        # organisation A `finance` preset (payments_approve)
    'partner_a',        # organisation A referral partner (legacy `partner` role)
    'member_a',         # organisation A `member` (no permissions; deny by default)
    'source_a',         # organisation A source user (deny by default; its own console)
    'mentor_a',         # organisation A mentor login, mentoring student A
    'org_admin_b',      # organisation B lead tier: the CROSS-TENANT caller
    'student_a',        # owns every student-side object below
    'student_b',        # a second scholar in organisation A: the CROSS-OWNER student
    'sponsor_a',        # approved sponsor funding student A
    'sponsor_b',        # approved sponsor funding nobody: the CROSS-OWNER sponsor
    'anon',             # no Authorization header at all
)

#: Review round 2 (H1): staff who hold a WRITE key but no READ of the case (the Scholars key alone, and
#: `students.approve` alone). Not manifest columns: swept only by the case-stage replay. S4: the Scholars key
#: alone is View scholars (it writes nothing now); Manage scholar files alone joins them (it reads a FILE, and
#: no case without one).
WRITERS_WITHOUT_A_READ = ('scholars_only_a', 'approve_only_a', 'manage_only_a')

#: S2 / M4a: the Payments switches, by key and not by label. Not manifest columns: `test_access_matrix`
#: holds them to the payment routes (`PAYMENT_CALLERS`). S6 retires `finance_a`.
PAYMENT_CALLERS = ('payments_holder_a', 'payments_viewer_a', 'oa_unkeyed_a')

#: S4 (owner Q3, Q-E): the scholar-file switches, by key and not by label. Not manifest columns:
#: `test_access_matrix` holds them to the scholar-file writes (`test_scholar_files_open_by_switch`) and holds
#: the newly invited member to `admin_a`'s answer on every route but those writes. `admin_a` is the admin
#: preset after courses 0101 (View scholars and Manage scholar files, as every live stored list holds them);
#: `admin_invited_a` is a team member newly invited to Admins after it: the admin preset only, View scholars
#: on and Manage off (owner Q-E).
SCHOLAR_CALLERS = ('admin_invited_a', 'scholars_viewer_a', 'scholars_manager_a')
#: S4a review M1 (owner Q-B): Payments: Prepare with the Applications read and NO View scholars — `see_all`, and
#: `review` (the test assigns app_a to it). Not manifest columns: `test_money_past_the_award_needs_view_scholars`
#: holds them refused on every money act on app_a's file.
MONEY_CALLERS = ('see_all_prepare_a', 'review_prepare_a')
#: TD-921: Manage applications (`students.manage`) alone. Not a manifest column. It brings no Applications read
#: (`b40_scope` asks `see_all` / `review` / `qc`), so, like the writers above, it writes nowhere: the case-stage
#: replay sweeps it, and `test_td921_no_widening` holds it to the close and reopen doors.
MANAGE_APP_CALLERS = ('apps_manage_only_a',)

#: S3 / M4b: the wallet-credit seats, by key and not by label. Not manifest columns: `test_access_matrix` holds
#: them to the credit routes and drives one credit through the chain (`test_a_credit_runs_by_switch`).
CREDIT_CALLERS = ('sponsors_editor_a',)

#: S5 (owner 3 Dec, Q1 = B, Q5): the mentor callers, by assignment and not by label. Not manifest columns but
#: `mentor_a` (the assigned one): `test_s5_nobody_changes` holds them to the activity POST and every other scholar
#: write. `mentor_unassigned_a` mentors nobody; `mentor_past_a`'s assignment to student A has ENDED;
#: `staff_mentor_view_a` is a team member with View scholars (not Manage) holding a mentor record — student A
#: has ONE open assignment (mentor_a's), so the test moves it to them inside a rolled-back block.
MENTOR_CALLERS = ('mentor_a', 'mentor_unassigned_a', 'mentor_past_a', 'staff_mentor_view_a')

#: S6b-2c' (owner 6 Dec, Invite > Sign-in > Membership > Role): the three callers that prove the order at every
#: door. Not manifest columns: `test_access_matrix` sweeps them against `member_a`'s answer (the self doors
#: only: profile, sign-in, role). `invitee_pending` holds an open staff invitation, has never signed in, and
#: carries the keys an old invite wrote (an invitee holds none: only a member does); `member_no_role` is a
#: bare signed-in member with no open membership; `reviewer_all_off` is in Reviewers with every switch off
#: (owner Q5: listed there, yet refused at every Reviewer door).
PENDING_CALLERS = ('invitee_pending', 'member_no_role', 'reviewer_all_off', 'invitee_d2')
#: S6b-2d: `invitee_d2` is a pending invitee AFTER D2 bucket 1 (`prune_never_signed_in`): bare `member`, no keys,
#: never signed in, an open staff invitation carrying its intended role (reviewer). Swept with the three above.
#: `keys_no_join` (TD-947) is signed in and holds the `review` key on its row, but has NO membership (owner Q8: a
#: key alone seats nobody). Not a manifest column: `test_access_matrix` records what it opens, as it stands.
KEYS_NO_JOIN = 'keys_no_join'

#: Callers that authenticate with a shared secret instead of a JWT. They carry no JWT, so on every
#: other route they ARE the anonymous caller (only the three internal views read these headers —
#: `cron.py` X-Cron-Secret, `cron.py` X-Vircle-Secret, `intake.py` X-Twilio-Signature).
SECRET_ROLES = ('cron_money', 'cron_paid', 'cron_email', 'cron_maintenance', 'vircle', 'twilio')
#: The cron-family caller -> its family key name in `TEST_SECRETS['CRON_FAMILY_SECRETS']`.
CRON_ROLES = {'cron_money': 'money', 'cron_paid': 'paid', 'cron_email': 'email',
              'cron_maintenance': 'maintenance'}
INTERNAL_ROUTES = ('api/v1/internal/cron/<str:job>/', 'api/v1/internal/vircle/airtable/',
                   'api/v1/scholarship/whatsapp/inbound/')

#: Test-only secrets (never real values). The family keys are distinct so a wrong-family key is
#: a real refusal; the shared legacy CRON_SECRET is unset, as the owner's end state has it.
TEST_SECRETS = dict(
    CRON_SECRET='',
    CRON_FAMILY_SECRETS={'money': 'test-cron-money', 'paid': 'test-cron-paid',
                         'email': 'test-cron-email', 'maintenance': 'test-cron-maintenance'},
    VIRCLE_AIRTABLE_SECRET='test-vircle-secret',
    TWILIO_AUTH_TOKEN='test-twilio-token',
)
#: The cron job the sweep names: a MONEY-family job, so every other family's key must be refused.
CRON_JOB = 'award-students-batch'


def roles_for(route):
    """The callers swept against ``route``."""
    return JWT_ROLES + (SECRET_ROLES if route in INTERNAL_ROUTES else ())


# ── Which object each URL id names ──────────────────────────────────────────────────────────
#: ``(route prefix, {kwarg: world attribute})``, most specific first. The first prefix that the
#: route starts with and that names the kwarg wins; then `DEFAULT_IDS` by kwarg name.
OBJECT_IDS = (
    # The maker's request acts only on an AWARDED case: student A's is active, so the route
    # names the awarded case `app_w` (a request already pending there answers past the seat).
    ('api/v1/admin/scholarship/applications/<int:pk>/withdrawal-request/', {'pk': 'app_w'}),
    # A sponsor may cancel only an OFFERED award inside the cool-off: `sponsorship_o`.
    ('api/v1/sponsor/sponsorships/<int:pk>/cancel/', {'pk': 'sponsorship_o'}),
    ('api/v1/admin/scholarship/contract-templates/', {'pk': 'template_a'}),
    ('api/v1/admin/scholarship/sponsor-terms/', {'pk': 'terms_a'}),
    ('api/v1/admin/scholarship/billing/corrections/', {'pk': 'correction_a'}),
    ('api/v1/admin/scholarship/billing/receipts/', {'pk': 'receipt_a'}),
    ('api/v1/admin/scholarship/billing/invoices/', {'pk': 'invoice_a'}),
    ('api/v1/admin/scholarship/billing/hours/', {'org_id': 'org_a'}),
    ('api/v1/admin/scholarship/payment-runs/', {'pk': 'run_a', 'item_id': 'run_item_a'}),
    ('api/v1/admin/scholarship/credits/', {'pk': 'credit_a'}),
    ('api/v1/admin/scholarship/disbursements/', {'pk': 'tranche_a'}),
    ('api/v1/admin/scholarship/withdrawal-requests/', {'pk': 'withdrawal_a'}),
    ('api/v1/admin/scholarship/resolution-items/', {'item_id': 'resolution_a'}),
    ('api/v1/admin/scholarship/requests/', {'pk': 'org_request_a'}),
    ('api/v1/admin/scholarship/programmes/', {'pk': 'gift_a'}),
    ('api/v1/admin/scholarship/intake-years/', {'pk': 'cohort_a'}),
    ('api/v1/admin/scholarship/sources/', {'pk': 'source_obj_a'}),
    ('api/v1/admin/scholarship/announcements/', {'pk': 'announcement_a'}),
    ('api/v1/admin/scholarship/surveys/', {'pk': 'survey_a'}),
    ('api/v1/admin/scholarship/development/', {'pk': 'module_a', 'app_id': 'app_a'}),
    # `mid`: the Growth module on a scholar's file (S6e part 1a-D), so the mentor's review door meets a real module.
    ('api/v1/admin/scholarship/scholars/', {'pk': 'app_a', 'result_id': 'result_a',
                                           'lid': 'letter_a', 'message_id': 'grad_message_a',
                                           'mid': 'module_a'}),
    ('api/v1/admin/scholarship/applications/', {'pk': 'app_a', 'ref_id': 'referee_a',
                                               'doc_id': 'document_a'}),
    ('api/v1/admin/source/', {'pk': 'app_a'}),
    ('api/v1/admin/mentor/students/', {'pk': 'app_a'}),
    ('api/v1/admin/mentors/', {'pk': 'mentor_obj_a'}),
    ('api/v1/admin/reviewers/', {'pk': 'reviewer_a'}),
    ('api/v1/admin/source-users/', {'pk': 'source_a'}),
    ('api/v1/admin/sponsors/', {'pk': 'sponsor_a'}),
    ('api/v1/admin/invitations/', {'pk': 'invitation_a'}),
    ('api/v1/admin/referral-partners/', {'org_id': 'org_a'}),
    ('api/v1/admin/students/', {'user_id': 'student_a'}),
    ('api/v1/admin/admins/', {'admin_id': 'reviewer_a2'}),
    ('api/v1/scholarship/applications/', {'pk': 'app_a'}),
    ('api/v1/scholarship/documents/', {'pk': 'document_a'}),
    ('api/v1/scholarship/resolution-items/', {'pk': 'resolution_a'}),
    ('api/v1/scholarship/bursary/letters/', {'lid': 'letter_a'}),
    ('api/v1/scholarship/bursary/surveys/', {'pk': 'survey_a'}),
    ('api/v1/scholarship/bursary/growth/', {'pk': 'module_a'}),
    ('api/v1/sponsor/sponsorships/', {'pk': 'sponsorship_a'}),
    ('api/v1/sponsor/pool/', {'ref': 'pool_ref_a'}),
    ('api/v1/sponsor/my-students/', {'ref': 'pool_ref_a'}),
    ('api/v1/reports/', {'report_id': 'report_a'}),
    ('api/v1/branding/', {'code': 'org_a_code'}),
    ('api/v1/internal/cron/', {'job': 'cron_job'}),
)
#: ``(route prefix, {kwarg: literal})`` for the verb-in-the-url routes, most specific first. Each is
#: a verb the view KNOWS: an unknown verb is refused (400 / 404) BEFORE the fence on several of
#: these views, and a sweep that only ever met that refusal would prove nothing about who may act.
ACTION_IDS = (
    ('api/v1/admin/scholarship/disbursements/', {'action': 'withhold'}),
    ('api/v1/admin/scholarship/resolution-items/', {'action': 'waive'}),
    ('api/v1/admin/scholarship/billing/invoices/<int:pk>/declaration/', {'action': 'declare'}),
    ('api/v1/admin/scholarship/billing/invoices/', {'action': 'send'}),
    ('api/v1/admin/scholarship/scholars/<int:pk>/letters/', {'action': 'resend'}),
    ('api/v1/admin/scholarship/scholars/<int:pk>/mentoring/', {'action': 'end'}),
    ('api/v1/admin/scholarship/surveys/', {'action': 'close'}),
    ('api/v1/admin/scholarship/development/<int:pk>/progress/', {'action': 'review'}),
    ('api/v1/admin/scholarship/development/', {'action': 'archive'}),
    ('api/v1/admin/mentors/', {'action': 'stop'}),
    ('api/v1/scholarship/bursary/letters/', {'action': 'read'}),
    ('api/v1/scholarship/bursary/growth/', {'action': 'read'}),
)
#: Literal fills by kwarg name (after `OBJECT_IDS` and `ACTION_IDS`).
DEFAULT_IDS = {'kind': 'weekly_summary', 'action': 'x', 'table': 'reviewers',
               'step': 'x', 'member': 'father', 'order': '1'}

#: The request body per route (else ``{}``). Where a view checks the body BEFORE the seat or the
#: fence, an empty body answers 400 to everybody and hides who could act; these bodies carry the
#: request past that check so the seat and the fence are what answer.
#:
#: ⚠ A BODY MAY BE A CALLABLE OF THE WORLD, so an id the body carries is a REAL organisation-A id.
#: The money and team routes name their sponsor, gift, admin or date in the body, not the URL; an
#: empty body met a 400 before any cross-organisation check, so org B's admin was never asked the
#: real question. These bodies are valid for organisation A, so org B's admin reaches the check
#: that must refuse it an org-A gift / admin (the cross-tenant BODY fence).
BODIES = {
    'api/v1/admin/sponsors/<int:pk>/review/': {'action': 'approve'},
    'api/v1/admin/scholarship/withdrawal-requests/<int:pk>/refuse/': {'reason': 'Access matrix'},
    'api/v1/admin/scholarship/applications/<int:pk>/withdrawal-request/':
        {'explanation': 'Access matrix'},
    # credits: the sponsor exists, so the programme guard (org-scoped) is what answers org B.
    'api/v1/admin/scholarship/credits/': lambda w: {
        'sponsor_id': w.sponsor_a.pk, 'programme_id': w.gift_a.pk, 'amount': '100.00',
        'external_reference': 'AM-CREDIT'},
    # payment runs: a valid date in a month no run holds yet, and organisation A's gift code.
    'api/v1/admin/scholarship/payment-runs/': lambda w: {
        'payment_date': (w.today + datetime.timedelta(days=45)).isoformat(),
        'payment_month': (w.today + datetime.timedelta(days=62)).strftime('%Y-%m'),
        'programme': w.gift_a.code},
    # invites: a sponsor invited INTO organisation A's gift (org B's admin must be refused it).
    'api/v1/admin/invitations/': lambda w: {
        'audience': 'sponsor', 'email': 'am-invitee@example.test', 'name': 'Invitee',
        'programme_id': w.gift_a.pk, 'programme_ids': [w.gift_a.pk]},
    # staff invite: names organisation A in the body; an org admin's invite must land in their own.
    'api/v1/admin/invite/': lambda w: {
        'email': 'am-staff@example.test', 'name': 'Staff Invitee', 'role': 'reviewer',
        'org_id': w.org_a.pk},
    # team change: organisation A's unassigned reviewer, a dry run (nothing would be saved).
    'api/v1/admin/team/<str:table>/': lambda w: {
        'admin_id': w.reviewer_a2.pk, 'action': 'remove', 'dry_run': True},
}


def object_for(route):
    """The world attribute the route's FIRST id names, or None when the route names no seeded
    object (no id at all, or an id `OBJECT_IDS` does not map)."""
    names = re.findall(r'<(?:\w+:)?(\w+)>', route)
    for prefix, ids in OBJECT_IDS:
        if route.startswith(prefix):
            for name in names:
                if name in ids:
                    return ids[name]
    return None


class World:
    """Holds the seeded rows and one client per caller."""

    def fill(self, route):
        def one(m):
            conv, name = m.group(1) or 'str', m.group(2)
            for prefix, ids in OBJECT_IDS:
                if route.startswith(prefix) and name in ids:
                    return str(self.ident(ids[name]))
            for prefix, ids in ACTION_IDS:
                if route.startswith(prefix) and name in ids:
                    return ids[name]
            if name in DEFAULT_IDS:
                return DEFAULT_IDS[name]
            return str(self.app_a.pk) if conv == 'int' else 'x'
        return '/' + re.sub(r'<(?:(\w+):)?(\w+)>', one, route)

    def ident(self, attr):
        value = getattr(self, attr)
        if attr == 'student_a':
            return value.supabase_user_id
        return getattr(value, 'pk', value)

    def call(self, role, route, method):
        url = self.fill(route)
        client = self.clients[role]
        headers = {}
        if role in CRON_ROLES:
            headers['HTTP_X_CRON_SECRET'] = TEST_SECRETS['CRON_FAMILY_SECRETS'][CRON_ROLES[role]]
        elif role == 'vircle':
            headers['HTTP_X_VIRCLE_SECRET'] = TEST_SECRETS['VIRCLE_AIRTABLE_SECRET']
        if route == 'api/v1/scholarship/whatsapp/inbound/':
            if role == 'twilio':
                headers['HTTP_X_TWILIO_SIGNATURE'] = twilio_signature('http://testserver' + url)
            return client.generic(method.upper(), url, data='',
                                  content_type='application/x-www-form-urlencoded', **headers)
        body = BODIES.get(route, {})
        if callable(body):
            body = body(self)
        return client.generic(method.upper(), url, data=json.dumps(body),
                              content_type='application/json', **headers)


def twilio_signature(url, params=None):
    """Twilio's own scheme (`whatsapp.verify_twilio_signature`), with the TEST token."""
    params = params or {}
    payload = url + ''.join(f'{k}{params[k]}' for k in sorted(params))
    digest = hmac.new(TEST_SECRETS['TWILIO_AUTH_TOKEN'].encode(), payload.encode(), hashlib.sha1)
    return base64.b64encode(digest.digest()).decode()


def build_world():
    """Seed both organisations and every caller. Runs once per module (inside an outer
    transaction the module fixture rolls back)."""
    from rest_framework.test import APIClient

    from apps.reports.models import GeneratedReport
    from apps.scholarship import pool
    from apps.scholarship.models import (
        AwardWithdrawalRequest, BankAccount, Consent, Disbursement, Donation, GraduationMessage,
        Invitation, Invoice, InvoiceReceipt, Letter, Mentor, MentorAssignment, OrgBillingCorrection,
        OrgRequest, PaymentRun, PaymentRunItem, ProgrammeReferralSource, Referee, ResolutionItem,
        SemesterResult, Sponsor, SponsorProgrammeMembership, Sponsorship,
    )
    from apps.scholarship.models import ApplicantDocument, Announcement, DevelopmentModule, Survey
    from apps.scholarship.models import BursaryAgreement, ContractTemplate, SponsorTermsVersion

    w = World()
    now = timezone.now()
    today = w.today = datetime.date.today()

    # ── organisation A ──
    w.org_a = make_org()
    w.org_a_code = w.org_a.code
    w.gift_a = make_programme(organisation=w.org_a)
    w.cohort_a = make_cohort(programme=w.gift_a)
    w.source_obj_a = make_source(organisation=w.org_a)
    ProgrammeReferralSource.objects.create(programme=w.gift_a, source=w.source_obj_a)

    w.super = make_admin('reviewer', super_admin=True)
    w.org_admin_a = make_admin('org_admin', owning_org=w.org_a)
    w.admin_a = make_admin('admin', owning_org=w.org_a)
    # The withdrawal MAKER's seat (`award_withdraw_request`) is in no preset and not in the lead
    # tier, so without it nobody could ask for a withdrawal and the route would prove nothing.
    w.admin_a.permissions = list(w.admin_a.permissions or []) + ['award_withdraw_request']
    w.admin_a.save(update_fields=['permissions'])
    # M3c (A9 / A12): a team member GRANTED, through the real editor, every key an organisation admin may
    # give. Outside JWT_ROLES (the manifest does not list it): `test_access_matrix` holds it to
    # org admin A's answers route by route, except `GRANTED_DIFFERS`.
    w.admin_granted_a = make_admin('admin', owning_org=w.org_a)
    from apps.courses import staff_permissions_v2 as v2
    from apps.scholarship import staff_permissions_admin as spa
    spa.change_permissions(w.admin_granted_a.pk, [*w.admin_granted_a.permissions, *v2.ORG_ADMIN_SET],
                           by=w.org_admin_a, with_v2=True)
    w.admin_granted_a.refresh_from_db()
    # S2 / M4a: an admin with Approve only, an admin with View only (no other key on either row), and an
    # organisation admin whose Organisation admin powers a super took away through the real editor.
    from apps.courses.models import PartnerAdmin
    w.payments_holder_a = make_admin('admin', owning_org=w.org_a)
    w.payments_viewer_a = make_admin('admin', owning_org=w.org_a)
    PartnerAdmin.objects.filter(pk=w.payments_holder_a.pk).update(permissions=['payments_approve'])
    PartnerAdmin.objects.filter(pk=w.payments_viewer_a.pk).update(permissions=['payments.view'])
    w.oa_unkeyed_a = make_admin('org_admin', owning_org=w.org_a)
    spa.change_permissions(w.oa_unkeyed_a.pk, [k for k in w.oa_unkeyed_a.permissions if k != v2.ORG_ADMIN_KEY],
                           by=w.super, with_v2=True, with_powers=True)
    for who in (w.payments_holder_a, w.payments_viewer_a, w.oa_unkeyed_a):
        who.refresh_from_db()
    # S3 / M4b: an admin with Sponsors: view + edit only (the credit maker's seat; no other key on the row).
    # The checker and approver by switch is `payments_holder_a` (Payments Approve, owner Q-C).
    w.sponsors_editor_a = make_admin('admin', owning_org=w.org_a)
    PartnerAdmin.objects.filter(pk=w.sponsors_editor_a.pk).update(permissions=['sponsors.view', 'sponsors.edit'])
    w.sponsors_editor_a.refresh_from_db()
    # S4 (owner Q-E): a team member newly invited to Admins after 0101 holds the admin preset as it is — View
    # scholars on, Manage scholar files off (the factory's `pre_s4` row is exactly that list). The withdrawal
    # maker's seat is added as on `admin_a`, so the two differ by the Manage key alone.
    w.admin_invited_a = make_admin('admin', owning_org=w.org_a, pre_s4=True)
    PartnerAdmin.objects.filter(pk=w.admin_invited_a.pk).update(
        permissions=[*w.admin_invited_a.permissions, 'award_withdraw_request'])
    # S4: View scholars only, and the same with Manage scholar files (the Applications read and the work pages
    # as the preset's; no Payments key on either).
    w.scholars_viewer_a = make_admin('admin', owning_org=w.org_a, pre_s4=True)
    w.scholars_manager_a = make_admin('admin', owning_org=w.org_a, pre_s4=True)
    viewer = [k for k in w.scholars_viewer_a.permissions if k not in ('spending', 'payments_prepare')]
    PartnerAdmin.objects.filter(pk=w.scholars_viewer_a.pk).update(permissions=viewer)
    PartnerAdmin.objects.filter(pk=w.scholars_manager_a.pk).update(permissions=[*viewer, 'scholars.approve'])
    for who in (w.admin_invited_a, w.scholars_viewer_a, w.scholars_manager_a):
        who.refresh_from_db()
    # S5 (Q5): View scholars (the viewer's list, no Manage) and a mentor record of organisation A.
    w.staff_mentor_view_a = make_admin('admin', owning_org=w.org_a, pre_s4=True)
    PartnerAdmin.objects.filter(pk=w.staff_mentor_view_a.pk).update(
        permissions=viewer, mentor=Mentor.objects.create(organisation=w.org_a))
    w.staff_mentor_view_a.refresh_from_db()
    # Review round 2 (H1): two keys that WRITE but give no READ of a case, outside JWT_ROLES like the
    # granted member. `test_access_matrix` sweeps them in the case-stage replay, where they are allowed nowhere.
    # S4: `scholars_only_a` is View scholars alone (made as before 0101, so it writes nothing at all now), and
    # `manage_only_a` is Manage scholar files alone: Manage brings View (`holds_scholars_key` reads the v2
    # view), so it reads a file (`test_manage_alone_reads_a_scholar_file`) but no case without one.
    w.scholars_only_a = make_admin('admin', owning_org=w.org_a, permissions=['scholars'], pre_s4=True)
    w.manage_only_a = make_admin('admin', owning_org=w.org_a, pre_s4=True)
    PartnerAdmin.objects.filter(pk=w.manage_only_a.pk).update(permissions=['scholars.approve'])
    w.manage_only_a.refresh_from_db()
    # S4a review M1: Payments: Prepare and the Applications read, without View scholars.
    w.see_all_prepare_a = make_admin('admin', owning_org=w.org_a, permissions=['see_all', 'payments_prepare'])
    w.review_prepare_a = make_admin('reviewer', owning_org=w.org_a, permissions=['review', 'payments_prepare'])
    w.approve_only_a = make_admin('admin', owning_org=w.org_a, permissions=['students.approve'])
    w.apps_manage_only_a = make_admin('admin', owning_org=w.org_a, permissions=['students.manage'])
    w.qc_a = make_admin('qc', owning_org=w.org_a)
    w.reviewer_a = make_admin('reviewer', owning_org=w.org_a, gifts=[w.gift_a])
    w.reviewer_a2 = make_admin('reviewer', owning_org=w.org_a, gifts=[w.gift_a])
    w.finance_a = make_admin('finance', owning_org=w.org_a)
    w.partner_a = make_admin('partner', org=w.org_a, owning_org=w.org_a)
    w.member_a = make_admin('member', owning_org=w.org_a)
    w.source_a = make_admin('source_partner', owning_org=w.org_a, source=w.source_obj_a)
    w.mentor_a = make_admin('mentor', owning_org=w.org_a)
    w.mentor_obj_a = w.mentor_a.mentor
    w.mentor_unassigned_a = make_admin('mentor', owning_org=w.org_a)
    w.mentor_past_a = make_admin('mentor', owning_org=w.org_a)

    w.student_a = make_shortlistable_student()
    w.student_b = make_shortlistable_student()
    w.app_a = make_application('active', cohort=w.cohort_a, student=w.student_a,
                               reviewer=w.reviewer_a, source=w.source_obj_a)
    # Student B's case is AWARDED with an OFFER open (below), so the award, comprehension and
    # guarantor-PIN routes have a rightful caller: they act on the caller's own current case.
    w.app_b = make_application('awarded', cohort=w.cohort_a, student=w.student_b,
                               reviewer=w.reviewer_a2)
    # S5: an ENDED assignment of `mentor_past_a` to student A, then mentor_a's open one.
    past = MentorAssignment.objects.create(application=w.app_a, mentor=w.mentor_past_a.mentor)
    MentorAssignment.objects.filter(pk=past.pk).update(ended_at=timezone.now())
    MentorAssignment.objects.create(application=w.app_a, mentor=w.mentor_obj_a)

    # ── money around student A ──
    w.sponsor_a = Sponsor.objects.create(
        supabase_user_id='access-matrix-sponsor-a', name='Test Sponsor A',
        email='sponsor-a@example.test', phone='0100000000', source='friend', consent_at=now,
        status='approved')
    w.sponsor_b = Sponsor.objects.create(
        supabase_user_id='access-matrix-sponsor-b', name='Test Sponsor B',
        email='sponsor-b@example.test', phone='0100000001', source='friend', consent_at=now,
        status='approved')
    for sponsor in (w.sponsor_a, w.sponsor_b):
        SponsorProgrammeMembership.objects.create(sponsor=sponsor, programme=w.gift_a,
                                                  status='approved')
    w.credit_a = Donation.objects.create(sponsor=w.sponsor_a, amount=Decimal('2000'),
                                         programme=w.gift_a, status=Donation.STATUS_CONFIRMED)
    w.sponsorship_a = Sponsorship.objects.create(sponsor=w.sponsor_a, application=w.app_a,
                                                 amount=Decimal('2000'), status='active')
    # Sponsor A's OFFER to student B, inside the cool-off (no good-news email yet): the one
    # state a sponsor's cancel acts on, and the offer student B's award routes answer.
    w.sponsorship_o = Sponsorship.objects.create(sponsor=w.sponsor_a, application=w.app_b,
                                                 amount=Decimal('2000'), status='offered')
    w.tranche_a = Disbursement.objects.create(application=w.app_a, sponsorship=w.sponsorship_a,
                                              amount=Decimal('500'), status='scheduled',
                                              sequence=1)
    w.bank_a = BankAccount.objects.create(application=w.app_a, bank_name='Test Bank',
                                          account_number='0000000001',
                                          account_holder=w.student_a.name, confirmed_at=now)
    w.run_a = PaymentRun.objects.create(organisation=w.org_a, programme=w.gift_a,
                                        payment_date=today + datetime.timedelta(days=7),
                                        period_month=today.replace(day=1),
                                        reference=f'AM-{w.app_a.pk}')
    w.run_item_a = PaymentRunItem.objects.create(run=w.run_a, application=w.app_a,
                                                 included=True, amount=Decimal('500'))
    w.invoice_a = Invoice.objects.create(
        number=f'INV-AM-{w.org_a.pk:04d}', organisation=w.org_a, period_month='2026-08',
        issued_on=datetime.date(2026, 9, 15), due_on=datetime.date(2026, 9, 29),
        subtotal_myr=Decimal('100.00'), total_myr=Decimal('100.00'),
        sent_at=now)   # a tenant sees only SENT invoices (`_visible_invoices`)
    w.receipt_a = InvoiceReceipt.objects.create(
        number=f'RCP-AM-{w.org_a.pk:04d}', invoice=w.invoice_a,
        received_on=datetime.date(2026, 10, 1), amount_myr=Decimal('100.00'), reference='TEST-1')
    w.correction_a = OrgBillingCorrection.objects.create(
        organisation=w.org_a, period_month='2026-08', amount_myr=Decimal('-1.00'),
        reason='Access matrix fixture')
    # The withdrawal chain acts only on an AWARDED case (`award_withdrawal.WITHDRAWABLE`) and checks
    # that before the checker's seat, so the pending request sits on a third, awarded case of
    # organisation A. The `admin` made it, so the lead tier (which holds the checker's seat) is
    # not refused as the maker.
    w.app_w = make_application('awarded', cohort=w.cohort_a, student=make_shortlistable_student(),
                               reviewer=w.reviewer_a)
    w.withdrawal_a = AwardWithdrawalRequest.objects.create(
        application=w.app_w, organisation=w.org_a, explanation='Access matrix fixture',
        requested_by=w.admin_a, requested_by_email=w.admin_a.email)

    # ── student A's own papers ──
    w.document_a = ApplicantDocument.objects.create(application=w.app_a, doc_type='ic',
                                                    storage_path='test/access-matrix/ic')
    w.letter_a = Letter.objects.create(
        application=w.app_a, kind='general', language='en', subject='S', body='B',
        response_due_on=today + datetime.timedelta(days=14),
        pdf_path=f'{w.org_a.pk}/{w.app_a.pk}/letters/1.pdf')
    w.result_a = SemesterResult.objects.create(application=w.app_a, semester='Sem 1',
                                               cgpa=Decimal('3.25'), review_status='pending')
    w.referee_a = Referee.objects.create(application=w.app_a, name='Test Referee',
                                         role='counsellor')
    w.resolution_a = ResolutionItem.objects.create(application=w.app_a, code='x', prompt='x',
                                                   created_by=w.reviewer_a.email)
    w.grad_message_a = GraduationMessage.objects.create(application=w.app_a,
                                                        raw_text='thank you', status='pending')
    w.report_a = GeneratedReport.objects.create(
        student=w.student_a, title='T', content='C', student_profile_snapshot={},
        eligible_courses_snapshot=[], model_used='none')
    # Signed by the student and guarantor, awaiting the foundation's countersignature; the
    # witness organisation is the source the case names (`bursary._resolve_witness_org`).
    # (Its template is the gift's draft `template_a`, which the template id routes name too.)
    w.template_a = ContractTemplate.objects.create(
        organisation=w.org_a, programme=w.gift_a, version='am-1', status='draft', title_en='T')
    w.agreement_a = BursaryAgreement.objects.create(
        application=w.app_a, version='am-v1', sponsorship=w.sponsorship_a, template=w.template_a,
        pdf_storage_path=f'{w.app_a.pk}/agreement.pdf', student_signed_at=now,
        guarantor_signed_at=now)
    w.terms_a = SponsorTermsVersion.objects.create(version='am-draft', title_en='Terms')
    w.pool_ref_a = pool.pool_ref(w.app_a.pk)
    Consent.objects.get_or_create(application=w.app_a, consent_type='share_with_sponsors',
                                  defaults={'version': 't', 'is_active': True})

    # ── organisation-level content ──
    w.org_request_a = OrgRequest.objects.create(organisation=w.org_a, submitted_by=w.org_admin_a,
                                                kind='bug', title='A bug', description='x')
    w.announcement_a = Announcement.objects.create(organisation=w.org_a, title='Notice', body='B')
    w.survey_a = Survey.objects.create(organisation=w.org_a, title='Survey', status='published',
                                       opens_at=now - datetime.timedelta(hours=1),
                                       closes_at=now + datetime.timedelta(days=10))
    w.module_a = DevelopmentModule.objects.create(
        organisation=w.org_a, title='Module', status='published',
        publish_at=now - datetime.timedelta(hours=1), task_kind='reflection', task_prompt='P')
    w.invitation_a = Invitation.objects.create(
        audience='staff', email='invitee-a@example.test', name='Somebody',
        code=f'am-{w.org_a.pk}', expires_at=now + datetime.timedelta(days=7),
        partner_admin=w.reviewer_a2)
    w.cron_job = CRON_JOB

    # ── organisation B ──
    w.org_b = make_org()
    w.gift_b = make_programme(organisation=w.org_b)
    w.org_admin_b = make_admin('org_admin', owning_org=w.org_b)

    # Every staff caller has opened the console before (`first_seen_at`): the maker-checker seats
    # refuse a holder who never signed in, and each swept request is rolled back, so the stamp
    # `get_admin` writes on a first request would never stick.
    from apps.courses.models import PartnerAdmin
    PartnerAdmin.objects.update(first_seen_at=now)

    # S6b-2c': the order's three callers, made AFTER the stamp above (the invitee must stay never-signed-in).
    w.invitee_pending = make_admin('admin', owning_org=w.org_a, first_seen_at=None, joined=False)
    Invitation.objects.create(
        audience='staff', email=w.invitee_pending.email, name='Waiting', code=f'am-pending-{w.org_a.pk}',
        expires_at=now + datetime.timedelta(days=7), partner_admin=w.invitee_pending)
    w.member_no_role = make_admin('member', owning_org=w.org_a)
    w.reviewer_all_off = make_admin('reviewer', owning_org=w.org_a, permissions=[])
    # S6b-2d: D2 bucket 1's shape (role bare, keys none, still never signed in, the invitation keeps the role).
    w.invitee_d2 = make_admin('member', owning_org=w.org_a, first_seen_at=None, permissions=[])
    Invitation.objects.create(
        audience='staff', email=w.invitee_d2.email, name='Waiting', role='reviewer', code=f'am-d2-{w.org_a.pk}',
        expires_at=now + datetime.timedelta(days=7), partner_admin=w.invitee_d2)
    w.keys_no_join = make_admin('reviewer', owning_org=w.org_a, permissions=['review'], joined=False)

    # ── one client per caller ──
    w.clients = {}
    for role in JWT_ROLES:
        if role == 'anon':
            w.clients[role] = APIClient(raise_request_exception=False)
            continue
        who = getattr(w, role)
        w.clients[role] = authed_client(who, APIClient(raise_request_exception=False))
    for role in SECRET_ROLES:
        w.clients[role] = APIClient(raise_request_exception=False)
    for role in ('admin_granted_a', *WRITERS_WITHOUT_A_READ, *PAYMENT_CALLERS, *CREDIT_CALLERS, *SCHOLAR_CALLERS,
                 *MONEY_CALLERS, *MANAGE_APP_CALLERS, *PENDING_CALLERS, KEYS_NO_JOIN,
                 *(r for r in MENTOR_CALLERS if r not in JWT_ROLES)):
        w.clients[role] = authed_client(getattr(w, role), APIClient(raise_request_exception=False))
    return w
