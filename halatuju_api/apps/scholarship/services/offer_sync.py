"""
Reading an offer letter back onto the application: dates, institution, pathway.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
import logging
from datetime import datetime, timezone as _tz

from django.utils.dateparse import parse_date

from apps.courses import public as courses_public

from ..document_snapshot import SNAPSHOT_ORDER
from ..school_names import keep_our_town
from .completeness import application_completeness

#: ⚠ THE PACKAGE NAME, WRITTEN OUT. Never `__name__`: in a submodule that reads
#: `apps.scholarship.services.<module>`, and the one `assertLogs('apps.scholarship.services')`
#: site would still pass (a parent logger records its children) while the name on every line
#: changed underneath it. H11 met exactly this in `views_admin`.
logger = logging.getLogger('apps.scholarship.services')


def sync_reporting_date_from_offer(application, offer=None):
    """Copy the offer letter's reporting date into ``ScholarshipApplication.reporting_date``.

    THE single owner of that copy (owner 2026-07-23). It exists as its own function because the
    date is an independent fact — when the student starts — that has nothing to do with settling
    which PATHWAY they are on, yet it used to be written at the bottom of
    ``autofill_pathway_from_offer``, below four guards that abandon on a pathway disagreement.
    Result: the students whose offer disagreed with their declaration (exactly the ones sent a
    "please confirm" query) silently lost their date, and with it the correct bursary size and
    their semester-result request.

    A later re-extraction that yields a date DOES overwrite an officer-entered one, deliberately:
    the officer only typed a value because the letter had none, so a letter we can now read is
    better evidence than a human's inference. Returns True when it wrote.
    """
    from ..models import ApplicantDocument
    from ..pathway_engine import student_offer_check, parse_reporting_date
    if offer is None:
        offer = (ApplicantDocument.objects.filter(
                    application=application, doc_type='offer_letter', superseded_at__isnull=True)
                 .order_by(*SNAPSHOT_ORDER).first())
    if offer is None:
        return False
    rd = parse_reporting_date(student_offer_check(offer).get('reporting_date'))
    if rd is None or application.reporting_date == rd:
        return False
    application.reporting_date = rd
    application.save(update_fields=['reporting_date'])
    return True


def sync_institution_from_catalogue(application, offer=None, offer_check=None):
    """Fill a BLANK ``chosen_programme.institution`` — WHERE the student will study.

    THE single owner of that copy, and its own function for the same reason
    ``sync_reporting_date_from_offer`` is: the institution is an independent fact that has nothing
    to do with settling which PATHWAY a student is on, yet it used to be written at the bottom of
    ``autofill_pathway_from_offer``, below four guards that abandon on a name/IC/junk/pathway
    disagreement (lessons #11 — "a fact riding as a passenger in a function whose real job is
    something else inherits every one of that function's exits"). #48 is the proof: one letter, one
    function, the date hoisted in 2026-07-23 and the institution left behind, so the cockpit showed
    a ticked reporting date beside an empty Institution.

    It matters because the field is sponsor-facing and its blank is INVISIBLE, not ugly:
    ``card_display.resolve_institution`` returns '' and the sponsor FE renders the line only when
    truthy, so an unfilled institution doesn't read as "—" to a sponsor — the line vanishes from the
    card. Owner 2026-07-25: it is a must-fill.

    Resolution order, most authoritative first — each already-sanctioned machinery, nothing new:
      1. the course is offered at exactly ONE campus → the catalogue IS the answer
         (``sole_catalogue_institution``; needs no offer at all, so it fixes a student who has
         uploaded nothing yet);
      2. multi-campus → the OFFER letter's institution, validated against the catalogue's campus
         list (``catalogue_institution``) — used ONLY when the letter is the applicant's own
         (name/IC not mismatched), so a wrong-person letter can never name a campus;
      3. MATRIC with no course_id → the catalogue college for the declared state, via the
         ``matric-<track>`` virtual course (12 state-unique colleges → a safe unique match).

    Deliberately NOT resolved: **STPM**. Its ~250 near-identical school names make a catalogue match
    unsafe (lessons #378), and laundering the student's own declared school into ``chosen_programme``
    would attribute their answer to the offer letter — the #117(d) guard. A blank STPM institution is
    a human's to fill, not this function's to guess.

    Never overwrites a non-blank value (a stored institution is the caller's to protect; junk is
    fixed at source, per ``card_display``). Only the ``institution`` sub-key is touched —
    ``course_id``/``course_name``/``source`` are preserved, so nothing is re-attributed to the offer.
    Idempotent. Returns True when it wrote.
    """
    resolved = institution_fill(application, offer=offer, offer_check=offer_check)
    if not resolved:
        return False
    from .. import card_display
    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    application.chosen_programme = card_display.with_institution(cp, resolved)
    application.save(update_fields=['chosen_programme'])
    return True


def institution_fill(application, offer=None, offer_check=None):
    """The institution ``sync_institution_from_catalogue`` would write, or '' — READ-ONLY, so the
    repair command's report and the writer share one answer (review 2026-10-31). See the writer."""
    from ..models import ApplicantDocument
    from ..pathway_engine import student_offer_check
    from .. import offer_pathway as op

    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    if (cp.get('institution') or '').strip():
        return ''                         # already recorded — never overwrite

    cid = (cp.get('course_id') or '').strip()

    # Read the letter once (the caller usually already has). Needed even for the sole-campus case,
    # because a letter that CONTRADICTS the declared course is a stop — see below.
    if offer_check is None:
        if offer is None:
            offer = (ApplicantDocument.objects.filter(
                        application=application, doc_type='offer_letter',
                        superseded_at__isnull=True)
                     .order_by(*SNAPSHOT_ORDER).first())
        offer_check = student_offer_check(offer) if offer is not None else {}
    wrong_person = (offer_check.get('name') == 'mismatch'
                    or offer_check.get('ic') == 'mismatch')
    offer_inst = '' if wrong_person else (offer_check.get('institution') or '').strip()
    # Junk in the institution slot (a leaked clause number "2.5." / a 'Tarikh' line — #47/#125) is
    # not an institution and must not be read as disagreeing with anything.
    from .. import card_display
    if offer_inst and (card_display.looks_like_clause_number(offer_inst)
                       or card_display.looks_like_date(offer_inst)):
        offer_inst = ''
    # The letter's PLACE — a hostel line yields to the issuer naming the university (2026-10-31).
    # The same `letter_place` the readers (institution_agreement / offer_contradicts_…) use.
    if cid and not wrong_person:
        from ..offer_course_match import letter_place
        offer_inst = letter_place(cid, offer_inst, (offer_check.get('issuer') or '').strip())

    resolved = op.sole_catalogue_institution(cid) if cid else ''
    if resolved and op.offer_contradicts_course_institution(cid, offer_inst):
        # The student's own letter names an institution that is NOT a campus of the course they
        # declared (#11 Politeknik Ungku Omar vs a UPNM asasi, #64 i-CATS vs UPM, #86 Cyberjaya vs
        # UMK, #113 UTAR vs UMK, #93 UniMAIWP vs UMK — every one a private/other place against a
        # declared public course). The catalogue's answer would be *consistent with the declaration*
        # and *wrong about the student*, on a SPONSOR-FACING field. Abstain: the pathway verdict
        # already raises this as a clash for a human to settle, and `backfill_institution` lists it.
        resolved = ''
    elif not resolved:
        if cid and offer_inst:
            # Multi-campus: the letter names the campus, the catalogue validates it is a campus OF
            # THIS course (unique match) and supplies the canonical casing.
            resolved = op.catalogue_institution(cid, offer_inst)
        elif not cid and (application.chosen_pathway or '').strip().lower() == 'matric':
            track = (application.pre_u_track or '').strip().lower()
            vc = op.preu_course_id('matric', track)
            hint = offer_inst or (application.pre_u_institution or '').strip()
            resolved = op.catalogue_institution(vc, hint) if (vc and hint) else ''

    return resolved or ''


def set_reporting_date_by_officer(application, admin, value):
    """Record a reporting date an officer established by hand — the fallback for a letter that
    carries no readable date (owner 2026-07-23).

    No provenance columns by owner decision: this is a rare one-off, and the cockpit already
    distinguishes a typed date from a documented one for free (its verified tick reads DOCUMENT
    corroboration, so a hand-typed date renders without one). WHO typed it is captured by the
    AUDIT log line below — the same treatment other one-off admin corrections get.

    Raises ValueError('date_required') on a blank/unparseable value."""
    if value is None or str(value).strip() == '':
        raise ValueError('date_required')
    if isinstance(value, str):
        value = parse_date(value.strip())
        if value is None:
            raise ValueError('date_required')
    application.reporting_date = value
    application.save(update_fields=['reporting_date'])
    logger.info('AUDIT reporting_date_set app_id=%s by=%s value=%s',
                application.id, (getattr(admin, 'email', '') or '?'), value)
    return True


def autofill_pathway_from_offer(application):
    """Silently settle a pathway the student had NOT yet locked, from a verified offer
    letter — no student query (the undecided→decided case the ``pathway_confirm`` query
    is *not* for). Mirrors the apply form's own storage shapes (see ``offer_pathway``):
    pre-U → ``chosen_pathway`` + ``pre_u_track`` + ``pre_u_institution`` (school as text);
    tertiary → ``chosen_programme`` with a canonical ``course_id`` on a confident catalogue
    match, else plain labels. Also clears the "still deciding" framing (``pathway_certainty
    = 'sure'``) so the cockpit stops showing the student as exploring.

    Deliberately does NOT stamp ``pathway_confirmed_at`` — that short-circuits the verdict
    BEFORE the clash check, so stamping here would mask a future genuinely-different offer.
    The verdict reaches 'verified' on its own (readable, non-clashing offer); writing
    ``chosen_programme`` also means a later clashing offer is now compared against it and
    correctly raises ``pathway_confirm``.

    Fires only when the offer is the applicant's (identity not mismatched), readable, and
    NOT a genuine clash with an already-specific declared programme (that stays the
    ``pathway_confirm`` query's job). No-op (returns False) otherwise. Idempotent."""
    from ..models import ApplicantDocument
    from ..pathway_engine import student_offer_check
    from .. import offer_pathway as op

    offer = (ApplicantDocument.objects.filter(
                application=application, doc_type='offer_letter', superseded_at__isnull=True)
             .order_by(*SNAPSHOT_ORDER).first())
    if offer is None:
        return False
    # FIRST, unconditionally: the reporting date is an independent fact about WHEN the student
    # starts. It used to be written at the BOTTOM of this function, below four `return False`
    # guards about the PATHWAY — so a letter whose programme disagreed with the declaration (the
    # very case that raises the confirm query) lost its date as collateral damage. 45% of
    # applications that needed a pathway confirm had a NULL date against 3.8% of the rest.
    # Its result is folded into this function's return value, which means "did I write
    # anything" (backfill_offer_pathways counts on it) — so moving the write out must not
    # silently turn a real update into a reported no-op.
    date_written = sync_reporting_date_from_offer(application, offer=offer)
    chk = student_offer_check(offer)
    # SECOND, also unconditionally: WHERE the student studies is likewise independent of settling
    # the pathway, and used to be written below these same guards — which is how #48 ended up with
    # a ticked reporting date and an empty Institution. sync_institution_from_catalogue owns the
    # copy now (it does its own wrong-person check before using the letter as a campus hint), so it
    # runs above every `return` below. Folded into this function's return value for the same
    # reason the date is: the value means "did I write anything".
    inst_written = sync_institution_from_catalogue(application, offer=offer, offer_check=chk)
    wrote_early = date_written or inst_written
    # Wrong-person letter (name OR IC clash) → never adopt. S6: nor a confirmation of studies (ruling 4).
    from ..pathway_engine import is_confirmation_letter
    if chk['ic'] == 'mismatch' or chk['name'] == 'mismatch' or is_confirmation_letter(offer):
        return wrote_early
    prog = (chk['programme'] or '').strip()
    inst = (chk['institution'] or '').strip()
    # A bare numbered-clause header ("2.4."/"2.5.") leaked from an offer's section numbering (#47)
    # is never a programme/institution — drop it before it reaches ANY stored field
    # (pre_u_institution as well as chosen_programme), defence-in-depth over the read-side guard.
    from .. import card_display
    if prog and card_display.looks_like_clause_number(prog):
        prog = ''
    if inst and card_display.looks_like_clause_number(inst):
        inst = ''
    if not prog and not inst:
        return wrote_early  # nothing readable to SETTLE — but date/institution may have landed
    from .offer_link import fill_empty_pick  # owner 2026-10-31 / 2026-11-01: realign, else fill an empty pick
    if realign_bumi_only_pick(application, offer, chk) or fill_empty_pick(application, offer, chk):
        return True
    # A genuine clash with a SPECIFIC declared programme is the confirm query's job, not a
    # silent overwrite.
    if chk['pathway'] == 'mismatch':
        return wrote_early

    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    locked = bool(cp.get('course_id')) and application.pathway_certainty == 'sure'

    fields = []

    # Pathway ADOPTION only runs when the student hasn't already locked a precise pick —
    # we never silently overwrite a deliberate, confirmed choice. (The reporting date below
    # is settled regardless: it's a fact off the offer, independent of the chosen pathway,
    # so a locked student must still get it persisted — this was the gap that left
    # reporting_date NULL for confirmed applicants.)
    ptype = op.detect_pathway_type(prog, inst)
    pw = (application.chosen_pathway or '').strip().lower() or ptype

    track = _standardise_preu_track(application, pw, prog, op, fields)
    effective_track = (application.pre_u_track or track or '').strip().lower()

    if not locked:
        _adopt_unlocked_pathway(application, cp, chk, ptype, prog, inst, pw, effective_track, op,
                                fields)

    if _normalise_catalogue_institution(application, offer, chk, op, fields):
        wrote_early = True    # it saved itself; don't re-add chosen_programme to `fields`
    # (The date and the must-fill institution are synced at the TOP — see their docstrings.)
    if not fields:
        return wrote_early
    application.save(update_fields=fields)
    return True


def _standardise_preu_track(application, pw, prog, op, fields):
    """Part of ``autofill_pathway_from_offer`` (split out by audit A3.8, unchanged): fill a blank
    pre-U track. Appends to ``fields``; returns the track it parsed ('' when none)."""
    # Standardise the pre-U TRACK first (it's needed below to reach the matric catalogue
    # college). Canonical vocabulary (Matrikulasi: sains/kejuruteraan/sains_komputer/
    # perakaunan; STPM: sains/sains_sosial); fill a blank/'not_sure' only — never clobber a
    # deliberate pick — regardless of lock state.
    track = ''
    if pw == 'matric':
        track = op.parse_matric_track(prog)
    elif pw == 'stpm':
        track = op.parse_stpm_stream(prog)
        if not track:
            profile = getattr(application, 'profile', None)
            track = op.infer_stpm_bidang(courses_public.spm_grades_for(profile),  # tertiary: prereq only (#62)
                                         getattr(profile, 'stream_subjects', None))
    if track and (application.pre_u_track or '').strip().lower() in ('', 'not_sure'):
        application.pre_u_track = track
        fields.append('pre_u_track')
    return track


def _canonical_preu_institution(application, pw, effective_track, inst, op):
    """Part of ``autofill_pathway_from_offer`` (a closure there until audit A3.8; body unchanged)."""
    # Matric → the catalogue college for the student's STATE (via the matric-<track> virtual
    # course; 12 state-unique colleges → safe). STPM → casing-only clean of the recorded
    # school (NO catalogue match: ~250 near-identical names, SMK vs SMJK indistinguishable —
    # would change which school the student attends). '' when nothing resolves.
    if pw == 'matric':
        vc = op.preu_course_id('matric', effective_track)
        hint = (inst or '').strip() or (application.pre_u_institution or '').strip()
        return op.catalogue_institution(vc, hint) if vc else ''
    if pw == 'stpm':
        # #117 (d): standardise ONLY what the offer letter actually read. Passing
        # application.pre_u_institution as a fallback laundered the student's OWN declared
        # school into chosen_programme stamped source='offer_letter_auto' whenever the offer's
        # institution failed to extract — so the cockpit showed the SMK as if the offer said so.
        # If the offer institution is blank, leave it blank rather than attribute the student's
        # own answer to the letter.
        return keep_our_town(application.pre_u_institution, op.clean_school_name(inst))
    return ''


def _adopt_unlocked_pathway(application, cp, chk, ptype, prog, inst, pw, effective_track, op,
                            fields):
    """Part of ``autofill_pathway_from_offer`` (split out by audit A3.8, unchanged): adopt the
    offer's pathway for a student with no locked pick. Sets fields on ``application`` and appends
    their names to ``fields``; the caller saves."""
    if op.is_pre_u(ptype):
        # Pre-U: structured pathway + school (apply-form parity). Fill blanks only —
        # never clobber something the student deliberately typed.
        if not (application.chosen_pathway or '').strip():
            application.chosen_pathway = ptype
            fields.append('chosen_pathway')
        if not (application.pre_u_institution or '').strip():
            application.pre_u_institution = inst
            fields.append('pre_u_institution')

    # Display programme: a canonical course_id for a confident tertiary match, else labels.
    # Pre-U course names are STANDARDISED ("Program Matrikulasi" / "Tingkatan Enam"; the
    # stream/jurusan lives in pre_u_track) AND the institution is canonicalised here too
    # (matric → catalogue college; STPM → casing-only), so a re-run is idempotent and never
    # reintroduces raw offer wording (e.g. "TINGKATAN ENAM SEMESTER 1 TAHUN 2025").
    # Write-side guard (defence-in-depth): a mis-slotted offer (institution in the
    # programme slot / a 'Tarikh' line in the institution slot — the #125 fault) is
    # sanitised before it can be stored.
    from .. import card_display
    g_prog, g_inst, _rep = card_display.sanitise_offer_slots(prog, inst)
    new_cp = {'course_name': g_prog, 'institution': g_inst, 'source': 'offer_letter_auto'}
    if op.is_pre_u(ptype):
        canon = op.canonical_pre_u_course(ptype)
        if canon:
            new_cp['course_name'] = canon
        canon_inst = _canonical_preu_institution(application, pw, effective_track, inst, op)
        if canon_inst:
            new_cp['institution'] = canon_inst
    else:
        match = op.resolve_catalogue_course(g_prog, g_inst, (chk.get('issuer') or '').strip())
        if match:
            new_cp = {**match, 'source': 'offer_letter_auto'}
    # Only overwrite when there's no precise existing pick to protect, and only when the
    # value actually changes (keeps re-runs idempotent).
    if not cp.get('course_id') and cp != new_cp:
        application.chosen_programme = new_cp
        fields.append('chosen_programme')

    # The place is confirmed — drop the "still deciding" framing.
    if application.pathway_certainty != 'sure':
        application.pathway_certainty = 'sure'
        fields.append('pathway_certainty')


def _normalise_catalogue_institution(application, offer, chk, op, fields):
    """Part of ``autofill_pathway_from_offer`` (split out by audit A3.8, unchanged): tidy a
    catalogue-linked institution name (appends to ``fields``), or fill a blank one. Returns True
    when the fill wrote (it saves itself)."""
    from .. import card_display
    # Single-source-of-truth for a catalogue-linked programme's institution NAME: the recommender
    # CATALOGUE (course_id → Institution), not the offer letter — so OCR variants ("POLITEKNIK
    # SEBERANG PERAI (POLITEKNIK PREMIER)") are ironed out and the bursary can't disagree with the
    # recommender. Runs regardless of lock state; only the institution sub-key is touched.
    #
    # Two DIFFERENT jobs, deliberately split (they used to be one block, which is how the must-fill
    # ended up below the guards):
    #   • NORMALISING an institution already on file — display tidying, stays here;
    #   • FILLING a blank one — the must-fill, owned by sync_institution_from_catalogue() and called
    #     at the TOP of this function, above every guard.
    # The fill is attempted once more here because the `not locked` branch above may just have
    # written a fresh course_id, and a course's institution can only be resolved once it exists.
    cp_now = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    cid_now = (cp_now.get('course_id') or '').strip()
    inst_now = (cp_now.get('institution') or '').strip()
    if cid_now and inst_now:
        canon_inst = op.catalogue_institution(cid_now, inst_now)
        if canon_inst and canon_inst != inst_now:
            application.chosen_programme = card_display.with_institution(cp_now, canon_inst)
            if 'chosen_programme' not in fields:
                fields.append('chosen_programme')
    elif cid_now:
        if sync_institution_from_catalogue(application, offer=offer, offer_check=chk):
            return True
    return False


#: When the scholarship course picker became COMPLETE (owner, 2026-11-01: a pick made before it was
#: made on an incomplete list, so it is not a real selection). The last piece, MARA's own diplomas
#: under MARA (commit fadedfc1), went live in the deploy of commit 1f91f495: Cloud Build 584c29de
#: (web) finished 2026-10-31 05:00:23 UTC and 92af6beb (api, the offerings endpoint) 05:10:20 UTC —
#: 13:10:20 MYT, read from `gcloud builds list` on 2026-11-01. The later one, rounded up a second.
PICKER_COMPLETE_AT = datetime(2026, 10, 31, 5, 10, 21, tzinfo=_tz.utc)


def realign_basis(application, course_id):
    """Why a genuine offer for ``course_id`` may replace this application's own pick — ``'bumi_only'``
    (the course is Bumiputera-only: owner, 2026-10-31) or ``'old_pick'`` (owner, 2026-11-01: picked
    before ``PICKER_COMPLETE_AT``, on an incomplete list) — or the skip: ``'new_pick'`` (submitted
    since, so a real choice) / ``'may_have_repicked'`` (submitted before, but the profile has been
    saved since; there is no per-pick timestamp and ``StudentProfile.updated_at`` moves on ANY full
    save of the profile, a pathway edit or not — so in doubt it is skipped, never realigned)."""
    from ..offer_course_match import is_bumiputera_only
    if is_bumiputera_only(course_id):
        return 'bumi_only'
    submitted = getattr(application, 'submitted_at', None)
    if submitted is None or submitted >= PICKER_COMPLETE_AT:
        return 'new_pick'
    saved = getattr(getattr(application, 'profile', None), 'updated_at', None)
    if saved is None or saved >= PICKER_COMPLETE_AT:
        return 'may_have_repicked'
    return 'old_pick'


def plan_bumi_realign(application, offer, chk):
    """``(skip_reason, new_chosen_programme, new_pathway)`` — whether the owner's Bumiputera-only
    realignment applies to this application's live offer. ``skip_reason`` '' means it does.

    Owner, 2026-10-31: *"Before the fix, bumiputra courses were not shown; so students may have
    picked others. Now that it is fixed, we may realign the course and institutions based on the
    offer letter, and not treat the previous selection as real selection. This should apply to all
    courses that are open only to bumiputra."* So a pick the STUDENT made gives way to the offer's
    course — even a locked one — when ALL of these hold, checked in this order (each failure is the
    reason the repair command prints):

    ``decided``          querying is locked (``querying_locked``: a locked status, or a submitted
                         interview) or an officer verdict is recorded (``verdict_decided_at`` / overall);
    ``not_own_letter``   the letter's name or IC is a mismatch;
    ``not_genuine``      the offer is not scored genuine (``offer_band``);
    ``pre_u_offer``      the letter is a Form 6 / matriculation offer (no catalogue course_id shape);
    ``unresolved``       the letter does not name ONE catalogue course, at the level it states (a
                         letter with no level word, or a pre-U virtual course, never realigns);
    ``campus_unpinned``  the course has several campuses and the letter names none or several — the
                         realignment never writes a campus it cannot pin (a human does);
    ``same_course``      the stored pick already is that course;
    ``new_pick`` /       the course is open to all (its OWN flag — the student's Bumiputera answer is
    ``may_have_repicked``  never read, decisions.md 2026-10-28) and the pick is not an OLD one: see
                         ``realign_basis`` (owner, 2026-11-01 — the date rule);
    ``confirmed_source`` a human or an earlier offer settled the pick (``CONFIRMED_CP_SOURCES``; an
                         ``offer_letter_auto`` pick WITHOUT a course_id is only labels, so not settled);
    ``pre_u``            the stored pathway is Form 6 / matriculation — a human decides.

    ``new_pathway`` is the course's own picker pathway (``course_pathway_type``), so the payment
    calendar, the funding estimate and the semester-result ask read the course she now holds."""
    from .. import card_display
    from .. import offer_pathway as op
    from ..family import CONFIRMED_CP_SOURCES
    from ..offer_course_match import pinned_match
    from ..pathway_engine import is_confirmation_letter, offer_band
    from .querying import querying_locked
    verdict = application.officer_verdict if isinstance(application.officer_verdict, dict) else {}
    if querying_locked(application) or application.verdict_decided_at or verdict.get('overall'):
        return 'decided', None, ''
    if chk.get('name') == 'mismatch' or chk.get('ic') == 'mismatch':
        return 'not_own_letter', None, ''
    if offer_band(offer) != 'genuine' or is_confirmation_letter(offer):
        return 'not_genuine', None, ''        # S6: a confirmation of studies never writes a pick
    prog, inst = (chk.get('programme') or '').strip(), (chk.get('institution') or '').strip()
    if op.is_pre_u(op.detect_pathway_type(prog, inst)):
        return 'pre_u_offer', None, ''
    # The link's and the confirm's own test (round-3 review): ONE course, never a pre-U virtual one,
    # at the level the letter STATES, at ONE campus.
    why, match = pinned_match(prog, inst, (chk.get('issuer') or '').strip())
    if why:
        return why, None, ''
    cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    if (cp.get('course_id') or '').strip() == match['course_id']:
        return 'same_course', None, ''
    basis = realign_basis(application, match['course_id'])
    if basis not in ('bumi_only', 'old_pick'):
        return basis, None, ''
    source = cp.get('source') or ''
    if source in CONFIRMED_CP_SOURCES and (source != 'offer_letter_auto' or cp.get('course_id')):
        return 'confirmed_source', None, ''
    if op.is_pre_u((application.chosen_pathway or '').strip().lower()):
        return 'pre_u', None, ''
    # card_display.with_institution owns the institution / institution_id pair: a pick that carried
    # an id gets the new place's catalogue id (or loses the key), never the old campus's id.
    new_cp = card_display.with_institution(
        {'institution_id': ''} if 'institution_id' in cp else {}, match['institution'])
    new_cp.update(course_id=match['course_id'], course_name=match['course_name'],
                  source='offer_letter_auto')
    return '', new_cp, courses_public.course_pathway_type(match['course_id'])


def realign_bumi_only_pick(application, offer, chk):
    """Apply ``plan_bumi_realign``: write the offer's course over the student's own pick, its
    pathway when that differs, and ``pathway_certainty='sure'``; refresh the PROFILE in the same
    transaction when it follows this application (as ``confirm_pathway`` does, TD-210 — else a later
    /profile save would copy the old pathway back). Logs an AUDIT line. Returns True when it wrote.
    Called from ``autofill_pathway_from_offer`` (upload, re-read, backfill) BEFORE its mismatch exit,
    and by ``realign_bumi_offers``. Idempotent: the written pick is a confirmed source."""
    from django.db import transaction

    from .confirmation import profile_follows, sync_profile_pathway
    reason, new_cp, new_pathway = plan_bumi_realign(application, offer, chk)
    if reason:
        return False
    basis = realign_basis(application, new_cp['course_id'])     # before the write: the profile sync
    old_cp = application.chosen_programme if isinstance(application.chosen_programme, dict) else {}
    old_pathway = application.chosen_pathway or ''
    application.chosen_programme = new_cp
    fields = ['chosen_programme']
    if new_pathway and new_pathway != old_pathway.strip().lower():
        application.chosen_pathway = new_pathway
        fields.append('chosen_pathway')
    if application.pathway_certainty != 'sure':
        application.pathway_certainty = 'sure'
        fields.append('pathway_certainty')
    with transaction.atomic():
        application.save(update_fields=fields)
        if profile_follows(application):
            sync_profile_pathway(application, may_clear=lambda f: False)
    logger.info('AUDIT bumi_offer_realign app_id=%s basis=%s old_course_id=%s new_course_id=%s '
                'old_pathway=%s new_pathway=%s', application.id, basis, old_cp.get('course_id') or '-',
                new_cp['course_id'], old_pathway or '-', application.chosen_pathway or '-')
    return True


def realign_after_rescore(offer_id, application_id, authenticity, apply):
    """TD-448: a genuineness score stored WITHOUT a re-read (``rescore_unscored_documents``) runs
    the same gated realignment the upload / re-read path runs, instead of waiting for one. Only when
    the scored row is still the application's live latest offer (the one the autofill reads). With
    ``apply`` False nothing is written: the plan is read against ``authenticity`` held in memory.
    Returns True when the realignment applies (applied, or would apply on a dry run)."""
    from ..models import ApplicantDocument
    from ..pathway_engine import student_offer_check
    offer = (ApplicantDocument.objects.select_related('application')
             .filter(application_id=application_id, doc_type='offer_letter', superseded_at__isnull=True)
             .order_by(*SNAPSHOT_ORDER).first())
    if offer is None or offer.pk != offer_id:
        return False
    vf = offer.vision_fields if isinstance(offer.vision_fields, dict) else {}
    offer.vision_fields = dict(vf, authenticity=authenticity)   # already saved on --apply; in memory otherwise
    chk = student_offer_check(offer)
    if not apply:
        return not plan_bumi_realign(offer.application, offer, chk)[0]
    return realign_bumi_only_pick(offer.application, offer, chk)


def is_complete_submission(application):
    """True when ``application`` is a submitted (``profile_complete``) case that is complete now.
    Data Safety S2 review round 2: the profile PUT reads it BEFORE its copy, and runs
    `revert_if_profile_incomplete` after only when it was True, so an edit never un-submits a case
    whose gap was already there."""
    return application.status == 'profile_complete' \
        and application_completeness(application)['complete']


def revert_if_profile_incomplete(application):
    """Honest-funnel guard: if a ``profile_complete`` application is edited back
    into an incomplete state (e.g. the student deletes a compulsory document, or
    clears a required story field), roll the status back to ``shortlisted`` and
    clear ``profile_completed_at`` so the funnel never shows "complete" on an
    incomplete profile. Only touches ``profile_complete`` — interviewing /
    interviewed / accepted are the admin's to own. Returns True if it reverted.
    """
    if application.status != 'profile_complete':
        return False
    if application_completeness(application)['complete']:
        return False
    from ..family_earners import keep_first_submit
    keep_first_submit(application)    # before clearing: the first submit date is kept for ever
    application.status = 'shortlisted'
    application.profile_completed_at = None
    # Back in the wizard: the frozen requirement set goes with the submission it belonged to.
    # The student now sees and is gated on the CURRENT configuration, and is re-frozen at
    # their next Submit. (A student can only reach here through their OWN edit — deleting a
    # compulsory document, blanking a required answer — never through a configuration change,
    # because the completeness check above read the frozen copy.)
    application.requirements_snapshot = None
    try:
        del application._requirements_memo
    except AttributeError:
        pass
    application.save(update_fields=['status', 'profile_completed_at', 'first_submitted_at',
                                    'requirements_snapshot'])
    return True
