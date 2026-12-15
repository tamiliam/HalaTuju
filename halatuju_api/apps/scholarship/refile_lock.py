"""After the interview lock a paper is judged once, by one rule, and nothing is filed elsewhere (audit fix 2.1a,
TD-1075).

Before the lock a paper sent under the wrong person or type is moved to the right one (``upload_read.judge``,
``views._reslot_income_doc``). After it only a paper we asked for comes in (`open_asks.py`), and a move would
replace a good live paper nobody asked about. So the paper stays as it was sent. ``fit`` judges it against its
person's live card, the roster and the profile, and ``stamp`` stores the answer ``{live, verdict, type, read_at}``
in its ``read_plan``: ``promotion.should_promote`` reads ``live`` and ``resolution.doc_match_verdict`` reads
``verdict``. A paper the reader read as another type keeps that type in ``READ_AS`` and is held as a mismatch.
No stamp, one a later read or re-file outdated, or a case no longer locked leaves the base code to decide.

A paper sent with NO person may still be given one when it is an STR: an STR may be asked for without naming
anybody (`open_asks._ONE_PERSON_TYPES`), so writing the recipient's name on it is not a move.

An EPF sent in the payslip slot may still go to the EPF slot of the SAME person when it answers that person's
income proof ask, whose words offer "a payslip or an EPF statement", or that parent's pension ask, which a
KWSP paper answers too (``epf_asked``). The upload's read does this (``upload_read.read_and_judge``), and so does
the hourly sweep's re-read that stands in for it (``services.read_retry._reread``); both then ask ``settle_move``.
The moved EPF is judged by ``fit``: one it finds is not that person's (or not a right paper) goes back to the payslip
slot and is held; any other answer is stamped on it as that person's EPF. A move a read settled BEFORE the lock
stands (``MOVED_BEFORE_LOCK``), and a re-read that comes back with no result undoes nothing (review round 2).
"""
import logging

logger = logging.getLogger(__name__)

#: In a moved EPF's ``read_plan``: was the move asked for (``epf_asked``)?
MOVED = 'moved_epf_asked'
#: In a moved EPF's ``read_plan``: its read settled the move before the lock (``settle_move``). A move decided before
#: the lock stands (review round 2, F1): ``sent_as`` then takes it as an EPF, so no later read undoes it.
MOVED_BEFORE_LOCK = 'moved_before_lock'


def closed(doc):
    """True once the student's documents are locked: `querying_locked`, the upload door's own test. Asked of
    the case as it is NOW, since a read takes up to half a minute and the lock may fall during it."""
    from .models import ScholarshipApplication
    from .services import querying_locked
    app = ScholarshipApplication.objects.filter(pk=doc.application_id).first()
    return app is not None and querying_locked(app)


def may_take_member(doc):
    """May the reader write the person it read on this paper? Asked only when it wants to."""
    return (doc.doc_type == 'str' and not (doc.household_member or '').strip()) or not closed(doc)


def asks_tried(doc, items):
    """The asks in ``items`` that this upload was a try at. After the lock, one that names only other members is
    left out. An ask that names nobody stays in, and a paper that names nobody is a try at them all."""
    from .open_asks import _household_members_named
    member = (doc.household_member or '').strip()
    if not member or not closed(doc):
        return list(items)
    return [i for i in items if member in (named := _household_members_named(i)) or not any(named)]


def epf_asked(app, doc):
    """Is this payslip-slot upload for an open income proof ask, or pension ask, that names exactly its person? A
    paper sent for an officer's request (``request_code``) answers that request, which asked for one type."""
    from .check2_specs import _MEMBER_PENSION_CODE, _MEMBER_PROOF_CODE
    from .open_asks import open_asks
    member = (doc.household_member or '').strip()
    if doc.doc_type != 'salary_slip' or not member or doc.request_code:
        return False
    codes = {*_MEMBER_PROOF_CODE.values(), *_MEMBER_PENSION_CODE.values()}
    return any(ask['code'] in codes and ask['household_member'] == member
               for ask in open_asks(app))


