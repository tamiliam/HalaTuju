"""The student's consent."""
import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from halatuju.middleware.supabase_auth import SupabaseIsAuthenticated
from .. import request_ip
from ..card_blocks import verdict_of
from ..card_notes import card_notes, student_notes
from ..document_snapshot import snapshot_unless_open
from ..models import Consent
from ..read_errors import ic_second_opinion_deferred
from ..serializers import ConsentCreateSerializer, ConsentSerializer
from ..services.consent_blockers import CHECKS_UNAVAILABLE, FAIL_SOFT_ERRORS
from ..services.income_gate import income_gate
from ..services import (
    consent_blockers,
    CONSENT_VERSION,
    is_minor,
    reconcile_income_route,
    record_consent,
)
from .common import _current_application

logger = logging.getLogger(__name__)


#: TD-1024: a brother's or sister's earner IC (the salary route tags it ``parent_ic`` too) is not the parent's.
_SIBLINGS = ('brother', 'sister')


def _consent_parent_ic(documents):
    """The ONE readable ``parent_ic`` the guardian's typed name and NRIC are held against (GET and POST alike).

    ``documents`` come in the model's order (``SNAPSHOT_ORDER``: newest upload first, then highest id), and the
    first readable one wins, as before. TD-1024: a sibling-tagged IC counts only when no other readable parent IC
    is on file. Before, the newest won even when it was a brother's, so he could type his own name and NRIC, call
    himself the father, and pass. With no other IC on file, the sibling's is still read (else nothing is checked)."""
    readable = [d for d in documents if d.doc_type == 'parent_ic' and d.vision_run_at and not d.vision_error]
    return min(readable, key=lambda d: d.household_member in _SIBLINGS, default=None)   # min keeps the first


def _consent_gate(app):
    """``consent_blockers``, but a fault of ours gives the system block ``checks_unavailable`` (logged, no
    PII) instead of a 500 (P2c review r1 finding 4). Never empty on a fault: consent stays refused."""
    try:
        return consent_blockers(app)
    except FAIL_SOFT_ERRORS:
        logger.exception('consent gate failed for application %s', app.pk)
        return [CHECKS_UNAVAILABLE]


def _income_reasons(app):
    """What the student's words need beside the income code (``income_gate``): codes, the earner, the document
    type. Never points, never an officer-only reason. Empty on a fault: the gate's own list says why."""
    try:
        return income_gate(app)['reasons']
    except FAIL_SOFT_ERRORS:
        logger.exception('consent page: income reasons failed for application %s', app.pk)
        return []


