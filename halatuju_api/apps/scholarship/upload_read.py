"""The upload's READ, run after the upload is recorded (A2.3, TD-519).

Before A2.3, ``DocumentListCreateView.post`` ran the paid read (Vision OCR, Gemini field extraction)
and the promote decision INSIDE the upload request: p95 about 27 s, so a phone on a weak line often
gave up before the answer came. Now the request only records the document (``queue_plan``, written
in the same insert) and answers at once with ``reading: true``. The read then runs in one of two
places, through the SAME function (``run_read``):

* **at once**, when the web asks for it (``POST documents/<id>/read/``, sent straight after the
  upload) — so the student still sees her result in the time the read takes, as before;
* **within 15 minutes**, from the ``read-documents`` cron (``run_pending_reads``), for any read
  nobody asked for (the phone dropped, the tab closed, an old web build).

``read_and_judge`` is the request's old body, MOVED VERBATIM from ``views.py``: the HEIC fix, the
reads, the tag guard, JUDGE → PROMOTE, the dedupe, the resolution sync, the offer autofill and the
re-ask notes. What a read decides is unchanged, so ``MODEL_VERSION`` is unchanged. The rules here,
each pinned in ``tests/test_upload_read.py``:

* **Claim before the paid call.** A conditional UPDATE claims the row and counts the attempt, so the
  web's call and the cron never read the same document twice. A claim older than ``STALE_CLAIM`` (a
  process killed mid-read) is claimable again; after ``MAX_ATTEMPTS`` the row is 'failed'.
* **A decided newer upload wins.** A read that starts after a NEWER upload in the same slot has
  already been read and judged is dropped unread (no paid call): that newer decision stands, and an
  older read finishing last must never bury it. (A newer one still waiting is simply read after.)
* **Judged against the slot as it is now.** The read compares with the slot's current live copy
  (an earlier upload read in between may now hold it), not the one the upload saw; the plan's copy
  is used only when the slot is empty.
* **No read, no wait.** A document type with no paid read (a photo, a reference letter) is judged
  inside the request exactly as before — there is nothing slow to move.
"""
import logging
from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from . import refile_lock
from .document_snapshot import SNAPSHOT_ORDER
from .models import ApplicantDocument

logger = logging.getLogger(__name__)

PENDING = 'pending'
FAILED = 'failed'
MAX_ATTEMPTS = 3
STALE_CLAIM = timedelta(minutes=10)
#: Per cron run. A read takes up to about 30 s and the cron endpoint has 300 s.
BATCH = 6


def needs_read(doc_type):
    """True for the document types the upload sends to a paid read (the three branches of
    ``read_and_judge``). Every other type is judged inside the request, as before."""
    from .views import SUPPORTING_NAME_CHECK_TYPES, TEXT_READ_DOC_TYPES
    return (doc_type in ('ic', 'parent_ic') or doc_type in SUPPORTING_NAME_CHECK_TYPES
            or doc_type in TEXT_READ_DOC_TYPES)


def queue_plan(staged, stale_ids, existing_live):
    """The columns the upload writes with the row so the read can be run later. ``stale_ids`` is
    the SAME list the slot write extends on a clash, so the plan holds what the insert saw."""
    return {'read_state': PENDING, 'read_plan': {
        'staged': bool(staged), 'stale_ids': stale_ids,
        'existing_live': existing_live.id if existing_live is not None else None}}


def pending_payload(doc):
    """The upload's answer while the read is still to run: the row, and 'pending' for the verdict
    (the Action Centre's existing "still checking" state)."""
    from .serializers import ApplicantDocumentSerializer
    data = ApplicantDocumentSerializer(doc).data
    data['match_verdict'] = 'pending'
    data['kept_previous'] = False
    data['reading'] = True
    return data


def read_and_judge(app, doc, *, staged, stale_ids, existing_live):
    """Read ``doc`` and decide its slot. Returns the upload's response body. MOVED VERBATIM from
    ``DocumentListCreateView.post`` (A2.3); only ``self.`` became the view class and the module
    helpers gained their ``views.`` prefix. A2.8a (TD-393): split, moves only, into the read
    (``_read_copy``) and the judging (``judge``), so the hourly sweep can judge a copy it re-read."""
    sent_as, epf_asked = refile_lock.sent_as(app, doc)        # asked before the read: the ask may close during it
    _read_copy(app, doc, epf_asked=epf_asked)
    refile_lock.settle_move(doc, sent_as, epf_asked)          # the lock may have fallen after the read re-typed it
    return judge(app, doc, staged=staged, stale_ids=stale_ids, existing_live=existing_live)


