"""Applicant-document serializers: read, sign-upload, create and the Action Centre resolution items."""

import logging

from rest_framework import serializers
from .. import doc_chips, doc_chips_student   # the modules, not their names: the dry run's guard patches them here
from ..models import ApplicantDocument, ResolutionItem

logger = logging.getLogger(__name__)
_READ_AT = serializers.DateTimeField()   # one instance, unbound: only its to_representation is used
#: Keys of the stored genuineness read (``vision_fields['authenticity']``) never served to any audience.
#: OCR-16 fix: the 3.8 path's closed ``defect_code`` names the sign that read as a fake; it is for the eval only.
AUTHENTICITY_HIDDEN = frozenset({'defect_code'})
# Chip standard S1 (N6): a chip fallback is LOUD. Each failure bumps this counter; the FIRST failure of
# each exception type in a process logs one error (document id + exception type name only).
CHIP_FALLBACKS = {'count': 0}
_CHIP_FALLBACK_LOGGED: set = set()


#: The semester result's institution read: the officer's row only (study 3.5), never served to the student.
#: So is the CGPA's term in the check (review r4, A2: the officer's row; the student gets no new value).
_OFFICER_ONLY_SEMESTER = ('institution', 'institution_status', 'cgpa_term')
#: The stored read's officer-only fields: the institution read and its state, and the CGPA's term (review r6).
_INSTITUTION_FIELDS = ('institution', 'semester_institution_state', 'semester_cgpa_term')
#: The reader stamp (``vision_fields['semester_reader_inputs']``) is the officer's only: page counts, where the
#: CGPA came from and the reader's calls. The student is served none of it (review r6).
_STAMP_KEY = 'semester_reader_inputs'


def _student_view(check):
    """The semester check as the STUDENT is served it: without the institution read, its status or the
    CGPA's term; the officer's 'check_latest' CGPA status is served as 'read' (no new ask of the student)."""
    if not isinstance(check, dict):
        return check
    out = {k: v for k, v in check.items() if k not in _OFFICER_ONLY_SEMESTER}
    if out.get('cgpa_status') == 'check_latest':
        out['cgpa_status'] = 'read'
    return out


def _without_institution(vf):
    """A copy of ``vision_fields`` without the institution read and its state, the CGPA's term, and the
    whole reader stamp (review r6). The stored read is untouched."""
    fields = vf.get('fields')
    if isinstance(fields, dict) and set(_INSTITUTION_FIELDS) & fields.keys():
        vf = {**vf, 'fields': {k: v for k, v in fields.items() if k not in _INSTITUTION_FIELDS}}
    if _STAMP_KEY in vf:
        vf = {k: v for k, v in vf.items() if k != _STAMP_KEY}
    return vf


def _without_warnings(vf):
    """TD-848: a copy of ``vision_fields`` without ``warnings``, the model's own free text about the document
    (it may quote a name, a number or odd wording). The student is served no free text; the officer keeps it.
    No student chip or check reads it. The stored read is untouched."""
    return {k: v for k, v in vf.items() if k != 'warnings'} if 'warnings' in vf else vf


def _chip_module(audience):
    """The officer's chips (``doc_chips``) or the student's (``doc_chips_student``)."""
    return doc_chips if audience == 'officer' else doc_chips_student


def _served_chips(instance, data, audience='student'):
    """The chips + pill for one payload. Display only, so it can never break the read: any raise
    (a junk value in a check object) serves no chips, 'unread'. A raise here would turn a document
    list into a 500 and, in ``upload_read.judge``, re-run a paid read. The fallback is loud, never
    quiet: ``CHIP_FALLBACKS['count']`` goes up every time, and the first raise of each exception
    type logs ONE error with the document id and the exception TYPE name only (no value, no message,
    no traceback: a payload carries names and IC numbers)."""
    try:
        module = _chip_module(audience)
        chips = module.chips_for(data)
        return chips, module.pill_for(chips)
    except Exception as exc:
        CHIP_FALLBACKS['count'] += 1
        kind = type(exc).__name__
        if kind not in _CHIP_FALLBACK_LOGGED:
            _CHIP_FALLBACK_LOGGED.add(kind)
            logger.error('doc chips failed for document %s (%s); serving no chips',
                         getattr(instance, 'pk', None), kind)
        return [], 'unread'