def move_to_epf(doc, asked):
    """File a payslip-slot paper as an EPF. The same write keeps ``asked`` (``MOVED``) on every move, the upload's
    read and the sweep's alike: a read that stops after the move and is run again decides as the first run would
    have, and after the lock the moved EPF's tries count at the payslip-slot ask it was sent for (``sent_types``)."""
    doc.doc_type = 'epf'
    doc.read_plan = {**(doc.read_plan or {}), MOVED: asked}
    doc.save(update_fields=['doc_type', 'read_plan'])


def settle_move(doc, sent_type, asked, *, read_failed=False):
    """After a read that filed the paper as another type than ``sent_type``, on a case locked NOW (the lock may fall
    during the read): undo the move the after-lock rule does not allow. An EPF that answers its person's ask (``asked``) stays an EPF unless ``fit`` finds it is not
    that person's paper (or not a right one): then it goes back to the slot it was sent in (``sent_type``) and is held.
    A held answer of any other kind (no figure, not read yet) is judged as an EPF, where the judging and replace-all
    decide. The one step for the upload's read and the sweep's re-read. On a case NOT locked now the move stands and
    is marked as settled before the lock (``MOVED_BEFORE_LOCK``), also after a read that failed; a read that began
    before the lock and ends after it is not. ``read_failed``: the read failed on our side and came back with no
    result (``read_errors.deferred_by_us``), so it decides nothing and undoes no move (review rounds 2 and 3)."""
    if doc.doc_type == sent_type:
        return
    if not closed(doc):
        plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
        if MOVED in plan and not plan.get(MOVED_BEFORE_LOCK):
            doc.read_plan = {**plan, MOVED_BEFORE_LOCK: True}
            doc.save(update_fields=['read_plan'])
        return
    if read_failed:
        return
    answer = fit(doc) if asked else None
    if not asked or (answer is not None and answer[1] == 'mismatch'):
        read_type, doc.doc_type = doc.doc_type, sent_type
        read_as_refused(doc, read_type, also=['doc_type'])   # held as a mismatch (``fit``)


def sent_as(app, doc):
    """``(type, epf_asked)`` as the upload came in, also when an earlier run of its read moved it and stopped.
    A paper already live has been decided, so it is taken as it is; so is a move a read settled before the lock
    (``MOVED_BEFORE_LOCK``)."""
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    asked = plan.get(MOVED)
    if (doc.doc_type == 'epf' and asked is not None and doc.superseded_at is not None
            and not plan.get(MOVED_BEFORE_LOCK)):
        return 'salary_slip', asked
    return doc.doc_type, epf_asked(app, doc)


def sent_types(doc):
    """The types whose asks this upload was a try at. After the lock an EPF the read moved from the payslip slot
    (``MOVED`` in its ``read_plan``) answers the payslip-slot ask it was sent for, so its tries count there too:
    ``('epf', 'salary_slip')``. Any other paper, and every paper before the lock: its own type. The lock is asked
    last: it reads the database."""
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    if doc.doc_type == 'epf' and MOVED in plan and closed(doc):
        return 'epf', 'salary_slip'
    return (doc.doc_type,)


# ── The rule after the lock (audit fix 2.1a rebuilt) ─────────────────────────────────────────────────────────
# One function judges a staged paper once (``fit``) and ``stamp`` stores the answer on the row, because the
# live card it is judged against may be gone once the new paper goes live.

#: In ``read_plan``: ``{live, verdict, type, read_at}``, written by ``stamp``.
AFTER_LOCK = 'after_lock'
#: In ``read_plan``: the type the reader read a paper as, when after the lock it was not filed as that type
#: (``read_as_refused``). ``fit`` holds such a paper as a mismatch: it is not the paper its slot asks for.
READ_AS = 'read_as'
#: In ``read_plan``, at the top level (``stamp`` rebuilds ``AFTER_LOCK``): a late card's try was counted after the
#: lock (``count_try_once``). Review round 2 (F3), lead ruling: a card counts one try, once, ever.
TRY_COUNTED = 'after_lock_try_counted'
#: Row 2 of the person table: the card's exact number alone fits (lead ruling 1 adds the payslip and EPF).
_NUMBER_IS_ENOUGH = ('parent_ic', 'salary_slip', 'epf')


