"""
The student confirming a complete Step-4 profile, and confirming a pathway.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
import logging

from django.utils import timezone

from .. import requirements
from ..document_snapshot import SNAPSHOT_ORDER
from ..school_names import keep_our_town
from ..emails import (
    send_profile_complete_admin_email, send_submission_received_email,
)
from .completeness import application_completeness
from .errors import IncompleteProfileError, RoundFinishedError

#: ⚠ THE PACKAGE NAME, WRITTEN OUT. Never `__name__`: in a submodule that reads
#: `apps.scholarship.services.<module>`, and the one `assertLogs('apps.scholarship.services')`
#: site would still pass (a parent logger records its children) while the name on every line
#: changed underneath it. H11 met exactly this in `views_admin`.
logger = logging.getLogger('apps.scholarship.services')


def confirm_profile(application):
    """Phase C: the student explicitly confirms a complete Step-4 profile.

    Flips status shortlisted → profile_complete, stamps ``profile_completed_at``,
    and notifies the admin. Idempotent: a second call on an already-confirmed (or
    further-along) application is a no-op returning False. Raises
    ``IncompleteProfileError`` (carrying the completeness dict) if the profile
    isn't complete. Completion is NOT a freeze — the student keeps editing rights
    (see POST_SHORTLIST_EDITABLE).
    """
    if application.status != 'shortlisted':
        return False  # already confirmed / further along — idempotent no-op
    # ⚠⚠ A FINISHED ROUND TAKES NO MORE SUBMISSIONS, AND THIS IS THE ONLY PLACE THAT IS TRUE.
    # Closing a round (`is_open=False`) stops NEW applications and nothing else — the intake gate
    # lives on `ApplicationCreateView` and a returning applicant never reaches it again. That grace
    # period is deliberate and production relied on it (thirty students submitted between the 2026
    # round closing on 1 July and the deadline on the 7th). `finished_at` is where the grace period
    # ends, so the refusal belongs on the SUBMIT path, not beside the create gate.
    cohort = application.cohort
    if cohort and cohort.finished_at:
        raise RoundFinishedError(cohort.code)
    completeness = application_completeness(application)
    if not completeness['complete']:
        raise IncompleteProfileError(completeness)
    # Layer 0: freeze what the programme asked for AT THIS MOMENT, before the status flips —
    # the same resolution the gate above just enforced. From here on a configuration change
    # cannot re-gate this student (see `requirements.freeze`). Saved in the same statement as
    # the status so the two can never be observed apart.
    requirements.freeze(application, save=False)
    application.status = 'profile_complete'
    application.profile_completed_at = timezone.now()
    from ..family_earners import keep_first_submit
    keep_first_submit(application)          # the FIRST submit only; a re-submit keeps the old date
    application.save(update_fields=['status', 'profile_completed_at', 'first_submitted_at',
                                    'requirements_snapshot'])
    # Best-effort admin notification (never blocks the confirm).
    name = getattr(application.profile, 'name', '') if application.profile else ''
    send_profile_complete_admin_email(application_id=application.id, applicant_name=name,
                                      programme_name=application.cohort.name)
    # Check 2: acknowledge the submission NOW (warm "we've got it, we'll review and
    # revert") and raise the clarify queries SILENTLY. The "we have a few questions"
    # email is deliberately delayed (send_due_query_emails, ~2h later) so it reads as a
    # human review, not an instant bot reply. All best-effort — never blocks the confirm.
    # The richer "your application is in — here's what happens next" email supersedes the
    # basic submission-ack when PROFILE_COMPLETE_EMAIL_ENABLED is on (avoids a double-email).
    from django.conf import settings as _settings
    from .. import usage as _usage
    # S6a: either notice may be switched off by the organisation (`student_email_catalogue`); the
    # platform flag still decides WHICH of the two is the one that would go.
    from .. import student_email_catalogue as _catalogue
    with _usage.usage_context(application=application):
        if getattr(_settings, 'PROFILE_COMPLETE_EMAIL_ENABLED', False):
            from ..emails import english_only_email, send_profile_complete_student_email
            if _catalogue.may_send(application, 'profile_complete'):
                send_profile_complete_student_email(
                    application.notify_email, student_name=name,
                    english_only=english_only_email(application))
        elif _catalogue.may_send(application, 'submission_received'):
            send_submission_received_email(
                to_email=application.notify_email, applicant_name=name,
                programme_name=application.cohort.name, lang=application.locale)
    try:
        from ..check2_queries import sync_check2_queries
        from ..resolution import sync_resolution_items
        sync_check2_queries(application)
        # Also materialise the system gaps NOW (missing-compulsory-doc requests etc.) so the
        # delayed query email can count them — the "review assistant" asks for them too.
        sync_resolution_items(application)
    except Exception:  # noqa: BLE001 — query raising must never fail a submission
        # ⚠ THE PACKAGE LOGGER BOUND AT THE TOP OF THIS FILE, never an inline
        # `getLogger(__name__)`. This is the ONLY alert that a student's Check-2 queries failed
        # to raise at submission, and in a submodule `__name__` reads
        # `apps.scholarship.services.confirmation` — a name the Cloud Logging metric that counts
        # by logger never sees. H15 moved this body verbatim out of `services.py`, where
        # `__name__` WAS the package name, so the line changed stream without anything changing
        # in it. Found by the audit of 2026-09-21; guarded by
        # `test_access_audit.AuditLoggerNameTest`, which now reads function bodies too.
        logger.warning(
            'Check-2 query raise failed for app %s', application.id, exc_info=True)
    return True


def _is_confirmation(offer):
    """S6 review M9: a confirmation of studies may stand in for an offer, but it names the programme she is
    ON — it never becomes her confirmed pick (`pathway_engine.is_confirmation_letter`)."""
    from ..pathway_engine import is_confirmation_letter
    if is_confirmation_letter(offer):
        logger.info('confirm_pathway refused a confirmation-of-studies letter (doc %s): a stale '
                    'pathway_confirm resolves without writing the pick', getattr(offer, 'id', None))
        return True
    return False


def confirmable_offer(application):
    """The offer letter ``confirm_pathway`` writes from (the latest live one), or None."""
    from ..models import ApplicantDocument
    return (ApplicantDocument.objects.filter(
                application=application, doc_type='offer_letter', superseded_at__isnull=True)
            .order_by(*SNAPSHOT_ORDER).first())


def confirm_pathway(application):
    """Record the student's latest offer letter as their FINAL chosen pathway.

    Driven by the student answering the AI-raised ``pathway_confirm`` Action-Centre
    query Yes (no human officer). Writes the offer's programme + institution into
    ``chosen_programme`` and stamps ``pathway_confirmed_at`` so the Pathway verdict
    reads 'verified'. Idempotent-ish (re-confirming just refreshes the snapshot).
    Returns False when there's no offer letter to confirm."""
    from .. import offer_pathway as op
    from ..pathway_engine import student_offer_check
    offer = confirmable_offer(application)
    if offer is None or _is_confirmation(offer):     # S6 review M9: never the pick from a confirmation
        return False
    chk = student_offer_check(offer)
    # Write-side guard (defence-in-depth): never store a mis-slotted offer value — a date/'Tarikh'
    # line in the institution slot, or an institution name in the programme slot (the #125 fault).
    # A parsed date fills reporting_date (when null); junk is dropped rather than stored.
    from .. import card_display
    from ..pathway_engine import parse_reporting_date
    prog, inst, rep_raw = card_display.sanitise_offer_slots(chk['programme'], chk['institution'])
    if not prog and (chk['programme'] or '').strip():
        logger.warning('offer-confirm guard dropped an institution-shaped programme (doc %s)', offer.id)
    # Offer letters are often ALL-CAPS; re-case a shouty programme name to Title Case so it
    # never reaches the sponsor pool / profile shouting (catalogue names are already cased — this
    # is the one path that writes raw offer text). Already-cased names pass through untouched.
    # The offer's institution may be ANOTHER campus than the one she picked: `with_institution`
    # keeps `institution_id` true to the name (2026-10-30 review), never the old campus's id.
    inst = _confirmed_place(op, application, prog, inst, (chk.get('issuer') or '').strip())
    cp = card_display.with_institution(application.chosen_programme, inst)
    cp.update({'course_name': op.title_case_programme(prog), 'source': 'offer_letter_confirmed'})
    application.chosen_programme = cp
    application.pathway_confirmed_at = timezone.now()
    update_fields = ['chosen_programme', 'pathway_confirmed_at']
    if rep_raw and application.reporting_date is None:
        _d = parse_reporting_date(rep_raw)
        if _d:
            application.reporting_date = _d
            update_fields.append('reporting_date')
            logger.warning('offer-confirm guard recovered reporting_date from a mis-slotted '
                           'institution value (doc %s)', offer.id)

    # TD-161: reconcile the pathway TYPE. confirm_pathway writes the programme but never the type;
    # a genuine offer of a DIFFERENT type than declared means the student is switching pathway
    # (#43: STPM → PISMP). Adopt the offer's detected type and drop the now-irrelevant pre-U
    # stream + school, so the record stops contradicting itself — chosen_pathway had stayed on the
    # ORIGINAL declaration, misclassifying funding. Same-type confirms are a no-op here.
    #
    # THIS RUNS FIRST, before the pre-U normalisation below, because that block is GATED on the
    # pathway type and must read the reconciled one (request #7, 2026-08-01). It used to sit after,
    # so a student who never declared a pathway — chosen_pathway '' — had the whole pre-U block
    # skipped on the stale value, and the type was then corrected 40 lines too late to matter:
    # #32 kept her offer's raw "Program Matrikulasi (SAINS)" at "KOLEJ MATRIKULASI SELANGOR" with
    # no track and no school, and read `matric` beside all three. An empty declaration is the
    # NORMAL case for a student who applies uncertain (`pathway_certainty='uncertain'`).
    offer_type = op.detect_pathway_type(prog, chk['institution'])
    ofam = op.pathway_family(offer_type)
    if ofam and ofam != op.pathway_family(application.chosen_pathway or ''):
        application.chosen_pathway = offer_type
        if 'chosen_pathway' not in update_fields:
            update_fields.append('chosen_pathway')
        if not op.is_pre_u(offer_type):
            for _f in ('pre_u_track', 'pre_u_institution'):
                if (getattr(application, _f) or '').strip():
                    setattr(application, _f, '')
                    if _f not in update_fields:
                        update_fields.append(_f)

    # The confirm query promises "we'll update your record to match" — so for an INSTITUTION
    # pathway (matric/STPM), also bring the displayed pre-U fields into line with the confirmed
    # offer. Without this, chosen_programme reflected the offer but `pre_u_institution` /
    # `pre_u_track` stayed on the student's ORIGINAL declaration, so the cockpit kept showing the
    # old school and the offer's Pathway chip kept a stream clash red (#117: confirmed a Sains
    # offer at Kolej Tingkatan Enam Gombak, but the record still read Sains Sosial at SMK P
    # Temenggong Ibrahim). The student confirmed THIS offer, so the offer is now authoritative.
    pw = (application.chosen_pathway or '').strip().lower()
    if op.is_pre_u(pw):
        vf = offer.vision_fields if isinstance(offer.vision_fields, dict) else {}
        f = vf.get('fields', {}) if isinstance(vf.get('fields'), dict) else {}
        if pw == 'stpm':
            stream = op.parse_stpm_stream(f'{f.get("stream", "")} {chk["programme"]}')
            inst = keep_our_town(application.pre_u_institution, op.clean_school_name(chk['institution']))
        else:  # matric — track from the programme, institution from the state-unique catalogue
            stream = op.parse_matric_track(chk['programme'])
            vc = op.preu_course_id('matric', stream or (application.pre_u_track or ''))
            inst = (op.catalogue_institution(vc, chk['institution']) if vc else '') \
                or op.clean_school_name(chk['institution'])
        if inst and inst != (application.pre_u_institution or ''):
            application.pre_u_institution = inst
            update_fields.append('pre_u_institution')
        if stream and stream != (application.pre_u_track or ''):
            application.pre_u_track = stream
            update_fields.append('pre_u_track')
        # Standardise chosen_programme to match the SILENT auto-settle (canonical course name +
        # the same cleaned institution), so a CONFIRMED pre-U pick reads identically to an
        # auto-settled one — never the raw "Tingkatan Enam Semester 1" / ALL-CAPS school the offer
        # prints (owner 2026-07-17; #119/#120 vs #103). The whole-doc write above kept the raw text.
        # Gate on the OFFER's own detected type (like autofill), NOT the declared pathway: a pre-U
        # pathway confirmed against an offer we could not type (detect returns '' — no keyword we
        # recognise) must keep its real programme name, never be forced to "Tingkatan Enam". A
        # CROSS-family offer (#43: stpm declared, PISMP offer) no longer reaches here at all — the
        # reconciliation above has already moved chosen_pathway off pre-U.
        if op.is_pre_u(offer_type):
            canon = op.canonical_pre_u_course(pw)
            cp_std = dict(application.chosen_programme) if isinstance(application.chosen_programme, dict) else {}
            if canon:
                cp_std['course_name'] = canon
            if inst:
                cp_std = card_display.with_institution(cp_std, inst)
            application.chosen_programme = cp_std   # chosen_programme already in update_fields

    # PISMP (owner 2026-07-18): pin the SPECIFIC catalogue course from the offer's stated BIDANG when it
    # resolves to a unique course (a vernacular bidang — Bahasa Tamil → SJKT). Recording the course_id
    # makes the cockpit link the right PISMP course instead of a stale STPM one (the #43 display bug).
    # A multi-aliran bidang is pinned via the profile Aliran picker instead (no unique course here).
    if offer_type == 'pismp':
        resolved = op.resolve_pismp_course((chk.get('bidang') or '').strip())
        if resolved:
            cp = dict(application.chosen_programme) if isinstance(application.chosen_programme, dict) else {}
            cp = card_display.with_institution(cp, cp.get('institution') or chk['institution'])
            cp.update({'course_id': resolved['course_id'], 'course_name': resolved['course_name'],
                       'source': 'offer_letter_confirmed'})
            application.chosen_programme = cp
            if 'chosen_programme' not in update_fields:
                update_fields.append('chosen_programme')

    _settle_stale_course_id(application, offer, prog, offer_type)   # TD-145: before the alignment
    # Align the institution to the recommender CATALOGUE — the single source of truth (owner
    # 2026-07-18). Offer letters often print the institution ALL-CAPS ("INSTITUT PENDIDIKAN GURU
    # KAMPUS TUANKU BAINUN") and confirm_pathway stored that raw text; the catalogue holds the clean
    # title-case name (the course selector reads it). For a catalogue-linked (tertiary) programme,
    # swap in the catalogue's canonical spelling when it UNIQUELY matches the stored value (same
    # place, cleaner — never a different institution). Matric aligns in the pre-U branch above; STPM
    # schools are deliberately NOT catalogue-matched. Mirrors autofill_pathway_from_offer.
    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    _cid = (cp.get('course_id') or '').strip()
    _inst = (cp.get('institution') or '').strip()
    if _cid and _inst and not op.is_pre_u(application.chosen_pathway or ''):
        canon = op.catalogue_institution(_cid, _inst)
        if canon and canon != _inst:
            cp = card_display.with_institution(cp, canon)
            application.chosen_programme = cp
            if 'chosen_programme' not in update_fields:
                update_fields.append('chosen_programme')

    _save_and_refresh_profile(application, update_fields)   # TD-210: the profile follows
    return True