def _read_copy(app, doc, *, epf_asked=False):
    """The upload's reads: the HEIC fix, then the IC / supporting-document / text read by type."""
    from django.conf import settings as _settings
    from .views import (BILL_DOC_TYPES, SUPPORTING_NAME_CHECK_TYPES, TEXT_READ_DOC_TYPES,
                        DocumentListCreateView, _reslot_income_doc)
    # iPhone HEIC → JPEG, in place, BEFORE any Vision/extraction — so OCR can read it and the
    # cockpit viewer / download URL serve a browser-renderable image (soft; no-op otherwise).
    from .imaging import convert_heic_to_jpeg
    convert_heic_to_jpeg(doc)
    # S13 + S17: auto-run Vision OCR on IC uploads (student's IC OR the
    # parent/guardian IC for minor consent). Soft signal — never blocks.
    ocr = None
    if doc.doc_type in ('ic', 'parent_ic'):
        from .vision import run_vision_for_document
        run_vision_for_document(doc)
    # Supporting docs: OCR once, then (a) the free name/address presence check
    # and (b) automatic Gemini field-extraction with student feedback. Soft,
    # never blocks. Gemini is guardrailed by the hourly per-application cap.
    elif doc.doc_type in SUPPORTING_NAME_CHECK_TYPES:
        from . import vision as _vision
        profile = app.profile
        names = _vision.reference_names(app)   # student + guardians + roster parents (#126)
        postcode = getattr(profile, 'postal_code', '') or ''
        city = getattr(profile, 'city', '') or ''
        street = getattr(profile, 'address', '') or ''   # #3: street line for the bill fallback
        check_address = doc.doc_type in BILL_DOC_TYPES
        ocr = _vision.ocr_document_full(doc)   # ONE fetch + ONE Vision call, shared by every consumer
        # RE-SLOT an EPF that arrived in the salary-slip slot (owner, 2026-07-14).
        #
        # The income-proof request says "his latest salary slip OR EPF (KWSP) statement", but it
        # has ONE slot — `salary_slip` — and the Action Centre uploads into whatever the item's
        # doc_type says. So an EPF landed in the payslip slot, scored `not_salary` ("no
        # recognisable payslip fields"), failed usable_salary_slip(), never cleared the request,
        # and looped the student into the circuit-breaker. We would have been inviting a document
        # and then refusing it — the #126 trap again, this time written into our own copy.
        #
        # The engine already accepts EITHER doc as income evidence (_parent_has_income_evidence
        # checks salary_slip OR epf). The ONLY broken link was the slot. So: file it where it
        # belongs, keep the member tag, and everything downstream resolves itself.
        _resloted = _reslot_income_doc(doc, ocr, epf_asked=epf_asked)
        if _resloted:
            check_address = doc.doc_type in BILL_DOC_TYPES
        match = _vision.run_vision_match_for_document(
            doc, names=names, postcode=postcode, city=city, street=street,
            check_address=check_address, ocr=ocr)
        if doc.doc_type in _vision.GEMINI_EXTRACT_DOC_TYPES:
            # force=True: this is the ONE document the student just uploaded in
            # response to a request — always read it now, even if the hourly
            # doc-assist cap is hit. A deferred read here is exactly what let an
            # unscanned re-upload greenlight its task (see resolution.doc_match_verdict).
            DocumentListCreateView._maybe_extract_fields(
                app, doc, _vision, ocr, names, postcode, city, street,
                check_address, match, _settings, force=True)
    # P1 (Check 2): the letter of intent — OCR its plain text so the submission
    # review can read motivation. No matching/extraction, just the text. Soft.
    elif doc.doc_type in TEXT_READ_DOC_TYPES:
        from . import vision as _vision
        _vision.read_text_document(doc)
    _check_sample(doc, ocr)


def _check_sample(doc, ocr=None):
    """H9: an uploaded SAMPLE (stamped SAMPLE / CONTOH / SPECIMEN) is flagged not genuine, so it
    follows the existing wrong-document path. Types with no read (photo, letters) are not checked."""
    from .genuineness import sample_stamp
    if not sample_stamp.check_enabled():      # switch off: no check and no extra Storage fetch
        return
    if doc.doc_type in ('ic', 'parent_ic'):
        from . import vision as _vision
        image = _vision._fetch_image_bytes(doc.storage_path)
        sample_stamp.check_uploaded_sample(doc, image)
    elif ocr and ocr.get('image'):
        sample_stamp.check_uploaded_sample(doc, ocr['image'], text=ocr.get('text') or '')


def _align_name_after_promotion(doc):
    """#67 scope 3 (D2): the student's own IC has just been promoted into the live slot, so it is
    now the card that speaks for them. The read ran while the upload was STAGED (not yet live), so
    the in-read alignment (``vision.ic.run_vision_for_document``) answered ``not_latest`` there; it
    is asked again here. A system write (the name lock never blocks it).

    The read's own lock step also ran while staged, against the OLD name, so a name this aligns
    (a misspelt or reordered profile name, the signature the card's exact words) would otherwise
    stay unlocked: when it aligns, the lock is taken again here, against the name it now holds.
    Two separate never-raise steps, as in the read: an upload never fails over a name, and a
    failed lock never undoes the alignment."""
    from . import identity
    outcome = None
    try:
        outcome = identity.align_name_to_ic(doc)
    except Exception:      # a promotion must survive a failed alignment
        logger.exception('ic name alignment after promotion failed for document %s', doc.id)
    if outcome != identity.ALIGNED:
        return
    try:
        from .vision.ic import _lock_nric_if_confirmed
        _lock_nric_if_confirmed(doc)
    except Exception:      # a promotion must survive a failed lock
        logger.exception('ic lock after promotion failed for document %s', doc.id)


def _usable(doc):
    """USABLE = the read did not CONFIRM a problem: 'ok' (clean) or 'pending' (not scanned yet —
    newest still wins, the task stays open, and the quality proxy keeps a pending doc from burying
    an 'ok' one). Only a CONFIRMED 'mismatch'/'unreadable' is not-usable → stays staged so a
    wrong/blurry re-upload can't displace a good live proof. S4: a higher result never displaces
    an SPM slip. The one test both ``judge`` and the officer Re-run (``rerun_rejudge``) ask."""
    from . import wrong_slip as _ws
    from .resolution import doc_match_verdict
    return doc_match_verdict(doc) not in ('mismatch', 'unreadable') and _ws.fills_spm_slot(doc)


