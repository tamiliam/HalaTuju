"""
What a student files: documents, referees, consents, onboarding answers.

Moved here VERBATIM from `apps/scholarship/models.py` at code health H15 (2026-09-20).
Moves only: no field, no `Meta`, no `db_table`, no `related_name` was touched, so the
database is untouched too — `makemigrations --check` reports no changes. See `__init__.py`.
"""
from django.db import models

from ..document_snapshot import SNAPSHOT_ORDER
from .applications import ScholarshipApplication

#: The kinds of higher results a `higher_results` document can carry — the tertiary qualifications
#: of `apps.courses.exam_questions.TERTIARY`, written out (models stay free of the courses app).
RESULTS_KIND_CHOICES = [('stpm', 'STPM'), ('matric', 'Matriculation'), ('asasi', 'Asasi'),
                        ('diploma', 'Diploma')]

class ApplicantDocument(models.Model):
    """A supporting document for an application, stored in a private Supabase
    Storage bucket. Only the storage path + metadata live here; file bytes never
    pass through Django."""
    DOC_TYPES = [
        ('ic', 'Identity Card'),
        ('results_slip', 'Results Slip'),
        ('photo', 'Photo'),
        ('epf', 'EPF Statement'),
        ('str', 'STR Document'),
        ('statement_of_intent', 'Statement of Intent'),
        ('reference_letter', 'Reference Letter'),
        ('salary_slip', 'Salary Slip'),
        # Phase 2A (P5b/D1): supporting proof for a DECLARED informal income when the family
        # has no valid STR — flexible, any ONE of an employer/wage letter, bank statements
        # showing income, or a community/penghulu letter. Tagged to the household member.
        ('income_support_doc', 'Income Support Document'),
        ('water_bill', 'Water Bill'),
        ('electricity_bill', 'Electricity Bill'),
        ('offer_letter', 'Offer Letter'),
        # S17 — minor consent flow. parent_ic is compulsory when the applicant
        # is under 18; guardianship_letter is compulsory when the consenting
        # adult is NOT the father or mother (e.g. legal guardian, grandparent,
        # older sibling, other relative).
        ('parent_ic', 'Parent/Guardian IC'),
        ('guardianship_letter', 'Guardianship Letter'),
        # Income Check-1: links the income earner to the student when the earner is the
        # MOTHER (the student-IC patronymic only names the father). OCR: child/mother/father.
        ('birth_certificate', 'Birth Certificate'),
        # Post-award: the student's bank statement / passbook proving the account the
        # bursary will be paid into. Gemini-extracts bank name + account number +
        # account holder; the holder MUST be the student (hard rule).
        ('bank_statement', 'Bank Statement'),
        # V4 — Check-2 academic-completeness docs promoted out of the 'other' catch-all (officers
        # were hand-requesting both). A school-leaving certificate (surat berhenti sekolah /
        # testimonial) for a post-SPM applicant; a current-semester result slip (latest CGPA) for
        # a student ALREADY studying (continuing STPM / college) — the model had no pre-award
        # current-performance box (SemesterResult is post-award only). Gemini-extracted; soft.
        ('school_leaving_cert', 'School Leaving Certificate'),
        ('semester_result', 'Semester Result Slip'),
        # Third results route S3a (2026-10-26, request #38): the ONE upload of a tertiary holder's
        # STPM / Matriculation / Asasi / Diploma results. WHICH kind is stored in `results_kind`
        # (set from the results page at upload, ruling D13); the SPM slip stays `results_slip`.
        ('higher_results', 'Higher Results'),
        # Catch-all for a reviewer-requested document not in the fixed list. Lands under "Other".
        ('other', 'Other Document'),
    ]
    VERIFICATION_CHOICES = [
        ('pending', 'Pending'),
        ('verified', 'Verified'),
        ('rejected', 'Rejected'),
    ]
    # Income Check-1 salary route: which household member this document belongs to,
    # so one application can hold father's AND mother's AND a sibling's IC/payslip/EPF
    # without them overwriting each other. '' for everything outside the multi-earner
    # flow (single-instance docs, STR-route parent_ic, IC/results slip/etc.). The
    # (doc_type, household_member) pair is the single-instance key for income docs.
    HOUSEHOLD_MEMBER_CHOICES = [
        ('', 'Not applicable'),
        ('father', 'Father'), ('mother', 'Mother'), ('guardian', 'Legal guardian'),
        ('brother', 'Brother'), ('sister', 'Sister'),
    ]
    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE, related_name='documents',
    )
    doc_type = models.CharField(max_length=30, choices=DOC_TYPES)
    household_member = models.CharField(
        max_length=10, blank=True, default='', choices=HOUSEHOLD_MEMBER_CHOICES,
        help_text="Salary-route income docs only — whose IC/salary slip/EPF this is. "
                  "Blank for all other documents.")
    # The officer ResolutionItem code (e.g. 'officer_3') this document satisfies — set
    # ONLY for a reviewer-requested upload via the Action Centre. It makes each request
    # its own single-instance slot: the slot key becomes (doc_type, household_member,
    # request_code). So multiple 'other' docs (4 separate "upload X" requests) coexist
    # instead of overwriting each other, and a reviewer-requested cross-person income
    # doc (e.g. father's IC on a mother-STR route) gets its own slot instead of
    # clobbering the student's route doc. '' = the student's own apply-form/route doc
    # (shared slot — unchanged behaviour).
    request_code = models.CharField(max_length=20, blank=True, default='')
    # Third results route S3a: for a `higher_results` upload, the kind of results it is meant to be
    # — always the student's results held at upload time (`exam_questions.results_held`, ruling D13:
    # no type picker). '' for every other document and for legacy rows. What the document actually
    # SAYS it is lives in `vision_fields['fields']['results_kind_detected']` (S3b, `results_kind.py`).
    results_kind = models.CharField(
        max_length=10, blank=True, default='', db_default='', choices=RESULTS_KIND_CHOICES,
        help_text="higher_results only: stpm / matric / asasi / diploma, from the results held.")
    storage_path = models.CharField(max_length=500)
    original_filename = models.CharField(max_length=255, blank=True, default='')
    content_type = models.CharField(max_length=100, blank=True, default='')
    size = models.IntegerField(default=0)
    verification_status = models.CharField(
        max_length=20, choices=VERIFICATION_CHOICES, default='pending',
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    # ── S13: Vision OCR (soft signal, never a hard block) ──────────────────
    # Populated only for doc_type='ic'. The admin verify-&-accept stays the
    # real identity gate; these fields are hints (and a UX nudge for typos).
    vision_nric = models.CharField(max_length=20, blank=True, default='')
    vision_name = models.CharField(max_length=200, blank=True, default='')
    # S18 (post-S14): MyKad address from OCR. Surfaced to the admin verify-&-accept
    # card alongside profile.address — no automated matcher (admin/interviewer
    # eyeballs it). Useful when the registered IC address differs from where the
    # student currently lives (e.g. relocated since IC issue).
    vision_address = models.CharField(max_length=500, blank=True, default='')
    vision_run_at = models.DateTimeField(null=True, blank=True)
    vision_error = models.CharField(max_length=200, blank=True, default='')
    # Soft supporting-document checks: does the student's OR a parent/guardian's
    # name appear in the document text (results_slip / str / salary_slip / epf /
    # water_bill / electricity_bill / offer_letter), and — for utility bills — does
    # the home address appear? Computed at upload against names + address on file.
    # SOFT signal only (never blocks); surfaced to the student and the interviewer.
    # '' = not run / not applicable; else 'found' / 'not_found' / 'unreadable'.
    vision_name_match = models.CharField(max_length=12, blank=True, default='')
    vision_address_match = models.CharField(max_length=12, blank=True, default='')
    # Document-assist: Gemini-extracted structured fields (admin-on-... no — runs
    # automatically on upload for the weak-OCR supporting docs). Shape:
    # {fields: {...per doc_type}, warnings: [...], student_verdict: 'ok'|
    # 'name_mismatch'|'address_mismatch'|'wrong_doc'|'unreadable'|'review_manually',
    # error: ''}. Empty dict = not run. SOFT signal, never blocks. Surfaced to the
    # student (corrective nudge) + the admin (extracted values). Additive, 0-row-safe.
    vision_fields = models.JSONField(default=dict, blank=True)
    vision_fields_run_at = models.DateTimeField(null=True, blank=True)
    # ── Version history (Documents-box reorg Phase 2) ──────────────────────
    # A re-upload no longer HARD-deletes the old copy — it stamps the old row
    # `superseded_at` and points `superseded_by` at the replacement, keeping an
    # audit trail of what was replaced (shown under the officer "Old / Replaced"
    # sub-list). `superseded_at IS NULL` = the live row.
    # CRITICAL: every verdict / gate / completeness / student-facing read MUST
    # exclude superseded rows — funnel through `ApplicantDocument.live(qs)`
    # below. The default manager is DELIBERATELY unfiltered so the admin
    # serializer still returns superseded rows to show the history (a filtering
    # default manager would hide them from `application.documents`).
    superseded_at = models.DateTimeField(null=True, blank=True)
    superseded_by = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL,
        related_name='supersedes',
    )
    # ── A2.3 / TD-519: the read queue (`upload_read.py`) ───────────────────
    # An upload that needs a paid read (Vision / Gemini) is recorded at once and READ AFTERWARDS:
    # 'pending' until the read and the promote decision have run, '' after (and for every row the
    # old image wrote), 'failed' after MAX_ATTEMPTS. `read_plan` holds what the upload decided
    # before the read ({staged, stale_ids, existing_live}), so the promote decision is the same one
    # the request used to take. `db_default` keeps the still-serving old image able to insert.
    read_state = models.CharField(max_length=10, blank=True, default='', db_default='')
    read_plan = models.JSONField(null=True, blank=True)
    read_claimed_at = models.DateTimeField(null=True, blank=True)
    read_attempts = models.PositiveSmallIntegerField(default=0, db_default=0)

    class Meta:
        db_table = 'applicant_documents'
        ordering = list(SNAPSHOT_ORDER)   # newest uploaded_at, then highest id (TD-292)
        constraints = [
            # TD-115 (audit A1.8): the DATABASE guard on the document slot — at most ONE live row per
            # (application, doc_type, household_member, request_code). request_code is part of the
            # key since TD-134 (0067): each officer request is its own slot. Both text columns are
            # NOT NULL ('' = none), so plain NULLS DISTINCT semantics never apply. Every writer
            # supersedes the old row BEFORE the new one goes live (see the 0203 docstring).
            # Carve-out: an in-programme results slip (request_code 'in_programme' =
            # results_review.SLIP_REQUEST_CODE, written as a literal here to keep models free of that
            # import) is EVIDENCE, one per semester, never a slot — so several live ones are by design.
            models.UniqueConstraint(
                fields=['application', 'doc_type', 'household_member', 'request_code'],
                condition=models.Q(superseded_at__isnull=True) & ~models.Q(request_code='in_programme'),
                name='applicant_document_one_live_per_slot',
            ),
        ]

    @staticmethod
    def live(qs):
        """Filter a documents queryset (e.g. `application.documents`) to the
        live rows only. The single helper every verdict/gate read funnels
        through — `superseded_at IS NULL`."""
        return qs.filter(superseded_at__isnull=True)

    def __str__(self):
        return f'{self.doc_type} for application #{self.application_id}'