def _served_card_chips(instance, serializer):
    """Request #90 P2b2: the key document v1.1 chips of this document (officer payload only), built by the
    ONE adapter the verdict's card points read (``card_chips``, ruling Q7 a), so the band and the colours
    the officer sees come from one source. Display only, so it can never break the read: any raise serves
    None, counted and logged like ``_served_chips`` (the exception TYPE name only, never a value)."""
    try:
        from ..card_chips import served_card_chips
        return served_card_chips(instance, serializer)
    except Exception as exc:
        CHIP_FALLBACKS['count'] += 1
        kind = type(exc).__name__
        if kind not in _CHIP_FALLBACK_LOGGED:
            _CHIP_FALLBACK_LOGGED.add(kind)
            logger.error('card chips failed for document %s (%s); serving none',
                         getattr(instance, 'pk', None), kind)
        return None


def _read_at(instance):
    """The later of the two read stamps, or None (also None, never a raise, on anything odd)."""
    try:
        stamps = [t for t in (getattr(instance, 'vision_run_at', None),
                              getattr(instance, 'vision_fields_run_at', None)) if t is not None]
        return _READ_AT.to_representation(max(stamps)) if stamps else None
    except Exception as exc:
        logger.warning('read_at failed for document %s (%s)', getattr(instance, 'pk', None),
                       type(exc).__name__)
        return None


# ── Documents / referee / consent (Sprint 5a) ────────────────────────────

