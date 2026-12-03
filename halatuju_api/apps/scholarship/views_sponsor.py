"""Phase E: sponsor-facing endpoints — self-registration + own account status.

A sponsor is an ordinary Supabase-authenticated user (signs in like a student),
registers here, and is then VETTED by an admin before getting any access to the
anonymised student pool. These endpoints govern the sponsor's OWN account only —
nothing here exposes student data. All paths are under /api/v1/sponsor/ and are
whitelisted from the NRIC gate (sponsors have no NRIC).
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db.models import Case, IntegerField, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from halatuju.middleware.supabase_auth import SupabaseIsAuthenticated, auth_sub
from halatuju.throttling import PublicCountRateThrottle

from . import pool
from . import in_programme as in_programme_service
from . import referrals as referral_service
from . import sponsor_feed
from . import sponsor_notify
from . import sponsorship as sponsorship_service
from . import sponsor_signup
from . import sponsor_terms
from . import trust as trust_service
from .emails import send_sponsor_interest_admin_email
from .models import Donation, ScholarshipApplication, Sponsor, Sponsorship, StandingGift
from .serializers import (
    GraduationRelaySerializer,
    SponsorPoolCardSerializer, SponsorPoolDetailSerializer,
    SponsorMyStudentDetailSerializer,
    SponsorReferralSerializer,
    SponsorSerializer, SponsorSponsorshipSerializer,
    StandingGiftSerializer,
)

# PDPA consent text version a sponsor accepts at registration. Bump when the
# sponsor consent wording changes (separate from the student CONSENT_VERSION).
SPONSOR_CONSENT_VERSION = '2026-sponsor-draft-1'


def _touch_last_seen(sponsor):
    """Stamp `last_seen_at`, at most once per `SPONSOR_SEEN_THROTTLE_HOURS`.

    Throttled because the question this answers is "is this sponsor still with us?", which
    is measured in days — writing on every portal request would put a pointless UPDATE on a
    read path for no extra information.

    Best-effort by design: swallowed on failure. A sponsor must never see their portal
    break because we could not record that they visited it.
    """
    try:
        hours = getattr(settings, 'SPONSOR_SEEN_THROTTLE_HOURS', 24)
        now = timezone.now()
        if sponsor.last_seen_at and (now - sponsor.last_seen_at) < timedelta(hours=hours):
            return
        # update() not save() — never touches `updated_at`, so a visit does not read as an
        # edit to the account, and it cannot race with a concurrent field write.
        Sponsor.objects.filter(pk=sponsor.pk).update(last_seen_at=now)
        sponsor.last_seen_at = now
    except Exception:   # noqa: BLE001 — telemetry must not break the caller
        pass


def _attribute_referral(data, sponsor):
    """F4: close the invitation this registration answers, if there is one.

    TWO ways in, tried in order: the ``?ref=<code>`` link they clicked, then the invitee
    email we sent the invite to. The code is the stronger signal (they demonstrably came
    through that link), so it wins; the email closes the far commoner case of someone who
    read the invite and then registered on their own — which, until 2026-07-28, left every
    such invitation reading "Invited" for ever.

    Best-effort: an attribution failure must never cost someone their registration.
    """
    try:
        ref = (data.get('ref') or '').strip()
        if ref and referral_service.attribute_referral(ref, sponsor):
            _close_admin_invitation(sponsor)
            return
        referral_service.attribute_referral_by_email(sponsor)
    except Exception:   # noqa: BLE001 — bookkeeping must not break the caller
        pass
    _close_admin_invitation(sponsor)


def _close_admin_invitation(sponsor):
    """Close an ADMIN-EXTENDED sponsor invitation this registration answers.

    Separate from the peer-to-peer `SponsorReferral` above and deliberately so: they are two
    different asks (a fellow sponsor saying "join me" vs the organisation itself inviting), the
    owner keeps them apart on the console, and one closing must not depend on the other having run.

    ⚠ Matched on EMAIL, because an admin invitation deliberately creates no account and carries no
    credential — the address is the only thread between the asking and the arriving. Acceptance
    here means "they registered", NOT "they were approved": vetting stays exactly where it was.
    """
    try:
        from django.utils import timezone as _tz
        from .models import Invitation
        Invitation.objects.filter(
            audience='sponsor', email__iexact=(sponsor.email or '').strip(),
            accepted_at__isnull=True, revoked_at__isnull=True,
        ).update(accepted_at=_tz.now(), sponsor=sponsor)
    except Exception:   # noqa: BLE001 — never costs somebody their registration
        pass


class SponsorMixin:
    """Resolve the Sponsor for the authenticated Supabase user (by UID)."""
    permission_classes = [SupabaseIsAuthenticated]

    def get_sponsor(self, request):
        # ⚠ THE REAL JWT SUBJECT, NEVER `request.user_id` (TD-254). A student's profile alias
        # redirects `user_id` at the auth seam; sponsor identity must not follow it.
        user_id = auth_sub(request)
        if not user_id:
            return None
        return Sponsor.objects.filter(supabase_user_id=user_id).first()

    def require_approved_sponsor(self, request):
        """For pool/browse endpoints (E2+): returns the Sponsor only if approved,
        else None. Keeps the access gate in one place."""
        sponsor = self.get_sponsor(request)
        return sponsor if (sponsor and sponsor.is_approved) else None


class SponsorRegisterView(SponsorMixin, APIView):
    """POST /api/v1/sponsor/register/ — self-register / complete a sponsor account.

    Requires the full registration details: name, phone, source ("how did you find
    us"), and PDPA consent (the password/email are handled by Supabase Auth on the
    client; the JWT proves the account). A Google sponsor lands without phone/source/
    consent and completes them here — so this also UPDATES an existing *incomplete*
    sponsor. An already-complete sponsor is an idempotent no-op (returns unchanged)."""
    def post(self, request):
        supa = getattr(request, 'supabase_user', None) or {}
        # ⚠ The REAL JWT subject (TD-254): a new Sponsor row must be keyed on the login that is
        # actually registering, never on a profile a student alias redirects to.
        user_id = auth_sub(request)
        # A sponsor must be a real signed-in account — reject anonymous guests.
        if not user_id or supa.get('is_anonymous', False):
            return Response({'error': 'not_signed_in'}, status=status.HTTP_400_BAD_REQUEST)

        existing = self.get_sponsor(request)
        # Already fully registered → idempotent no-op (don't re-validate / re-stamp).
        if existing and existing.phone and existing.source and existing.consent_at:
            return Response(SponsorSerializer(existing).data)

        data = request.data
        name = (data.get('name') or (existing.name if existing else '') or '').strip()
        phone = (data.get('phone') or '').strip()
        source = (data.get('source') or '').strip()
        consent = bool(data.get('consent'))

        missing = [f for f, v in (('name', name), ('phone', phone), ('source', source)) if not v]
        if missing:
            return Response({'error': 'missing_fields', 'fields': missing},
                            status=status.HTTP_400_BAD_REQUEST)
        if not consent:
            return Response({'error': 'consent_required'}, status=status.HTTP_400_BAD_REQUEST)

        email = supa.get('email') or (data.get('email') or (existing.email if existing else '') or '').strip()
        organisation = (data.get('organisation') or (existing.organisation if existing else '') or '').strip()
        note = (data.get('note') or (existing.note if existing else '') or '').strip()

        if existing:
            # Complete-details path (e.g. after Google sign-in). Vetting state untouched.
            existing.name = name
            existing.email = existing.email or email
            existing.phone = phone
            existing.source = source
            existing.organisation = organisation
            existing.note = note
            existing.consent_at = timezone.now()
            existing.consent_version = SPONSOR_CONSENT_VERSION
            existing.save()
            _attribute_referral(data, existing)
            # Also called here, not just on create: this path serves a sponsor whose row already
            # exists, so it heals a missing membership rather than assuming create ran first.
            # ⚠ The gifts are RESOLVED, never assumed — `signup_programmes_for` reads the
            # invitation they answered, else the platform's sole active gift, else none (and none
            # writes nothing). Create-only: an existing membership is never downgraded (I3).
            sponsor_signup.open_signup_memberships(existing)
            sponsor_notify.send_welcome(existing)
            return Response(SponsorSerializer(existing).data)

        sponsor = Sponsor.objects.create(
            supabase_user_id=user_id,
            name=name,
            email=email,
            phone=phone,
            source=source,
            organisation=organisation,
            note=note,
            consent_at=timezone.now(),
            consent_version=SPONSOR_CONSENT_VERSION,
            status='pending',
        )
        _attribute_referral(data, sponsor)
        # Onboard them into the gifts they registered for, PENDING — vetting settles them. Without
        # this the account exists but belongs to no gift, so the pool reads empty and no credit
        # can be recorded (the 2026-07-28 gap; see sponsorship.sync_account_membership).
        #
        # ⚠ RESOLVED AFTER `_attribute_referral`, and the ORDER MATTERS: that call closes the
        # admin invitation and links it to this sponsor, and the invitation is where the gifts are
        # stated. Resolving first would read an invitation that had not been matched yet.
        sponsor_signup.open_signup_memberships(sponsor)   # one PENDING row per gift (I3)
        # S3: the first thing we have ever said to a sponsor. Dark until the template is switched
        # on; best-effort either way, so a mail problem can never cost someone their registration.
        sponsor_notify.send_welcome(sponsor)
        # Best-effort: alert the admin there's a new sponsor to vet.
        send_sponsor_interest_admin_email(
            name=sponsor.name, email=sponsor.email,
            organisation=sponsor.organisation, message=sponsor.note, ref=f'sponsor {sponsor.pk}',
        )
        return Response(SponsorSerializer(sponsor).data, status=status.HTTP_201_CREATED)


class SponsorMeView(SponsorMixin, APIView):
    """GET /api/v1/sponsor/me/ — the caller's own sponsor account, or
    {registered: false} if they haven't registered yet.

    Also the ONE place `last_seen_at` is stamped. Every sponsor page calls this, so it is
    the natural heartbeat; the alternative (a stamp per endpoint) would be five places to
    forget. Best-effort and throttled — see `_touch_last_seen`.
    """
    def get(self, request):
        sponsor = self.get_sponsor(request)
        if not sponsor:
            return Response({'registered': False})
        _touch_last_seen(sponsor)
        return Response(SponsorSerializer(sponsor).data)


class SponsorNotificationsView(SponsorMixin, APIView):
    """PATCH /api/v1/sponsor/notifications/ {notify_frequency: realtime|weekly|off}
    — the sponsor sets how often they hear about newly-published students (F3).
    Self-only; available to any registered sponsor (not gated on approval)."""
    def patch(self, request):
        sponsor = self.get_sponsor(request)
        if not sponsor:
            return Response({'error': 'not_registered'}, status=status.HTTP_400_BAD_REQUEST)
        freq = (request.data.get('notify_frequency') or '').strip()
        valid = {c for c, _ in Sponsor.NOTIFY_FREQUENCIES}
        if freq not in valid:
            return Response({'error': 'bad_frequency', 'allowed': sorted(valid)},
                            status=status.HTTP_400_BAD_REQUEST)
        sponsor.notify_frequency = freq
        sponsor.save(update_fields=['notify_frequency', 'updated_at'])
        return Response(SponsorSerializer(sponsor).data)


class SponsorReferralView(SponsorMixin, APIView):
    """GET/POST /api/v1/sponsor/referrals/ — a sponsor invites a prospective sponsor
    (F4). Approved sponsors only (they vouch for the invite). GET lists their own
    invitations + conversion status. POST {invitee_email, invitee_name?, note?}
    records the invite + sends the email (400 `bad_email`). A duplicate still-pending
    invite to the same email is idempotent (no second email)."""
    def get(self, request):
        sponsor = self.require_approved_sponsor(request)
        if not sponsor:
            return Response({'error': 'not_approved'}, status=status.HTTP_403_FORBIDDEN)
        return Response({'referrals': SponsorReferralSerializer(
            referral_service.sponsor_referrals(sponsor), many=True).data})

    def post(self, request):
        sponsor = self.require_approved_sponsor(request)
        if not sponsor:
            return Response({'error': 'not_approved'}, status=status.HTTP_403_FORBIDDEN)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            referral = referral_service.create_referral(
                sponsor,
                invitee_email=data.get('invitee_email', ''),
                invitee_name=data.get('invitee_name', ''),
                note=data.get('note', ''),
            )
        except referral_service.ReferralError as exc:
            return Response({'error': exc.code, 'code': exc.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SponsorReferralSerializer(referral).data, status=status.HTTP_201_CREATED)


class SponsorPoolCountView(APIView):
    """GET /api/v1/sponsor/pool/count/ — PUBLIC count of students currently waiting
    in the anonymised pool, for the F1 sponsor-landing live counter.

    Count ONLY — exposes no student data (not even an id). Behind SPONSOR_POOL_ENABLED:
    while the flag is off (lawyer-gated) it returns {count: 0, enabled: False} so the
    landing hides the counter and the whole sponsor programme stays dark until go-live.
    No auth (a public marketing page calls it); the NRIC gate skips anonymous callers."""
    permission_classes = [AllowAny]
    throttle_classes = [PublicCountRateThrottle]

    def get(self, request):
        if not getattr(settings, 'SPONSOR_POOL_ENABLED', False):
            return Response({'count': 0, 'enabled': False})
        # TD-240. The one pool read in this file with nothing to narrow to: the caller is
        # ANONYMOUS (a public marketing page), so there is no sponsor and no membership.
        # sponsor-fence: none — platform-wide COUNT only, never a row and never an id.
        count = pool.eligible_pool_queryset(ScholarshipApplication).count()
        return Response({'count': count, 'enabled': True})


class _PoolBase(SponsorMixin, APIView):
    """Shared gate for the Phase E2 anonymised pool: the whole pool is behind the
    SPONSOR_POOL_ENABLED flag (off until lawyer sign-off), and only APPROVED
    sponsors may browse. Returns (sponsor, error_response); error is None when OK."""
    def _gate(self, request):
        if not getattr(settings, 'SPONSOR_POOL_ENABLED', False):
            # Don't reveal the feature exists while it's gated off.
            return None, Response({'error': 'pool_not_available'}, status=status.HTTP_404_NOT_FOUND)
        sponsor = self.require_approved_sponsor(request)
        if not sponsor:
            return None, Response({'error': 'not_approved'}, status=status.HTTP_403_FORBIDDEN)
        return sponsor, None


class SponsorPoolListView(_PoolBase):
    """GET /api/v1/sponsor/pool/ — the anonymised student pool for an approved
    sponsor. Each card is an allowlist of non-identifying fields only."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        # The DISPLAY pool includes just-funded students (grace window) shown as read-only
        # "Sponsored" cards — not the strict fundable set (see pool.display_pool_queryset).
        # Annotate the funded-so-far total (sum of HOLDING sponsorships) once per row so
        # the funding-bar field doesn't fire a per-card aggregate across the grid.
        # ORDER (owner 2026-07-21): unfunded ('recommended') cards first, then the just-sponsored
        # grace-window cards — one list, no separator. Within each group, newest-relevant-event
        # first (a funded card by when it was sponsored = awarded_at; an open one by when it entered
        # the pool = recommended_at). Sorting is server-side, so no timestamp leaks to the card.
        # Programme fence: only the gifts this sponsor is accepted into (platform
        # programme layer). No approved membership → an empty pool, never the platform's.
        qs = pool.for_sponsor(
            pool.display_pool_queryset(ScholarshipApplication), sponsor,
        ).annotate(
            funded_total=Sum('sponsorships__amount',
                             filter=Q(sponsorships__status__in=Sponsorship.HOLDING)),
            _unfunded_first=Case(When(status='recommended', then=Value(0)),
                                 default=Value(1), output_field=IntegerField()),
            _pool_ts=Coalesce('awarded_at', 'recommended_at'),
        ).order_by('_unfunded_first', '-_pool_ts')
        return Response({'students': SponsorPoolCardSerializer(qs, many=True).data})


