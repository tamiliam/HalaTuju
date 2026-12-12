"""Phase E2 — the anonymised sponsor discovery pool.

Pure, deterministic helpers for *who* is in the pool and *what non-identifying*
summary a sponsor may see. The hard safety boundary is here + in the allowlist
serializers: a sponsor never sees a name/NRIC/address/phone/email/school/photo.

Eligibility (decided with the user): a student appears in the pool when their
``SponsorProfile`` is **anon-published** AND the application has an **active
share_with_sponsors consent** (consent IS the opt-in). The whole pool is also
gated behind the ``SPONSOR_POOL_ENABLED`` flag (off until lawyer sign-off).
"""
import hashlib
import re

from apps.courses import public as courses_public

from .school_names import school_name_core
from .shortlisting import count_spm_a_grades

# Fixed salt so a student's public alias is stable across deploys but not a
# guessable/sequential id (avoids leaking pool size or application order).
_REF_SALT = 'halatuju-sponsor-pool-v1'

SHARE_CONSENT_TYPE = 'share_with_sponsors'


def pool_ref(application_id):
    """A stable, non-sequential, non-identifying alias for a pooled student,
    e.g. ``S-A3F9C1``. Derived from the application id via a salted hash."""
    digest = hashlib.sha256(f'{_REF_SALT}:{application_id}'.encode()).hexdigest()
    return f'S-{digest[:6].upper()}'


_REF_RE = re.compile(r'^S-[0-9A-F]{6}$')


def resolve_ref(ids, ref):
    """TD-074: the application id behind a sponsor-facing ``ref`` — or None.

    ``ids`` MUST already be fenced to what the caller may see (``for_sponsor`` over the display
    pool, or the sponsor's own sponsorships): the ref is matched ONLY inside it, so a ref copied or
    computed for another programme's student resolves to nothing — the same 404 as a ref that never
    existed. A raw numeric id (the pre-TD-074 link) fails the format check and also resolves to
    nothing. Two ids sharing a ref (a 24-bit collision) resolve to None too: an ambiguous ref is
    never opened or funded. Case-insensitive, so the lowercased email link works."""
    norm = (ref or '').strip().upper()
    if not _REF_RE.match(norm):
        return None
    hits = {i for i in ids if pool_ref(i) == norm}   # a set: a join may repeat an id
    return next(iter(hits)) if len(hits) == 1 else None


def academic_band(profile):
    """A coarse, non-identifying academic summary string for the card.
    SPM → A-count; STPM → PNGK. Returns '' when unknown.

    A summary of results, so it reads `results_held` — held on the declaration by Now sprint 4,
    switched the same day on the owner's ruling (2026-10-02, TD-324: 68 live agree, 1 Form Six
    explorer now reads 'SPM · N As' instead of a bare 'STPM', 0 declared-SPM students with a
    recorded STPM completion whose card would turn to 'STPM · PNGK x').

    Third results route S2a: Matriculation / Asasi / Diploma read as STPM-equivalent:
    'Matriculation · CGPA 3.47' (the OVERALL CGPA, 2 decimals), or the bare name when there is no
    usable CGPA. `emails.sponsor_cards._acad_score` parses this line."""
    if profile is None:
        return ''
    held = courses_public.results_held(profile)
    if held == 'stpm':
        cgpa = courses_public.stpm_cgpa_of(profile)      # CGPA sprint C2: from the grades, else the stored figure
        return f'STPM · PNGK {cgpa}' if cgpa is not None else 'STPM'
    if held in courses_public.THIRD_ROUTE:
        label = courses_public.QUALIFICATION_LABELS[held]
        cgpa = courses_public.overall_cgpa(profile)
        return f'{label} · CGPA {cgpa:.2f}' if cgpa is not None else label
    a = count_spm_a_grades(courses_public.spm_grades_for(profile))
    return f"SPM · {a} A{'' if a == 1 else 's'}"