def _save_and_refresh_profile(application, update_fields):
    """Save the confirmed application and, in the SAME transaction, refresh the student's PROFILE.

    TD-210 (owner 2026-10-05, "Yes" to option (B) of the 2026-08-01 sync decision). The profile is
    the durable home of the pathway and the two-way sync (``family.copy_pathway``) lets a populated
    profile value win on the next /profile edit, so a profile left on the student's ORIGINAL
    declaration would push the superseded pathway back (#43: application pismp, profile stpm).

    Runs only when this confirm CHANGED the pathway itself — the type or the pre-U stream/school,
    i.e. one of ``OFFER_WRITTEN_PATHWAY_FIELDS`` is in ``update_fields`` (each is appended only on
    a change) — and only when the profile follows this application (``profile_follows``). A blank
    reaches the profile only where THIS confirm cleared the field; any other blank on the
    application never erases a profile value (``copy_pathway``'s own rule)."""
    from django.db import transaction

    from ..family import OFFER_WRITTEN_PATHWAY_FIELDS
    with transaction.atomic():
        application.save(update_fields=update_fields)
        if not any(f in update_fields for f in OFFER_WRITTEN_PATHWAY_FIELDS):
            return
        if profile_follows(application):
            sync_profile_pathway(application, may_clear=lambda f: f in update_fields)