def _locked_app(doc):
    """The case as it is NOW when its documents are locked, else None."""
    from .models import ScholarshipApplication
    from .services import querying_locked
    app = ScholarshipApplication.objects.filter(pk=doc.application_id).first()
    return app if app is not None and querying_locked(app) else None


def _member(doc):
    """The person a family paper is for: its tag, else the STR route's one earner."""
    from .income_engine import implied_single_member
    return (doc.household_member or '').strip() or implied_single_member(doc.application)


def _card_of(app, member):
    """That person's live IC that has been read (a name or a number), or None."""
    from .income_engine import _cluster_docs
    if not member:
        return None
    return next((c for c in _cluster_docs(app, member, 'parent_ic') if c.vision_name or c.vision_nric), None)


def fits_person(doc, member, name, number):
    """Is the person this paper names (``name``, ``number`` as read) ``member``? The person table of design A:
    the first yes or no wins. "Form" is the roster name, "card" that person's live read IC."""
    from .income_engine import _roster_candidates
    from .vision import nric_close, nric_match, relationship_name_match
    app = doc.application
    name, number = (name or '').strip(), (number or '').strip()
    roster = _roster_candidates(app)
    forms = [n for m, n in roster if member and m == member]
    card = _card_of(app, member)
    c_name = (card.vision_name or '').strip() if card else ''
    c_number = (card.vision_nric or '').strip() if card else ''

    def level(ref):
        return relationship_name_match(name, ref) if name and ref else 'mismatch'

    full_form = any(level(f) == 'match' for f in forms)
    others = [n for m, n in roster if m != member] + [getattr(app.profile, 'name', '') or '']
    if name and not full_form and level(c_name) != 'match' and any(level(o) == 'match' for o in others):
        return False                                                                    # 1
    if doc.doc_type in _NUMBER_IS_ENOUGH and nric_match(number, c_number):
        return True                                                                     # 2
    if not name or not (forms or card):
        return False                                                                    # 3
    near = nric_match(number, c_number) or nric_close(number, c_number)
    if near and any(level(f) in ('match', 'partial') for f in forms):
        return True                                                                     # 4
    if full_form and (not card or not c_number
                      or all(relationship_name_match(c_name, f) == 'mismatch' for f in forms)):
        return True                                                                     # 5
    if full_form and not number and doc.doc_type != 'parent_ic':
        return True                                                                     # 6
    if near and level(c_name) in ('match', 'partial'):
        return True                                                                     # 7
    return level(c_name) == 'match' and not number and not c_number                     # 8, else 9


def _person(doc, name, number):
    return (True, 'ok') if fits_person(doc, _member(doc), name, number) else (False, 'mismatch')


def _sample(doc):
    from .genuineness.sample_stamp import is_sample_flagged
    return is_sample_flagged(doc)


def _genuine_or_unscored(doc, doc_type):
    """Not scored suspect and not scored as another kind of paper."""
    from .genuineness.bands import canonical_status, stored_status
    return canonical_status(stored_status(doc.vision_fields), doc_type) in ('', 'genuine')


def _verdict_read(doc):
    """The field read's verdict: '' when read, else 'pending' (not read, ours) or 'unreadable'."""
    sv = (doc.vision_fields or {}).get('student_verdict', '') if isinstance(doc.vision_fields, dict) else ''
    if sv in ('', 'review_manually'):
        return 'pending'
    return 'unreadable' if sv in ('wrong_doc', 'unreadable', 'incomplete') else ''


def _ic_unread(doc):
    """'pending' (not read, or our side failed), 'unreadable' (no name), or '' for a read card."""
    from .read_errors import ic_second_opinion_deferred, is_ic_service_error
    if not doc.vision_run_at or is_ic_service_error(doc.vision_error) or ic_second_opinion_deferred(doc):
        return 'pending'
    return '' if doc.vision_name else 'unreadable'


