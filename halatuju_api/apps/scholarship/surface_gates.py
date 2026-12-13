"""Who may OPEN each admin surface — one predicate per surface, shared by the surface's own view and
by the activity reader (common profile S4 review, M3, 2026-10-31).

Before this, each gate was written inline in its view, so the activity list (`staff_activity_read`)
could only COPY it, and a copy is a second rule that drifts: an org_admin demoted to reviewer kept
reading a benefactor's name on their activity list after `admin/sponsors/` had started answering 403.
Now the view and the reader ask the same function, so the label disappears the moment the screen
does. Each predicate takes a `PartnerAdmin` and answers a bool; the views keep their own 404-vs-403
choice around it.
"""
from django.conf import settings

from apps.courses import staff_tables


def may_read_sponsors(admin):
    """The Sponsors list (`AdminSponsorListView`), the sponsor detail and the sponsorships list: the v2
    key `sponsors.view` (Team tables T5c). Its holders are T1's: super / org_admin / Admin-General /
    finance — finance READ-ONLY (role matrix 2026-07-23) — and a person at the ADMINS table by an admin
    key; qc and reviewer are refused."""
    return staff_tables.opens_door(admin, 'sponsors_read')


def may_read_team(admin):
    """The Team page's reads (`_ReviewersBase._side`: the Reviewers tab and a reviewer's page): Team View,
    `team.view`, alone (TD-965 review round 1, owner 13 Dec 2026: Team View opens the six tabs, read-only).
    Until then one door served Team and Invitations and asked `invitations.view` too."""
    return staff_tables.opens_door(admin, 'team_read')


def may_read_invitations(admin):
    """The Invitations page (`AdminInvitationsView`, its Cancel, its Mentor kind, the Overview card, an
    invitation's activity label): `invitations.view` AND `team.view`, the keys it asked before the split
    (TD-965 review round 1), so nobody newly reads it."""
    return staff_tables.opens_door(admin, 'invitations_page')


def billing_live():
    """`BILLING_USAGE_ENABLED`: a non-super sees no billing surface (dark 404) while it is off."""
    return bool(getattr(settings, 'BILLING_USAGE_ENABLED', False))


def may_read_invoices(admin):
    """The invoices screen (`_InvoiceBase._caller`): `billing.view` (M3b G7), while billing is live for
    anyone but a super (a super reads it always). Holders: a super, an organisation admin."""
    if admin is None:
        return False
    return bool(admin.is_super or (billing_live() and staff_tables.opens_door(admin, 'billing_read')))


def may_read_billing(admin):
    """The usage and build-hours reads (`AdminBillingUsageView`, `AdminOrgBuildHoursView.get`):
    `billing.view` (M3b G7). Paying the bill is `billing.approve` (O15; TD-965): `may_write_billing`."""
    return staff_tables.opens_door(admin, 'billing_read')


def may_edit_billing_details(admin):
    """TD-965 A2 (owner 12 Dec: Change = the page's general changes; approvals are extra switches): write the
    bill-to (`AdminOrgBillingDetailsView.post`) on the Usage & Billing page's Change, `billing.edit`. An
    organisation admin holds it through Organisation admin powers (`POWER_KEYS_V2`); a super holds every key."""
    return staff_tables.opens_door(admin, 'billing_details')


def may_write_billing(admin):
    """Pay the bill (O15): declare a payment against an invoice (`AdminInvoiceDeclarationView`
    'declare'): `billing.approve` (TD-965; the bill-to is `may_edit_billing_details` since A2). An organisation
    admin holds it through Organisation admin powers (`LEAD_BY_ROLE_V2`), a super holds every key, and since
    TD-965 a team member holds it when given "Pay the HalaTuju bill"; `billing.view` alone reads the bill but
    cannot act on it (NAVKEYS review).
    The reads stay on `billing.view` (`may_read_invoices`, `may_read_billing`)."""
    return staff_tables.opens_door(admin, 'billing_write')


def may_open_contracts(admin):
    """READ the contract templates (`_ContractsBase`, a GET): `contracts.view` (M3b G9)."""
    return staff_tables.opens_door(admin, 'contracts_read')


def may_write_contracts(admin):
    """WRITE a contract template (`_ContractsBase`, any other method): `contracts.edit` (M3b G9).
    Deploying a template stays super only (OVERRIDE, in its view)."""
    return staff_tables.opens_door(admin, 'contracts_write')


def may_edit_settings(admin):
    """The organisation's settings, theme and Overview layout: `settings.edit` (M3b G3)."""
    return staff_tables.opens_door(admin, 'settings')


def may_edit_programmes(admin):
    """A gift's settings (programme configuration, the gift-scoped pages): `programmes.edit` (M3b G4)."""
    return staff_tables.opens_door(admin, 'programme_settings')


#: The methods that only READ (the page's View door); any other asks the page's Change.
READS = ('GET', 'HEAD', 'OPTIONS')


def settings_door(admin, method):
    """TD-965 A3: an Organisation Settings endpoint (settings, theme, Overview layout): a read asks
    `settings.view` (`settings_read`), a write `settings.edit`. A Change implies its View."""
    if method in READS:
        return staff_tables.opens_door(admin, 'settings_read')
    return may_edit_settings(admin)


def programmes_door(admin, method):
    """TD-965 A3: a Programme Settings endpoint (a gift's configuration, intake years, criteria): a read asks
    `programmes.view` (`programme_settings_read`), a write `programmes.edit`."""
    if method in READS:
        return staff_tables.opens_door(admin, 'programme_settings_read')
    return may_edit_programmes(admin)


def may_read_spending(admin):
    """TD-965 A3: the Spending page and a shop's flag log, and the scholar file's Spending link:
    `spending.view` (the old key `spending` means it, and Change implies it)."""
    return staff_tables.opens_door(admin, 'spending_read')