def _tag_guard_member(app, doc):
    """The member the tag guard files this income doc under when that is NOT its tag now, else ''.
    The one rule ``judge`` writes with and the officer Re-run skips on (``rerun_rejudge``).
    (c) LAST RESORT, blank tag only — the name could not be read at all, but the household admits
    exactly one candidate (the STR route's declared earner), so the document cannot belong to anyone
    else. BrightPath #20: WITHOUT this, an unreadable untagged income doc keeps its blank tag, and a
    blank tag is a slot of its own — permanently empty, so the doc wins it by default and sits in the
    live documents beside the good copy it was meant to replace. Deliberately last: a readable name
    always decides first, and the salary route (where several members may each hold documents)
    returns '' and leaves the blank alone. Safe by construction — the re-tagged doc still goes
    through STAGE → JUDGE → PROMOTE, and an unreadable doc is not `usable`, so it lands in Replaced."""
    if doc.doc_type not in ('parent_ic', 'salary_slip', 'epf', 'str'):
        return ''
    from .income_engine import implied_single_member, name_contradicts_tag, resolved_member_for
    tag = (doc.household_member or '').strip()
    derived = (name_contradicts_tag(app, doc) if tag
               else (resolved_member_for(app, doc) or implied_single_member(app)))
    return derived if derived and derived != tag else ''


def _link_busy_copy(doc, live):
    """Audit fix 1.1b: an IC sent with no member, which our renderer was too busy to open, has just been filed under
    the STR earner and kept out by that person's older card. The upload door saw an empty slot, so the copy names no
    card; the hourly sweep reads again or settles only a copy that does (``read_retry._kept_out_busy_ics``). With the
    link, the student's Remove of the live card takes this copy too, as it does for one sent with the member."""
    from .read_errors import ic_render_busy
    if (doc.doc_type in ('ic', 'parent_ic') and ic_render_busy(doc) and doc.superseded_by_id is None
            and live.id < doc.id):
        doc.superseded_by = live
        doc.save(update_fields=['superseded_by'])


def _against_the_persons_copies(doc, stale_ids):
    """``(stale_ids, existing_live, newer)`` for a STAGED paper the after-lock stamp judged (design A, replace-all).
    The set it replaces when live: every live copy of its person and type under any request code
    (``refile_lock.live_copies``), plus the upload door's own copies of the same type. Never a copy of another type:
    an EPF the read moved from the payslip slot leaves that person's payslips alone. ``existing_live`` is the newest
    of them, and the row points at it, as a staged upload points at the copy it was judged against.
    ``newer``: one of them was uploaded after this paper, so it stays and this one does not go live
    (``refile_lock.newer_live``)."""
    copies = {c.id: c for c in ApplicantDocument.objects.filter(
        id__in=stale_ids, doc_type=doc.doc_type, superseded_at__isnull=True).exclude(id=doc.id)}
    copies.update((c.id, c) for c in refile_lock.live_copies(doc))
    existing_live = max(copies.values(), key=refile_lock.upload_order, default=None)
    keeper_id = existing_live.id if existing_live is not None else None
    stale_ids = list(copies)
    if doc.superseded_by_id != keeper_id:
        doc.superseded_by = existing_live
        doc.read_plan = {**(doc.read_plan or {}), 'stale_ids': stale_ids, 'existing_live': keeper_id}
        doc.save(update_fields=['superseded_by', 'read_plan'])
    return stale_ids, existing_live, refile_lock.newer_live(doc, copies.values())