def _fenced_pool_app(sponsor, ref):
    """TD-074: the display-pool application behind ``ref`` for THIS sponsor, or None. The ref is
    resolved only among the ids already inside the sponsor's programme fence, so the detail and the
    fund action share one lookup and one answer for "not yours" and "no such student"."""
    fenced = pool.for_sponsor(pool.display_pool_queryset(ScholarshipApplication), sponsor)
    app_id = pool.resolve_ref(fenced.values_list('id', flat=True), ref)
    if app_id is None:
        return None
    return fenced.filter(id=app_id).first()


class SponsorPoolDetailView(_PoolBase):
    """GET /api/v1/sponsor/pool/<ref>/ — one anonymised student (card + the
    generated anonymous blurb). 404 unless the student is currently pool-eligible.
    TD-074: keyed by the opaque ``ref`` (S-XXXXXX), never the raw application id."""
    def get(self, request, ref):
        sponsor, err = self._gate(request)
        if err:
            return err
        # Display pool (incl. just-funded grace-window cards) — a funded student's detail stays
        # viewable (read-only) for the window; the fund action itself remains gated by is_fundable.
        # Programme-fenced: a student in a gift this sponsor isn't accepted into reads as
        # not_found, never as forbidden — an existence leak would defeat the fence. The ref is
        # resolved INSIDE the fence, so a guessed/copied ref outside it is simply not found.
        app = _fenced_pool_app(sponsor, ref)
        if not app:
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(SponsorPoolDetailSerializer(app).data)


