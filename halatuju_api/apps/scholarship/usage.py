"""Per-tenant usage meter (Billing & usage v1 — Sprint 13a).

The meter is a thin, ABSOLUTELY best-effort logger wrapped around the sanctioned
billable seams (Gemini / Cloud Vision / OpenAI / Brevo email / Twilio WhatsApp).
Two hard promises:

1. **Unconditional** — metering runs from deploy with NO flag. Rows are cheap; the
   data accrues immediately for reconciliation. The ``BILLING_USAGE_ENABLED`` flag
   gates ONLY the read endpoint/UI, never this logger.
2. **Best-effort** — a metering failure can NEVER break the user-facing call. Every
   public entry point here swallows *all* exceptions (``record_usage`` is the fault
   boundary; a failing DB write is logged and dropped). A fault-injection test proves
   it.

Call sites thread a lightweight context (organisation / application / source tag) via
``usage_context``; the seam reads it when it logs, so the seams' public return shapes
never change. Token counts (AI only) are read from each provider response's own usage
metadata inside the seam.

NO prices anywhere in v1 (units/tokens only) — there is no price table yet.
"""
import contextvars
import logging
from contextlib import contextmanager

logger = logging.getLogger(__name__)

# ── Service tags (mirror UsageEvent.SERVICE_CHOICES) ───────────────────────────
GEMINI = 'gemini'
VISION_OCR = 'vision_ocr'
OPENAI = 'openai'
EMAIL = 'email'
WHATSAPP = 'whatsapp'

# ── Call-path context (thread/async-safe) ──────────────────────────────────────
# A frame holds {source, org_id, app_id}. A nested usage_context inherits any value
# it does not itself supply, so a low-level seam (e.g. the IC Gemini second opinion)
# can re-tag ONLY the source while keeping the org/application the outer doc set.
_ctx: 'contextvars.ContextVar[dict]' = contextvars.ContextVar('usage_ctx', default={})


@contextmanager
def usage_context(*, source='', application=None, organisation_id=None, application_id=None):
    """Set the billing attribution context for any billable seam called within the block.

    Pass ``application`` to resolve BOTH the owning organisation (the denormalised
    ``owning_organisation``) and the application id in one go; or pass the ids directly.
    Anything not supplied is inherited from the enclosing context (so a nested block can
    override just ``source``). Never raises — attribution is best-effort scaffolding."""
    cur = _ctx.get() or {}
    try:
        org_id = organisation_id
        app_id = application_id
        if application is not None:
            if app_id is None:
                app_id = getattr(application, 'id', None)
            if org_id is None:
                org_id = getattr(application, 'owning_organisation_id', None)
        frame = {
            'source': source or cur.get('source', ''),
            'org_id': org_id if org_id is not None else cur.get('org_id'),
            'app_id': app_id if app_id is not None else cur.get('app_id'),
        }
    except Exception:  # noqa: BLE001 — context must never break the wrapped call
        frame = dict(cur)
    token = _ctx.set(frame)
    try:
        yield
    finally:
        _ctx.reset(token)


def current_context() -> dict:
    return _ctx.get() or {}


# ── The logger (the fault boundary) ────────────────────────────────────────────
def _int_or_none(v):
    """Only genuine ints survive — a Mock/float/str token value becomes None, so a
    test that mocks the provider client can't leak a Mock into the DB."""
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def record_usage(service, *, model='', source=None, quantity=1,
                 input_tokens=None, output_tokens=None,
                 organisation_id=None, application_id=None):
    """Log ONE billable event. ABSOLUTELY best-effort: any exception (including a DB
    write failure) is caught and dropped so the surrounding user-facing call is never
    broken. Reads org/application/source from the current usage_context when not given.
    """
    try:
        ctx = _ctx.get() or {}
        if source is None:
            source = ctx.get('source', '') or ''
        if organisation_id is None:
            organisation_id = ctx.get('org_id')
        if application_id is None:
            application_id = ctx.get('app_id')
        from .models import UsageEvent
        UsageEvent.objects.create(
            organisation_id=organisation_id,
            application_id=application_id,
            service=service,
            model=(model or '')[:80],
            source=(source or '')[:40],
            quantity=quantity if isinstance(quantity, int) and quantity > 0 else 1,
            input_tokens=_int_or_none(input_tokens),
            output_tokens=_int_or_none(output_tokens),
        )
    except Exception as exc:  # noqa: BLE001 — a metering failure must NEVER surface
        logger.warning('usage metering failed (service=%s): %s', service, type(exc).__name__)