#: The pathway fields a confirm writes and the profile is refreshed with (TD-210).
PROFILE_SYNCED_FIELDS = ('chosen_pathway', 'pre_u_track', 'pre_u_institution', 'chosen_programme')


def profile_follows(application):
    """Does the student's profile follow THIS application? The /profile edit syncs into the
    student's latest application that is still OPEN (``apps/courses/views.py``), so the profile
    follows this one unless a LATER application is still open. A later decided one does not count:
    it is not where a /profile edit lands."""
    from ..family import DECIDED_STATUSES
    profile = application.profile
    return profile is not None and not (
        profile.scholarship_applications.filter(id__gt=application.id)
        .exclude(status__in=DECIDED_STATUSES).exists())


def _blank(v):
    return not (v.strip() if isinstance(v, str) else v)


def sync_profile_pathway(application, *, may_clear, write=True):
    """Copy ``PROFILE_SYNCED_FIELDS`` from the application onto its profile where they differ, and
    return the names of the fields written. A blank replaces a populated profile value only when
    ``may_clear(field)`` says so. Reads the profile ROW first: ``application.profile`` may be a
    cached instance older than a /profile edit made since it was loaded. ``write=False`` only
    reports (the backfill's dry run)."""
    profile = application.profile
    profile.refresh_from_db(fields=list(PROFILE_SYNCED_FIELDS))
    changed = []
    for f in PROFILE_SYNCED_FIELDS:
        new, old = getattr(application, f), getattr(profile, f)
        if new == old or (_blank(new) and not _blank(old) and not may_clear(f)):
            continue
        changed.append(f)
    if changed and write:
        for f in changed:
            setattr(profile, f, getattr(application, f))
        profile.save(update_fields=changed)
    return changed