def _not_an_ic(doc):
    from .genuineness.bands import canonical_status, stored_status
    return _sample(doc) or canonical_status(stored_status(doc.vision_fields), 'ic').startswith('not_')


def _fit_family_ic(doc):
    from .vision import nric_match
    if unread := _ic_unread(doc):
        return False, unread
    if _not_an_ic(doc) or nric_match(doc.vision_nric, getattr(doc.application.profile, 'nric', '') or ''):
        return False, 'mismatch'
    return _person(doc, doc.vision_name, doc.vision_nric)


def _fit_own_ic(doc):
    from .vision import name_match, nric_match
    if unread := _ic_unread(doc):
        return False, unread
    if _not_an_ic(doc):
        return False, 'mismatch'
    if not doc.vision_nric:
        return False, 'unreadable'
    prof = doc.application.profile
    if not nric_match(doc.vision_nric, getattr(prof, 'nric', '') or '') or name_match(
            doc.vision_name, getattr(prof, 'name', '') or '') == 'mismatch':
        return False, 'mismatch'
    return True, 'ok'


def _older_than_hers(doc, member):
    """Lead ruling 3: a live payslip / EPF of the same person that fits her has a LATER pay month than this one,
    both months read. Same month, or a month not read on either paper: no date test."""
    from .income_engine import _doc_fields
    from .income_engine.freshness import _income_doc_recency
    from .models import ApplicantDocument
    mine = _income_doc_recency(doc)
    if not mine or not mine[1]:
        return False
    live = ApplicantDocument.objects.filter(
        application_id=doc.application_id, doc_type=doc.doc_type, superseded_at__isnull=True,
        household_member__in={doc.household_member or '', member}).exclude(pk=doc.pk)
    for other in live:
        theirs = _income_doc_recency(other)
        f = _doc_fields(other)
        if theirs and theirs[1] and theirs > mine and fits_person(other, member, f.get('name'), f.get('nric')):
            return True
    return False


def _money(doc, wrong_type):
    from .income_engine import _doc_fields
    from .income_engine.salary_figures import _epf_monthly_salary
    if unread := _verdict_read(doc):
        return False, unread
    f = _doc_fields(doc)
    # An EPF needs a figure the income engine can read: the contribution totals, the old combined field, or a
    # No. Majikan of zeros (0.0, no employer). A 0.0 is a fact and fits; only no figure at all is unreadable.
    if doc.doc_type == 'epf' and _epf_monthly_salary(f) is None:
        return False, 'unreadable'
    if _sample(doc) or wrong_type(doc):
        return False, 'mismatch'
    live, verdict = _person(doc, f.get('name'), f.get('nric'))
    if live and _older_than_hers(doc, _member(doc)):
        return False, 'mismatch'
    return live, verdict


def _fit_payslip(doc):
    from .income_shown import proof_flagged
    return _money(doc, lambda d: proof_flagged(d, 'salary_slip'))


def _fit_epf(doc):
    from .income_engine.freshness import _doc_genuine_rank
    return _money(doc, lambda d: _doc_genuine_rank(d) != 1)


def _fit_str(doc):
    """The asked person's STR, or any one member's when none is named. A stranger's is never live. The family's
    own REJECTED STR is the one split answer: live (it is news) but 'mismatch' (the ask stays open). Its own NOT
    APPROVED page keeps the base behaviour (TD-718): never over a live STR, into an empty slot as on base, and
    'mismatch' either way."""
    from .document_snapshot import live_docs
    from .income_engine import _doc_fields, _roster_candidates, student_str_check
    state = (student_str_check(doc) or {}).get('current_status')
    if state in (None, 'unknown'):
        return False, 'pending'
    f = _doc_fields(doc)
    member = (doc.household_member or '').strip()
    members = [member] if member else list(dict.fromkeys(
        [m for m, _ in _roster_candidates(doc.application)]
        + [c.household_member for c in live_docs(doc.application, 'parent_ic') if c.household_member]))
    fits = any(fits_person(doc, m, f.get('recipient_name'), f.get('recipient_nric')) for m in members)
    if _sample(doc):
        return False, 'mismatch'
    if state == 'rejected':
        return fits, 'mismatch'
    if state == 'not_approved':
        return fits and not any(c.pk != doc.pk for c in live_docs(doc.application, 'str')), 'mismatch'
    if state not in ('current', 'unconfirmed'):
        return False, 'unreadable' if state == 'unreadable' else 'mismatch'
    return (True, 'ok') if fits else (False, 'mismatch')


