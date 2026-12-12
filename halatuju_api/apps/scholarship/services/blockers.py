"""
The checks on the student's own IC (and the retired offer rule an eval command still reads). Every other
document stops a student through its CARD: Identity, Academic and Pathway since request #90 P2c
(``card_blocks``), Income since #90 Sprint 3 (``income_gate``). Both gates read them in ``document_gate``.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from .. import requirements
from ..document_snapshot import latest_doc
# The IC's decode-vs-service split (TD-080) lives in `read_errors` since 2026-10-24, so the
# supporting-document path in `vision` can use it too (`services` still re-exports both names).
from ..read_errors import ic_second_opinion_deferred, is_ic_decode_error


def ic_identity_blockers(application):
    """Identity gate on the student's OWN uploaded IC (doc_type='ic').

    The IC is OCR'd once at upload (run_vision_for_document, synchronous), so by
    consent time the vision_* fields are populated or carry an error. Returns the
    relevant blocker code(s):
      - 'ic_service_down'  : the OCR service errored (Vision down / quota / config), or (TD-390)
                             the read needed the Gemini second opinion and our outage skipped it
                             → re-uploading won't help; tell the student to retry later.
      - 'ic_unreadable'    : OCR ran but couldn't read the IC, or read no NRIC (TD-401) → re-upload.
      - 'ic_nric_mismatch' : the IC's NRIC doesn't match the profile NRIC.
      - 'ic_name_mismatch' : the IC's name is a different person's (disjoint tokens).
    A 'partial' name (one set a subset of the other — same person, shorter/longer
    form) is NOT blocked: the NRIC is the hard identity key. Empty profile NRIC/name
    are skipped (can't compare). Caller guarantees an 'ic' document exists.
    """
    from ..vision import nric_match, name_match
    ic = latest_doc(application, 'ic')
    if ic is None or not ic.vision_run_at:
        return ['ic_service_down']  # never processed — treat as a system issue
    if ic.vision_error:
        # A decode/fetch error ("Bad image data." from a PDF/video, "empty image",
        # "could not fetch") means the FILE is the problem → re-upload (ic_unreadable).
        # A genuine service error (module/API/network/quota) → retry later
        # (ic_service_down). Pre-TD-080 this lumped "Bad image data." into
        # service_down, stranding PDF-IC students with a false "system down".
        return ['ic_unreadable'] if is_ic_decode_error(ic.vision_error) else ['ic_service_down']
    # TD-390: the read needed the Gemini second opinion and OUR outage skipped it — a block that
    # opinion might have lifted is "service down, try later", never the student's mismatch. It STILL
    # blocks: a deferred IC never passes identity.
    deferred = ic_second_opinion_deferred(ic)
    if not (ic.vision_nric or ic.vision_name):
        return ['ic_service_down' if deferred else 'ic_unreadable']  # read nothing usable (poor image)
    # TD-401 (owner hard-gate ruling: identity rests on a VERIFIED NRIC). A card whose NRIC did not
    # read at all used to pass on its name alone; it is now "re-upload a clearer photo" — whether or
    # not the profile has an NRIC to compare, because the identity must rest on the CARD's number.
    if not ic.vision_nric:
        return ['ic_service_down' if deferred else 'ic_unreadable']
    out = []
    pnric = (getattr(application.profile, 'nric', '') or '').strip()
    pname = (getattr(application.profile, 'name', '') or '').strip()
    nric_verified = bool(ic.vision_nric and pnric and nric_match(ic.vision_nric, pnric))
    if ic.vision_nric and pnric and not nric_match(ic.vision_nric, pnric):
        out.append('ic_nric_mismatch')
    # Name is a SOFT cross-check. When the NRIC already verifies identity, a name
    # 'mismatch' is almost always an OCR name-extraction miss (the MyKad name line
    # read imperfectly) — NOT a different person — so it must not block consent;
    # the NRIC is the hard identity key. Only block on a name mismatch when the
    # NRIC did NOT verify (a genuine wrong-IC risk). The admin still sees the soft
    # name-mismatch chip either way.
    if not nric_verified and ic.vision_name and pname and name_match(ic.vision_name, pname) == 'mismatch':
        out.append('ic_name_mismatch')
    # A half read passes only on a VERIFIED NRIC — a matching name alone (the NRIC unread, the very
    # field the second opinion was asked for) is not identity (review, 2026-10-25).
    return ['ic_service_down'] if (deferred and (out or not nric_verified)) else out


# The outage detectors (`detect_vision_outage`, and the Gemini one beside it) live in `outage.py`
# since 2026-10-24.


# The self-heal sweep (`reprocess_unread_ic_documents` and its helpers) lives in `reprocess_sweep.py`
# since sprint #78 (2026-11-23); re-exported here so `services.blockers.<name>` still resolves.
from .reprocess_sweep import (  # moved out of blockers.py, 2026-11-23
    REPROCESS_ATTEMPTED, _SELF_HEAL_READ_TYPES, _stuck_unread_documents, reprocess_unread_ic_documents,
)


def _offer_blocks(application):
    """RETIRED from the consent gate by request #90 P2c (the Pathway CARD blocks now, and the STPM exemption
    below is gone from the gate: owner ruling Q3). Kept only for ``eval/offer_s6_dry_run``.

    Whether the offer should BLOCK submission: ONLY when it is scored ``not_offer_letter`` — a FAIL
    for the bursary (owner ruling 1, 2026-11-01; offer exact-read S6, ``pathway_engine.offer_fails``).
    A ``suspect`` offer NEVER blocks (ruling 8: the student is told it is not an offer letter and urged
    to upload hers; Check 2 or a reviewer can ask for it). An offer that is missing / genuine / UNKNOWN
    (unscored, or NOT CHECKED) never blocks — we don't gate on our own gap (unchanged).

    ⚠ S6 SUPERSEDES the 2026-07-08 rule "block a not-official offer unless the pathway verdict is
    Probable+": it blocked every suspect (the ladder stacked a red Pathway chip on its step, which read
    Unsure), and it let a not_offer_letter through whenever the date bonus lifted its band.

    STPM route (owner 2026-07-20): a Form-Six student has no university-style offer letter — their
    pathway proof is school enrolment (a *Surat Pengesahan Pelajar*), which the offer-genuineness
    model isn't trained to recognise, so it reads not_genuine and the pathway sits red. We never bar
    an STPM student at the submission door on that gap: the reviewer audits the pathway by hand (the
    verdict may legitimately stay red). Presence is still required (`offer_letter_missing` — they must
    upload *something*); only the genuineness block is lifted, and only for STPM. Other routes —
    incl. Matriculation, which DOES get a recognisable official offer — are unaffected."""
    # Layer 0: a programme that does not ask for an offer letter cannot be blocked by one.
    # This is the ORGANISATION's setting; the STPM exemption immediately below is a per-STUDENT
    # rule and is untouched — the two are different questions and stay separate.
    if not requirements.asks_for(application, 'document', 'offer_letter'):
        return False
    if (getattr(application, 'chosen_pathway', '') or '').strip().lower() == 'stpm':
        return False
    from ..pathway_engine import offer_fails
    offer = latest_doc(application, 'offer_letter')
    return offer is not None and offer_fails(offer)