def spending_door(admin, method):
    """TD-965 A3: a Spending endpoint: a read `spending.view`, a write (correct a category, flag, note or
    clear a shop) `spending.edit`."""
    return may_read_spending(admin) if method in READS else staff_tables.opens_door(admin, 'spending_write')


def may_edit_invitations(admin):
    """Send or cancel an invitation (`views_admin/invitations.py`): `invitations.edit` (M3b G2)."""
    return staff_tables.opens_door(admin, 'invitations')


def may_assign(admin):
    """Give a case to a reviewer (`AdminAssignReviewerView`, `assignment.may_hand_to`): `students.edit`
    (M3b G5). Never to yourself (E3): that is the hand-off rule's, not this door's."""
    return staff_tables.opens_door(admin, 'assign')


def org_less_non_super(admin):
    """A non-super of NO organisation (TD-627): `assignment.may_hand_to` hands such a caller nobody, and the
    plain assign picker list (`AdminAssignableAdminsView`, TD-851) refuses them, so its organisation filter
    never reads "no organisation" as a tenant of its own. A super of no organisation is not one."""
    return not admin.is_super and admin.owning_organisation_id is None


def may_work_students(admin):
    """Nudge a student, the parent-call filter, correct a guardian, write notes for the reviewer:
    `students.edit` (M3b G5)."""
    return staff_tables.opens_door(admin, 'students_write')


def may_decide(admin):
    """Turn down a shortlisted applicant ("Reject applications"): `students.approve` (M3b G5). TD-921: reject
    only; a close and a reopen ask `may_manage_applications`."""
    return staff_tables.opens_door(admin, 'decide')


def may_manage_applications(admin):
    """TD-921 (owner "921 ok", 6 Dec): "Manage applications" (`students.manage`, door `manage_applications`) —
    close an application before or after the award, reopen a recorded decision and cancel that reopen, and the
    writes on a case that ended before the award. Organisation-blind: each door adds its own fence
    (`views_admin.base.may_write_case`, `views_admin.manage_gates.may_reopen`)."""
    return staff_tables.opens_door(admin, 'manage_applications')


def may_vet_sponsors(admin):
    """Vet a sponsor account, accept a sponsor into a gift, publish sponsor terms: `sponsors.approve`
    (M3b G6). Vetting a sponsor ACCOUNT reaches every organisation (owner decision D6)."""
    return staff_tables.opens_door(admin, 'sponsor_vet')


def may_approve_platform_sponsors(admin):
    """Vet a sponsor ACCOUNT (`AdminSponsorReviewView`) and publish the sponsor TERMS
    (`AdminSponsorTermsPublishView`): `sponsors.approve` AND a super or Organisation admin powers (M3c,
    the fence decisions.md "M3c" names; S2 / M4a: the key, `holds_org_admin_powers`, not the role). Both
    are platform-level — a `Sponsor` and a `SponsorTermsVersion` belong to no organisation — so they reach
    every one (D6). A team member GRANTED the key accepts sponsors into their own organisation's gifts
    (`AdminSponsorMembershipView`, fenced by gift) and nothing platform-wide. Every organisation admin
    keeps exactly what they had.

    TD-965 (owner 12 Dec): the power can be GIVEN — "Approve sponsors from the HalaTuju platform"
    (`sponsors.platform_approve`, door `sponsors_platform`). Giving it never takes it from the org admin."""
    from apps.courses import staff_permissions as sp
    return may_vet_sponsors(admin) and bool(
        admin.is_super or sp.holds_org_admin_powers(admin) or staff_tables.opens_door(admin, 'sponsors_platform'))


def may_correct_vircle_id(admin):
    """CORRECT a scholar's Vircle ID on the case (`AdminApplicationDetailView.patch`, Payments D9): a super,
    Organisation admin powers, or the Payments Approve switch (S3 / M4b, TD-664 d; owner Q-C, 23 Nov — the
    ID decides where money goes, so it sits with the people who approve money). The case's own write
    fence (`_require_app_write`) still comes first, in the view."""
    from apps.courses import staff_permissions as sp
    return bool(admin is not None and (admin.is_super or sp.holds_org_admin_powers(admin)
                                       or sp.holds(admin, 'payments_approve')))


def may_view_scholars(admin):
    """S4: "View scholars" — the v2 `scholars.view` (the old key `scholars`, or implied by Manage), so
    "Manage scholar files" always reads too. `views_admin.base.holds_scholars_key` asks it."""
    return staff_tables.opens_door(admin, 'scholars_read')


def may_manage_scholar_files(admin):
    """S4 (owner Q3): "Manage scholar files" (`scholars.approve`, door `scholar_files`) — every write on a
    scholar's file and every letter. The file is fenced by its view (`views_admin.base.may_write_file`)."""
    return staff_tables.opens_door(admin, 'scholar_files')


def requests_live():
    """`REQUESTS_ENABLED`: the Requests space answers 404 to everybody while it is off."""
    return bool(getattr(settings, 'REQUESTS_ENABLED', False))


def requests_role(admin):
    """READ the Requests area (`_OrgRequestsBase._org_side`, the pending card, the activity list):
    `requests.view` (M3b G8). Holders: a super, an organisation admin."""
    return staff_tables.opens_door(admin, 'requests_read')


def may_write_requests(admin):
    """Raise a request, answer, defer or modify a quote, comment, attach: `requests.edit` (M3b G8)."""
    return staff_tables.opens_door(admin, 'requests_write')


def may_decide_requests(admin):
    """Approve or decline a quote: `requests.approve` (O15: an organisation admin holds it by role;
    M3b G8)."""
    return staff_tables.opens_door(admin, 'requests_decide')