def has_active_share_consent(application):
    """True if an active share_with_sponsors consent exists for this application."""
    return application.consents.filter(
        consent_type=SHARE_CONSENT_TYPE, is_active=True,
    ).exists()


# F2/F9a: a coarse, non-identifying progress signal a sponsor sees for a student
# they fund. A student isn't "in progress" until they're actually sponsored; once
# sponsored, the band is DERIVED from their latest SemesterResult (F9a) — the
# uploaded slip stays myNADI-only, only this coarse band crosses. This is the single
# source of truth for the band (no stored column to drift). Reading the model
# directly (not via in_programme) keeps the allowlist serializer free of any
# in_programme import.
PROGRESS_STATES = ('on_track', 'semester_completed', 'needs_attention', 'graduated')

# Post-award lifecycle (roadmap docs/scholarship/post-award-lifecycle-plan.md):
# A funder has committed (or the student is in-programme / closed) → no longer in the sponsor
# DISCOVERY pool. A 'recommended' student is still poolable, awaiting a funder.
IN_PROGRAMME_OR_BEYOND = ('awarded', 'active', 'maintenance', 'closed')
# The funded in-programme states a progress band applies to (active = executed/pre-payout;
# maintenance = funded).
FUNDED_STATES = ('active', 'maintenance')


def derive_progress_state(application):
    """The student's progress band, or None when there's nothing to report yet
    (not in-programme). Bands (from the latest ACCEPTED SemesterResult, non-identifying):
    ``graduated`` (the result marks graduation) > ``needs_attention`` (CGPA strictly below the
    organisation's ``maintenance_failing_cgpa`` — the staff standing ``failing``) >
    ``semester_completed`` (a CGPA is recorded) > ``on_track`` (in-programme, no result yet, or a
    result with no CGPA)."""
    # S4a: on the maintenance predicate (an awarded student with a live wallet now reads on_track,
    # not None), and only an ACCEPTED result moves the band — never a self-reported, unreviewed one.
    # S4a review M2: ONE line for both audiences — `standing.is_failing` (was a fixed `<= 2.0` here,
    # so 2.00 itself read "needs attention" to a sponsor while staff called it underperforming).
    from .maintenance_scope import is_in_maintenance
    from .results_review import latest_accepted
    from .standing import is_failing
    if not is_in_maintenance(application):
        return None
    latest = latest_accepted(application)   # M3: `-created_at, -id` — a tie never flips the band
    if latest is None:
        return 'on_track'
    if latest.graduated:
        return 'graduated'
    if latest.cgpa is not None and is_failing(latest.cgpa, application.owning_organisation):
        return 'needs_attention'
    if latest.cgpa is not None:
        return 'semester_completed'
    return 'on_track'


# Closure reasons that mean the student LEFT before finishing (vs 'graduated'/'completed' = positive).
# 'stalled' (TD-352): an officer closed a case that stopped moving — for a funded student that is a
# discontinuation, never 'on track'.
_NEGATIVE_CLOSURES = ('withdrawn', 'lapsed', 'terminated', 'stalled')
# The application statuses a portfolio (post-acceptance) badge applies to. A 'recommended' discovery
# card returns None immediately (no query), so this is safe to compute across the whole pool grid.
_PORTFOLIO_STATES = ('awarded', 'active', 'maintenance', 'closed', 'withdrawn')


