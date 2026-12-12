"""What a programme asks its applicants for — the ONE place that question is answered.

Layer 0 of the configuration roadmap (`docs/plans/2026-07-28-configuration-layers-roadmap.md`).

**Status.** Sprint 2 landed this module inert (nothing called it), Sprint 3a moved the backend
DOCUMENT gates onto it, Sprint 3b put the resolved document sets on the application payload
so the front end renders what it is told, and Sprint 4 (2026-08-30) did both halves for the
QUESTIONS: `application_completeness` gates the story/funding/address parts on the resolved
question set, and the payload's `requirements` block carries `questions` beside `documents`.
The staging was deliberate: landing the seam and the switchover together would
mean the sprint that introduces the abstraction is also the sprint that changes behaviour, with
nothing to diff against.

**The seam rule, from the branding extraction that did this well in July:** this module is the
only place the catalogue tables are read for a decision. No per-call-site queries. When Sprint 3
rewires `application_completeness`, it asks here — it does not learn to query
`ProgrammeApplicationItem` itself.

**Resolution order**, and why a missing row is not the same as `off`:

    an explicit ProgrammeApplicationItem row  →  its state
    no row, item is core                      →  'required'   (a floor an org cannot lower)
    no row                                    →  the item's default_on
    no programme at all                       →  PLATFORM_DEFAULTS

The last line matters more than it looks. An application can reach here with no programme —
legacy rows predating the programme layer, and test fixtures built without one. Returning "asks
for nothing" would silently unblock every gate for exactly those applications, which is the
worst possible failure: it looks like everything passing. So an unresolvable programme falls
back to today's behaviour, not to an empty set.
"""
from __future__ import annotations

from django.db.models import OuterRef, Subquery

from .models import ApplicationItem, ProgrammeApplicationItem

# ── The one exception to "a document code names a real DOC_TYPE" ─────────────
#
# `income_proof` is a SWITCH OVER AN ENGINE, not a document type. Household income is proved by
# a route — STR or salary — with per-member evidence, judged by the Income card (`services.income_gate`),
# and the documents it may involve are several (`str`, `salary_slip`, `epf`, `income_support_doc`,
# per-member `ic`). Modelling those individually would let an organisation take the route engine
# apart one document at a time, which breaks "engine logic stays programme-agnostic" and is
# precisely where BrightPath would get broken. So the catalogue offers ONE item covering the whole
# route: on, and the engine runs exactly as today; off, and it does not run at all.
#
# `test_requirements.py` asserts every other document code IS a real `ApplicantDocument.DOC_TYPES`
# value, so this set is the complete list of aggregates and cannot grow silently.
DOCUMENT_AGGREGATES = frozenset({'income_proof'})

# ── The floor, when there is no programme to ask ─────────────────────────────
#
# These mirror what `services.py` hard-codes TODAY for BrightPath. They are not a second source
# of truth to be maintained: `test_requirements.py` asserts them against the live literals, so
# the two cannot drift without a test failing. They exist so that an application with no
# programme keeps behaving exactly as it does now.
PLATFORM_REQUIRED_DOCUMENTS = ('ic', 'results_slip', 'offer_letter', 'income_proof')
# ⚠ `higher_results` (third results route S3a) is NOT a catalogue item and never appears in these
# tuples: it is the per-applicant relabelling of the core `results_slip` item by
# `results_route.map_documents` (D12) — an organisation asks for "the results", and WHICH upload
# carries them is the student's route, not the organisation's setting.
PLATFORM_OPTIONAL_DOCUMENTS = ('water_bill', 'electricity_bill', 'statement_of_intent', 'photo',
                               # Sprint 3b: rendered by the student Documents tab since long
                               # before Layer 0, and missing from every list that claimed to
                               # describe it. See the seed command for the full account.
                               'school_leaving_cert')
PLATFORM_REQUIRED_QUESTIONS = (
    'aspirations', 'plans', 'daily_life', 'fears',
    'family_roster', 'funding', 'address',
    # `consent_done` in `application_completeness`. Omitted from the first draft of this tuple and
    # caught by the test comparing this fallback against the seeded catalogue — the two describe
    # the same thing and must not be written independently. Kept because a legacy application with
    # no programme must still be gated on consent, which is a legal requirement rather than a
    # programme preference.
    'consent',
)
PLATFORM_OPTIONAL_QUESTIONS = ('justification', 'anything_else')


def _programme_of(application):
    """The programme an application belongs to, or None.

    Read defensively: `programme` is denormalised onto the application and set once in `save()`,
    but legacy rows predate the column. `getattr` rather than a bare attribute so a caller may
    pass a lightweight stub — which the gates in `services.py` are full of.
    """
    if application is None:
        return None
    return getattr(application, 'programme', None)