class SponsorMyStudentDetailView(_PoolBase):
    """GET /api/v1/sponsor/my-students/<ref>/ — the detail of a student the CALLER sponsors
    (``ref`` = the student's opaque pool ref, TD-074; never the raw application id), at ANY
    lifecycle status. Unlike the discovery-pool detail this serves
    a student the sponsor has already funded — including past the grace window when they've dropped
    off the pool. Gated to the caller's OWN sponsorship (404 otherwise, so it can't be used to probe
    other students); read-only — no funding controls. Returns the sponsorship + student card + the
    generated anon PROFILE."""
    def get(self, request, ref):
        sponsor, err = self._gate(request)
        if err:
            return err
        # TD-074: the ref is resolved over the caller's OWN sponsorships only.
        app_id = pool.resolve_ref(
            set(sponsor.sponsorships.values_list('application_id', flat=True)), ref)
        if app_id is None:
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        sponsorship = (sponsor.sponsorships
                       .filter(application_id=app_id)
                       .select_related('application', 'application__sponsor_profile', 'application__profile')
                       .order_by('-offered_at')
                       .first())
        if sponsorship is None:
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(SponsorMyStudentDetailSerializer(sponsorship).data)


class SponsorWalletView(_PoolBase):
    """GET /api/v1/sponsor/wallet/ — directed-giving balance + donations + the
    sponsor's holding allocations."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        donations = [
            {'amount': str(d.amount), 'reference': d.reference, 'created_at': d.created_at}
            for d in sponsorship_service.visible_donations(sponsor)
        ]
        holding = sponsor.sponsorships.filter(status__in=Sponsorship.HOLDING).select_related(
            'application', 'application__profile', 'application__sponsor_profile')
        return Response({
            # DISPLAY total across every wallet this sponsor holds. Each ringgit is
            # restricted to the programme it was given to, so this figure is never a
            # spend authority — funding checks call sponsor_balance(sponsor, programme).
            'balance': str(sponsorship_service.sponsor_available_total(sponsor)),
            'balances': [
                {'programme': p.code if p else None,
                 'programme_name': p.name_en if p else '',
                 'available': str(bal)}
                for p, bal in sponsorship_service.sponsor_programme_balances(sponsor)
            ],
            'donations': donations,
            'sponsorships': SponsorSponsorshipSerializer(holding, many=True).data,
        })


class SponsorImpactView(_PoolBase):
    """GET /api/v1/sponsor/impact/ — aggregate giving impact for the My Giving
    dashboard (R2): total given, students supported/active/graduated, semesters
    completed, and the donut breakdown (committed/completed/available). Counts +
    money ONLY — allowlist-safe, no student identity. Behind SPONSOR_POOL_ENABLED +
    approved-sponsor (via _gate)."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        return Response(sponsorship_service.sponsor_impact(sponsor))