class ApplicantDocumentSerializer(serializers.ModelSerializer):
    # Chip standard S1: whose chips this payload serves. The student's own payload serves the
    # STUDENT chips; the officer's serializer (``sgd_conversion.AdminApplicantDocumentSerializer``)
    # sets 'officer'. Same keys either way (chips, chip_pill, read_at).
    chip_audience = 'student'
    download_url = serializers.SerializerMethodField()
    # S13: server-computed match verdicts (so client doesn't reimplement matchers).
    vision_nric_verdict = serializers.SerializerMethodField()
    vision_name_verdict = serializers.SerializerMethodField()
    # Genuineness fingerprint (verification-assurance): {status, reason, doc_seen} — soft,
    # flag-gated. status ∈ canonical genuine / suspect / not_<type>. Null if it didn't run.
    authenticity = serializers.SerializerMethodField()
    # Check-1 Academic: the results slip's three clinical checks (name/subjects/results) vs the
    # student's own profile; S3b: the higher-results check (`higher_results`). Null otherwise.
    academic_check = serializers.SerializerMethodField()
    higher_check = serializers.SerializerMethodField()
    # Check-1 Pathway: the offer-letter facts (name + IC + data points) — null unless offer_letter.
    pathway_check = serializers.SerializerMethodField()
    # Check-1 Income: the earner-IC relationship facts (parent_ic); a member-tagged slip / EPF vs the IC.
    income_ic_check = serializers.SerializerMethodField()
    income_proof_check = serializers.SerializerMethodField()
    # Check-1 Income: the STR document — recipient vs the earner IC + currency.
    str_check = serializers.SerializerMethodField()
    # Check-1 Income: a utility bill — address (vs home) + monthly bill + unpaid balance.
    utility_check = serializers.SerializerMethodField()
    # Check-1 Income: relationship proof — birth certificate / guardianship letter.
    bc_check = serializers.SerializerMethodField()
    guardianship_check = serializers.SerializerMethodField()
    # V1: the declared-income supporting doc — whether it READ (officer chip).
    support_doc_check = serializers.SerializerMethodField()
    # Academic: a post-SPM semester-result slip — name/NRIC (vs the student) + CGPA. Null otherwise.
    semester_check = serializers.SerializerMethodField()
    # Academic: a school-leaving cert — school + name/NRIC (vs the student) + kelakuan + activities.
    school_leaving_check = serializers.SerializerMethodField()
    # Officer box: whose income doc this is — its tag, else resolved by the name on it. Display-only.
    resolved_member = serializers.SerializerMethodField()
    # H6: the replaces this slot has used, the replaces it has left (the server's own answer, a person's
    # ask included) and the cap, so the student pages say "N more times" without mirroring the rule.
    replace_count = serializers.SerializerMethodField()
    replaces_left = serializers.SerializerMethodField()
    replace_limit = serializers.SerializerMethodField()
    replace_support = serializers.SerializerMethodField()

    class Meta:
        model = ApplicantDocument
        fields = [
            'id', 'doc_type', 'household_member', 'original_filename', 'content_type', 'size',
            'verification_status', 'uploaded_at', 'download_url', 'results_kind',
            # S13: Vision OCR soft-signal fields (IC only); post-S14 vision_address (admin, no matcher).
            'vision_nric', 'vision_name', 'vision_address',
            'vision_run_at', 'vision_error',
            'vision_nric_verdict', 'vision_name_verdict', 'authenticity',
            # Supporting-doc soft checks (name/address presence). Stored at upload.
            'vision_name_match', 'vision_address_match',
            # Document-assist: Gemini-extracted fields + student verdict (stored).
            'vision_fields', 'vision_fields_run_at',
            # Check-1 Academic: results-slip 3-check; third route S3b: the higher-results check.
            'academic_check', 'higher_check',
            # Check-1 Pathway: offer-letter facts (null unless doc_type=offer_letter).
            'pathway_check',
            # Check-1 Income: earner-IC relationship facts (null unless doc_type=parent_ic).
            'income_ic_check',
            # Check-1 Income: salary slip / EPF vs the member's IC (null otherwise).
            'income_proof_check',
            # Check-1 Income: STR recipient vs the earner IC + currency (null otherwise).
            'str_check',
            # Check-1 Income: utility bill — address + monthly bill + unpaid balance.
            'utility_check',
            # Check-1 Income: relationship proof checklists (BC / guardianship letter).
            'bc_check', 'guardianship_check',
            # V1: declared-income supporting doc read-status (null unless income_support_doc).
            'support_doc_check',
            # Academic: semester-result name/NRIC/CGPA (null unless semester_result).
            'semester_check',
            # Academic: school-leaving cert school/name/NRIC/kelakuan/activities (null otherwise).
            'school_leaving_check',
            # Officer box: resolved household member (stored tag or name-resolved). Display-only.
            'resolved_member',
            # Phase 2 version history: when this doc was replaced (null = live) + which
            # doc replaced it. The admin path returns superseded rows to show history;
            # the student GET filters them out.
            'superseded_at', 'superseded_by',
            # H6: how many replaces this document's slot has used, and the cap. `replace_support`: the
            # slot is shut before consent at the hard ceiling and only support can help (fix round 3).
            'replace_count', 'replaces_left', 'replace_limit', 'replace_support',
        ]
        read_only_fields = [
            'vision_nric', 'vision_name', 'vision_address',
            'vision_run_at', 'vision_error',
            'vision_name_match', 'vision_address_match',
            'vision_fields', 'vision_fields_run_at',
            'superseded_at', 'superseded_by',
        ]

    def to_representation(self, instance):
        """Case 1048: a declaration in the salary-slip slot does not SHOW the read's payslip-only warnings
        (no employer / no pay period — a declaration has neither by design). A copy is shown; the stored
        read is never edited (`income_engine.declaration_name.shown_warnings`). The read's topic codes
        (``warning_topics``) are dropped from the served copy for every audience: display rules read them, no page.
        So is a parent card's free-check outcome (``parent_ic_rules``, OCR-15): its failed-check code
        (``name_mismatch``, ...) would tell an applicant how to retype the roster. And the genuineness read's
        ``authenticity.defect_code`` (OCR-16 fix, `AUTHENTICITY_HIDDEN`): a closed code that says which sign
        read as a fake (``edited_values``, ...) would coach a forger; it is for the eval count only.
        A semester result's ``student_verdict`` is served through ``semester_status.stored_verdict``
        (TD-NEW-SEM320): an older 'ok' on an exam-body final is served 'wrong_doc'.

        Chip standard (display only): this audience's chips + pill (``chip_audience``), worked out from
        THIS payload (no query of its own), and ``read_at`` = the later of the two read stamps (null if neither).
        ONE override only: a second ``to_representation`` in this class silently replaces this one."""
        data = super().to_representation(instance)
        vf = data.get('vision_fields')
        if isinstance(vf, dict):
            from ..vision.warning_topics import KEY as _TOPICS    # case 1048: the topic codes are never served
            from ..vision.ic import PARENT_IC_RULES    # OCR-15: a failed-check code would coach a retype
            hidden = {_TOPICS, PARENT_IC_RULES}
            served = {k: v for k, v in vf.items() if k not in hidden} if hidden & vf.keys() else vf
            auth = served.get('authenticity')
            if isinstance(auth, dict) and AUTHENTICITY_HIDDEN & auth.keys():    # OCR-16 fix: never served
                served = {**served, 'authenticity': {k: v for k, v in auth.items() if k not in AUTHENTICITY_HIDDEN}}
            if isinstance(served.get('warnings'), list) and served['warnings']:
                from ..income_engine.declaration_name import shown_warnings
                kept = shown_warnings(instance, served['warnings'])     # reads the STORED topics
                if kept is not served['warnings']:
                    served = {**served, 'warnings': kept}
            if instance.doc_type == 'semester_result' and served.get('student_verdict') == 'ok':
                # TD-NEW-SEM320 (review r2): an older read stored 'ok' on an exam-body final is served as
                # the wrong document, to every audience, like its red Type chip. Judged on the STORED read
                # (the student's copy has no institution); nothing is written.
                from ..semester_status import stored_verdict
                sv = stored_verdict(instance.doc_type, instance.vision_fields)
                if sv != 'ok':
                    served = {**served, 'student_verdict': sv}
            if self.chip_audience == 'student':
                served = _without_warnings(served)     # TD-848: the model's free text never reaches the student
            if self.chip_audience == 'student' and instance.doc_type == 'semester_result':
                served = _without_institution(served)     # study 3.5, r6: officer-only reads stripped
            if self.chip_audience == 'officer' and isinstance(served.get('warnings'), list) and served['warnings']:
                from ..vision.warning_words import plain_warnings    # TD-861: staff read words, not field keys
                served = {**served, 'warnings': plain_warnings(served['warnings'])}
            if served is not vf:
                data['vision_fields'] = served
        data['chips'], data['chip_pill'] = _served_chips(instance, data, self.chip_audience)
        if self.chip_audience == 'officer':
            data['card_chips'] = _served_card_chips(instance, self)
        data['read_at'] = _read_at(instance)
        return data

    def get_download_url(self, obj):
        from ..storage import create_signed_download_url, resolve_org_for_path
        # org-fence (Sprint 4, belt-and-braces): refuse to sign a doc whose key-org
        # disagrees with its application's org. The real fence is upstream (student
        # sees own docs; admin reads are org-scoped) — this catches a mis-keyed blob.
        app = getattr(obj, 'application', None)
        path_org = resolve_org_for_path(obj.storage_path)
        if path_org is not None and app is not None and path_org != app.owning_organisation_id:
            return None
        return create_signed_download_url(obj.storage_path)

    def get_vision_nric_verdict(self, obj):
        """'match' / 'mismatch' / 'unreadable' — soft signal. Empty when Vision hasn't run."""
        if obj.doc_type != 'ic' or obj.vision_run_at is None:
            return ''
        from ..read_errors import ic_second_opinion_deferred
        from ..vision import nric_match
        v = ('unreadable' if obj.vision_error or not obj.vision_nric else 'match'
             if nric_match(obj.vision_nric, getattr(obj.application.profile, 'nric', '') or '') else 'mismatch')
        # TD-390: a read our outage left half-done shows as not-yet-read, never a red chip.
        return '' if v != 'match' and ic_second_opinion_deferred(obj) else v

    def get_vision_name_verdict(self, obj):
        """'match' / 'partial' / 'mismatch' / 'unreadable' — soft signal. Empty when Vision hasn't run."""
        if obj.doc_type != 'ic' or obj.vision_run_at is None:
            return ''
        from ..read_errors import ic_second_opinion_deferred
        from ..vision import name_match
        v = ('unreadable' if obj.vision_error or not obj.vision_name
             else name_match(obj.vision_name, getattr(obj.application.profile, 'name', '') or ''))
        return '' if v in ('unreadable', 'mismatch') and ic_second_opinion_deferred(obj) else v   # TD-390

    def get_authenticity(self, obj):
        """Genuineness fingerprint summary {status, reason, doc_seen} — soft, flag-gated.
        IC/parent_ic (Sprint 1) + the standardised supporting docs (Sprint 2: STR, results
        slip, birth cert, EPF). Null when the check didn't run (flag off / AI outage)."""
        from ..document_replace import AUTH_TYPES, AUTH_WRONG_TYPE_ONLY   # H6 shares these lists
        from ..genuineness.sample_stamp import is_sample_flagged
        # H9: a flagged sample shows its reason on EVERY type the sample check can flag, not only AUTH_TYPES.
        if obj.doc_type not in AUTH_TYPES and not is_sample_flagged(obj):   # incl. STPM exact-read S3
            return None
        vf = obj.vision_fields if isinstance(obj.vision_fields, dict) else {}
        auth = vf.get('authenticity')
        if not isinstance(auth, dict) or not auth.get('status'):
            return None
        from ..genuineness.bands import shown_status
        # Expose the CANONICAL outcome (genuine / suspect / not_<type>), folding any legacy
        # stored value, so the FE renders one consistent vocabulary across all document types.
        status = shown_status(auth.get('status'), obj.doc_type, auth.get('doc_seen', ''))   # + M4b final_owed
        # Salary slip, electricity bill, water bill, school-leaving cert: surface ONLY the wrong-type
        # reject (not_<type>) as the red chip; the thin/cropped 'suspect' band (common for real B40
        # families) is amber noise, so a genuine/suspect copy renders normally.
        if obj.doc_type in AUTH_WRONG_TYPE_ONLY and not status.startswith('not_'):
            return None
        return None if not status else {'status': status,   # NOT CHECKED (1.8.0) reads as unscored
                                        'reason': auth.get('reason', ''), 'doc_seen': auth.get('doc_seen', '')}

    def get_academic_check(self, obj):
        """{name, subjects, results, candidate_name, missing, mismatched, slip_count} for a results
        slip — the three clinical checks against the student's own profile. Null otherwise."""
        if obj.doc_type != 'results_slip':
            return None
        from ..academic_engine import student_slip_check
        chk = student_slip_check(obj)
        if isinstance(chk, dict) and not chk.get('higher_kind'):
            chk = {**chk, **self._slip_school(obj)}      # TD-733: the school the SPM slip prints
        return chk

    @staticmethod
    def _slip_school(obj) -> dict:
        """``{school, school_status}`` of a real SPM slip against the student's profile school, read
        from the slip text already stored (no re-read). '' / 'no_ref' when none is stored."""
        from ..academic_compare import slip_school
        from ..academic_engine import _school_match
        vf = obj.vision_fields if isinstance(obj.vision_fields, dict) else {}
        f = vf.get('fields') if isinstance(vf.get('fields'), dict) else {}
        school = slip_school(f, vf)
        profile = getattr(getattr(obj, 'application', None), 'profile', None)
        return {'school': school,
                'school_status': _school_match(school, (getattr(profile, 'school', '') or '').strip())}

    def get_higher_check(self, obj):
        if obj.doc_type != 'higher_results':          # S3b: `higher_results.student_higher_check`
            return None
        from ..higher_results import student_higher_check
        return student_higher_check(obj)

    def get_pathway_check(self, obj):
        """{name, ic, + data points} for an offer letter — the clinical facts against
        the student's own profile, plus ``switched_from`` on the LIVE offer when it replaced a
        genuinely different prior offer (the course-switch note). Null for every other doc type."""
        if obj.doc_type != 'offer_letter':
            return None
        from ..pathway_engine import student_offer_check, offer_pathway_switch
        chk = student_offer_check(obj)
        sw = offer_pathway_switch(obj.application) if getattr(obj, 'superseded_at', None) is None else None
        chk['switched_from'] = ({'programme': sw['from_programme'], 'institution': sw['from_institution'],
                                 'confirmed': self._switch_confirmed(obj)} if sw else None)
        chk['start_year_note'] = self._start_year_note(obj)
        return chk

    @staticmethod
    def _switch_confirmed(obj):
        """Key document v1.2 line 370 (owner 9 Dec): the student tapped "Use the course on my letter"
        (``confirmation.confirm_pathway`` writes ``pathway_confirmed_at``) AT OR AFTER this live offer
        arrived (``uploaded_at``). A confirm made before a newer offer arrived does not count."""
        at = getattr(getattr(obj, 'application', None), 'pathway_confirmed_at', None)
        arrived = getattr(obj, 'uploaded_at', None)
        return bool(at and arrived and at >= arrived)

    @staticmethod
    def _start_year_note(obj):
        """H3a, owner ruling "1A" (2026-11-15): {years} when the course started in a year the gift
        does not take, so the student sees a short reason. Shown on the LIVE offer only. Not a
        block: a reviewer still decides. Null for an unknown year or a gift with no setting."""
        if getattr(obj, 'superseded_at', None) is not None:
            return None
        from ..start_year import reading
        r = reading(obj.application)
        return {'years': r['years']} if r and r['state'] == 'outside' and r['years'] else None

    def get_income_ic_check(self, obj):
        """{nric, name, address, member, name_status, readable} for an income earner's
        IC (parent_ic) — the OCR'd values + the RELATIONSHIP verdict (the earner's IC
        links to the student's family via patronymic / birth cert / letter), NOT an
        identity match against the student. Null for every other doc type."""
        if obj.doc_type != 'parent_ic':
            return None
        from ..income_engine import student_income_ic_check, income_cluster_advice
        chk = student_income_ic_check(obj)
        if chk:
            # The CLUSTER verdict (relationship + coherence across this member's income
            # docs) drives the single per-member coach anchored on the IC.
            chk['cluster_status'] = (income_cluster_advice(obj.application, chk['member'])
                                     if chk['member'] else '')
            # TD-742 Phase 1: display-only fields beside the decision fields (`link_display`).
            from ..link_display import income_ic_display
            chk.update(income_ic_display(obj, chk))
            if self.chip_audience != 'officer':   # request #87 (b): the name-pattern hint is officer-only
                chk.pop('display_name_pattern', None)
        return chk

    def get_income_proof_check(self, obj):
        """{name, nric, amount, period, member, name_status, nric_status, ic_present}
        for a salary slip / EPF in an income context — the earner facts cross-checked
        against THAT earner's IC (salary route = the member's IC; STR route = the single
        earner's IC). Null for everything else (the check returns None with no context)."""
        if obj.doc_type not in ('salary_slip', 'epf'):
            return None
        from ..income_engine import student_income_proof_check
        from ..link_display import income_proof_display
        chk = student_income_proof_check(obj)
        if not chk:
            return chk
        # TD-742 Phase 1: display-only fields beside the decision fields (`link_display`).
        shown = income_proof_display(obj, chk)
        if self.chip_audience != 'officer':      # TD-802: 'close' is a reviewer-only hint
            from ..link_display import for_student
            shown = for_student(shown)
        return {**chk, **shown}

    def get_str_check(self, obj):
        """{name, nric, status, year, member, name_status, nric_status, current_status,
        ic_present, ic_slots} for an STR document — recipient vs the household ICs, currency, and
        the ICs that would settle whose it is (TD-309). Null for every other doc type."""
        if obj.doc_type != 'str':
            return None
        from ..income_str_ownership import student_str_payload
        from ..link_display import str_display
        out = student_str_payload(obj)
        # TD-742 Phase 1: display-only fields beside the decision fields (`link_display`).
        return {**out, **str_display(obj, out)} if out else out

    def get_utility_check(self, obj):
        """{name, address, monthly_bill, unpaid_balance, address_status, current_status, bill_month,
        reasonable_status, reasonable_detail, outstanding_status, name_note} for a water /
        electricity bill — address + soft consumption/recency/arrears signals + the standardised
        'MMM YYYY' bill month, never the student's name. Null for every other doc type."""
        if obj.doc_type not in ('water_bill', 'electricity_bill'):
            return None
        from ..income_engine import utility_check
        return utility_check(obj)

    def get_bc_check(self, obj):
        """{child/mother/father names + statuses} for a birth certificate — links the
        student to their mother (the income earner). Null for other doc types."""
        if obj.doc_type != 'birth_certificate':
            return None
        from ..income_engine import student_bc_check
        from ..link_display import bc_display
        chk = student_bc_check(obj)
        # TD-742 Phase 1: display-only fields beside the decision fields (`link_display`).
        return {**chk, **bc_display(obj, chk)} if chk else chk

    def get_guardianship_check(self, obj):
        """{guardian/ward names + statuses + doc_kind} for a guardianship letter — ties the
        guardian to the student. Null for other doc types."""
        if obj.doc_type != 'guardianship_letter':
            return None
        from ..income_engine import student_guardianship_check
        return student_guardianship_check(obj)

    def get_semester_check(self, obj):
        """{name, nric, cgpa, name_status, nric_status} for a semester-result slip — null otherwise. A
        semester-reader read also carries institution, institution_status, kind_status, cgpa_status."""
        if obj.doc_type != 'semester_result':
            return None
        from ..academic_engine import semester_check
        return _student_view(semester_check(obj)) if self.chip_audience == 'student' else semester_check(obj)

    def get_school_leaving_check(self, obj):
        """{school, name, name_status, nric, nric_status, kelakuan, activities} for a school-leaving
        certificate — the officer chips (name/NRIC vs the student) + school/conduct/leadership.
        Null for every other doc type."""
        if obj.doc_type != 'school_leaving_cert':
            return None
        from ..academic_engine import student_school_leaving_check
        return student_school_leaving_check(obj)

    def get_support_doc_check(self, obj):
        """{name/amount/issuer/kind + read_status} for a declared-income supporting doc.
        Null for other doc types. V1: the officer sees whether the declared informal income
        actually has a readable supporting document behind it."""
        if obj.doc_type != 'income_support_doc':
            return None
        from ..income_engine import student_income_support_check
        return student_income_support_check(obj)

    def _slot_answer(self, obj, what):
        """H6: the slot's replaces used / left from `document_replace.SlotBook`, the same book the upload
        door refuses on (every accepted upload counted, Remove included). The student list passes one book
        in the context; a document served alone builds its own; a list with no book (admin) gets None."""
        from ..document_replace import SlotBook, slot_members
        book = self.context.get('slot_book') if hasattr(self, 'context') else None
        if book is None and self.parent is None and getattr(obj, 'application_id', None):
            book = self.__dict__.setdefault('_own_slot_book', SlotBook(obj.application))
        if book is None:
            return None
        members = slot_members(book.app, obj.doc_type, obj.household_member, obj.request_code)
        return getattr(book, what)(obj.doc_type, members, obj.request_code)

    def get_replace_count(self, obj):
        return self._slot_answer(obj, 'replaces_used')

    def get_replaces_left(self, obj):
        return self._slot_answer(obj, 'replaces_left')

    def get_replace_limit(self, obj):
        from ..document_replace import REPLACE_LIMIT
        return REPLACE_LIMIT

    def get_replace_support(self, obj):
        return self._slot_answer(obj, 'support_only')

    def get_resolved_member(self, obj):
        """The household member this income doc belongs to — stored tag, or name-resolved for a
        blank-tagged doc. '' for non-income docs / when unresolvable. The cockpit box uses it to
        place a doc under the right person even when it was uploaded without a tag."""
        from ..income_engine import resolved_member_for
        return resolved_member_for(obj.application, obj)


class SignUploadSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=[c[0] for c in ApplicantDocument.DOC_TYPES])
    filename = serializers.CharField(max_length=255, required=False, allow_blank=True)


class DocumentCreateSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=[c[0] for c in ApplicantDocument.DOC_TYPES])
    # Salary-route income docs tag the household member they belong to (so father's
    # and mother's payslips don't overwrite each other). Blank for everything else.
    household_member = serializers.ChoiceField(
        choices=[c[0] for c in ApplicantDocument.HOUSEHOLD_MEMBER_CHOICES],
        required=False, allow_blank=True, default='')
    # Set ONLY for an Action-Centre reviewer-requested upload (the officer ResolutionItem
    # code, e.g. 'officer_3') — gives each request its own document slot. Blank otherwise. H6: the view
    # refuses (400 bad_request_code) any code that is not an officer document request on the case.
    request_code = serializers.CharField(max_length=20, required=False, allow_blank=True, default='')
    storage_path = serializers.CharField(max_length=500)
    original_filename = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')
    content_type = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    size = serializers.IntegerField(required=False, default=0)
    # H6: a UI hint only. The server decides what counts as a replace (document_replace.py).
    replace = serializers.BooleanField(required=False)


class ResolutionItemSerializer(serializers.ModelSerializer):
    """A resolution ticket (S3). Read-only to the client; the `code` resolves to
    `admin.scholarship.verdict.item.<code>` copy on the frontend (officer items
    carry their own `prompt`)."""
    vircle_expected = serializers.SerializerMethodField()
    decline_reasons = serializers.SerializerMethodField()
    decline_list = serializers.SerializerMethodField()
    weight = serializers.SerializerMethodField()
    numbers_changed = serializers.SerializerMethodField()
    # #74: when the STUDENT answered (an upload, a typed answer or a confirm, "I don't have this"); None for a
    # system or admin resolve and for an open (or re-opened) item. `created_at` is when it was asked.
    answered_at = serializers.SerializerMethodField()

    class Meta:
        model = ResolutionItem
        fields = [
            'id', 'fact', 'code', 'params', 'prompt', 'kind', 'doc_type',
            'status', 'source', 'resolution_text', 'created_at', 'resolved_at', 'answered_at',
            'vircle_expected', 'decline_reasons', 'decline_list', 'weight', 'numbers_changed',
        ]
        read_only_fields = fields

    def get_answered_at(self, obj):
        if obj.resolved_by != 'student' or obj.resolved_at is None:
            return None
        return serializers.DateTimeField().to_representation(obj.resolved_at)

    def get_weight(self, obj):
        """Income S2: 'important' or 'useful' (the owner-approved tier table). The student's Action
        Centre sorts, groups and counts by it; the reviewer's Outstanding panel tags Useful items.
        Tone, order and fold only: nothing on the server reads it (ask_tiers.py)."""
        from ..ask_tiers import weight_for
        return weight_for(obj)

    def get_numbers_changed(self, obj):
        """A student-confirmed ``household_size_confirm`` whose numbers are no longer today's (the
        cockpit gives it no tick): the officer's answered list shows a grey note on it. False else."""
        if (obj.code != 'household_size_confirm' or obj.status != 'resolved'
                or obj.resolved_by != 'student'):
            return False
        from ..check2_confirms import household_size_confirmed_now
        return not household_size_confirmed_now(obj.application, item=obj)

    def get_decline_reasons(self, obj):
        """H7 + income S1b: the reason keys a Check 2 document ask accepts for "I don't have this"; []
        when it cannot be declined (a post-award task, a non-document ask, one the student cannot see)."""
        from ..optional_asks import reasons_for
        return reasons_for(obj)

    def get_decline_list(self, obj):
        """Income S1b: which reason list those keys belong to (a document type, or 'general'); the
        front end's label key. None when the ask cannot be declined."""
        from ..optional_asks import is_declinable, list_for
        return list_for(obj) if is_declinable(obj) else None

    def get_vircle_expected(self, obj):
        """Vircle setup task only: the account type Vircle's own birth-year rule expects —
        'principal' (born 2008 or earlier) or 'child'. SERVED, not derived in the browser,
        because the rule lives in vircle.can_register (owner-confirmed against Vircle's
        1-January counting: born 31/12/2008 is 18, born 1/1/2009 is not). None elsewhere."""
        from ..resolution import VIRCLE_CODE
        if obj.code != VIRCLE_CODE:
            return None
        from ..vircle import can_register
        return 'principal' if can_register(obj.application) else 'child'