def gemini_tokens(resp):
    """(input, output) token counts from a genai response's usage_metadata, or
    (None, None). Never raises; a mocked response yields (None, None).

    ⚠ TD-459: OUTPUT INCLUDES THE THINKING TOKENS. The 2.5 Flash models report them apart
    (`thoughts_token_count`) and bills them at the output rate; on 216 offer reads they were
    ~84% of the billed output. So output = candidates + thoughts. A response with no thoughts
    reads exactly as before; one with thoughts and no candidates still counts the thoughts.
    Forward-only: rows written before this keep their old (candidates-only) count."""
    try:
        md = getattr(resp, 'usage_metadata', None)
        if md is None:
            return (None, None)
        out = _int_or_none(getattr(md, 'candidates_token_count', None))
        thoughts = _int_or_none(getattr(md, 'thoughts_token_count', None))
        if thoughts is not None:
            out = (out or 0) + thoughts
        return (_int_or_none(getattr(md, 'prompt_token_count', None)), out)
    except Exception:  # noqa: BLE001 — usage metering must never break the call it measures
        return (None, None)


def openai_tokens(completion):
    """(input, output) token counts from an OpenAI completion's usage, or (None, None)."""
    try:
        u = getattr(completion, 'usage', None)
        if u is None:
            return (None, None)
        return (_int_or_none(getattr(u, 'prompt_tokens', None)),
                _int_or_none(getattr(u, 'completion_tokens', None)))
    except Exception:  # noqa: BLE001 — usage metering must never break the call it measures
        return (None, None)


# ── Aggregation for the super-only usage screen ────────────────────────────────
# Plain allowlist dicts (NO model passthrough, NO prices). The endpoint's exact-key
# snapshot test pins these shapes.
_ZERO = {'events': 0, 'quantity': 0, 'input_tokens': 0, 'output_tokens': 0}


def available_months():
    """Descending list of 'YYYY-MM' strings that have at least one usage event."""
    from .models import UsageEvent
    return [d.strftime('%Y-%m')
            for d in UsageEvent.objects.dates('created_at', 'month', order='DESC')]


def _service_row(service, agg, models=()):
    """One service's totals, plus WHICH AI VERSIONS did the work.

    ⚠ **AN ALLOWLIST, DELIBERATELY WIDENED (2026-09-09 → 2026-09-11).** Every row this function
    builds is typed out by hand so no column of `UsageEvent` can reach a screen by accident; the
    view says so. `models` is the one field added since, and it is added for a reason the owner
    asked for out loud: **the model name was already written on every AI call and nothing ever
    read it back.** Units and token sums only — still NO prices.

    `models` is empty for a non-AI service (email, WhatsApp, Cloud Vision OCR), which have no
    model name to record. Never render an empty list as "unknown".
    """
    return {
        'service': service,
        'events': int(agg.get('events') or 0),
        'quantity': int(agg.get('quantity') or 0),
        'input_tokens': int(agg.get('input_tokens') or 0),
        'output_tokens': int(agg.get('output_tokens') or 0),
        'models': list(models),
    }


def _model_row(agg):
    """One AI version's share of a service. `first_seen`/`last_seen` are dates, not timestamps —
    the question this answers is "are we still running the old one", which a date settles.

    ⚠ **LOCALTIME BEFORE `.date()`, AND THAT IS TD-209 AGAIN.** `created_at` is stored UTC; the
    month grouping above filters on `created_at__year`/`__month`, which Django evaluates in the
    project's timezone. Taking `.date()` off the raw UTC value put a call made this evening in
    Malaysia on YESTERDAY — so a version used today could read as last used the day before, and
    on the 1st of a month it would fall outside the very month it was grouped into.
    """
    from django.utils import timezone   # lazy: this module is imported at app load

    def _day(dt):
        return timezone.localtime(dt).date().isoformat() if dt else None

    return {
        'model': agg.get('model') or '',
        'events': int(agg.get('events') or 0),
        'input_tokens': int(agg.get('input_tokens') or 0),
        'output_tokens': int(agg.get('output_tokens') or 0),
        'first_seen': _day(agg.get('first')),
        'last_seen': _day(agg.get('last')),
    }


def sole_organisation_id(org_ids):
    """Exactly ONE distinct real organisation among ``org_ids`` → that id; else None.

    The attribution rule for work that is ABOUT a set of records rather than about one
    (a partner digest covering many applications; a sponsor who may be accepted into more
    than one gift). Today every such set resolves to a single organisation, so this reads as
    "attribute it to BrightPath" — but it is written as a refusal, not a lookup, for the case
    that is coming:

    ⚠ **A PARTNER DIGEST'S FENCE IS DELIBERATELY GLOBAL** (`partner_comms.source_tally` —
    the Sources registry spans tenants and the house org's count is the residual). So the
    moment a second organisation exists, one digest can legitimately cover applications from
    two of them, and there is no honest single answer. Guessing would put one tenant's cost on
    another's invoice, which is worse than the platform row it replaces.

    NULL therefore keeps its original meaning — "no single tenant owns this" — instead of
    becoming the dumping ground it had drifted into. Same shape as
    `services.resolve_open_cohort`: refuse when ambiguous rather than pick.
    """
    try:
        distinct = {i for i in org_ids if i is not None}
        return distinct.pop() if len(distinct) == 1 else None
    except Exception:  # noqa: BLE001 — attribution is best-effort, never a raise
        return None