def _settle_stale_course_id(application, offer, prog, offer_type):
    """TD-145 (owner 2026-10-04): a tertiary confirm to a DIFFERENT place must not keep the old
    ``course_id``.

    The sponsor card (``card_display.programme_split``) and ``course_href`` prefer the catalogue's
    name and link through ``course_id`` over the free-text name, so a student who picked a UMK
    course and confirmed a UTHM offer would otherwise show UMK's course, and a link to it, beside
    "UTHM". The id is STALE when either
      * it is a pre-U virtual course (stpm-sains, matric-…) and the RECONCILED pathway is tertiary —
        left in place, the catalogue alignment below would pick one of its ~240 SCHOOLS as the
        institution; or
      * the verdict's own test says the confirmed institution is a different place:
        ``institution_agreement(cid, '', inst) == 'clash'``. 'unknown' (a variant we cannot place,
        "UNIVERSITI KEBANGSAAN MALAYSIA, 43600 BANGI") keeps the id — the confirm and the chip
        never disagree; or, for a MULTI-campus course (where that test can only say 'unknown' with
        nothing recorded), the letter names none of its campuses AND exactly names another known
        catalogue institution (a poly diploma pick, a UTHM letter); or
      * TD-331 (2026-10-04): the place is the same but the letter names a DIFFERENT catalogue course
        there — the verdict's own ``programme_agreement(cid, prog, inst) == 'clash'`` — and the
        letter states its level (``detect_pathway_type``). 'unknown' (an umbrella name, a course
        we cannot pin, a letter with no level word) keeps the id: cannot tell is not a change.
    A stale id is re-pinned when ``resolve_catalogue_course`` names a UNIQUE tertiary course at the
    new place AT THE SAME LEVEL as the letter (``detect_pathway_type``: a degree letter never pins a
    diploma), else the key is dropped. A pick with NO id is linked by ``offer_link.pinned_course``
    (2026-11-01). Pre-U and PISMP confirms (pinned above by their own rules) keep what they have. Mutates ``application.chosen_programme`` only; the caller saves it."""
    from .. import offer_pathway as op
    # ⚠ The RECONCILED type: confirm_pathway has already moved a stpm→degree switch to 'degree'.
    pw = (application.chosen_pathway or '').strip().lower()
    if op.is_pre_u(pw) or pw == 'pismp' or offer_type == 'pismp':
        return
    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    cid, inst = (cp.get('course_id') or '').strip(), (cp.get('institution') or '').strip()
    # The letterhead too (2026-10-31): a hostel line yields to it, as in every other reader.
    vf = offer.vision_fields if isinstance(offer.vision_fields, dict) else {}
    issuer = str(((vf.get('fields') or {}) if isinstance(vf.get('fields'), dict) else {}).get('issuer') or '').strip()
    if not cid:
        # 2026-11-01: a LABELS-only confirm is linked to the catalogue course the letter names (ONE
        # course, a pinned campus, the letter's own level) — #243 was confirmed before the matcher
        # could read a degree, and stayed unlinked. Nothing to re-pin when nothing pins: keep labels.
        from .offer_link import pinned_course
        application.chosen_programme = pinned_course(cp, prog, inst, issuer) or cp
        return
    preu_ids = set(op.PREU_COURSE_SLUG.values())
    level = op.detect_pathway_type(prog, '')
    if not (cid in preu_ids or (inst and (
            _names_another_place(op, cid, inst, issuer)
            or (level and op.programme_agreement(cid, prog, inst, issuer) == 'clash')))):
        return
    cp = dict(cp)
    match = op.resolve_catalogue_course(prog, inst, issuer) or {}
    pinned = match.get('course_id') or ''
    # Never a pre-U virtual course: the catalogue links them to ~250 schools whose names share a
    # university's tokens ("SMK Bandar Tun Hussein Onn 2"), so a 'Sains' degree at UTHM can
    # "resolve" to stpm-sains. A tertiary confirm re-pins only to a tertiary course of its level.
    if (pinned and pinned not in preu_ids and level
            and level == op.detect_pathway_type(match.get('course_name') or '', '')
            and not op.offer_contradicts_course_institution(pinned, inst, issuer)):
        cp['course_id'] = pinned
    else:
        cp.pop('course_id', None)
        # Ids only — never a name (the doc and the application are enough to find it).
        logger.warning('pathway confirm dropped a stale course_id (doc %s, application %s)',
                       offer.id, application.id)
    application.chosen_programme = cp