class DocumentSlotReplaces(models.Model):
    """H6: how many uploads a document slot has taken, kept when the student taps Remove.

    One row per (application, doc type, household member, request code). `uploads` counts every upload
    the door accepted into the slot (each is a paid read) and is never lowered: Remove hard-deletes the
    copies, not this row. Replaces used = uploads - 1; the cap is `document_replace`. `last_upload_at` is
    when the latest one came in, so a person's ask raised after it can let one more in. A slot with no row
    yet (older uploads) is counted from its stored copies and seeded from them on first write."""
    application = models.ForeignKey(ScholarshipApplication, on_delete=models.CASCADE, related_name='slot_replaces')
    doc_type = models.CharField(max_length=30)
    household_member = models.CharField(max_length=10, blank=True, default='')
    request_code = models.CharField(max_length=20, blank=True, default='')
    uploads = models.PositiveSmallIntegerField(default=0)
    last_upload_at = models.DateTimeField(null=True, blank=True)
    # TD-921 [H]: the extra uploads "Manage applications" allowed this row, never lowered (each grant is
    # logged in `DocumentSlotGrant`). The cap is `document_replace.GRANT_MAX_TOTAL` over the slot's rows.
    granted = models.PositiveSmallIntegerField(default=0, db_default=0)  # db_default: the old image inserts

    class Meta:
        db_table = 'document_slot_replaces'
        constraints = [
            models.UniqueConstraint(
                fields=['application', 'doc_type', 'household_member', 'request_code'],
                name='document_slot_replaces_one_per_slot'),
        ]

    def __str__(self):
        return f'{self.doc_type}/{self.household_member} x{self.uploads} for application #{self.application_id}'