# ── Storage: measured from the files Supabase actually holds (2026-09-15) ─────
# ⚠ THE OWNER COMPARED THIS SCREEN WITH SUPABASE'S OWN USAGE PAGE: 1.1 GB here, 1.347 GB there.
# Two faults, both ours. (1) The figure summed the `size` WE recorded on our document rows, which
# misses every file whose row was replaced or removed but whose object is still stored — and still
# billed. (2) It divided by 1024³ and printed "GB"; Supabase's GB is 10⁹. So the figure now comes
# from `storage.objects`, the table Supabase bills from, and the screen formats it in decimal units.
#
# Attribution needs no join to our metadata: the storage layout already names the owner.
#   b40-documents/<application id>/<doc type>/<file>   → the application's owning organisation
#   b40-documents/requests/<organisation id>/<request>/<file>
# The two course-image buckets serve every organisation and belong to the platform total only.
DOCUMENTS_BUCKET = 'b40-documents'

_ORG_STORAGE_SQL = """
    SELECT COALESCE(SUM((o.metadata->>'size')::bigint), 0)
    FROM storage.objects o
    WHERE o.bucket_id = %s AND (
        (split_part(o.name, '/', 1) ~ '^[0-9]+$'
         AND split_part(o.name, '/', 1)::bigint IN (
             SELECT id FROM scholarship_applications WHERE owning_organisation_id = %s))
        OR (split_part(o.name, '/', 1) = 'requests' AND split_part(o.name, '/', 2) = %s)
    )
"""
_ALL_STORAGE_SQL = "SELECT COALESCE(SUM((metadata->>'size')::bigint), 0) FROM storage.objects"


def _measured_storage(sql, params=()):
    """Run a `storage.objects` sum, or return None when it cannot be measured.

    None, never 0: a caller that cannot measure falls back to our own records and says so in the
    log. Only Postgres has the `storage` schema — a local SQLite test database does not — so the
    fallback is also what every unit test exercises.
    """
    from django.db import connection
    if connection.vendor != 'postgresql':
        return None
    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            return int(cur.fetchone()[0] or 0)
    except Exception:  # noqa: BLE001 — a storage read must never break the usage screen
        logger.warning('usage: could not read storage.objects; using document records', exc_info=True)
        return None


def org_storage_bytes(org_id):
    """Stored bytes for ONE organisation, measured from Supabase's own file table.

    Falls back to the sizes on our document rows when `storage.objects` cannot be read. That
    figure is known to UNDER-count (see the note above), which is why it is the fallback.
    """
    measured = _measured_storage(_ORG_STORAGE_SQL, [DOCUMENTS_BUCKET, org_id, str(org_id)])
    if measured is not None:
        return measured
    try:
        from django.db.models import Sum
        from .models import ApplicantDocument, OrgRequestAttachment
        docs = (ApplicantDocument.objects
                .filter(application__owning_organisation_id=org_id)
                .aggregate(b=Sum('size'))['b'] or 0)
        atts = (OrgRequestAttachment.objects
                .filter(org_request__organisation_id=org_id)
                .aggregate(b=Sum('size'))['b'] or 0)
        return int(docs) + int(atts)
    except Exception:  # noqa: BLE001 — a storage reading that fails reports 0 rather than breaking the page
        return 0


def bucket_storage_bytes():
    """EVERY stored file, all buckets, all organisations — the figure Supabase's usage page shows.
    The platform reconciliation total. Falls back to our document records; best-effort → 0."""
    measured = _measured_storage(_ALL_STORAGE_SQL)
    if measured is not None:
        return measured
    try:
        from django.db.models import Sum
        from .models import ApplicantDocument, OrgRequestAttachment
        docs = ApplicantDocument.objects.aggregate(b=Sum('size'))['b'] or 0
        atts = OrgRequestAttachment.objects.aggregate(b=Sum('size'))['b'] or 0
        return int(docs) + int(atts)
    except Exception:  # noqa: BLE001 — a storage reading that fails reports 0 rather than breaking the page
        return 0


