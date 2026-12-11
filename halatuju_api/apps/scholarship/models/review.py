"""
Reviewing a case: resolution items, reviewers, assignments, results, referrals.

Moved here VERBATIM from `apps/scholarship/models.py` at code health H15 (2026-09-20).
Moves only: no field, no `Meta`, no `db_table`, no `related_name` was touched, so the
database is untouched too — `makemigrations --check` reports no changes. See `__init__.py`.
"""
from django.db import models

from .applications import ScholarshipApplication
from .documents import ApplicantDocument
from .sponsors import Sponsor

class ResolutionItem(models.Model):
    """A discrete, independently-resolvable action raised against an application
    (the IBKR model — see docs/scholarship/verification-verdict-plan.md, S3).

    Most items are GENERATED from the verification verdict's ``unresolved`` list
    (``verdict_engine.build_verdict``) by ``resolution.sync_resolution_items`` —
    one ``source='system'`` item per (application, code), created once and
    auto-resolved when the underlying gap clears. An officer may also raise a
    ``source='officer'`` item by hand (the structured successor to the freeform
    ``info_request_note``). Each item closes by a **document**, a typed
    **explanation**, or a one-tap **confirm** — so the student clears the queue
    self-service and a phone call stays the exception.
    """
    KIND = [
        ('doc', 'Upload a document'),
        ('confirm', 'Confirm / correct a value'),
        ('explanation', 'Explain in your own words'),
        # Check 2 STEP 2:
        ('clarify', 'Answer a question'),          # AI student query (one-line, non-sensitive)
        ('human', 'For the reviewer'),             # AI-triaged to the human; never shown to the student
    ]
    STATUS = [
        ('open', 'Open'),
        ('resolved', 'Resolved'),
        ('waived', 'Waived'),     # officer decided it isn't needed
    ]
    # 'check2' = an AI clarify/human query raised by the Check-2 submission review;
    # kept OUT of the verdict-driven sync (which only reconciles source='system').
    SOURCE = [('system', 'System'), ('officer', 'Officer'), ('check2', 'Check 2')]

    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE, related_name='resolution_items',
    )
    # The verdict fact this item belongs to (identity/academic/income/pathway),
    # or 'other' for an officer-raised item that isn't tied to a fact.
    fact = models.CharField(max_length=20, default='other')
    # The verdict item code (e.g. 'income_proof_missing') or, for officer items,
    # a synthetic 'officer_<n>'. Drives the i18n copy + the resolution UI (S4).
    code = models.CharField(max_length=60)
    # The verdict item's params, frozen for display (so the queue reads the same
    # even if the underlying data later changes). Exceptions on purpose: an OPEN
    # household_size_confirm follows the live roster count and stated size (request
    # 913), an OPEN pathway ask (pathway_confirm / pathway_undeclared /
    # pathway_type_switch) follows the live verdict's params (check2_confirms._follow_live),
    # and the higher-results declare ask refreshes its doc_on_file flag
    # (higher_owed.refresh_params). A STUDENT-confirmed household_size_confirm
    # can also re-open (while the machine may ask) when the over-count is still
    # there with different numbers; the earlier answer is then kept in params
    # as last_confirmed_described / last_confirmed_size / last_confirmed_at.
    params = models.JSONField(default=dict, blank=True)
    prompt = models.TextField(
        blank=True, default='',
        help_text='Officer-written ask (officer items); system items resolve copy from code via i18n.',
    )
    kind = models.CharField(max_length=20, choices=KIND, default='doc')
    # For kind='doc': which ApplicantDocument.doc_type the student should upload.
    doc_type = models.CharField(max_length=30, blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS, default='open')
    source = models.CharField(max_length=20, choices=SOURCE, default='system')
    # The student's response: a typed explanation/confirmation, and/or the
    # document they uploaded to satisfy a 'doc' item.
    resolution_text = models.TextField(blank=True, default='')
    resolution_doc = models.ForeignKey(
        ApplicantDocument, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='resolves_items',
    )
    created_by = models.CharField(
        max_length=254, blank=True, default='',
        help_text="Email of the PartnerAdmin for officer items; '' for system items.",
    )
    resolved_by = models.CharField(
        max_length=254, blank=True, default='',
        help_text="'student' / 'system' / a PartnerAdmin email.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'resolution_items'
        ordering = ['-created_at']
        constraints = [
            # One SYSTEM item per (application, code), ever — generation is
            # idempotent and never re-nags. Officer items aren't constrained.
            models.UniqueConstraint(
                fields=['application', 'code'], condition=models.Q(source='system'),
                name='uniq_system_resolution_per_code'),
            # Same idempotence for Check-2 AI queries: one per (application, code), ever.
            models.UniqueConstraint(
                fields=['application', 'code'], condition=models.Q(source='check2'),
                name='uniq_check2_resolution_per_code'),
        ]

    def __str__(self):
        return f'ResolutionItem #{self.id} app={self.application_id} {self.code} ({self.status})'


class ReviewerProfile(models.Model):
    """A reviewer's own credentials + contact details (F6, Phase E/F Sprint 5).

    OneToOne to courses.PartnerAdmin (a cross-app FK, like the rest of this app's
    references to the courses domain). Lives here, not on PartnerAdmin, so the
    sensitive staff PII (phone/address) sits in its own table with its own RLS and
    is edited only via the self-scoped /admin/reviewer-profile/ endpoint — it can
    never reach the student/sponsor allowlist serializers. NO password field
    (authentication is Supabase's; passwords are never modelled).

    ⚠ SINCE COMMON PROFILE S2 (2026-10-31) THIS IS EVERY STAFF MEMBER'S PROFILE ROW, NOT ONLY A
    REVIEWER'S — `StaffProfile` below is the name to use in new code; this class keeps its name
    (and Django's model name `ReviewerProfile`) on purpose, because renaming a model costs a
    `RenameModel` operation and a content-type rewrite, and the migration had to be ADD COLUMNs
    only (migrate-first, the old image still inserting rows). One row per person, made by
    `get_or_create` wherever it is first needed. The table name is unchanged.

    The six S2 columns (`job_title`, `about`, `photo_path`, `share_phone_with_team`, `other_language`,
    `other_language_fluency`) and request #69's `highest_position` carry a
    DATABASE default as well as a Python one (`db_default`): between the migration and the deploy
    the old image still runs `get_or_create` without naming them, and NOT NULL without a database
    default would refuse that insert (lessons.md, 2026-10-19).

    ⚠ PHONE: revised 2026-10-31 (owner) — the phone is shown on the Team (People) page when its
    owner switched `share_phone_with_team` on, and a SOURCE user's phone to the organisation that
    invited it. The ADDRESS stays private: no serializer but the owner's own reviewer profile reads it.
    ⚠ `photo_path` is a key in the private `b40-documents` bucket (`staff-photos/<admin id>/<uuid>.webp`,
    `apps/scholarship/staff_photo.py`); the orphan sweep knows it (`cleanup_orphan_blobs.known_paths`)
    and deleting the row deletes the object (`staff_photo.on_profile_deleted`). Staff only: never in a
    student, sponsor or source-console payload.
    """
    partner_admin = models.OneToOneField(
        'courses.PartnerAdmin', on_delete=models.CASCADE,
        related_name='reviewer_profile',
    )
    highest_qualification = models.CharField(max_length=120, blank=True, default='')
    university = models.CharField(max_length=200, blank=True, default='')
    graduation_year = models.PositiveSmallIntegerField(null=True, blank=True)
    field_of_study = models.CharField(max_length=200, blank=True, default='')
    # Language fluency — used to match a reviewer to a student's preferred call language
    # (StudentProfile.preferred_call_language). 'conversational' or 'fluent' = can review in it.
    LANG_FLUENCY = [('', 'None'), ('conversational', 'Conversational'), ('fluent', 'Fluent')]
    english_fluency = models.CharField(max_length=20, blank=True, default='', choices=LANG_FLUENCY)
    bm_fluency = models.CharField(max_length=20, blank=True, default='', choices=LANG_FLUENCY)
    tamil_fluency = models.CharField(max_length=20, blank=True, default='', choices=LANG_FLUENCY)
    # Common profile S2 (owner, 2026-10-31): ONE optional fourth language — Mandarin, Kadazandusun,
    # Bajau… (students from Sabah) — stored by NAME, with its fluency. Both or neither (the serializer).
    # ⚠ It does NOT count for the onboarding hold, which still needs English, BM or Tamil
    # (`reviewer_onboarding.LANG_FIELDS`): reviewers interview in those three.
    other_language = models.CharField(max_length=60, blank=True, default='', db_default='')
    other_language_fluency = models.CharField(max_length=20, blank=True, default='', db_default='',
                                              choices=LANG_FLUENCY)
    # Whether the reviewer's phone may be shared with students assigned to them (in the advance
    # "your interviewer will contact you" email). Opt-in by DEFAULT (True); a reviewer can opt out.
    share_phone_with_students = models.BooleanField(default=True)
    # Sensitive staff PII — reviewer + super only, never exposed to students/sponsors.
    phone = models.CharField(max_length=30, blank=True, default='')
    address = models.TextField(blank=True, default='')   # legacy single-line; kept for back-compat
    # Structured address (2026-06 redesign), mirroring the student address split.
    street_address = models.CharField(max_length=255, blank=True, default='')
    postcode = models.CharField(max_length=10, blank=True, default='')
    city = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=50, blank=True, default='')
    # Common profile S2 (2026-10-31): every person's own card. See the class docstring for why
    # each has `db_default`.
    job_title = models.CharField(max_length=120, blank=True, default='', db_default='')
    about = models.TextField(blank=True, default='', db_default='',
                             help_text='Capped at 600 characters by the admin/me/ PATCH.')
    photo_path = models.CharField(max_length=255, blank=True, default='', db_default='',
                                  help_text='Key in the private b40-documents bucket; blank = no photo.')
    share_phone_with_team = models.BooleanField(
        default=False, db_default=False,
        help_text='Show this phone on the Team (People) page. Off by default.')
    # Request #69 (2026-11-17): the highest position the person has EVER held (retirees too). Blank =
    # not given. Optional; counted by the completion bar; sponsors only ever see org totals
    # (`volunteer_positions.py`, five answers or more). `db_default` for the migrate-first deploy.
    HIGHEST_POSITIONS = [('c_level', 'C-level, founder or business owner'),
                         ('head', 'Head of department or senior manager'),
                         ('manager', 'Manager'),
                         ('individual', 'Individual contributor (academic, doctor, etc.)')]
    highest_position = models.CharField(max_length=20, blank=True, default='', db_default='',
                                        choices=HIGHEST_POSITIONS)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reviewer_profiles'

    def __str__(self):
        return f'ReviewerProfile for {self.partner_admin_id}'

    def spoken_other_language(self):
        """The fourth language's NAME when they speak it conversationally or better, else ''. The one
        reader of the rule — the People list and the assignment picker serve it beside the en/ms/ta
        codes, never inside them."""
        name = (self.other_language or '').strip()
        return name if name and self.other_language_fluency in ('conversational', 'fluent') else ''