def judge(app, doc, *, staged, stale_ids, existing_live, after_lock_only=False):
    """Decide the slot of a document that HAS been read: the tag guard, JUDGE → PROMOTE, the dedupe,
    the resolution sync, the offer autofill and the re-ask notes. Returns the upload's response body.
    ``after_lock_only`` (the sweep's re-judge of a paper held after the lock): when the case is no longer locked at the
    stamp, nothing is decided and None is returned, so a case unlocked since the sweep's check never takes the base
    path for a paper the base sweep would not judge."""
    from django.conf import settings as _settings
    from . import slot_writes
    from .serializers import ApplicantDocumentSerializer
    from .views import (_ACADEMIC_SINGLE_TYPES, _collapse_duplicate_docs, _flag_needs_officer_eye,
                        _note_unresolved_attempts, _stage_attempts_exhausted)
    # ── Tag guard (the airtight last line): attribute an income doc (parent_ic / salary_slip /
    # epf / str) to the household member by the NAME now read off it (Vision/Gemini has run above),
    # in two cases:
    #   (a) FILL a blank tag — a memberless request (income_doc_stale), a reviewer mis-classify,
    #       a direct/legacy client left it untagged (lenient: first roster name-match wins).
    #   (b) CORRECT a tag the NAME contradicts — the #80/#112 class, where a pre-consent STR-route
    #       force-tag stamped the father's payslip onto the mother. Strict: only when the name
    #       matches EXACTLY ONE member who isn't the current tag (see income_engine.name_contradicts_tag).
    # STR is included so a salary-route STR (recipient may differ from the declared income_earner —
    # #45) or a mis-selected STR-route STR files under its actual RECIPIENT (matched on recipient_name),
    # keeping the docs box in step with the verdict's own recipient match.
    # Either way the doc is never PERSISTED under the wrong person where the name is determinable;
    # the verdict then reads it under the right member. A genuinely-unresolvable name leaves the
    # tag untouched (the cockpit catch-all still shows a blank — never hidden).
    #   (c) the LAST RESORT for a blank tag (``_tag_guard_member``).
    # After the interview lock the paper is not moved; the stamp below judges it where it was sent (``refile_lock``).
    derived = _tag_guard_member(app, doc)
    if derived and not refile_lock.may_take_member(doc):
        derived = ''
    if derived:
        doc.household_member = derived
        doc.save(update_fields=['household_member'])
        # The create-time replace ran with the OLD (blank or wrong) member and couldn't match
        # this person's slot, so now that the correct member is known, supersede any prior live
        # copy in the (doc_type, member, request_code) slot — the re-attributed doc REPLACES
        # that member's existing doc instead of duplicating it. Retained as history (Phase 2),
        # never hard-deleted.
        prior = list(ApplicantDocument.objects.filter(
            application=app, doc_type=doc.doc_type, household_member=derived,
            request_code=doc.request_code, superseded_at__isnull=True,
        ).exclude(id=doc.id).values_list('id', flat=True))
        if staged:
            # The member changed → the promote decision must also supersede the DERIVED
            # member's live slot (e.g. a mother-tagged STR replacing a blank-tagged legacy
            # copy). Fold it into the staged-against set + recompute the doc to protect.
            stale_ids = list(dict.fromkeys(list(stale_ids) + list(prior)))
            existing_live = (ApplicantDocument.objects.filter(
                id__in=stale_ids, superseded_at__isnull=True).exclude(id=doc.id)
                .order_by(*SNAPSHOT_ORDER).first())
        elif prior:
            from django.utils import timezone as _tz2
            ApplicantDocument.objects.filter(id__in=prior).update(
                superseded_at=_tz2.now(), superseded_by=doc)
    # After the interview lock the paper is judged once, here, while its ask is still open and before anything
    # reads the answer (``refile_lock.stamp``). Before the lock nothing is written. A stamped paper is judged
    # against every live copy of its person and type, whatever request it answered (replace-all).
    newer = False
    after_lock = staged and refile_lock.stamp(doc) is not None
    if after_lock_only and not after_lock:
        logger.info('AUDIT after_lock_rejudge_unlocked doc=%s app=%s', doc.id, app.id)
        return None
    if after_lock:
        stale_ids, existing_live, newer = _against_the_persons_copies(doc, stale_ids)
    # JUDGE → PROMOTE (owner 2026-07-09): the staged doc has now been read. Decide whether it takes
    # the prime slot. USABLE = doc_match_verdict 'ok' (not-fake ∧ right-type ∧ readable ∧ right-
    # person); promote iff it is at least as good as the existing live doc (promotion.should_promote
    # — quality is str_proof_quality for STR, else a readable+genuine+recency proxy). Otherwise it
    # stays staged (Old / Replaced) and the existing proof KEEPS its slot — a worse/wrong re-upload
    # can never bury a good live doc. This generalises the former STR-only keep-better swap-back to
    # EVERY key type; the four TestStrKeepBetterGuard cases are now instances of it:
    #   * #83 junk wrong_type re-upload → not usable → kept out;  * a real Ditolak (quality None)
    #     → news → replaces;  * #30 Lulus dashboard (3,1) vs Lulus Semakan (3,2) → kept;  * #112 a
    #     newer Lulus dashboard over a weaker semakan → currency dominates → replaces.
    kept_previous = False
    if staged:
        from . import promotion
        if not newer and promotion.should_promote(doc, existing_live, usable=_usable(doc)):
            # Promote: supersede everything this upload replaces — the staged-against set (the
            # slot sweep, incl. any blank-tagged legacy copy) PLUS any other live copy in this
            # doc's exact slot — then unstage this one into the prime slot.
            # One transaction; a clash with a concurrent live copy keeps that copy (TD-115). After the lock the
            # person's copies are read again inside it, so a newer one that went live meanwhile stays.
            if not slot_writes.promote_into_slot(app, doc, stale_ids, replace_all=after_lock):
                # A clash: another copy went live in this slot first. Only an OLDER live copy
                # means "we kept your previous one"; a NEWER one is usually the student's own
                # double tap, so no kept_previous (the newest upload is live, nothing was refused).
                kept_previous = ApplicantDocument.objects.filter(
                    application=app, doc_type=doc.doc_type, household_member=doc.household_member,
                    request_code=doc.request_code, superseded_at__isnull=True, id__lt=doc.id).exists()
            doc.refresh_from_db()
            if doc.doc_type == 'ic' and doc.superseded_at is None:
                _align_name_after_promotion(doc)
        else:
            # None: a held paper (``refile_lock``) of a person with no live copy. ``newer``: the copy that stays is
            # a NEWER upload, so nothing was refused in its favour (as on a clash, below the promotion).
            kept_previous = existing_live is not None and not newer
            if existing_live is not None:
                _link_busy_copy(doc, existing_live)
            # Circuit-breaker: don't trap a student forever on an unsatisfiable read. After K
            # not-usable attempts, flag the open request for the officer (the existing best doc
            # stays live — a HOLD for human review, never an auto-resolve).
            if _stage_attempts_exhausted(app, doc, _settings):
                _flag_needs_officer_eye(app, doc)
    # copies of THIS doc-type to the single newest (newest pay month / latest-dated STR); the
    # rest drop to Old / Replaced (retained). Runs after the tag guard so the member is final.
    # After the interview lock a stamped paper sets off neither. A held one is not live, so it may change nothing;
    # a live one has already replaced every live copy of its person and type (replace-all), with no ranking.
    from . import income_engine as _ie
    stamped = refile_lock.stamped(doc) is not None
    if doc.doc_type in _ie._DEDUP_DOC_TYPES and not stamped:
        _ie.dedupe_income_proof(app, (doc.household_member or '').strip(), doc.doc_type)
    # Academic single-per-person docs: an officer can request the same cert/slip twice, each
    # request opening its own slot → two live copies survive the slot-scoped supersede. Collapse
    # to the single best live copy across request codes (owner 2026-07-15, app #66).
    elif doc.doc_type in _ACADEMIC_SINGLE_TYPES and not stamped:
        _collapse_duplicate_docs(app, doc.doc_type, (doc.household_member or '').strip())
    # S3: a new upload may clear a verdict gap → auto-resolve its ticket
    # (and link the doc), or surface a fresh ticket. Idempotent, never blocks.
    from .resolution import sync_resolution_items, resolve_doc_items_for_upload
    sync_resolution_items(app)
    from .income_route_follow import follow_documents   # request #88 Part 2: the route follows the papers
    follow_documents(app, doc.doc_type)
    # A verified offer letter silently settles a pathway the student hadn't locked
    # (undecided→decided) — no query; mirrors the apply form's storage shapes. A
    # genuine clash with a specific declared pick is left for the pathway_confirm
    # query. Soft + best-effort: never let it break the upload response.
    if doc.doc_type == 'offer_letter':
        try:
            from .services import autofill_pathway_from_offer
            autofill_pathway_from_offer(app)
        except Exception:
            logging.getLogger(__name__).warning(
                'autofill_pathway_from_offer failed for app %s', app.id, exc_info=True)
    # Action Centre (post-submit): a clean upload also clears its OFFICER doc task,
    # and the returned verdict tells the frontend whether to surface Cikgu Gopal's
    # advice (mismatch/unreadable) or treat the task as done (ok).
    match_verdict = resolve_doc_items_for_upload(app, doc)
    # Human-aware re-ask (#83, owner 2026-07-08): students routinely re-send the SAME file, or a
    # different-but-still-wrong one, without following the request's instruction. When this
    # upload leaves its doc-request OPEN, stamp the attempt on the item so the Action Centre
    # acknowledges what happened ("you re-sent the same document" / "we received it, but it
    # isn't what we asked for") instead of repeating the original copy as if nothing arrived.
    _note_unresolved_attempts(app, doc, stale_ids, kept_previous)
    data = ApplicantDocumentSerializer(doc).data
    data['match_verdict'] = match_verdict
    # The STR keep-better guard fired: the previous (better) proof stays live; this upload is
    # stored as history. The FE may surface this immediately; the Action Centre note persists.
    data['kept_previous'] = kept_previous
    return data


