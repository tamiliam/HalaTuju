"""Staff accounts: `PartnerAdmin`.

Moved verbatim out of `models.py` (staff permissions Sprint 1, request #39, 2026-10-19), a
moves-only split: `models.py` is a ledgered oversize file (see `halatuju_api/CLAUDE.md`, `## Code
standards`) and sat at 1240 of its 1244 allowance, and Sprint 1 adds the `permissions` field here.
`models.py` re-exports the name at its foot, so every `from apps.courses.models import
PartnerAdmin` and every migration's `courses.PartnerAdmin` is unchanged. The only edit is that
the two foreign keys name `'PartnerOrganisation'` as a string — the same model, resolved by
Django's registry — because a module imported from the foot of `models.py` must not import
`models.py` back (the `models_stpm.py` precedent).
"""
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now
from django.utils import timezone

from . import staff_permissions

#: Source sign-in S1 (2026-10-30): the role of a referral SOURCE's own login. See `PartnerAdmin.source`.
SOURCE_ROLE = 'source_partner'
#: Student maintenance S7a (2026-10-31): the role of a MENTOR's own login. See `PartnerAdmin.mentor`.
MENTOR_ROLE = 'mentor'
#: Team membership M1a (lead, 2026-11-10): a staff member in NO group ("No group" on the Staff list).
#: Holds no key, deny by default (`member_methods`): only their Profile, sign-in and password open.
#: Listed on Staff, so NOT in `NOT_STAFF_ROLES`. Keeps any mentor link (the Mentor deactivated).
MEMBER_ROLE = 'member'
#: The roles that sign in to the console and are NOT staff: no permission, deny by default on every
#: view that has not opted in, never on a staff list. One tuple, so a reader cannot forget one.
NOT_STAFF_ROLES = (SOURCE_ROLE, MENTOR_ROLE)
#: Student maintenance S7d (owner, 2026-11-01): the STAFF roles that may ALSO mentor, on the same login
#: (`scholarship/staff_mentor.py`). Never a super, a partner or a source user. S6c: the retired `qc`
#: label left with the label itself (TD-663; production held no `qc` row).
STAFF_MENTOR_ROLES = ('org_admin', 'admin', 'reviewer')
#: The roles a row carrying `mentor_id` may hold (the database check). M1a: `member` too (a person removed
#: from their last group keeps the link, the mentor deactivated: the mentor's name lives on this login).
#: ⚠ S6c: the two RETIRED labels (`qc`, `finance`) stay in the CHECK, in its old order, until a migration
#: after the D3 data step narrows it: narrowing it in S6c's own migration would refuse a leftover row before
#: D3 relabels it (docs/plans/s6c-deploy-order.md). No writer gives either label any more.
MENTOR_LINK_ROLES = (MENTOR_ROLE, 'org_admin', 'admin', 'reviewer', 'qc', 'finance', MEMBER_ROLE)