class ConsentView(APIView):
    """GET consent status / POST record consent (guardian gate for minors)."""
    permission_classes = [SupabaseIsAuthenticated]

    def get(self, request):
        app = _current_application(request.user_id)
        consents = Consent.objects.filter(application=app, is_active=True) if app else Consent.objects.none()
        # S19: surface the bits the FE needs to render the parent-voice consent
        # text (student name + masked NRIC + pronoun) and run the live name+NRIC
        # mismatch check (parent_ic Vision OCR). Keeps the FE to one fetch.
        from ..services import gender_from_nric
        profile = app.profile if app else None
        student_nric = (getattr(profile, 'nric', '') or '') if profile else ''
        gender = gender_from_nric(student_nric) if profile else None
        parent_ic = _consent_parent_ic(app.documents.filter(superseded_at__isnull=True)) if app else None
        if parent_ic is not None and ic_second_opinion_deferred(parent_ic):
            parent_ic = None    # TD-400: half a read gives no live "doesn't match"; the POST says try later
        blockers, notes, income_reasons = ['no_application'], [], []
        if app:
            with snapshot_unless_open(app):
                # #90 P2c: the gate and the card notes read ONE verdict, built once for this request.
                if app.profile_completed_at is None:
                    try:
                        app._cached_verdict = verdict_of(app)
                        notes = student_notes(card_notes(app))
                    except FAIL_SOFT_ERRORS:  # P2c review r1 finding 4: no 500, the gate says why
                        logger.exception('consent page: card notes failed for application %s', app.pk)
                        notes = []
                blockers = _consent_gate(app)
                income_reasons = _income_reasons(app)
        return Response({
            'is_minor': is_minor(profile) if profile else False,
            'consent_version': CONSENT_VERSION,
            'consents': ConsentSerializer(consents, many=True).data,
            # Student context for the parent-voice consent text — pure interpolation
            # values; the consent body itself lives in the FE i18n bundle.
            'student_name': (getattr(profile, 'name', '') or '') if profile else '',
            'student_nric': student_nric,
            'student_gender': gender or '',  # '' if NRIC unparseable; FE falls back to "they/their"
            # Parent IC Vision values for the FE's live mismatch check (only
            # populated when parent_ic is uploaded + OCR has run).
            'parent_ic_vision_nric': (parent_ic.vision_nric or '') if parent_ic else '',
            'parent_ic_vision_name': (parent_ic.vision_name or '') if parent_ic else '',
            # Every unmet precondition for giving consent (empty = ready). The FE
            # renders these as a checklist and keeps the consent button disabled
            # until it's empty; the POST enforces the same list (defence-in-depth).
            'blockers': blockers,
            # #90 P2c: the rows under the Identity / Academic / Pathway cards (codes; the FE words them).
            # Before submit only (after submit nothing new blocks).
            'card_notes': notes,
            # #90 P2f2d1a: why the Income card is red, as codes (an amount that cannot be read, the limit).
            'income_reasons': income_reasons,
        })

    def post(self, request):
        app = _current_application(request.user_id)
        if app is None:
            return Response({'error': 'No shortlisted application.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = ConsentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        # Consent is the FINAL step: the profile must be complete, the required
        # documents uploaded, and the uploaded IC must be readable + match the
        # student's name/NRIC. Return ALL outstanding items at once so the student
        # can fix them in one pass (the FE shows the same list). Hard block. A fault of ours is the
        # system block ``checks_unavailable``: still a refusal, never a 500 (P2c review r1 finding 4).
        blockers = _consent_gate(app)
        if blockers:
            return Response(
                {'error': 'consent_not_ready', 'blockers': blockers},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if is_minor(app.profile):
            # S17: guardian must give the consent (not the minor).
            # S19: typed NRIC also required (alongside name + relationship).
            if (d['granted_by'] != 'guardian'
                    or not d['guardian_name'].strip()
                    or not d['guardian_relationship'].strip()
                    or not d['guardian_nric'].strip()):
                return Response(
                    {'error': 'A guardian must consent for applicants under 18 '
                              '(name + NRIC + relationship required).'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # S17: the guardian's IC must already be uploaded — without it the
            # attested identity is unverifiable. Block at consent submit time.
            present_qs = app.documents.filter(superseded_at__isnull=True)
            present = {d2.doc_type for d2 in present_qs}
            if 'parent_ic' not in present:
                return Response(
                    {'error': 'parent_ic_required',
                     'message': "Please upload your IC photo in Documents "
                                "(step 4) before signing this consent."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # S19: hard-gate the typed name + NRIC against the parent_ic Vision
            # OCR. Was a soft anomaly flag in S17; lawyers won't accept anyone
            # being able to type a fake parent name in someone else's session,
            # so this is now a 400 block. The FE pre-checks on the same data
            # so the toggle stays disabled — backend is defence-in-depth.
            from ..identity import GUARANTOR_IC_PENDING, guarantor_mismatch   # bursary's comparison too
            parent_ic = _consent_parent_ic(present_qs)    # TD-1024: a sibling's IC is not the parent's
            why = parent_ic and guarantor_mismatch(parent_ic, d['guardian_name'], d['guardian_nric'])
            if why:   # TD-400: a value differing from a card our outage left half-read is "try later"
                return Response(
                    {'error': why,
                     'message': "Our document-check service is temporarily unavailable. Please try again later."
                                if why == GUARANTOR_IC_PENDING else
                                f"The {'NRIC' if 'nric' in why else 'name'} you typed doesn't match the IC you "
                                "uploaded. Please check both."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Non-parent guardians (grandparent / legal guardian / sibling /
            # relative) MAY upload a guardianship letter, but it is no longer
            # required — the letter is optional, not a hard block.
        consent = record_consent(
            app,
            consent_type=d['consent_type'],
            locale=d['locale'],
            granted_by=d['granted_by'],
            guardian_name=d['guardian_name'],
            guardian_relationship=d['guardian_relationship'],
            guardian_nric=d.get('guardian_nric', ''),
            ip=request_ip.signer_ip(request),
        )
        # Silently align the income route with whichever evidence actually cleared the gate (a
        # valid dispositive STR vs a complete salary cluster), so the officer's verdict reads the
        # correct route rather than a false route-mismatch red. Audit-logged, never re-blocks.
        reconcile_income_route(app, by='auto_consent')
        return Response(ConsentSerializer(consent).data, status=status.HTTP_201_CREATED)