# ── The queue ────────────────────────────────────────────────────────────────

def _read_claimable(now):
    return Q(read_claimed_at__isnull=True) | Q(read_claimed_at__lt=now - STALE_CLAIM)


def _claim_read(doc_id, now):
    """Atomically claim one pending row and count the attempt. True iff this caller won it."""
    return ApplicantDocument.objects.filter(
        _read_claimable(now), pk=doc_id, read_state=PENDING, read_attempts__lt=MAX_ATTEMPTS,
    ).update(read_claimed_at=now, read_attempts=F('read_attempts') + 1) == 1


def _finish_read(doc_id, token, state=''):
    """Close the claim: '' (done) or FAILED. Only the claim holder's token closes it."""
    ApplicantDocument.objects.filter(pk=doc_id, read_claimed_at=token).update(
        read_state=state, read_claimed_at=None)


def newer_decided_uploads(application_id, doc_type, household_member, request_code, after_id):
    """The NEWER uploads in a slot whose read has already finished — the one definition
    `_newer_upload_decided` asks of a row and the sweep's kept-out query asks with ``OuterRef``s
    (A2.8a re-check). ``request_code`` None: whatever request it answered (1.1b).
    Audit fix 2.1a: `_newer_upload_decided` also drops the rows the after-lock stamp holds, in Python; this query
    does not. See there for why the two may now disagree."""
    rows = ApplicantDocument.objects.filter(
        application_id=application_id, doc_type=doc_type, household_member=household_member,
        id__gt=after_id).exclude(read_state=PENDING)
    return rows if request_code is None else rows.filter(request_code=request_code)