def monthly_usage(month, *, restrict_org_id=None, include_platform=False):
    """Per-organisation metered usage + a live document-storage snapshot for ``month``
    ('YYYY-MM'). Units and token sums ONLY — no prices. Returns a plain allowlist dict.

    Dual audience, enforced HERE by construction:
      * org_admin — pass ``restrict_org_id`` = the caller's own organisation. The query
        filters ``organisation_id=<that org>`` so NO other org and NO platform (NULL-org)
        row can ever be built. ``include_platform`` is ignored.
      * super — pass ``restrict_org_id=None`` + ``include_platform=True`` for every
        organisation PLUS the platform (NULL-org) row. The platform block is SUPER-ONLY.
    """
    from django.db.models import Count, Max, Min, Sum
    from apps.courses.models import PartnerOrganisation
    from .models import UsageEvent

    try:
        year, mon = (int(x) for x in str(month).split('-'))
    except Exception:  # noqa: BLE001 — a malformed month yields an empty (but valid) payload
        year, mon = 0, 0

    qs = UsageEvent.objects.filter(created_at__year=year, created_at__month=mon)
    if restrict_org_id is not None:
        # org_admin fence: only this org's rows survive — platform (NULL) drops out here.
        qs = qs.filter(organisation_id=restrict_org_id)
    rows = (qs.values('organisation_id', 'service')
            .annotate(events=Count('id'), quantity=Sum('quantity'),
                      input_tokens=Sum('input_tokens'), output_tokens=Sum('output_tokens'))
            .order_by('organisation_id', 'service'))

    # WHICH AI VERSION did the work, inside each service (2026-09-11). A second grouped pass over
    # the SAME filtered queryset, so it inherits the org fence above by construction rather than
    # re-deriving it — the fence is the thing that must never be written twice.
    #
    # ⚠ BLANK MODELS ARE DROPPED, NOT SHOWN AS "unknown". Email, WhatsApp and Cloud Vision OCR
    # record no model because they have none; a row reading "unknown: 402 events" would invent a
    # mystery out of three services that are working exactly as designed.
    model_rows = (qs.exclude(model='')
                  .values('organisation_id', 'service', 'model')
                  .annotate(events=Count('id'), input_tokens=Sum('input_tokens'),
                            output_tokens=Sum('output_tokens'),
                            first=Min('created_at'), last=Max('created_at'))
                  .order_by('organisation_id', 'service', '-events'))
    by_service_model = {}
    for r in model_rows:
        by_service_model.setdefault((r['organisation_id'], r['service']), []).append(_model_row(r))

    by_org = {}
    for r in rows:
        by_org.setdefault(r['organisation_id'], []).append(r)

    names = {}
    ids = [oid for oid in by_org if oid is not None]
    if restrict_org_id is not None and restrict_org_id not in ids:
        ids.append(restrict_org_id)   # always render the caller's own org, even at zero usage
    if ids:
        names = dict(PartnerOrganisation.objects.filter(pk__in=ids).values_list('id', 'name'))

    def org_block(org_id, service_rows):
        services = [_service_row(r['service'], r,
                                 by_service_model.get((org_id, r['service']), []))
                    for r in service_rows]
        totals = {
            'events': sum(s['events'] for s in services),
            'quantity': sum(s['quantity'] for s in services),
            'input_tokens': sum(s['input_tokens'] for s in services),
            'output_tokens': sum(s['output_tokens'] for s in services),
        }
        is_platform = org_id is None
        return {
            'organisation_id': org_id,
            'organisation': (names.get(org_id, 'Organisation') if not is_platform else 'Platform'),
            'is_platform': is_platform,
            'services': services,
            'totals': totals,
            # Live snapshot (not metered): document bytes we hold for this org; the platform
            # block carries the whole-bucket total for reconciliation (super-only).
            'storage_bytes': (bucket_storage_bytes() if is_platform else org_storage_bytes(org_id)),
        }

    organisations = []
    # Platform (NULL org) first — SUPER-ONLY, and only when asked for.
    if include_platform and restrict_org_id is None:
        organisations.append(org_block(None, by_org.pop(None, [])))
    elif None in by_org:
        # Defensive: never let a NULL-org block into an org-scoped payload.
        by_org.pop(None, None)

    if restrict_org_id is not None:
        organisations.append(org_block(restrict_org_id, by_org.get(restrict_org_id, [])))
    else:
        for org_id in sorted((i for i in by_org if i is not None),
                             key=lambda i: (names.get(i, '') or '').lower()):
            organisations.append(org_block(org_id, by_org[org_id]))

    from .platform_cost import PLATFORM_SERVICES
    return {
        'month': str(month),
        'months': available_months(),
        'can_see_platform': bool(include_platform and restrict_org_id is None),
        'organisations': organisations,
        # BOTH audiences (2026-09-15): the shared services behind the numbers above, named with
        # their plan and nothing else. Copied, so no caller can mutate the module constant.
        'platform_services': [dict(s) for s in PLATFORM_SERVICES],
    }