def _base(doc):
    """The base per-type check (``resolution_doc_match``): '' when it accepts."""
    from .resolution_doc_match import DOC_MATCH_CHECKS
    return DOC_MATCH_CHECKS[doc.doc_type](doc, doc.doc_type) or ''


def _relationship(doc, check, own, parents):
    """Birth certificate / guardianship letter: the child or ward row is a positive match and no parent row in
    ``parents`` is a mismatch."""
    if verdict := _base(doc):
        return False, verdict
    # After the lock a SUSPECT birth certificate or guardianship letter stays held for an officer's eye: it never
    # goes live on its own, however well its rows match (lead ruling, item 13).
    if _sample(doc) or not _genuine_or_unscored(doc, doc.doc_type):
        return False, 'mismatch'
    chk = check(doc) or {}
    if chk.get(own) == 'match' and all(chk.get(p) != 'mismatch' for p in parents):
        return True, 'ok'
    return False, 'mismatch'


def _father_named(doc):
    """Does the birth certificate's own tag, or the open ask under its request code, name the father?"""
    from .models import ResolutionItem
    from .open_asks import _household_members_named
    member = (doc.household_member or '').strip()
    if member or not doc.request_code:
        return member == 'father'
    return any('father' in _household_members_named(item) for item in ResolutionItem.objects.filter(
        application_id=doc.application_id, code=doc.request_code, status='open'))


def _fit_birth_certificate(doc):
    """The base check (``resolution_doc_match._birth_certificate``) already holds a child or mother row
    mismatch, and leaves the father row out (owner ruling #23). The father row counts only when the paper or its
    open ask names the father."""
    from .income_engine import student_bc_check
    rows = ('mother_status', 'father_status') if _father_named(doc) else ('mother_status',)
    return _relationship(doc, student_bc_check, 'child_status', rows)


def _fit_guardianship_letter(doc):
    """One parent row, the guardian's; the base check already holds a guardian or ward mismatch."""
    from .income_engine import student_guardianship_check
    return _relationship(doc, student_guardianship_check, 'ward_status', ('guardian_status',))


def _fit_results_slip(doc):
    from .academic_engine import student_slip_check
    from .wrong_slip import fills_spm_slot
    if verdict := _base(doc):
        return False, verdict
    if _sample(doc) or not fills_spm_slot(doc) or not _genuine_or_unscored(doc, 'results_slip'):
        return False, 'mismatch'
    return (True, 'ok') if (student_slip_check(doc) or {}).get('name') == 'match' else (False, 'mismatch')


def _fit_offer_letter(doc):
    from .pathway_engine import offer_official_status, student_offer_check
    if verdict := _base(doc):
        return False, verdict
    if _sample(doc) or offer_official_status(doc) == 'not_genuine':
        return False, 'mismatch'
    chk = student_offer_check(doc) or {}
    return (True, 'ok') if chk.get('name') == 'match' and chk.get('ic') != 'mismatch' else (False, 'mismatch')


def _fit_support_letter(doc):
    """Lead ruling 4: the read stores ``name`` and ``nric`` (``vision/schemas.py``), so the person is
    ``fits_person``."""
    from .income_engine import _doc_fields
    if unread := _verdict_read(doc):
        return False, unread
    if _sample(doc):
        return False, 'mismatch'
    f = _doc_fields(doc)
    return _person(doc, f.get('name'), f.get('nric'))