class PartnerAdmin(models.Model):
    """Admin user for a partner organisation. Separate from StudentProfile."""
    # Role categories. `role` is the ONLY super marker: the legacy `is_super_admin` boolean was
    # retired by TD-064 (A1.10b, courses 0093 — state-only; the owner drops the column by hand).
    #   super    — PLATFORM superadmin (the owner). Everything, cross-org; the only role
    #              that sees the platform surfaces (Dashboard / Students directory / Course
    #              Data) — those are super-only from the surface-partition sprint (2026-07-15).
    #   admin    — a B40 staff role, org-scoped: sees its OWN organisation's B40 applications
    #              (read; write only where assigned). NO LONGER sees the platform Students/
    #              Dashboard/Course-Data surfaces (that admin-branch became super-only in the
    #              surface partition). "View-only admin" in the UI.
    #   org_admin — ORGANISATION superadmin (e.g. BrightPath's programme lead): org-wide B40
    #              READ + the QC gate + STAFF MANAGEMENT (invite/list/resend/revoke reviewers,
    #              admins, qc) for its OWN organisation only. Never cross-org, never the
    #              platform surfaces, never super. Includes QC powers (small-team compromise,
    #              owner decision 2026-07-15). UI label: "Organisation admin".
    #   partner  — a REFERRAL organisation rep: Dashboard + Students + Profile, scoped to their
    #              OWN referral org's students only (referral semantics, not the B40 tenant fence).
    #   reviewer — an individual volunteer: B40 Applications + Profile, scoped to the
    #              applicants ASSIGNED to them only; records the verdict → 'interviewed' (awaiting QC).
    #   qc       — quality control: reads its org's B40 applications but its only WRITE is the
    #              QC gate on an 'interviewed' case — Accept (→ recommended) or Reopen (→ back to
    #              the reviewer with comments). Cannot record verdicts / verify / interview.
    #   finance  — org FINANCE admin: the payment-run CHECKER (the middle signature between the
    #              maker and the approver), plus Payments read and the funding summary. NO B40
    #              scope at all (`_b40_scope` → 'none'): no applicant list, no cockpit, no
    #              documents, no income, no verdicts — its only student data is the
    #              award/paid/remaining/eWallet allowlist inside the Payments module. Sponsors
    #              view-only; Administration view-only. Never reviews, QCs or takes an
    #              assignment. **The chain's finance step is DORMANT until the organisation has
    #              ≥1 active finance admin** — evaluated live, never stored on the run.
    #   source_partner — a referral SOURCE's own login (source sign-in S1, 2026-10-30; roadmap
    #              docs/plans/2026-10-30-source-sign-in-roadmap.md). NOT STAFF: it holds no
    #              permission (`staff_permissions.resolve` → ()), and `PartnerAdminMixin.get_admin`
    #              answers None for it on every view that has not opted in — DENY BY DEFAULT. Bound
    #              to one `source` and to that source's organisation (see `source` below).
    #   mentor   — a MENTOR's own login (student maintenance S7a, 2026-10-31). NOT STAFF, exactly
    #              like a source user: no permission, deny by default (`mentor_methods`), on no
    #              staff list. Bound to one `scholarship.Mentor` and to its organisation (`mentor`).
    #   member   — a staff member in NO group (team membership M1a, 2026-11-10): removed from their
    #              last group, kept on the Staff list until deleted. No permission, deny by default
    #              (`member_methods`): Profile, sign-in and set-password only.
    # ('viewer' retired 2026-06-09 → folded into 'admin'; 0 viewers existed on prod.)
    ROLE_CHOICES = [
        ('super', 'Super admin'),
        ('admin', 'Admin'),
        ('org_admin', 'Organisation admin'),
        ('partner', 'Partner'),
        ('reviewer', 'Reviewer'),
        # S6c (TD-663): 'qc' and 'finance' retired; D3 relabels a leftover row (`retire_legacy_labels`)
        ('source_partner', 'Source partner'),   # a literal: the web's drift test parses this list
        ('mentor', 'Mentor'),
        ('member', 'No group'),
    ]
    SOURCE_ROLE = SOURCE_ROLE
    MENTOR_ROLE = MENTOR_ROLE
    MEMBER_ROLE = MEMBER_ROLE
    NOT_STAFF_ROLES = NOT_STAFF_ROLES
    STAFF_MENTOR_ROLES = STAFF_MENTOR_ROLES
    MENTOR_LINK_ROLES = MENTOR_LINK_ROLES
    supabase_user_id = models.CharField(
        max_length=100, unique=True, null=True, blank=True,
        help_text='Set on first login via UID or email match',
    )
    org = models.ForeignKey(
        'PartnerOrganisation', on_delete=models.CASCADE,
        null=True, blank=True, related_name='admins',
        help_text='NULL for super admin',
    )
    # Platform tenancy (Sprint 3a): the organisation whose programme this staff
    # member works within — the ACCESS-CONTROL boundary for B40 applications.
    # DISTINCT from `org` above: `org` is the *referring* organisation (referral
    # attribution, used for the partner-students list + bursary witness), never for
    # access control. NULL = platform-level: `super` (global, sees every org) and
    # `partner` (no B40 access — `_b40_scope` returns 'none'). A non-super B40 staff
    # role (admin/reviewer/qc) is bound to exactly one owning organisation.
    owning_organisation = models.ForeignKey(
        'PartnerOrganisation', on_delete=models.PROTECT,
        null=True, blank=True, related_name='staff',
        help_text='Tenant org this staff member is scoped to for B40 access '
                  '(NULL = platform-level: super/partner). Never the referral org.',
    )
    # ⚠ RETIRED AS A SOURCE OF TRUTH (multi-gift tagging, 2026-11-06). Which gifts a reviewer
    # covers now lives in `ReviewerGift` rows (below): NO rows = every gift. NOTHING READS this
    # column any more. It is kept only as a WRITE-ONLY rollback mirror, written by
    # `staff_gift.set_gifts` (exactly one gift -> that id, otherwise NULL — NULL reads "every
    # gift" to the old image, the permissive side). Dropping it is TD-540, once the deploy is proven.
    programme = models.ForeignKey(
        'scholarship.Programme', on_delete=models.SET_NULL,
        null=True, blank=True, related_name='staff',
        help_text='Gift programme this person is scoped to. NULL = every gift the organisation '
                  'runs, which is the default and what every existing staff member has.',
    )
    # ⚠ THE SOURCE A `source_partner` SIGNS IN FOR, AND NO OTHER ROW CARRIES ONE (source sign-in S1,
    # 2026-10-30). A `scholarship.ReferralSource`, NEVER `org` above: `org` is the platform REFERRAL
    # partner, a different thing (roadmap conflict C2). "role `source_partner` ⇔ source set, and
    # never a super" is a DATABASE check (Meta), so an `.update()` cannot break it either; `save`
    # adds the half a check cannot see — `owning_organisation` IS the source's organisation, which
    # is the fence every reader cuts on. PROTECT: a source with a login is switched off
    # (`ReferralSource.is_active`), never deleted. A string reference: no `courses → scholarship`
    # import. NOT access control on its own — `apps/scholarship/source_access.py` decides what it sees.
    source = models.ForeignKey(
        'scholarship.ReferralSource', on_delete=models.PROTECT,
        null=True, blank=True, related_name='users', db_column='source_id',
        help_text='The referral source a source_partner signs in for. NULL for every other role.',
    )
    # ⚠ THE MENTOR A `mentor` LOGIN IS (student maintenance S7a, 2026-10-31) — AND, SINCE S7d
    # (2026-11-01), THE MENTOR A STAFF MEMBER ALSO IS, on the same login (`STAFF_MENTOR_ROLES`; added
    # from the Mentors page, `scholarship/staff_mentor.py`). "role `mentor` ⇒ mentor set; mentor set ⇒
    # a `MENTOR_LINK_ROLES` role, never a super" is a DATABASE check (Meta); `save` adds that
    # `owning_organisation` IS the mentor's organisation. Whether the person mentors NOW is
    # `mentors_now` (an eligible role and the mentor not deactivated), never "mentor_id is set".
    # PROTECT: a mentor with work is never deleted, only deactivated (`Mentor.deactivated_at`); one
    # with none is deleted WITH this login (D6, `mentor_invite.delete_mentor`). A string
    # reference: no `courses → scholarship` import.
    mentor = models.ForeignKey(
        'scholarship.Mentor', on_delete=models.PROTECT,
        null=True, blank=True, related_name='users', db_column='mentor_id',
        help_text='The mentor this login is: a mentor login, or a staff member who also mentors (S7d). '
                  'NULL for everybody else.',
    )
    role = models.CharField(
        max_length=20, choices=ROLE_CHOICES, default='reviewer',
        help_text='super / admin / partner / reviewer. Backfilled from is_super_admin.',
    )
    is_active = models.BooleanField(default=True)
    # ⚠ READ THIS BEFORE REACHING FOR `is_active` TO MEAN "step back for a while".
    #
    # `is_active=False` is REVOKED — the account is gone. `get_admin` (courses/views_admin.py)
    # filters on it, so an inactive admin cannot even sign in; it also drops them from
    # notification sets, disarms the finance check and feeds the last-org-admin guard.
    #
    # `paused_at` is PAUSED — a volunteer taking a breather, and the whole point is that they
    # keep their account: they sign in, finish the interviews already theirs, and un-pause
    # themselves. It blocks ONE thing, NEW assignment (`services._can_review`), and deliberately
    # not `scheduling._can_review`, because a paused reviewer must still be able to propose times
    # for a case they are already holding.
    #
    # Two flags that nearly mean the same thing WILL be confused (lessons.md, IC lock 2026-07-29),
    # so the difference is named here rather than left to be inferred, and
    # `test_reviewer_pause.py` asserts pause ≠ revoke on each behaviour that separates them.
    # NULL = participating. Request #10, 2026-08-02.
    paused_at = models.DateTimeField(
        null=True, blank=True,
        help_text='When this reviewer stepped back. NULL = participating. Blocks NEW assignment '
                  'only — never sign-in, and never work already theirs. NOT a revoke: that is '
                  'is_active.',
    )
    name = models.CharField(max_length=200)
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # ⚠ UNTIL 2026-08-03 THIS SYSTEM COULD NOT SAY WHETHER AN INVITED PERSON EVER TURNED UP.
    # There was no last_login, no accepted_at, nothing — so somebody invited five minutes ago and a
    # colleague of a year both read "Active" on the staff table. These two fields answer the two
    # different questions that were being asked of one missing fact.
    #
    # ⚠ `supabase_user_id` IS NOT THE SIGNAL, and it looks like one. It is written at INVITE time
    # for a non-Google address (the account is provisioned then), and stays NULL for a Google or
    # already-registered invitee until `get_admin` backfills it. So it records how somebody was
    # provisioned, not whether they came. Do not reach for it again.
    #
    # NULL is "NOT RECORDED", never "never signed in" — both columns start empty for everybody who
    # was already here, and the backfill from Supabase is best-effort. Any screen must say so.
    first_seen_at = models.DateTimeField(
        null=True, blank=True,
        help_text='First time this person opened the console. Set once, never updated — it is what '
                  'closes their invitation. NULL means not recorded, not "never came".',
    )
    last_seen_at = models.DateTimeField(
        null=True, blank=True,
        help_text='Most recent console session, throttled to about once a day. Answers "are they '
                  'still with us?". NULL means not recorded.',
    )
    # ⚠ NULL MEANS "THE PRESET OF `role`", AND THERE IS NO BACKFILL (request #39, 2026-10-19).
    # Every person alive today and every future invitee holds their role's preset without anyone
    # writing a value — the invite, re-invite and factory doors never touch this column. A saved
    # edit (Sprint 4) stores the FULL explicit list, and a list equal to the preset is stored as
    # NULL, so "custom" is just `permissions IS NOT NULL`. NEVER READ THIS FIELD DIRECTLY: go
    # through `permission_set` / `has_perm`, which resolve NULL, the lead tier, a super and a
    # partner, and read a hand-written list fail-closed (`apps/courses/staff_permissions.py`).
    permissions = models.JSONField(
        null=True, blank=True,
        help_text='Staff permission keys (staff_permissions.CATALOGUE). NULL = the preset of role, '
                  'which is the default. Read through has_perm, never directly.',
    )
    # ⚠ ARCHIVED (team membership M1a, owner O7, 2026-11-10): deleted from the Staff list but kept,
    # because their name stands on past records. Always with `is_active=False` and no login
    # (`courses/staff_archive.py`). Every reader that lists or targets a staff row skips one
    # (`test_m1_archive_reader_census.py`); re-inviting the same email restores THIS row.
    archived_at = models.DateTimeField(
        null=True, blank=True,
        help_text='When this person was deleted from the Staff list and archived (records kept). NULL = not archived.',
    )
    # db_default: the OLD image inserts staff rows without the column between migrate and deploy.
    archived_by_email = models.CharField(max_length=254, blank=True, default='', db_default='')

    class Meta:
        db_table = 'partner_admins'
        constraints = [
            # Source sign-in S1: every row alive on 2026-10-30 has `source` NULL and another role,
            # so this holds for production as it stands and is added with the column (courses 0089).
            models.CheckConstraint(
                condition=(Q(role=SOURCE_ROLE, source__isnull=False)
                           | (~Q(role=SOURCE_ROLE) & Q(source__isnull=True))),
                name='partner_admin_source_iff_source_partner'),
            # Student maintenance S7a: the same shape for a mentor (courses 0090). RELAXED by S7d
            # (courses 0091; the name is kept): role `mentor` ⇒ `mentor_id` set; `mentor_id` set ⇒ a
            # role in `MENTOR_LINK_ROLES` and never a super. A staff member may now ALSO be a mentor.
            models.CheckConstraint(
                condition=((~Q(role=MENTOR_ROLE) & Q(mentor__isnull=True))
                           | Q(mentor__isnull=False, role__in=MENTOR_LINK_ROLES)),
                name='partner_admin_mentor_iff_mentor'),
            # S7a review fix: ONE login per mentor, in the database too (courses 0090).
            models.UniqueConstraint(fields=['mentor'], condition=Q(mentor__isnull=False),
                                    name='partner_admin_one_login_per_mentor'),
        ]

    #: The columns a change to which can break the source or mentor binding; a
    #: `save(update_fields=…)` that names none of them (a sign-in stamp, a name edit) is not re-checked.
    _SOURCE_BINDING_FIELDS = frozenset({'role', 'source', 'source_id', 'owning_organisation',
                                        'owning_organisation_id', 'mentor', 'mentor_id'})

    @property
    def is_source_user(self):
        """True for a referral source's own login (source sign-in S1). Never staff."""
        return self.role == SOURCE_ROLE

    @property
    def is_mentor(self):
        """True for a mentor's own login (student maintenance S7a). Never staff. ⚠ NOT "mentors":
        a staff member who also mentors (S7d) is `is_staff_mentor`; who mentors NOW is `mentors_now`."""
        return self.role == MENTOR_ROLE

    @property
    def is_member(self):
        """M1a: a staff member in no group. Deny by default; listed on Staff."""
        return self.role == MEMBER_ROLE

    @property
    def is_archived(self):
        """M1a: deleted from the Staff list but kept for the records (`staff_archive`)."""
        return self.archived_at is not None

    @property
    def is_staff_mentor(self):
        """S7d: a STAFF login that carries a mentor record (active or not) — staff first, mentor too."""
        return self.mentor_id is not None and self.role != MENTOR_ROLE

    @property
    def mentors_now(self):
        """S7d: does this login mentor students NOW? A mentor record that is not deactivated, on an active
        login, never a super. THE rule for the mentor's desk, the menu's My students and the profile's
        Mentoring card (`scholarship.mentor_desk.mentor_of`, `staff_contact.works_with_students`).
        S6b: the Mentor role's membership IS the mentor record — no label is read. A row that may not
        mentor (a Finance switch, "No group") keeps its link only with the mentor DEACTIVATED (their
        writers stop it: `staff_mentor.leave`), and the database check (`MENTOR_LINK_ROLES`) keeps the
        link off every other kind of account. Owner (6 Dec): only MEMBERS hold roles and Mentor is one, so the
        login must be a member too (`staff_membership.may_hold_roles`: signed in, not archived) — a mentor
        record forced active on a never-signed-in or archived row outside every writer never reads as
        mentoring. Still no label check."""
        from .staff_membership import may_hold_roles   # a leaf; inside the call, as the model is in it
        if self.mentor_id is None or not self.is_active or not may_hold_roles(self):
            return False
        return self.mentor.deactivated_at is None

    def source_binding_problem(self):
        """Why this row breaks the source or mentor binding, or None. Reads the source (or mentor)
        only for a source user (or a row carrying a mentor)."""
        if self.is_source_user != (self.source_id is not None):
            return 'A source user needs its source, and no other account may have one.'
        if self.is_mentor and self.mentor_id is None:
            return 'A mentor login needs its mentor.'
        if self.mentor_id is not None:
            if self.role not in MENTOR_LINK_ROLES:
                return 'Only a mentor login or a staff member who may mentor can have a mentor record.'
            if self.owning_organisation_id != self.mentor.organisation_id:
                return "A mentor belongs to its mentor record's organisation."
            return None
        if not self.is_source_user:
            return None
        if self.owning_organisation_id != self.source.organisation_id:
            return "A source user belongs to its source's organisation."
        return None

    def clean(self):
        super().clean()
        problem = self.source_binding_problem()
        if problem:
            raise ValidationError(problem)

    def save(self, *args, **kwargs):
        fields = kwargs.get('update_fields')
        if fields is None or self._SOURCE_BINDING_FIELDS & set(fields):
            problem = self.source_binding_problem()
            if problem:
                raise ValidationError(problem)
        super().save(*args, **kwargs)

    @property
    def is_super(self):
        """True for a super admin. The role is the single source (TD-064 retired the legacy flag)."""
        return self.role == 'super'

    @property
    def is_paused(self):
        """True when this person has stepped back from NEW work. Never means revoked."""
        return self.paused_at is not None

    @property
    def permission_set(self):
        """The permission keys this person holds, a tuple in catalogue order (request #39)."""
        return staff_permissions.resolve(self)

    def has_perm(self, key):
        """Whether this person holds staff permission ``key``. A super passes every key; an
        unknown key raises. The payment gates read it since Sprint 2 and the student-file, QC,
        assignment and Spending gates since Sprint 3 (the golden table in
        `apps/courses/tests/test_permission_presets.py` proves the presets reproduce today)."""
        return staff_permissions.holds(self, key)

    def __str__(self):
        org_name = self.org.name if self.org else 'Super Admin'
        return f'{self.name} ({org_name})'