#: The name for new code (common profile S2): the one personal-profile row every staff member and
#: source user has. The SAME class — not a subclass, not a proxy — so there is one model, one table
#: and one migration history; `ReviewerProfile` stays importable for every existing caller.
StaffProfile = ReviewerProfile


class AssignmentEvent(models.Model):
    """An audit row for each (re)assignment of an application to a reviewer (F7).

    `from_admin`/`to_admin` are nullable FKs (admins are soft-deactivated, never
    hard-deleted, so the identity survives); `by_email` snapshots who performed it.
    A `to_admin` of None records an unassignment.
    """
    application = models.ForeignKey(
        'ScholarshipApplication', on_delete=models.CASCADE,
        related_name='assignment_events',
    )
    from_admin = models.ForeignKey(
        'courses.PartnerAdmin', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+',
    )
    to_admin = models.ForeignKey(
        'courses.PartnerAdmin', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+',
    )
    by_email = models.CharField(
        max_length=254, blank=True, default='',
        help_text="Email of the super-admin who performed the (re)assignment.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # A2.3 / TD-519: the assignment emails (reviewer + student) are sent AFTER the request by the
    # `assign-emails` cron (`assign_notify.py`). 'pending' until sent, '' after (and for every row
    # the old image wrote — it sent inline), 'failed' after MAX_ATTEMPTS. `db_default` keeps the
    # still-serving old image able to insert.
    notify_state = models.CharField(max_length=10, blank=True, default='', db_default='')
    notify_claimed_at = models.DateTimeField(null=True, blank=True)
    notify_attempts = models.PositiveSmallIntegerField(default=0, db_default=0)

    class Meta:
        db_table = 'assignment_events'
        ordering = ['-created_at']

    def __str__(self):
        return f'AssignmentEvent app={self.application_id} -> {self.to_admin_id} ({self.created_at})'


class SemesterResult(models.Model):
    """B40 Phase E/F (F9a): an in-programme student's latest-semester academic
    result. This is the IN-PROGRAMME progress signal — distinct from the pre-award
    ``results_slip`` (the SPM slip captured at application). The uploaded slip is
    **myNADI-only** (never crosses to a sponsor); only the DERIVED, non-identifying
    ``cgpa``/``graduated`` band feeds ``pool.derive_progress_state`` (the coarse
    ``progress_state`` a sponsor sees). The latest ACCEPTED row (by ``created_at``) wins (S4a)."""
    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE,
        related_name='semester_results',
    )
    # Free label for the semester, e.g. "2026 Sem 1" / "Year 1 Sem 2". Display-only;
    # ordering uses created_at, not this string.
    semester = models.CharField(max_length=50, blank=True, default='')
    # 0.00–4.00 (Malaysian CGPA). Nullable — a student may record completion before
    # the official CGPA is published.
    cgpa = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    graduated = models.BooleanField(
        default=False,
        help_text="True when this result marks the student's graduation.",
    )
    # The myNADI-only proof slip. SET_NULL + related_name='+' — the slip is internal
    # evidence; deleting the doc must never cascade-delete the progress record.
    results_slip = models.ForeignKey(
        ApplicantDocument, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+',
    )
    note = models.CharField(max_length=500, blank=True, default='')
    # Student maintenance S4a (2026-10-29): an officer REVIEWS each result. Only an ACCEPTED one
    # counts — for standing (`standing.py`) and for every sponsor reader (`results_review.accepted`).
    # `queried` sends it back with a note the student sees. db_default: the old image inserts rows
    # without these columns between the migrate and the deploy.
    REVIEW_STATUSES = [('pending', 'Awaiting review'), ('accepted', 'Accepted'), ('queried', 'Queried')]
    review_status = models.CharField(max_length=10, choices=REVIEW_STATUSES, default='pending',
                                     db_default='pending')
    reviewed_by = models.CharField(max_length=254, blank=True, default='', db_default='')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True, default='', db_default='')
    # Which result term this is (S4b's `ResultsExpectation` keys on it); null until S4b sets it.
    term_index = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'semester_results'
        ordering = ['-created_at']

    def __str__(self):
        return f'SemesterResult app={self.application_id} {self.semester} cgpa={self.cgpa}'