_FIT = {'parent_ic': _fit_family_ic, 'ic': _fit_own_ic, 'salary_slip': _fit_payslip, 'epf': _fit_epf,
        'str': _fit_str, 'birth_certificate': _fit_birth_certificate,
        'guardianship_letter': _fit_guardianship_letter, 'results_slip': _fit_results_slip,
        'offer_letter': _fit_offer_letter, 'income_support_doc': _fit_support_letter}


def fit(doc):
    """After the lock, ``(live, verdict)`` for a staged paper: ``live`` = it may take its place, ``verdict`` one
    of 'ok' | 'mismatch' | 'unreadable' | 'pending'. None when the rule does not apply (before the lock, a row
    already live, a type outside the table): the base code then decides. Once QC has decided, always
    ``(False, 'pending')``: nothing moves or counts. The lock is asked last: it reads the database."""
    from .family import DECIDED_STATUSES
    check = _FIT.get(getattr(doc, 'doc_type', ''))
    if check is None or getattr(doc, 'superseded_at', None) is None:
        return None
    app = _locked_app(doc)
    if app is None:
        return None
    if app.status in DECIDED_STATUSES:
        return False, 'pending'
    plan = doc.read_plan if isinstance(doc.read_plan, dict) else {}
    if plan.get(READ_AS) and plan[READ_AS] != doc.doc_type:   # read as another type, the move refused
        return False, 'mismatch'
    return check(doc)


def read_as_refused(doc, read_type, also=()):
    """After the lock the reader read this paper as ``read_type`` and it was not filed as that type: record what it
    saw (``READ_AS``) so ``fit`` holds the paper. ``also``: other columns already set on ``doc``, saved with it."""
    doc.read_plan = {**(doc.read_plan if isinstance(doc.read_plan, dict) else {}), READ_AS: read_type}
    doc.save(update_fields=['read_plan', *also])
    logger.info('AUDIT read_as_refused doc=%s app=%s read_as=%s', doc.pk, doc.application_id, read_type)


def try_already_counted(doc):
    """Has this card's try been counted after the lock (``TRY_COUNTED``)? Reads only, writes nothing: ``judge`` asks
    it at its first counting step and writes the mark (``count_try_once``) only with the try's note, so a read that
    stops in between leaves no mark and its retry still counts the try (review round 3, S1)."""
    return bool((doc.read_plan if isinstance(doc.read_plan, dict) else {}).get(TRY_COUNTED))


def count_try_once(doc):
    """May this card's try be counted now? True once only: the first time, the card is marked (``TRY_COUNTED``)
    before the caller counts, in a write that keeps the other ``read_plan`` keys. Never again after that, whatever
    its stamp says since: a staff Re-run that stamps it 'pending' again does not let a later sweep count once more
    (review round 2, F3)."""
    if try_already_counted(doc):
        return False
    doc.read_plan = {**(doc.read_plan if isinstance(doc.read_plan, dict) else {}), TRY_COUNTED: True}
    doc.save(update_fields=['read_plan'])
    return True


def _read_time(doc):
    return doc.vision_run_at if doc.doc_type in ('ic', 'parent_ic') else doc.vision_fields_run_at


def read_at(doc):
    """When the row's read ran, as stored in its stamp: a later read no longer matches it."""
    when = _read_time(doc)
    return when.isoformat() if when else ''


def _instant(value):
    """A stored or column time as a timezone-aware datetime; a naive one is in the site's time zone, as Django
    reads it. None for no time; '' never equals a time. ``False`` for a stored value that is not a time."""
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    if value in (None, ''):
        return None
    if isinstance(value, str):
        try:
            value = parse_datetime(value)
        except ValueError:
            value = None
    if not hasattr(value, 'tzinfo'):
        return False
    return timezone.make_aware(value) if timezone.is_naive(value) else value


def _same_read(stored, doc):
    """Is ``stored``, a stamp's ``read_at``, the row's own read time? Compared as instants, not as text: the same
    time written naive, in another zone or with other digits is the same read."""
    if stored is None:                                  # no read_at written: not a stamp of ours
        return False
    then = _instant(stored)
    return then is not False and then == _instant(_read_time(doc))