class ReviewerGift(models.Model):
    """ONE GIFT A STAFF MEMBER COVERS (multi-gift tagging, owner design 2026-11-06).

    ⚠ NO ROWS MEANS EVERY GIFT — the owner's default, and what every staff member had before (a
    NULL `PartnerAdmin.programme`). Rows NARROW the offer to those gifts; they are a NARROWING,
    never a read fence: the read boundary is still the organisation (`_org_scoped`/`_org_allows`)
    plus assignment. Since 2026-11-06 they BLOCK assignment: `assign_reviewer` refuses
    `gift_mismatch` when the case's gift is not among them (`services.assignment.gift_allows`).

    ⚠ EVERY GIFT IS THE REVIEWER'S OWN ORGANISATION'S. A database check cannot see across the two
    FKs, so the ONE writer, `staff_gift.set_gifts`, is only ever handed gifts resolved inside that
    organisation (`staff_gift.resolve_gifts`, 404 otherwise). Never write rows anywhere else.
    A string reference to the gift: no `courses -> scholarship` import.
    """
    partner_admin = models.ForeignKey(PartnerAdmin, on_delete=models.CASCADE, related_name='gift_rows')
    programme = models.ForeignKey('scholarship.Programme', on_delete=models.CASCADE,
                                  related_name='reviewer_rows')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reviewer_gifts'
        constraints = [models.UniqueConstraint(fields=['partner_admin', 'programme'],
                                               name='reviewer_gift_one_row_per_pair')]

    def __str__(self):
        return f'{self.partner_admin_id} covers gift {self.programme_id}'