class DocumentSlotGrant(models.Model):
    """TD-921 [H]: ONE row per grant of extra uploads to a document slot (who, when, which slot, how many, why).
    The app only ever INSERTS here (`document_replace.grant_uploads`); no code edits or deletes a row, so it is
    the log the cockpit trail reads. `granted_by_email` is a snapshot kept for the record when the person is
    later removed; it is never served to anyone but a super. CASCADE with the application, like its counter."""
    application = models.ForeignKey(ScholarshipApplication, on_delete=models.CASCADE, related_name='slot_grants')
    doc_type = models.CharField(max_length=30)
    household_member = models.CharField(max_length=10, blank=True, default='')
    request_code = models.CharField(max_length=20, blank=True, default='')
    extra = models.PositiveSmallIntegerField()                 # 1..GRANT_MAX_EACH
    granted_after = models.PositiveSmallIntegerField()         # the slot's grant total after this one
    reason = models.TextField()
    granted_by = models.ForeignKey('courses.PartnerAdmin', on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='+')
    granted_by_email = models.EmailField(blank=True, default='')
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'document_slot_grants'
        indexes = [models.Index(fields=['application', 'doc_type'], name='document_slot_grants_app_type')]

    def __str__(self):
        return f'+{self.extra} {self.doc_type}/{self.household_member} for application #{self.application_id}'