def _confirmed_place(op, application, prog, inst, issuer):
    """The institution the confirm stores: the letter's line, unless it is a hostel / centre line that
    yields to the letterhead (``letter_place``, round-2 review 2026-10-31) — then the CATALOGUE's
    spelling of that campus, never the hostel ("KOLEJ SRI RAJANG" + UPM → "Universiti Putra
    Malaysia"). The course is the letter's own, else the stored pick (TD-447, A2.7a: a STALE stored
    course read the hostel against the wrong course's campuses and kept it). No issuer, no yield."""
    from ..offer_course_match import letter_place
    if not issuer:
        return inst
    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    cid = (op.resolve_catalogue_course(prog, inst, issuer) or {}).get('course_id') or (
        cp.get('course_id') or '').strip()
    place = letter_place(cid, inst, issuer) if cid else inst
    if place == inst:
        return inst
    return op.catalogue_institution(cid, place) or op.sole_catalogue_institution(cid) or place


def _names_another_place(op, cid, inst, issuer=''):
    """TD-145: is ``inst`` demonstrably NOT where course ``cid`` is taught? The verdict's own clash,
    or — multi-campus — no campus named AND the letter exactly names another catalogue institution.
    A place we cannot read is never 'another place' (the id is kept)."""
    if op.institution_agreement(cid, '', inst, issuer) == 'clash':
        return True
    return bool(op.offer_contradicts_course_institution(cid, inst, issuer)
                and op._names_another_institution('', '', inst))