class TeamRoleMembership(models.Model):
    """ONE PERSON'S PLACE IN ONE TEAM ROLE (ACCESS-BY-SWITCHES S6a, owner rulings 6 Dec 2026).

    The owner: a person is in a role because they JOINED it, and leaves it only by LEAVING (Invite >
    Sign-in > Membership > Role). One row per person per role joined, kept as HISTORY: `left_at` NULL
    while they are in the role; a Leave stamps `left_at` / `left_by` and never deletes the row. At most
    ONE open row per (person, role) (the partial unique below). An archived person has every row closed.

    ⚠ S6a IS A DUAL WRITE: nothing READS these rows yet. The tables are still DERIVED
    (`courses/staff_tables.py`); every writer that can move a derived table writes the row beside it
    (`courses/staff_membership.sync`), and `test_s6_membership_drift` holds stored == derived for every
    row. S6b turns the readers to this table. The Mentor role stays on the mentor record (`mentors_now`).

    Columns nullable or with `db_default`, so the old image keeps running between migrate and deploy
    (it never touches this table). PROTECT on the member: an erase (a person with no records) deletes
    their rows on purpose first (`staff_membership.erase_history`); nothing else may.
    """
    ADMIN = 'admin'
    REVIEWER = 'reviewer'
    ORG_ADMIN = 'org_admin'
    ROLE_CHOICES = [(ADMIN, 'Admin'), (REVIEWER, 'Reviewer'), (ORG_ADMIN, 'Organisation admin')]

    partner_admin = models.ForeignKey(PartnerAdmin, on_delete=models.PROTECT, related_name='role_memberships')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    joined_at = models.DateTimeField(default=timezone.now, db_default=Now())
    joined_by = models.ForeignKey(PartnerAdmin, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='+', help_text='Who added them. NULL for a sign-in or the D1 seed.')
    left_at = models.DateTimeField(null=True, blank=True, help_text='NULL while they are in the role.')
    left_by = models.ForeignKey(PartnerAdmin, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='+')
    # A string reference: no `courses -> scholarship` import (the `mentor` / `source` precedent).
    invitation = models.ForeignKey('scholarship.Invitation', on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+', help_text='The invitation that brought them in, if one did.')

    class Meta:
        db_table = 'team_role_memberships'
        constraints = [
            models.UniqueConstraint(fields=['partner_admin', 'role'], condition=Q(left_at__isnull=True),
                                    name='team_role_membership_one_open_per_role'),
            models.CheckConstraint(condition=Q(role__in=('admin', 'reviewer', 'org_admin')),
                                   name='team_role_membership_role_known'),
        ]

    def __str__(self):
        state = 'open' if self.left_at is None else 'left'
        return f'{self.partner_admin_id} {self.role} ({state})'