def _newer_upload_decided(doc, doc_type=None):
    """A NEWER upload in this slot whose read has already finished. Its decision stands: reading
    this older one now could promote it over the newer (``promote_into_slot`` supersedes every other
    live copy in the slot). A newer one still waiting is read AFTER this one, as inline uploads were.
    ``doc_type`` asks of another slot type (a copy the re-read reslotted, asked of its old slot).
    Audit fix 2.1a: a newer row the after-lock stamp HOLDS (``refile_lock.held``) decided nothing, so it is
    ignored: an earlier right paper read after a later wrong one is still judged. Asked in Python over the rows.
    The sweep's query (``newer_decided_uploads`` with ``OuterRef``s) still counts a held row, so the two can now
    disagree. They disagree on the cautious side only: every row this check drops the query drops too, so the
    sweep never re-judges a copy this check would refuse; it may leave alone one this check would judge."""
    return any(not refile_lock.held(row) for row in newer_decided_uploads(
        doc.application_id, doc_type or doc.doc_type, doc.household_member, doc.request_code, doc.id))


def _newer_upload_decided_in_either_slot(doc, keeper):
    """A copy the re-read reslotted (salary_slip → epf) is asked of BOTH slots: its own and its
    keeper's (A2.8a third check). The sweep's query asks the same two through ``OuterRef``s."""
    return _newer_upload_decided(doc) or (
        keeper.doc_type != doc.doc_type and _newer_upload_decided(doc, doc_type=keeper.doc_type))


def _slot_now(doc, stale_ids):
    """``(stale_ids, existing_live)`` for judging a STAGED ``doc`` against its slot as it is now."""
    # Judge against the slot AS IT IS NOW, not as the upload saw it: an earlier upload read
    # since (or a copy that replaced the plan's) may hold the slot, and should_promote(.., None)
    # always promotes, so a stale "nothing" would let a mismatch bury a good live copy. The
    # slot's live copies join the staged-against set; the pick is the tag guard's own
    # (SNAPSHOT_ORDER over that set).
    # An empty slot is judged against nothing: the plan's copy was moved out or deleted.
    live_now = ApplicantDocument.objects.filter(
        application_id=doc.application_id, doc_type=doc.doc_type,
        household_member=doc.household_member, request_code=doc.request_code,
        superseded_at__isnull=True).exclude(id=doc.id).values_list('id', flat=True)
    stale_ids = list(dict.fromkeys(list(stale_ids) + list(live_now)))
    existing_live = (ApplicantDocument.objects.filter(
        id__in=stale_ids, superseded_at__isnull=True).exclude(id=doc.id)
        .order_by(*SNAPSHOT_ORDER).first())
    return stale_ids, existing_live


def kept_out_by_outage(doc):
    """A2.8a (TD-393): a STAGED upload kept out of its slot (it was judged against an OLDER live copy,
    ``superseded_by_id < id``, the ``answer_for`` rule) whose read our outage deferred, while that
    live copy still holds the slot and no newer upload in the slot has been decided. Only a copy the
    upload judged as STAGED (its ``read_plan``): one the dedupe or the academic collapse pushed out
    was never kept out by the judging, so it is not re-judged (A2.8a review)."""
    from .read_errors import deferred_by_us
    keeper = doc.superseded_by
    return (doc.superseded_at is not None and keeper is not None and keeper.id < doc.id
            and keeper.superseded_at is None and doc.read_state != PENDING
            and bool((doc.read_plan or {}).get('staged'))
            and deferred_by_us(doc.vision_fields) and not _newer_upload_decided_in_either_slot(doc, keeper))


def judge_reread_copy(doc):
    """A2.8a (TD-393): the hourly sweep re-read a staged copy our outage kept out
    (``services.read_retry``); judge it now exactly as the upload would have, against its slot as it
    is now: promote it if it is at least as good as the live copy, else it stays kept out. Returns
    the upload's response body (unused by the sweep), or None when it is skipped.
    A2.8a review: the slot is re-checked on a FRESH row first. A newer upload decided while the sweep
    was reading, or the older live copy no longer holding the slot, means the copy is not kept out by
    our outage any more: it is left as it is, so it can never push a newer decision out. A copy the
    re-read reslotted (salary_slip → epf) is asked of BOTH slots: its new one and its keeper's.
    Audit fix 1.1b: an IC (``read_retry._kept_out_busy_ics``) takes the slot or changes nothing (``_judge_late_ic``).
    Audit fix 2.1a (D2b): a late IC with a keeper on a locked case goes through the after-lock late-IC path
    (``_judge_late_ic_after_lock``); a held IC counts a try only when newly judged another person's (lead ruling S3)."""
    doc = ApplicantDocument.objects.select_related('application', 'superseded_by').filter(pk=doc.pk).first()
    if doc is None:                                   # removed since the sweep picked it
        return None
    if held_in_an_empty_place(doc):
        logger.info('AUDIT after_lock_rejudged doc=%s app=%s', doc.id, doc.application_id)
        return judge(doc.application, doc, staged=True, stale_ids=list((doc.read_plan or {}).get('stale_ids') or []),
                     existing_live=None, after_lock_only=True)
    if held_with_a_keeper(doc):
        logger.info('AUDIT after_lock_rejudged doc=%s app=%s keeper=%s', doc.id, doc.application_id,
                    doc.superseded_by_id)
        if doc.doc_type in ('ic', 'parent_ic'):
            return _judge_late_ic_after_lock(doc)
        stale_ids, existing_live = _slot_now(doc, (doc.read_plan or {}).get('stale_ids') or [])
        return judge(doc.application, doc, staged=True, stale_ids=stale_ids, existing_live=existing_live,
                     after_lock_only=True)
    keeper = doc.superseded_by
    if (doc.superseded_at is None or keeper is None or keeper.id > doc.id or keeper.superseded_at is not None
            or _newer_upload_decided_in_either_slot(doc, keeper)):
        logger.info('AUDIT upload_rejudge_skipped doc=%s app=%s', doc.id, doc.application_id)
        return None
    if doc.doc_type in ('ic', 'parent_ic'):
        return _judge_late_ic(doc)
    plan = doc.read_plan or {}
    stale_ids, existing_live = _slot_now(doc, plan.get('stale_ids') or [])
    logger.info('AUDIT upload_rejudged doc=%s app=%s', doc.id, doc.application_id)
    return judge(doc.application, doc, staged=True, stale_ids=stale_ids, existing_live=existing_live)