def stamp(doc):
    """Write ``fit``'s answer into ``read_plan[AFTER_LOCK]``, or clear an old one when the rule does not apply.
    Returns the answer."""
    answer = fit(doc)
    plan = dict(doc.read_plan) if isinstance(doc.read_plan, dict) else {}
    if answer is None:
        if AFTER_LOCK not in plan:
            return None
        plan.pop(AFTER_LOCK)
    else:
        plan[AFTER_LOCK] = {'live': answer[0], 'verdict': answer[1], 'type': doc.doc_type, 'read_at': read_at(doc)}
    doc.read_plan = plan
    doc.save(update_fields=['read_plan'])
    logger.info('AUDIT after_lock doc=%s app=%s answer=%s', doc.pk, doc.application_id, answer)
    return answer


def stamped(doc):
    """The stored answer ``{live, verdict, type, read_at}``, only while it still belongs to the row: its type and
    its read time are the row's own, and the case is locked NOW (lead ruling, 15 Dec: a case unlocked again, a
    reopened decision, falls back to the base rules in every reader). Else None (no stamp, a later Re-run or
    re-file, or no lock): the base code decides. Every reader asks here or in ``held``. The lock is asked last, and
    only of a stamp that still belongs to the row: it reads the database."""
    plan = getattr(doc, 'read_plan', None)
    answer = plan.get(AFTER_LOCK) if isinstance(plan, dict) else None
    if not isinstance(answer, dict) or answer.get('type') != doc.doc_type or not _same_read(answer.get('read_at'), doc):
        return None
    return answer if closed(doc) else None


def held(doc):
    """A valid stamp that keeps the paper out of its place (``live`` False)."""
    answer = stamped(doc)
    return answer is not None and not answer.get('live')


# ── Replace-all (design A, "fits means live, with no ranking") ───────────────────────────────────────────────
#: Family papers: the person is the paper's tag or, for a blank tag, the STR route's one earner (``_member``).
_FAMILY_TYPES = ('parent_ic', 'salary_slip', 'epf', 'income_support_doc')


def live_copies(doc, *, lock=False):
    """Every live copy of this paper's person and type that a live stamp replaces. Only STR and the family papers
    (``_FAMILY_TYPES``) reach across request codes, since a person has one of each: STR the household's, whoever it
    names; a family paper its tag's and its person's (``_member``). Any other type replaces only its tag's copies
    under its OWN request code, as before replace-all: two offer letters asked for under two requests are two
    papers. Never an in-programme results slip (``SLIP_REQUEST_CODE``), and nothing at all for a paper sent under
    that code: those have their own slots. ``lock``: inside the promotion's transaction, row locks on the copies
    (``slot_writes.promote_into_slot``)."""
    from .models import ApplicantDocument
    from .results_review import SLIP_REQUEST_CODE
    if (doc.request_code or '') == SLIP_REQUEST_CODE:
        return []
    q = ApplicantDocument.objects.filter(application_id=doc.application_id, doc_type=doc.doc_type,
                                         superseded_at__isnull=True).exclude(pk=doc.pk).exclude(
        request_code=SLIP_REQUEST_CODE)
    if doc.doc_type != 'str':
        tags = {(doc.household_member or '').strip()}
        if doc.doc_type in _FAMILY_TYPES:
            tags.add(_member(doc) or '')
        else:
            q = q.filter(request_code=doc.request_code or '')
        q = q.filter(household_member__in=tags)
    return list(q.select_for_update() if lock else q)


def upload_order(doc):
    """Upload order, as ``document_snapshot.SNAPSHOT_ORDER`` reads it: the row written last is the newest."""
    return (doc.uploaded_at, doc.id)


def newer_live(doc, copies):
    """The one exception to replace-all: a copy in ``copies`` uploaded AFTER this paper is already live. It stays,
    and this older paper does not go live beside it (two live copies of one person and type never stay)."""
    return any(upload_order(c) > upload_order(doc) for c in copies)