def resolve(application, kind: str) -> dict[str, str]:
    """`{code: state}` for every active catalogue item of `kind`, for this application.

    The single entry point. `state` is one of 'off' | 'optional' | 'required'.

    **ONE query, and memoised per application instance.** `application_completeness` calls this,
    and the serializers call THAT once per row — so a careless implementation becomes an N+1 the
    moment Sprint 3 wires it in. The catalogue and the programme's overrides are fetched together
    by a correlated subquery rather than two round trips, and the result is cached on the instance
    for the life of the request.

    The memo is per INSTANCE, deliberately, rather than per programme in a module-level dict. A
    process-wide cache would go stale the moment an org_admin changed a setting on another Cloud
    Run instance, and a wrong answer about what an application requires is far worse than a query.
    """
    memo = getattr(application, '_requirements_memo', None)
    if memo is not None and kind in memo:
        return memo[kind]

    # ⚠ A SUBMITTED APPLICATION READS ITS FROZEN COPY, NEVER THE LIVE CATALOGUE.
    #
    # `confirm_profile` freezes both kinds at the Step-4 Submit (see `freeze`). From then on the
    # answer to "what does this programme ask of THIS student" is the answer that was true when
    # they submitted — so an organisation switching a question ON afterwards cannot make a
    # submitted form incomplete, and `revert_if_profile_incomplete` cannot un-submit it. A
    # snapshot with no entry for this kind (never written that way; defensive) or no snapshot at
    # all (not yet submitted, reverted, or a pre-2026-08-30 row awaiting the backfill) falls
    # through to the live resolution below. The frozen copy is the STORED value, not re-derived
    # — the same reason the intake snapshot and a published terms version are stored.
    frozen = getattr(application, 'requirements_snapshot', None)
    if isinstance(frozen, dict) and isinstance(frozen.get(kind + 's'), dict):
        return _memoise(application, kind, dict(frozen[kind + 's']))

    programme = _programme_of(application)
    if programme is None:
        out = _platform_defaults(kind)
    else:
        out = programme_states(programme, kind)

    # Third results route S3a (D12): WHICH results upload is required follows the chosen course —
    # a per-APPLICANT rule applied on top of the programme's catalogue, like `_offer_blocks`' STPM
    # exemption. Only for an application not yet submitted: once submitted it reads its frozen copy
    # above (and a submitted row with no copy — none live, defensive — keeps the catalogue's answer,
    # so nothing it was gated on can move). `freeze` reads through here, so the mapping is frozen.
    if kind == 'document' and getattr(application, 'profile_completed_at', None) is None \
            and getattr(application, 'pk', None) is not None:
        from .results_route import map_documents
        out = map_documents(application, out)

    return _memoise(application, kind, out)


def programme_states(programme, kind: str) -> dict[str, str]:
    """`{code: state}` for every active catalogue item of `kind`, for ONE programme — the live
    catalogue resolution with no application in hand.

    Sprint 5 extracted this from `resolve` so the configuration screen reads the SAME rule the
    gates enforce (an explicit row → its state, core-floored; no row → core → required, else the
    item's default). Two copies of this rule would be the drift the layer exists to remove.

    ⚠⚠ AN EMPTY CATALOGUE MEANS "NOT CONFIGURED", NEVER "ASKS FOR NOTHING".

    This guard exists because its absence was nearly shipped. Every one of the 143 live
    applications carries a programme, and production's catalogue tables were still empty
    (seeding was deferred to a later sprint on the grounds that nothing read them). Without
    this line the resolved set came back {} for every one of them, `documents_done` became
    `set().issubset(present)` — vacuously true — and all 60 students inside the submission
    gate could have submitted with no documents at all.

    The full 5018-test suite passed throughout, because no fixture seeds the catalogue: the
    tests never exercised the dependency they were supposedly covering. Green meant nothing.

    So: the catalogue is only believed when it has something to say. Falling back costs a
    cheap COUNT; getting it wrong opens every gate in the system silently.
    """
    if not ApplicationItem.objects.filter(kind=kind, is_active=True).exists():
        return _platform_defaults(kind)
    chosen = (ProgrammeApplicationItem.objects
              .filter(item_id=OuterRef('pk'), programme_id=programme.pk)
              .values('state')[:1])
    items = (ApplicationItem.objects
             .filter(kind=kind, is_active=True)
             .annotate(chosen=Subquery(chosen)))
    out = {}
    for item in items:
        if item.chosen is not None:
            # ⚠ A core item cannot be switched off even by an explicit row. The UI refuses it
            # and the API refuses it, but the FLOOR belongs here too — a row written by a
            # migration, a fixture or a future bulk edit passes through neither.
            out[item.code] = 'required' if (item.is_core and item.chosen == 'off') else item.chosen
        elif item.is_core:
            out[item.code] = 'required'
        else:
            out[item.code] = item.default_state
    return out