OCR_TEXT_SOURCES = [('pdf_text_layer', 'PDF text layer'), ('vision_ocr', 'Cloud Vision OCR'), ('other', 'Other')]


class ApplicantDocumentOcrText(models.Model):
    """OCR S0b: the text a read saw on a document, kept so a new rule can be re-tested on live
    documents without paying for a second read. PRIVATE: no serializer, admin or export names it,
    it is never copied into `vision_fields`, and only `ocr_keep.keep` writes it.

    A side table, not a column on `applicant_documents`: that table is read with SELECT * on every
    list, snapshot and detail call, so a big text there would ride along on each one. Here it is
    loaded only when asked for. `related_name='+'` gives the document no way to reach it.
    Deleted WITH the document (CASCADE: Remove, an application delete, any erasure).

    One joined text, exactly as the reader saw it: a digital PDF's text layer is every page joined
    by newlines; a Cloud Vision read is the image, or page 1 of a scanned PDF. At most
    `ocr_keep.MAX_CHARS` characters (the head, with a marker when cut)."""
    # ⚠ The DATABASE's `ON DELETE CASCADE` on this key exists ONLY in 0214's hand-run SQL (Django never
    # writes one). A future migration that alters or re-creates this field must re-add it by hand.
    document = models.OneToOneField(
        ApplicantDocument, on_delete=models.CASCADE, primary_key=True, related_name='+',
    )
    text = models.TextField()
    source = models.CharField(max_length=20, choices=OCR_TEXT_SOURCES)
    reader = models.CharField(max_length=40, blank=True, default='')   # which read stored it
    stored_at = models.DateTimeField()

    class Meta:
        db_table = 'applicant_document_ocr_text'

    def __str__(self):
        return f'OCR text ({self.source}) for document #{self.document_id}'