def held_in_an_empty_place(doc):
    """Audit fix 2.1a, step 3 (D2a): a staged paper the after-lock stamp held with NO copy to keep its place
    (``superseded_by`` None: its person had no live paper of that type), which the hourly sweep may read again and
    judge (``services.read_retry._held_after_lock``). The kept-out selectors above need a live keeper, so without this
    such a paper held on our outage would never be read again. All of: a stamp is on the row, its type is one the rule
    judges (``refile_lock._FIT``), the read is not still queued, the case is locked NOW and QC has not decided it, and
    no newer upload of that person and type, nor of the slot it was sent for (``refile_lock.sent_types``), was
    decided. ``judge`` then stamps it afresh and decides by the after-lock rule (replace-all against any copy that went
    live since). A paper held WITH a keeper is ``held_with_a_keeper``. The lock is asked last."""
    return doc.superseded_by_id is None and _held_for_the_sweep(doc)


def held_with_a_keeper(doc):
    """Audit fix 2.1a, step 3 (D2b): the same checks (``_held_for_the_sweep``) for a staged paper held after the lock
    that WAS judged against a live copy (``superseded_by`` set), read again by the sweep. After the re-read its stamp's
    read time is stale, so without this it would be judged by the base rules: a stranger's card read late would take
    the place of the person's own. Also asked of its keeper's type (a copy the re-read moved to another slot)."""
    keeper = doc.superseded_by
    return keeper is not None and _held_for_the_sweep(doc, keeper.doc_type)


def _held_for_the_sweep(doc, *also):
    """The checks ``held_in_an_empty_place`` and ``held_with_a_keeper`` share: replaced, staged, carrying an after-lock
    stamp (stale or not), of a type the rule judges, its read not queued, QC not decided, no newer decided upload of its
    types (``refile_lock.sent_types``, and ``also``), and the case locked NOW. The lock is asked last."""
    from .family import DECIDED_STATUSES
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    return (doc.superseded_at is not None and bool(plan.get('staged'))
            and isinstance(plan.get(refile_lock.AFTER_LOCK), dict) and doc.doc_type in refile_lock._FIT
            and doc.read_state != PENDING and doc.application.status not in DECIDED_STATUSES
            and not any(_newer_upload_decided(doc, t) for t in {*refile_lock.sent_types(doc), *also})
            and refile_lock.closed(doc))


def _judge_late_ic_after_lock(doc):
    """Audit fix 2.1a, step 3 (D2b): a card held after the lock with a keeper, which our side could not open, has now
    been read (``held_with_a_keeper``). Judged by the after-lock rule, in this order: stamped afresh on the new read;
    when it fits, judged against every live copy of its person (replace-all) and promoted inside the case lock. When it
    goes live: the name is aligned (own IC), the route follows the papers and the questions that waited are answered.
    When it is held, the live card stays and nothing is closed. Lead ruling S3 (review round 1): a card now judged
    another person's ('mismatch', when its stamp before said otherwise) counts one try at its ask, as ``judge`` counts
    one read at once, and may hand the ask to an officer; once only, since a later judging of a card already stamped
    'mismatch' counts none. Still unread, or her own card kept out, counts none; a staff Re-run never comes here. A
    case unlocked since the check changes nothing. Returns None, as ``_judge_late_ic`` does."""
    from django.conf import settings
    from . import promotion, slot_writes
    from .ic_busy_questions import after_busy_read
    from .income_route_follow import follow_documents
    from .views import _flag_needs_officer_eye, _note_unresolved_attempts, _stage_attempts_exhausted
    app = doc.application
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    before = (plan.get(refile_lock.AFTER_LOCK) or {}).get('verdict')
    answer = refile_lock.stamp(doc)
    live, stale_ids, existing_live, newer = bool(answer and answer[0]), [], None, False
    if live:
        stale_ids, existing_live, newer = _against_the_persons_copies(
            doc, _slot_now(doc, (doc.read_plan or {}).get('stale_ids') or [])[0])
    if (not live or newer or not promotion.should_promote(doc, existing_live, usable=_usable(doc))
            or not slot_writes.promote_into_slot(app, doc, stale_ids, replace_all=True)):
        logger.info('AUDIT late_ic_held_after_lock doc=%s app=%s answer=%s', doc.id, app.id, answer)
        if answer is not None and answer[1] == 'mismatch' and before != 'mismatch':
            if _stage_attempts_exhausted(app, doc, settings):
                _flag_needs_officer_eye(app, doc)
            _note_unresolved_attempts(app, doc, list(plan.get('stale_ids') or []), True)
        return None
    logger.info('AUDIT late_ic_promoted_after_lock doc=%s app=%s', doc.id, app.id)
    doc.refresh_from_db()
    if doc.doc_type == 'ic':
        _align_name_after_promotion(doc)
    follow_documents(app, doc.doc_type)
    after_busy_read(doc.pk)
    return None