def _memoise(application, kind: str, out: dict[str, str]) -> dict[str, str]:
    """Cache on the instance for the life of the request; never fail because caching failed."""
    try:
        memo = getattr(application, '_requirements_memo', None)
        if memo is None:
            memo = {}
            application._requirements_memo = memo
        memo[kind] = out
    except AttributeError:
        pass  # a frozen/slotted stub — correctness does not depend on the memo
    return out


def _platform_defaults(kind: str) -> dict[str, str]:
    if kind == 'document':
        req, opt = PLATFORM_REQUIRED_DOCUMENTS, PLATFORM_OPTIONAL_DOCUMENTS
    else:
        req, opt = PLATFORM_REQUIRED_QUESTIONS, PLATFORM_OPTIONAL_QUESTIONS
    return {**{c: 'required' for c in req}, **{c: 'optional' for c in opt}}


def required_documents(application) -> set[str]:
    """Document codes this application MUST provide."""
    return {c for c, s in resolve(application, 'document').items() if s == 'required'}


def optional_documents(application) -> set[str]:
    """Document codes offered but never blocking."""
    return {c for c, s in resolve(application, 'document').items() if s == 'optional'}


def required_questions(application) -> set[str]:
    return {c for c, s in resolve(application, 'question').items() if s == 'required'}


def optional_questions(application) -> set[str]:
    return {c for c, s in resolve(application, 'question').items() if s == 'optional'}


def asks_for(application, kind: str, code: str) -> bool:
    """Does this programme ask for `code` at all (required OR optional)?

    The question Sprint 3's gates need most: a document that is not asked for must not be
    chased, must not appear as outstanding, and must not produce a verdict fact.
    """
    return resolve(application, kind).get(code, 'off') != 'off'


def freeze(application, *, save: bool = True) -> dict:
    """Freeze the LIVE resolution of both kinds onto `application.requirements_snapshot`.

    Called by `services.confirm_profile` at the Step-4 Submit — the moment the student's form
    becomes a record rather than a draft. Reads through `resolve`, so what is frozen is exactly
    what the gate just enforced and the wizard just drew. Deliberately clears the per-instance
    memo first: a caller may have resolved earlier in the same request against a now-stale
    catalogue read, and the snapshot must not inherit that.

    Idempotent on an already-frozen application: it returns the existing snapshot untouched
    (the whole point is that a later call must NOT overwrite the first). Pass `save=False` to
    build without persisting (the backfill's report mode).
    """
    existing = getattr(application, 'requirements_snapshot', None)
    if isinstance(existing, dict) and existing.get('captured_at'):
        return existing
    try:
        del application._requirements_memo
    except AttributeError:
        pass
    from django.utils import timezone
    snapshot = {
        'captured_at': timezone.now().isoformat(),
        'documents': resolve(application, 'document'),
        'questions': resolve(application, 'question'),
    }
    application.requirements_snapshot = snapshot
    if save:
        application.save(update_fields=['requirements_snapshot'])
    return snapshot


def thaw(application) -> None:
    """Drop the frozen copy — the student is back in the editing wizard (a revert to
    `shortlisted`), so they must see, and be gated on, the CURRENT configuration and be
    re-frozen at their next Submit."""
    if getattr(application, 'requirements_snapshot', None) is None:
        return
    application.requirements_snapshot = None
    try:
        del application._requirements_memo
    except AttributeError:
        pass
    application.save(update_fields=['requirements_snapshot'])


def payload_for(application, kind: str) -> dict[str, list[str]]:
    """The resolved sets, shaped for a serializer: `{'required': [...], 'optional': [...]}`.

    **The front end is sent VALUES, never the rule that produced them** — `docs/lessons.md`
    (2026-07-22): *"before mirroring a rule across the language boundary, ask what the other side
    actually needs — usually a VALUE."* The web app used to carry its own `COMPULSORY_DOC_TYPES`,
    and it disagreed with this module in production: it said `['ic', 'results_slip']` while the
    submission gate required an offer letter and the income route as well. Two descriptions of one
    rule, drifted. This function exists so there is one description.

    Sorted, so a payload diff means a real change rather than a dict-ordering artefact.

    Only `kind='document'` has a caller today (Sprint 3b). Sprint 4 adds the questions block to
    the serializer; this function needs nothing for that, which is why it takes `kind` rather than
    hard-coding one.
    """
    resolved = resolve(application, kind)
    return {
        'required': sorted(c for c, s in resolved.items() if s == 'required'),
        'optional': sorted(c for c, s in resolved.items() if s == 'optional'),
    }