class GraduationMessage(models.Model):
    """B40 Phase E/F (F9a): a student's anonymity-preserving graduation thank-you.

    Pipeline (owner decision 2026-06-09): the student submits ``raw_text`` →
    ``pool.scan_anon_for_identifiers`` runs as a STRUCTURAL gate (any leak of the
    student's own name/school/city/NRIC/phone/email → ``status='blocked'`` with the
    leaked ``scan_result`` fields, the student must edit) → a clean message is
    ``pending`` → myNADI staff approve (``approved``) or reject. An approved message
    is surfaced to the funding sponsor as *"a message from a student you supported"*
    linked ONLY to the anonymous ``pool.pool_ref`` — never a direct channel, never
    the student's identity. ``scrubbed_text`` is what the sponsor sees (defaults to
    ``raw_text`` on approval; staff may lightly redact)."""
    STATUS_CHOICES = [
        ('pending', 'Pending review'),     # clean scan, awaiting staff approval
        ('blocked', 'Blocked — identifiers'),  # scan found the student's own tokens
        ('approved', 'Approved'),          # staff-approved, sponsor-visible
        ('rejected', 'Rejected'),          # staff declined
    ]
    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE,
        related_name='graduation_messages',
    )
    raw_text = models.TextField()
    scrubbed_text = models.TextField(blank=True, default='')
    # List of identifying field names the scan flagged (e.g. ['name', 'city']);
    # empty when the message is clean.
    scan_result = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    # Email of the staff member who approved/rejected (admins are soft-deactivated,
    # so a snapshot string is kept rather than an FK).
    approved_by = models.CharField(max_length=254, blank=True, default='')
    review_note = models.CharField(max_length=500, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'graduation_messages'
        ordering = ['-created_at']

    def __str__(self):
        return f'GraduationMessage app={self.application_id} [{self.status}]'


class SponsorReferral(models.Model):
    """B40 Phase E/F (F4): one sponsor inviting a prospective sponsor to the F1
    landing. The full guest-book model (owner decision 2026-06-09): each invite is a
    row, so the inviter sees their invitations + conversion. The invitee's email/name
    is PII for someone who has NOT consented — a 60-day purge (``purge_expired_referrals``)
    scrubs ``invitee_email``/``invitee_name`` and flips a still-``invited`` row to
    ``expired`` (the row stays for the inviter's count, minus the personal data)."""
    STATUS_CHOICES = [
        ('invited', 'Invited'),    # email sent, not yet joined
        ('joined', 'Joined'),      # the invitee registered as a sponsor (attributed)
        ('expired', 'Expired'),    # 60 days passed without joining; PII purged
    ]
    inviter = models.ForeignKey(
        Sponsor, on_delete=models.CASCADE, related_name='referrals_sent',
    )
    invitee_email = models.EmailField(blank=True, default='')   # cleared on purge
    invitee_name = models.CharField(max_length=200, blank=True, default='')
    note = models.CharField(max_length=500, blank=True, default='')   # the inviter's personal message
    # Opaque, non-guessable invite code carried by the /sponsor?ref=<code> link.
    code = models.CharField(max_length=32, unique=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='invited')
    # The account the invitee became, once they register (attribution). SET_NULL so
    # deleting a sponsor never cascades away the referral history.
    registered_sponsor = models.ForeignKey(
        Sponsor, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    joined_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'sponsor_referrals'
        ordering = ['-created_at']

    def __str__(self):
        return f'SponsorReferral {self.code} by sponsor={self.inviter_id} [{self.status}]'