def supported_semesters(application):
    """How many SEMESTERS this bursary funds, or None when unknown. The owner-set
    ``supported_semesters`` wins; otherwise the heuristic ``award_amount // 1000`` (RM1,000 ≈ one
    semester — STPM 3 / continuing-STPM 1 / Matric-Asasi-others 2, for the amounts in use today).
    Pure; used by the 'Semester completed' badge (results uploaded >= this)."""
    if application is None:
        return None
    explicit = getattr(application, 'supported_semesters', None)
    if explicit is not None:
        return explicit
    amt = getattr(application, 'award_amount', None)
    if amt is None:
        return None
    try:
        n = int(amt // 1000)
    except (TypeError, ValueError):
        return None
    return n or None


def sponsor_portfolio_status(application):
    """The SINGLE sponsor-facing lifecycle badge for a student in the portfolio, priority-ordered so
    exactly one shows (owner 2026-07-21). Distinct from the academic ``derive_progress_state``:
      ``discontinued``       — dropped out / withdrew / terminated (a negative close, or status=withdrawn)
      ``graduated``          — finished the whole programme
      ``paused``             — support paused (maintenance on_hold; repeated shortfall → money held)
      ``semester_completed`` — the SUPPORTED semesters are done (results >= supported_semesters, or a
                               manual 'completed' close); the student carries on beyond the support
      ``needs_attention``    — a dip below the academic line, or an admin at-risk (probation) flag
      ``on_track``           — funded, in good standing (default)
    Returns None for a not-yet-accepted / non-funded case (e.g. a 'recommended' discovery card, or a
    rejected one) — 'Awaiting acceptance' is decided on the FRONTEND from the sponsorship 'offered'
    status, not here. Pure; one status read + (only when it reaches the semester check) one count."""
    if application is None or application.status not in _PORTFOLIO_STATES:
        return None
    from .maintenance import is_on_hold
    status = application.status
    reason = (getattr(application, 'closure_reason', '') or '')
    if status == 'withdrawn' or (status == 'closed' and reason in _NEGATIVE_CLOSURES):
        return 'discontinued'
    if reason == 'graduated' or derive_progress_state(application) == 'graduated':
        return 'graduated'
    if is_on_hold(application):
        return 'paused'
    sup = supported_semesters(application)
    from .results_review import accepted_count
    if reason == 'completed' or (sup and accepted_count(application) >= sup):
        return 'semester_completed'
    if (derive_progress_state(application) == 'needs_attention'
            or getattr(application, 'maintenance_substate', '') == 'probation'):
        return 'needs_attention'
    return 'on_track'


def profile_published(application):
    """THE ONE HOME of "this sponsor profile is published" (S6e part 1a-B; Wipe Guard, 11 Dec 2026): the
    anonymised write-up an admin reviewed and published (`publish_profile_to_pool`). A draft, an unreviewed
    or a reopened (`reopen` sets `anon_published` back to False) profile is NOT published. `is_pool_eligible`
    and a mentor's scholar file (`scholars.mentor_file_payload`) read it; the pool querysets below are the SQL
    form of the same flag (`sponsor_profile__anon_published=True`)."""
    sp = getattr(application, 'sponsor_profile', None)
    return sp is not None and bool(sp.anon_published)


def is_pool_eligible(application):
    """A single application is poolable iff its SponsorProfile is anon-published, it is in
    the QC-cleared ``recommended`` stage, AND it has an active share_with_sponsors consent.

    A student is sponsor-visible ONLY at ``recommended`` — the single stage between QC
    clearance and a funder committing. Before QC (under review / awaiting QC) they are held
    back even if a profile was generated; once funded (awarded/active/maintenance/closed)
    they have left the discovery pool. Publishing is bound to the QC-Accept transition
    (``publish_profile_to_pool``); this status check is the belt-and-suspenders read gate so a
    stray publish can never leak a not-yet-cleared case."""
    if not profile_published(application):
        return False
    if application.status != 'recommended':
        return False
    return has_active_share_consent(application)


def prepare_pool_blurb(application):
    """The card blurb `publish_profile_to_pool` would generate as its fallback, made BEFORE the
    caller takes a row lock — it calls Gemini, and a DB lock is never held across a network call
    (A1.5 review). Same input and the same identifier scan as the fallback. Returns '' when no call
    is needed (no profile text, already published, a profile leak, a blurb already on file) or the
    blurb fails the scan. Pass the result on: ``publish_profile_to_pool(app, blurb=...)``."""
    from .models import SponsorProfile
    from .profile_engine import generate_anon_blurb
    sp = SponsorProfile.objects.filter(application=application).first()
    profile = getattr(application, 'profile', None)
    if (sp is None or not (sp.anon_markdown or '').strip() or sp.anon_published
            or (sp.anon_blurb or '').strip() or scan_profile_pii(sp.anon_markdown, profile)):
        return ''
    blurb = generate_anon_blurb(application, sp.anon_markdown)
    return blurb if (blurb and not scan_anon_for_identifiers(blurb, profile)) else ''


def publish_profile_to_pool(application, *, blurb=None):
    """Make a QC-cleared student's already-generated anon profile visible to sponsors.

    Publishing is bound to the QC-Accept transition (→ ``recommended``) — the SINGLE point a
    student becomes sponsor-visible. The reviewer's verdict only PREPARES the profile
    (``final_markdown``/``anon_markdown`` + the card blurb); it does NOT publish, so a case
    AWAITING QC is never shown to sponsors.

    Idempotent and PII-backstopped: a no-op when there is no profile, it is already published,
    or the redaction scan finds a leak (left unpublished for a super to regenerate). The card
    blurb is generated here only as a fallback (the reviewer's finalise usually made it).
    ``blurb``: one made earlier by `prepare_pool_blurb`, outside the caller's lock. Any str (even
    '') is used instead of the fallback, so no network call runs here; None keeps the fallback.
    Returns True iff it published now."""
    from django.utils import timezone
    from .models import SponsorProfile
    from .profile_engine import generate_anon_blurb
    sp = SponsorProfile.objects.filter(application=application).first()
    if sp is None or not (sp.anon_markdown or '').strip() or sp.anon_published:
        return False
    if scan_profile_pii(sp.anon_markdown, getattr(application, 'profile', None)):
        return False
    fields = ['anon_published', 'anon_published_at', 'realtime_notified_at', 'updated_at']
    sp.anon_published = True
    sp.anon_published_at = timezone.now()
    sp.realtime_notified_at = None
    if not (sp.anon_blurb or '').strip():
        if blurb is None:
            blurb = generate_anon_blurb(application, sp.anon_markdown)
        sp.anon_blurb = blurb if (blurb and not scan_anon_for_identifiers(
            blurb, getattr(application, 'profile', None))) else ''
        fields.append('anon_blurb')
    sp.save(update_fields=fields)
    return True


# ── TD-074b: pre-publish identifier backstop ─────────────────────────────────
# The anonymous blurb is GENERATED from non-identifying inputs, but it is fed the
# student's free-text narrative, so a name/school/place could slip through despite
# the prompt instruction. This scan is the STRUCTURAL gate: an admin cannot publish
# an anonymous profile that contains the student's own identifying tokens.

# Connectors/short tokens that are not identifying on their own.
_NAME_CONNECTORS = {'bin', 'binti', 'a/l', 'a/p', 's/o', 'd/o', 'al', 'ap', 'so', 'do'}
# Generic school-type words — common to thousands of schools, not identifying alone.
_GENERIC_SCHOOL = {
    'sekolah', 'menengah', 'kebangsaan', 'rendah', 'smk', 'smjk', 'sjk',
    'sjkc', 'sjkt', 'college', 'kolej', 'school', 'agama', 'teknik', 'vokasional',
    'islam', 'integrasi', 'harian', 'asrama', 'penuh',
}


def _distinct_tokens(value, stop):
    """Lowercased word tokens (>=3 chars) from a name/school, minus generic stop words."""
    out = []
    for raw in re.split(r'[\s/]+', (value or '').lower()):
        tok = raw.strip('.,()-\'"')
        if len(tok) >= 3 and tok not in stop:
            out.append(tok)
    return out


def scan_anon_for_identifiers(text, profile):
    """Return the list of identifying FIELDS that appear in the blurb (e.g. ['name',
    'city']). Empty when clean. STRICT anonymity — used by the graduation-message relay,
    where a student's note to sponsors must reveal nothing (name/school/city/NRIC/phone/
    email). (The sponsor PROFILE uses the looser ``scan_profile_pii`` below.)"""
    if not text or profile is None:
        return []
    low = text.lower()
    digits = re.sub(r'\D', '', low)
    found = []

    for tok in _distinct_tokens(getattr(profile, 'name', ''), _NAME_CONNECTORS):
        if re.search(rf'\b{re.escape(tok)}\b', low):
            found.append('name')
            break
    # The school's NAME only: the ", TOWN" our lists add to a same-name school is not the school, and a
    # blurb saying "Kuala Lumpur" must not read as naming it (school_name_core, owner 2026-10-31).
    for tok in _distinct_tokens(school_name_core(getattr(profile, 'school', '')), _GENERIC_SCHOOL):
        if re.search(rf'\b{re.escape(tok)}\b', low):
            found.append('school')
            break

    city = (getattr(profile, 'city', '') or '').strip().lower()
    if len(city) >= 3 and re.search(rf'\b{re.escape(city)}\b', low):
        found.append('city')

    for field, attr, minlen in (('nric', 'nric', 6), ('phone', 'contact_phone', 7)):
        d = re.sub(r'\D', '', getattr(profile, attr, '') or '')
        if len(d) >= minlen and d in digits:
            found.append(field)

    email = (getattr(profile, 'contact_email', '') or '').strip().lower()
    if email and email in low:
        found.append('email')
    return found


def scan_profile_pii(text, profile):
    """Publish-time BACKSTOP for the sponsor PROFILE under the 2026-06-15 redaction policy:
    the profile is PII-redacted, NOT strictly anonymous — school + town/state are ALLOWED.
    So this blocks only the machine-checkable PII the policy forbids: the student's name,
    NRIC, phone and email. (Street address + photo are left to the generator's instruction —
    street tokens entangle with the now-allowed town/state, so flagging them here would
    false-positive.)"""
    if not text or profile is None:
        return []
    low = text.lower()
    digits = re.sub(r'\D', '', low)
    found = []

    for tok in _distinct_tokens(getattr(profile, 'name', ''), _NAME_CONNECTORS):
        if re.search(rf'\b{re.escape(tok)}\b', low):
            found.append('name')
            break
    for field, attr, minlen in (('nric', 'nric', 6), ('phone', 'contact_phone', 7)):
        d = re.sub(r'\D', '', getattr(profile, attr, '') or '')
        if len(d) >= minlen and d in digits:
            found.append(field)
    email = (getattr(profile, 'contact_email', '') or '').strip().lower()
    if email and email in low:
        found.append('email')
    return found


def approved_programme_ids(sponsor):
    """The programme ids this sponsor is ACCEPTED into. Empty when they hold no approved
    membership — which correctly yields an empty pool rather than the whole platform's."""
    if sponsor is None:
        return []
    from .models import SponsorProgrammeMembership
    return list(
        SponsorProgrammeMembership.objects
        .filter(sponsor=sponsor, status='approved')
        .values_list('programme_id', flat=True)
    )


def for_sponsor(qs, sponsor):
    """Narrow a pool queryset to the programmes this sponsor is accepted into — **the ONE
    seam** for per-programme pool visibility (platform programme layer, 2026-07-26).

    The owner's rule: a sponsor sees a programme's students only if they onboarded into it
    AND were accepted, *"and that is not a given"*. No membership → sees nothing, which is
    the safe direction: a sponsor accepted into Sabah must not discover that a flagship
    student exists, and vice versa.

    This governs WHICH cards are visible. It deliberately does NOT touch the allowlist that
    governs WHAT a card shows — anonymity is absolute and enforced separately (see the module
    docstring + decisions.md, "Benefactor anonymity is absolute"). Every sponsor-facing read
    of the pool — list, detail, notifications, standing gifts — goes through here.
    """
    return qs.filter(programme_id__in=approved_programme_ids(sponsor))


def eligible_pool_queryset(model):
    """The FUNDABLE pool — applications a sponsor may still fund (anon-published + active share
    consent + at the QC-cleared ``recommended`` stage). ``model`` is ``ScholarshipApplication``
    (passed in to avoid a circular import). This is the STRICT gate: the public waiting-count and
    the fundability read both use it, so a funded student is never double-funded nor counted as
    still-waiting. ``display_pool_queryset`` is the wider set the sponsor SEES."""
    return (
        model.objects
        .filter(
            sponsor_profile__anon_published=True,
            status='recommended',   # sponsor-visible ONLY at the QC-cleared stage (see is_pool_eligible)
            consents__consent_type=SHARE_CONSENT_TYPE,
            consents__is_active=True,
        )
        .select_related('sponsor_profile', 'profile')
        .distinct()
    )


# A just-funded student LINGERS in the sponsor's view as a read-only "Funded" card — social proof
# of momentum — before dropping off. How LONG is per-organisation configuration now
# (`org_config` `pool_funded_grace_days`, Org Config Sprint A; platform default still
# POOL_FUNDED_GRACE_HOURS, owner 2026-07-21).
# These are the funded lifecycle states the grace window shows (keyed on awarded_at, stamped by
# fund_student). 'closed' is excluded (a wrapped-up case, not a fresh win).
RECENTLY_FUNDED_STATES = ('awarded', 'active', 'maintenance')


def _funded_grace_window():
    """The grace-window Q for the display pool, PER ORGANISATION (Org Config Sprint A).

    The window is organisation configuration now (`org_config` key `pool_funded_grace_days`,
    set on Organisation → Settings → Configuration; BrightPath's owner set 30 days on
    2026-09-07). The platform default still delegates to `POOL_FUNDED_GRACE_HOURS` (48h = 2
    days), so an organisation that never chose behaves exactly as before.

    ⚠ THE DEFAULT ARM MUST BE SPELLED `~Q(id__in=…) | Q(isnull)`, NOT `~Q(id__in=…)` ALONE.
    SQL's `NOT (col IN (…))` is NULL — i.e. false — for a NULL column, so the bare negation
    silently drops every application whose `owning_organisation` is NULL (they exist; the
    NOT-NULL tightening is still an open TD). A NULL-org application follows the platform
    default; it must never vanish from the pool because somebody ELSE configured a window.
    """
    from datetime import timedelta
    from django.db.models import Q
    from django.utils import timezone
    from apps.courses import org_config

    now = timezone.now()
    funded = Q(status__in=RECENTLY_FUNDED_STATES)
    custom = org_config.custom_values('pool_funded_grace_days')
    default_cutoff = now - timedelta(days=org_config.default('pool_funded_grace_days'))
    if not custom:
        return funded & Q(awarded_at__gte=default_cutoff)
    window = (Q(awarded_at__gte=default_cutoff)
              & (~Q(owning_organisation_id__in=list(custom))
                 | Q(owning_organisation_id__isnull=True)))
    for org_id, days in custom.items():
        window |= Q(owning_organisation_id=org_id,
                    awarded_at__gte=now - timedelta(days=days))
    return funded & window


def display_pool_queryset(model):
    """The DISPLAY pool — what an approved sponsor SEES: every fundable (``recommended``) student
    PLUS anyone funded within their organisation's grace window (shown as a full-bar "Funded"
    card, not fundable; see ``_funded_grace_window``). Same anon-published + active-share-consent
    privacy gate as the fundable set. The grace window is a pure query-time filter — a funded
    student simply falls out once the window passes, so nothing schedules or writes to "hide"
    them. Used by the pool LIST + DETAIL views only; fundability and the public count keep
    ``eligible_pool_queryset``."""
    from django.db.models import Q
    return (
        model.objects
        .filter(
            Q(status='recommended') | _funded_grace_window(),
            sponsor_profile__anon_published=True,
            consents__consent_type=SHARE_CONSENT_TYPE,
            consents__is_active=True,
        )
        .select_related('sponsor_profile', 'profile')
        .distinct()
    )