class SponsorStatementView(_PoolBase):
    """GET /api/v1/sponsor/statement/ — R4: the giving statement's two ledgers —
    donations INTO the trust + gifts OUT to students (anonymous ref only). Money +
    refs only, allowlist-safe. Behind SPONSOR_POOL_ENABLED + approved-sponsor."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        return Response(sponsorship_service.sponsor_statement(sponsor))


class SponsorActivityView(_PoolBase):
    """GET /api/v1/sponsor/activity/ — R3: a time-ordered feed of THIS sponsor's
    own students' lifecycle events (funded/accepted/semester/graduated/thank-you),
    each carrying the anonymous ``ref`` only. Allowlist-safe, flag + approval gated."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        return Response({'events': sponsor_feed.sponsor_activity(sponsor)})


class SponsorCommunityView(_PoolBase):
    """GET /api/v1/sponsor/community/ — R3: programme-wide belonging counts for the
    My Giving community strip (approved sponsors · students supported · still waiting).
    Counts only, nothing identifying. Flag + approval gated."""
    def get(self, request):
        _, err = self._gate(request)
        if err:
            return err
        return Response(sponsor_feed.community_stats())


class SponsorTrustView(_PoolBase):
    """GET /api/v1/sponsor/trust/ — R5: the Trust & Transparency hub content
    (who-we-are / governance / sources & uses / independent assurance) + live
    community counts, and the sponsor's organisation's volunteer totals (#69). Counts only — no
    student, staff or sponsor identity, allowlist-safe by construction. Behind SPONSOR_POOL_ENABLED +
    approved-sponsor (via _gate)."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        return Response(trust_service.get_trust_content(sponsor))


class SponsorStandingGiftView(_PoolBase):
    """GET/PUT /api/v1/sponsor/standing-gift/ — R6 AutoSponsor. The sponsor's own
    standing-gift config (field/state prefs + optional per-student cap + active).
    GET returns the config (``configured: false`` if none set). PUT upserts it.
    The sponsor's own settings only — no student data. Each allocation still
    produces an OFFERED sponsorship the student must accept (no real money moves).
    Behind SPONSOR_POOL_ENABLED + approved-sponsor (via _gate)."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        sg = StandingGift.objects.filter(sponsor=sponsor).first()
        if sg is None:
            return Response({'configured': False, 'active': False})
        return Response({'configured': True, **StandingGiftSerializer(sg).data})

    def put(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        data = request.data if isinstance(request.data, dict) else {}
        ser = StandingGiftSerializer(data=data)
        ser.is_valid(raise_exception=True)
        sg, _ = StandingGift.objects.update_or_create(
            sponsor=sponsor, defaults=ser.validated_data)
        return Response({'configured': True, **StandingGiftSerializer(sg).data})


class SponsorGraduationMessagesView(_PoolBase):
    """GET /api/v1/sponsor/graduation-messages/ — the staff-approved graduation
    thank-yous from the students this sponsor actively funds (F9a). Each is *"a
    message from a student you supported"*, linked ONLY to the anonymous ``ref`` —
    never the student's identity, never a reply channel. Behind SPONSOR_POOL_ENABLED
    + approved-sponsor (via _gate); allowlist by construction (GraduationRelaySerializer)."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        messages = in_programme_service.approved_messages_for_sponsor(sponsor)
        return Response({'messages': GraduationRelaySerializer(messages, many=True).data})


class SponsorDonateView(_PoolBase):
    """POST /api/v1/sponsor/wallet/donate/ {amount} — **MOCK** donation (dev/dummy
    only; the real toyyibPay integration is a later, gated step). A donation is
    final and credits the sponsor's balance.

    ⚠ **GATED OFF BY DEFAULT (TD-258, 2026-09-18) AND NEVER TO BE SWITCHED ON IN
    PRODUCTION.** This endpoint mints a CONFIRMED, programme-less credit out of nothing —
    self-minted spendable balance — which is fine on dummy data and is real money's shape
    everywhere else. The real money-in path in production is the admin wallet credit
    (`sponsorship.record_admin_credit` → the maker/approver sign-off chain), never this.

    The flag is checked BEFORE `_gate`, and the refusal is `_gate`'s own hidden-feature
    answer — 404 `pool_not_available` — so a caller cannot tell a switched-off mock from a
    route that was never wired. Naming the mock in the error would advertise it."""
    def post(self, request):
        if not getattr(settings, 'SPONSOR_MOCK_DONATIONS_ENABLED', False):
            return Response({'error': 'pool_not_available'}, status=status.HTTP_404_NOT_FOUND)
        sponsor, err = self._gate(request)
        if err:
            return err
        try:
            amount = Decimal(str(request.data.get('amount')))
        except (InvalidOperation, TypeError):
            return Response({'error': 'invalid_amount'}, status=status.HTTP_400_BAD_REQUEST)
        if amount <= 0:
            return Response({'error': 'invalid_amount'}, status=status.HTTP_400_BAD_REQUEST)
        Donation.objects.create(sponsor=sponsor, amount=amount, reference='mock')
        return Response({'balance': str(sponsorship_service.sponsor_available_total(sponsor))},
                        status=status.HTTP_201_CREATED)


class SponsorFundView(_PoolBase):
    """POST /api/v1/sponsor/pool/<ref>/fund/ — fund a student IN FULL for their
    admin-set award amount → an 'offered' award (1:1, full-or-nothing for now).

    **THE RULE (TD-258, 2026-09-18): the fence decides what is VISIBLE, the service decides
    what is FUNDABLE.** Everything the sponsor may not SEE is ONE answer — 404 `not_found`
    — so an id that holds no row, an id in a gift they were never accepted into, and an id
    that exists but is not in the pool are INDISTINGUISHABLE. Until today this view fetched
    the application straight off the model manager by bare id, and so told those three
    apart — an existence-and-state oracle over every tenant's students.

    ⚠ It resolves through the **DISPLAY** pool, the same seam and the same set as its
    sibling `SponsorPoolDetailView` — deliberately NOT the stricter fundable set. What a
    sponsor can act on must be exactly what they can see: a just-funded grace-window card
    is on their screen as a full-bar "Sponsored" card, so answering `not_fundable` for it
    tells them nothing the card did not, while a 404 would claim a student they are
    looking at does not exist. Fundability stays where it belongs, in
    `award_and_notify` → `fund_student` → `is_fundable`.

    Distinctions therefore survive only INSIDE the visible pool, where they are useful and
    leak nothing: `insufficient_balance` is news about the caller's own wallet, and
    `not_fundable` is news about a card whose state they can already read."""
    def post(self, request, ref):
        sponsor, err = self._gate(request)
        if err:
            return err
        app = _fenced_pool_app(sponsor, ref)
        if app is None:
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        try:
            sponsorship = sponsorship_service.award_and_notify(sponsor, app)
        except sponsorship_service.SponsorshipError as e:
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SponsorSponsorshipSerializer(sponsorship).data, status=status.HTTP_201_CREATED)


class SponsorSponsorshipsView(_PoolBase):
    """GET /api/v1/sponsor/sponsorships/ — the sponsor's holding allocations
    (offered/active), each as the anonymised student card + money/status."""
    def get(self, request):
        sponsor, err = self._gate(request)
        if err:
            return err
        qs = sponsor.sponsorships.filter(status__in=Sponsorship.HOLDING).select_related(
            'application', 'application__profile', 'application__sponsor_profile')
        return Response({'sponsorships': SponsorSponsorshipSerializer(qs, many=True).data})


class SponsorCancelOfferView(_PoolBase):
    """POST /api/v1/sponsor/sponsorships/<pk>/cancel/ — withdraw an OFFERED award within the
    cool-off, i.e. before the good-news email has gone out; the amount returns to the sponsor's
    balance and the student reverts to 'recommended' (back in the pool). Once the student has been
    emailed the award, cancelling is refused (400 ``already_notified``)."""
    def post(self, request, pk):
        sponsor, err = self._gate(request)
        if err:
            return err
        try:
            s = sponsorship_service.cancel_offer(sponsor, pk)
        except sponsorship_service.SponsorshipError as e:
            if e.code == 'not_found':
                return Response({'error': e.code}, status=status.HTTP_404_NOT_FOUND)
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SponsorSponsorshipSerializer(s).data)

# ── Sponsor terms (T3) ───────────────────────────────────────────────────────
# What a sponsor reads and accepts. SIGNED-IN ONLY (owner: "These terms cannot be reached by
# outsiders") — the public /terms page carries the short summary an outsider gets.

class _TermsBase(SponsorMixin, APIView):
    """Any registered sponsor may read the terms, including one still pending vetting.

    Deliberately NOT `require_approved_sponsor`: acceptance is part of onboarding, and a sponsor
    waiting on vetting should be able to read what they will be agreeing to.
    """
    def _sponsor_or_error(self, request):
        sponsor = self.get_sponsor(request)
        if sponsor is None:
            return None, Response({'error': 'not_registered'}, status=status.HTTP_404_NOT_FOUND)
        return sponsor, None


class SponsorTermsView(_TermsBase):
    """GET /api/v1/sponsor/terms/ — the active version, plus where this sponsor stands with it.

    Readable at ANY time, not just while the gate is up: half of TD-186 is that a sponsor could
    never re-read what they had agreed to.
    """
    def get(self, request):
        sponsor, err = self._sponsor_or_error(request)
        if err:
            return err
        terms = sponsor_terms.active_version()
        if terms is None:
            return Response({'terms': None, 'state': sponsor_terms.acceptance_state(sponsor)})
        locale = request.query_params.get('locale') or 'en'
        row = sponsor_terms.acceptance_for(sponsor, terms)
        return Response({
            'terms': sponsor_terms.document(terms, locale),
            'state': sponsor_terms.acceptance_state(sponsor),
            # What they signed, if they did — never a grandfathered row's blank name.
            'signed_name': row.signed_name if (row and row.basis == 'accepted') else '',
            'accepted_at': row.accepted_at if (row and row.basis == 'accepted') else None,
        })


class SponsorTermsQuizView(_TermsBase):
    """GET /api/v1/sponsor/terms/quiz/ — the checkpoints for the active version.

    ⚠ The `correct` index IS returned. This is a comprehension check, not an exam: the whole design
    is that a wrong answer explains itself and lets them try again, unlimited, so hiding the answer
    would buy nothing and cost a round trip per attempt.
    """
    def get(self, request):
        sponsor, err = self._sponsor_or_error(request)
        if err:
            return err
        terms = sponsor_terms.active_version()
        if terms is None:
            return Response({'error': 'no_active_terms'}, status=status.HTTP_404_NOT_FOUND)
        locale = request.query_params.get('locale') or 'en'
        return Response({
            'version': terms.version,
            'checkpoints': sponsor_terms.quiz_checkpoints(terms, locale),
        })


class SponsorTermsAcceptView(_TermsBase):
    """POST /api/v1/sponsor/terms/accept/ {version, signed_name, locale?}.

    Typing a name IS the signature. A version that changed while they were reading returns
    **409 version_changed** so the client re-fetches and re-takes rather than recording an
    acceptance of wording nobody saw — the same guard the student comprehension flow uses.
    """
    def post(self, request):
        sponsor, err = self._sponsor_or_error(request)
        if err:
            return err
        terms = sponsor_terms.active_version()
        if terms is None:
            return Response({'error': 'no_active_terms'}, status=status.HTTP_404_NOT_FOUND)

        posted = (request.data.get('version') or '').strip()
        if posted and posted != terms.version:
            return Response({'error': 'version_changed', 'version': terms.version},
                            status=status.HTTP_409_CONFLICT)
        try:
            sponsor_terms.record_acceptance(
                sponsor, terms,
                signed_name=request.data.get('signed_name') or '',
                locale=request.data.get('locale') or 'en',
                ip_address=_client_ip(request),
            )
        except sponsor_terms.SponsorTermsError as exc:
            return Response({'error': exc.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(SponsorSerializer(sponsor).data)


def _client_ip(request):
    """The caller's address for the acceptance record: `request_ip.signer_ip` (the rightmost
    X-Forwarded-For hop, kept only when it parses as an address; TD-429, A1.9)."""
    from .request_ip import signer_ip
    return signer_ip(request)