class Referee(models.Model):
    """A person who can vouch for the applicant (teacher, counsellor, referring
    org contact). The B40 analysis flagged the absence of a referee."""
    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE, related_name='referees',
    )
    name = models.CharField(max_length=200)
    role = models.CharField(
        max_length=200, blank=True, default='',
        help_text='e.g. teacher, school counsellor, referring org contact',
    )
    relationship = models.CharField(max_length=100, blank=True, default='')
    phone = models.CharField(max_length=30, blank=True, default='')
    email = models.EmailField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'referees'

    def __str__(self):
        return f'Referee {self.name} for application #{self.application_id}'


class Consent(models.Model):
    """A versioned, withdrawable consent record. For a minor (<18), consent must
    be granted by a guardian. Replaces the verbal consent the B40 analysis
    flagged as insufficient for PDPA."""
    GRANTED_BY = [('self', 'Self'), ('guardian', 'Guardian')]
    # S19 — relationship list refined: older_sibling split into brother/sister
    # (no "older" qualifier — the existing parent_ic_underage rule already
    # blocks anyone <18 from acting as guardian, so age is enforced upstream);
    # other_relative shortened to relative. 'Other' remains intentionally
    # excluded — unusual cases route through legal_guardian + letter.
    GUARDIAN_RELATIONSHIPS = [
        ('father', 'Father'),
        ('mother', 'Mother'),
        ('legal_guardian', 'Legal guardian (court-appointed)'),
        ('grandparent', 'Grandparent'),
        ('brother', 'Brother'),
        ('sister', 'Sister'),
        ('relative', 'Relative'),
    ]
    application = models.ForeignKey(
        ScholarshipApplication, on_delete=models.CASCADE, related_name='consents',
    )
    consent_type = models.CharField(max_length=50, default='share_with_sponsors')
    version = models.CharField(max_length=20)
    locale = models.CharField(max_length=2, default='en')
    granted_by = models.CharField(max_length=20, choices=GRANTED_BY, default='self')
    guardian_name = models.CharField(max_length=200, blank=True, default='')
    # S17: now a code from GUARDIAN_RELATIONSHIPS (no DB-level enum change — chars
    # work; the choices list is enforced at the serializer + admin level). Pre-S17
    # rows that hold free text are kept as-is; they just won't pass the new validator
    # if re-saved. Backfill ad-hoc as needed; no migration needed for that.
    guardian_relationship = models.CharField(max_length=100, blank=True, default='')
    # S19 — guardian's own NRIC (typed by them). Validated at consent submit
    # against the OCR'd NRIC from the uploaded parent_ic; mismatch is a hard
    # gate (not a soft anomaly flag). Stored in masked YYMMDD-PB-#### form
    # for legibility; comparisons strip non-digits.
    guardian_nric = models.CharField(max_length=20, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'consents'
        ordering = ['-granted_at']

    def __str__(self):
        return f'Consent {self.consent_type} v{self.version} for application #{self.application_id}'


class OnboardingResponse(models.Model):
    """B40 Phase E/F (F8a): the student's post-award onboarding — the questionnaire
    answers + the acknowledgement consent. One row per application (re-submitting
    updates it). Kept as a dedicated row rather than a JSON blob on the application
    for a clean audit trail of what was answered and when. The matching
    ``student_onboarding_ack`` Consent is the legal record; this holds the content."""
    application = models.OneToOneField(
        ScholarshipApplication, on_delete=models.CASCADE, related_name='onboarding_response',
    )
    # Free-form questionnaire payload (the F8b frontend defines the shape); JSON so
    # the questions can evolve without a migration. Never holds identity documents.
    answers = models.JSONField(default=dict, blank=True)
    consent = models.ForeignKey(
        Consent, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'onboarding_responses'

    def __str__(self):
        return f'OnboardingResponse for application #{self.application_id}'