def _judge_late_ic(doc):
    """Audit fix 1.1b: a kept-out IC our renderer was too busy to open has now been read. The upload's own rule
    (``_usable``, ``promotion.should_promote``) and its own swap. When it takes the slot, the open questions about that
    person are answered. When it does not, nothing changes: the live card stays, and no question is closed, counted as
    a failed try or flagged, since the student sent nothing new. Also left kept out: a copy the tag guard would file
    under ANOTHER member (lead ruling: it is not moved), one with ANY newer decided upload for that person, whatever
    request it answered, and one on a case decided since. Returns None, as a skipped copy does."""
    from . import promotion, slot_writes
    from .family import DECIDED_STATUSES
    from .ic_busy_questions import after_busy_read
    from .income_route_follow import follow_documents
    app = doc.application
    stale_ids, live = _slot_now(doc, (doc.read_plan or {}).get('stale_ids') or [])
    if (app.status in DECIDED_STATUSES or _tag_guard_member(app, doc)
            or newer_decided_uploads(app.pk, doc.doc_type, doc.household_member, None, doc.id).exists()
            or not promotion.should_promote(doc, live, usable=_usable(doc))
            or not slot_writes.promote_into_slot(app, doc, stale_ids)):
        logger.info('AUDIT late_ic_kept_out doc=%s app=%s', doc.id, app.id)
        return None
    logger.info('AUDIT late_ic_promoted doc=%s app=%s', doc.id, app.id)
    doc.refresh_from_db()
    if doc.doc_type == 'ic':
        _align_name_after_promotion(doc)
    follow_documents(app, doc.doc_type)
    after_busy_read(doc.pk)
    return None


def run_read(doc_id):
    """Claim, read, judge. Returns ``(outcome, data)``: outcome 'done', 'retry', 'failed',
    'superseded' or 'not_claimed'; ``data`` is the upload's response body on 'done', else None."""
    now = timezone.now()
    if not _claim_read(doc_id, now):
        return 'not_claimed', None
    doc = ApplicantDocument.objects.select_related('application').get(pk=doc_id)
    if _newer_upload_decided(doc):
        _finish_read(doc_id, now)
        logger.info('AUDIT upload_read_superseded doc=%s app=%s', doc_id, doc.application_id)
        return 'superseded', None
    plan = doc.read_plan or {}
    stale_ids = list(plan.get('stale_ids') or [])
    existing_live = None
    if plan.get('staged'):
        stale_ids, existing_live = _slot_now(doc, stale_ids)
    try:
        data = read_and_judge(doc.application, doc, staged=bool(plan.get('staged')),
                              stale_ids=stale_ids, existing_live=existing_live)
    except Exception:  # never raise into the cron or the student's call: one failed attempt
        logger.warning('upload read failed doc=%s attempt=%s', doc_id, doc.read_attempts,
                       exc_info=True)
        if doc.read_attempts >= MAX_ATTEMPTS:
            _finish_read(doc_id, now, FAILED)
            return 'failed', None
        ApplicantDocument.objects.filter(pk=doc_id, read_claimed_at=now).update(read_claimed_at=None)
        return 'retry', None
    _finish_read(doc_id, now)
    data['reading'] = False
    return 'done', data


def answer_for(doc):
    """The read endpoint's answer for a document this call did not read (already read, being read
    by the cron, or superseded): the row as it stands, the verdict as it stands."""
    from .resolution import doc_match_verdict
    from .serializers import ApplicantDocumentSerializer
    reading = doc.read_state == PENDING
    data = ApplicantDocumentSerializer(doc).data
    data['match_verdict'] = 'pending' if reading else doc_match_verdict(doc)
    # Staged and never promoted: the copy it was judged against (an OLDER one) kept the slot.
    # A paper the after-lock stamp judged, with no such copy, never had one: its slot was empty (``refile_lock``).
    data['kept_previous'] = (not reading and doc.superseded_at is not None
                             and (refile_lock.stamped(doc) is None if doc.superseded_by_id is None
                                  else doc.superseded_by_id < doc.id))
    data['reading'] = reading
    return data


def run_pending(limit=BATCH):
    """The cron body: read up to ``limit`` queued uploads, oldest first. Never raises."""
    counts = {'done': 0, 'retry': 0, 'failed': 0, 'superseded': 0, 'not_claimed': 0, 'error': 0}
    now = timezone.now()
    # A read killed mid-call on its LAST attempt can never be claimed again: close it as failed.
    counts['failed'] += ApplicantDocument.objects.filter(
        read_state=PENDING, read_attempts__gte=MAX_ATTEMPTS, read_claimed_at__lt=now - STALE_CLAIM,
    ).update(read_state=FAILED, read_claimed_at=None)
    ids = list(ApplicantDocument.objects.filter(_read_claimable(now), read_state=PENDING,
                                                read_attempts__lt=MAX_ATTEMPTS)
               .order_by('uploaded_at', 'id').values_list('pk', flat=True)[:limit])
    for doc_id in ids:
        try:
            counts[run_read(doc_id)[0]] += 1
        except Exception:  # one bad row never stops the batch
            logger.warning('upload read run failed doc=%s', doc_id, exc_info=True)
            counts['error'] += 1
    return counts
