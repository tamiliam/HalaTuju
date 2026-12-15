"""The hourly sweep's second half: re-read documents whose stored read is OUR service failing.

2026-10-24: Gemini's prepaid credit ran out (402) for ~20 hours. Every read in that window failed on
our side and is stored as a deferred read (`review_manually` + `service_error`, see
`read_errors`) — or, for rows written before that fix, as `unreadable` with the same error. This
re-reads them through the cockpit's Re-run core (`reextract.reextract_document`) once the service
answers again, called from `blockers.reprocess_unread_ic_documents` (the `reprocess-ic-vision`
cron, hourly).

The rules, each pinned in `tests/test_ai_outage.py`:

* **Never over a real read.** Only a live document whose stored read has no fields and a
  service-error string is picked; and `vision`'s clobber guard refuses to let a service-error
  result replace any real verdict.
* **Never past the upload path's throttle.** A `rate_limited` read waits until its application is
  under `DOC_ASSIST_RATE_LIMIT_PER_HOUR` reads in the last hour, the same cap the upload uses.
* **Never while Gemini is still down, and never more than one paid probe per run.** Each re-read
  costs a Vision OCR call billed to the organisation, so the batch is skipped while
  `outage.gemini_reads_down`, and stops at the first document that still fails on our side.
* **Never for ever.** Each document gets `SERVICE_RETRY_WINDOW` from the first time the sweep
  tries it (stamped on the row BEFORE the read, with the read stamp, so a process killed mid-read
  moves to the back of the queue and still runs out of time). After that only an officer's Re-run
  reads it again; a new failed read from that Re-run starts a fresh window.
* **Never a decided case.** Applications in `decline.CASE_CLOSED_STATES` are left as they are.

#374 / owner ruling 2A (2026-10-28): the same pass also re-reads, ONCE each, live income documents whose
read predates the approver fields (`approval_unchecked_documents`), so none stays "still checking".
Owner ruling 2026-11-03 (#53): that includes a STAMPED support document read before `has_signature`.

#90 Sprint 3 (review round 1): an IC that read NOTHING because Google Vision failed on our side is re-read too
(`_unread_ics`), for 72 hours from its upload: the Income card holds the student on it, so it must not wait for ever.
Round 2: that IC carries `reprocess_attempted` while it is read, so a read that kills the process is never tried
again by the sweep; and a Vision failure of our own stops the batch, as a Gemini failure does.

Audit fix 1.1b step 2: an IC our PDF renderer was too busy to draw (`pdf_render_busy`) is one of those ICs, with two
differences. It does not stop the batch (it says nothing about Google, and no paid call was made), and once its 72
hours are over `settle_busy_ics` ends the wait: the file itself may be what the renderer cannot finish. That holds
too when its re-read was killed or crashed: the row keeps a mark that it began as busy (`BEGAN_BUSY`).
A second IC that was busy on upload and so was kept out of its slot is read again and settled the same way
(`_kept_out_busy_ics`); once its read lands, the upload's own rule decides whether it takes the slot.
"""
import logging
from datetime import timedelta
from functools import reduce
from operator import or_

from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone

from ..income_declaration import APPROVAL_TRIED
from ..models import ApplicantDocument
from ..pdf_render_reason import PDF_GATE_REFUSED, PDF_RENDER_BUSY
from ..read_errors import (IC_REREAD_BEGAN_BUSY, IC_SECOND_OPINION_ERROR, RATE_LIMITED, SERVICE_ERROR_PREFIXES,
                           SERVICE_RETRY_UNTIL, ic_second_opinion_deferred, is_ai_service_error,
                           is_ocr_service_error)
from .blockers import _SELF_HEAL_READ_TYPES

logger = logging.getLogger('apps.scholarship.services')   # the package's name: the log metric counts by it

#: Every document type whose read a service outage can defer: the gate's read types, plus the
#: soft / post-award reads that field-extract too (`vision.GEMINI_EXTRACT_DOC_TYPES`). They are
#: retried here because a read WAS attempted and our outage broke it. They are deliberately NOT
#: added to the never-read half of the sweep: that half exists for the submission gate (TD-151), and
#: widening it would re-read every legacy unread bill and statement at one paid OCR each.
SERVICE_RETRY_TYPES = _SELF_HEAL_READ_TYPES + (
    'water_bill', 'electricity_bill', 'bank_statement', 'school_leaving_cert', 'semester_result')
SERVICE_RETRY_WINDOW = timedelta(hours=72)
#: Epoch seconds (a number, so the database compares it as one on SQLite and Postgres alike). Defined in
#: `read_errors` (A2.8a) so Check 2's hold reads the same window.
RETRY_UNTIL = SERVICE_RETRY_UNTIL
#: In an IC's `vision_fields`, stamped with the sweep's marker before a re-read: the IC was `pdf_render_busy`. The
#: marker replaces that code, and only an IC that began so may settle. It means something only beside a marker; a row
#: stamped before this was kept has none, and is left alone.
#: A KEPT-OUT IC keeps the mark through every later failure of ours: it is how the sweep tells that copy from any
#: other replaced one (`_kept_out_busy_ics`).
BEGAN_BUSY = IC_REREAD_BEGAN_BUSY
#: How long after its stamp a marked read may still be running. One sweep request lives 300 seconds at most.
REREAD_MARGIN = timedelta(hours=1)


def service_error_documents(limit):
    """Live documents holding a service-error read and no fields, least recently tried first.
    Never raises: a failure here must not take down the never-read half of the sweep."""
    if limit <= 0:
        return []
    try:
        from .decline import CASE_CLOSED_STATES
        from ..results_review import SLIP_REQUEST_CODE
        errs = reduce(or_, [Q(vision_fields__error__startswith=p) for p in SERVICE_ERROR_PREFIXES],
                      Q(vision_fields__error=RATE_LIMITED))
        now = timezone.now()
        rows = (ApplicantDocument.objects
                .filter(errs, doc_type__in=SERVICE_RETRY_TYPES, superseded_at__isnull=True)
                .exclude(application__status__in=CASE_CLOSED_STATES)
                .exclude(request_code=SLIP_REQUEST_CODE)   # S4a: a results slip is read by a person, never re-read
                .filter(~Q(vision_fields__has_key=RETRY_UNTIL)
                        | Q(vision_fields__service_retry_until__gt=int(now.timestamp())))
                .order_by('vision_fields_run_at')[:limit])
        hour_ago = now - timedelta(hours=1)
        cap = getattr(settings, 'DOC_ASSIST_RATE_LIMIT_PER_HOUR', 15)
        fields = [d for d in rows if not d.vision_fields.get('fields')     # never re-read over a good read
                  and (d.vision_fields.get('error') != RATE_LIMITED
                       or ApplicantDocument.objects.filter(application_id=d.application_id,
                                                           vision_fields_run_at__gte=hour_ago).count() < cap)]
        # TD-390 (2026-10-25): ICs whose REQUIRED Gemini second opinion our outage skipped, in the
        # room left — same gate, same window (stamped at the failure), same open-case rule.
        ics = (ApplicantDocument.objects
               .filter(doc_type__in=('ic', 'parent_ic'), superseded_at__isnull=True,
                       vision_fields__has_key=IC_SECOND_OPINION_ERROR,
                       vision_fields__ic_second_opinion_until__gt=int(now.timestamp()))
               .exclude(application__status__in=CASE_CLOSED_STATES)
               .order_by('vision_run_at')[:max(limit - len(fields), 0)])
        picked = fields + list(ics)
        picked += _unread_ics(now, limit - len(picked), {d.pk for d in picked})
        picked += _kept_out_documents(errs, now, max(limit - len(picked), 0))
        picked += _kept_out_busy_ics(now, limit - len(picked))
        return picked + _held_after_lock(errs, now, limit - len(picked), {d.pk for d in picked})
    except Exception:                   # the never-read sweep must still run
        logger.exception('service-error retry selection failed; the never-read sweep continues')
        return []


def _held_after_lock(errs, now, limit, taken):
    """Audit fix 2.1a, step 3 (D2a): LAST, in the room left, a paper held after the interview lock because our read
    failed (``refile_lock`` stamp verdict 'pending') in an EMPTY place: its person had no live copy, so it names no
    keeper, and the selectors above never reach it (they need a live keeper). It must be one the sweep's judge takes
    (``upload_read.held_in_an_empty_place``: case locked now, QC not decided, no newer decided upload for its type or
    the slot it was sent for), so no paid read is spent on a paper that would only be skipped. A paper is read in its
    window: the field-read types while their ``RETRY_UNTIL`` is open and their read was deferred by us
    (``deferred_by_us``); an IC for 72 hours from its upload, not a sample, while our side failed it. Least recently
    tried first. The query is filtered in Python BEFORE the batch is cut, so rows the Python check drops never take
    the places. Never raises. An IC held with a keeper is not picked here (part D2b)."""
    if limit <= 0:
        return []
    try:
        from .. import refile_lock
        from ..family import DECIDED_STATUSES
        from ..genuineness.sample_stamp import is_sample_flagged
        from ..read_errors import deferred_by_us
        from ..results_review import SLIP_REQUEST_CODE
        from ..upload_read import PENDING, held_in_an_empty_place
        ics = ('ic', 'parent_ic')
        fields = [t for t in SERVICE_RETRY_TYPES if t in refile_lock._FIT and t not in ics]
        in_window = errs & Q(doc_type__in=fields) & (~Q(vision_fields__has_key=RETRY_UNTIL)
                                                    | Q(vision_fields__service_retry_until__gt=int(now.timestamp())))
        rows = (ApplicantDocument.objects.select_related('application')
                .filter(in_window | Q(doc_type__in=ics, uploaded_at__gte=now - SERVICE_RETRY_WINDOW),
                        superseded_at__isnull=False, superseded_by__isnull=True, read_plan__staged=True,
                        **{f'read_plan__{refile_lock.AFTER_LOCK}__verdict': 'pending'})
                .exclude(pk__in=taken).exclude(read_state=PENDING)
                .exclude(application__status__in=DECIDED_STATUSES)
                .exclude(request_code=SLIP_REQUEST_CODE))

        def ours(d):
            if d.doc_type not in ics:
                return deferred_by_us(d.vision_fields)
            if is_sample_flagged(d):
                return False
            return (ic_second_opinion_deferred(d) if d.vision_name or d.vision_nric
                    else d.vision_error == 'reprocess_failed' or is_ocr_service_error(d.vision_error))

        def wanted(d):
            return ((d.read_plan.get(refile_lock.AFTER_LOCK) or {}).get('type') == d.doc_type and ours(d)
                    and held_in_an_empty_place(d))
        found = [d for d in rows if wanted(d)]
        return sorted(found, key=lambda d: (refile_lock._read_time(d) is not None,
                                            refile_lock._read_time(d) or now))[:limit]
    except Exception as exc:            # the rest of the sweep must still run; TD-1097: the class only, no trace
        logger.error('held after-lock selection failed; the rest of the sweep continues: %s', type(exc).__name__)
        return []


def _unread_ics(now, limit, taken):
    """Live ICs of open cases that read NOTHING because our OCR service failed (`is_ocr_service_error`) or the
    sweep's own read crashed ('reprocess_failed'), uploaded within the window; least recently tried first. Never
    'reprocess_attempted': that read killed the process once. A file-level error is the student's to send again."""
    if limit <= 0:
        return []
    from .decline import CASE_CLOSED_STATES
    rows = (ApplicantDocument.objects
            .filter(doc_type__in=('ic', 'parent_ic'), superseded_at__isnull=True, vision_run_at__isnull=False,
                    vision_nric='', vision_name='', uploaded_at__gte=now - SERVICE_RETRY_WINDOW)
            .exclude(vision_error='').exclude(pk__in=taken)
            .exclude(application__status__in=CASE_CLOSED_STATES)
            .order_by('vision_run_at'))
    return [d for d in rows if d.vision_error == 'reprocess_failed' or is_ocr_service_error(d.vision_error)][:limit]


def _kept_out_busy_ics(now, limit):
    """Audit fix 1.1b: in the room left, second ICs judged against an older live one while our renderer was too busy to
    open them, and so kept out: still busy, or begun busy and failed on our side since (`BEGAN_BUSY`), or read but for
    the second opinion we owe. Uploaded within the window, least recently tried first. The rules are those of
    `_kept_out_documents`: the older copy still holds the slot, no newer upload was decided (for that person, whatever
    request it answered), the case is not decided.
    No other replaced copy is picked, nor one the upload's sample check marked."""
    if limit <= 0:
        return []
    try:
        from django.db.models import Exists, OuterRef
        from ..family import DECIDED_STATUSES
        from ..genuineness.sample_stamp import is_sample_flagged
        from ..upload_read import PENDING, newer_decided_uploads
        rows = (ApplicantDocument.objects
                .filter(Q(vision_error=PDF_RENDER_BUSY) | Q(vision_fields__has_key=BEGAN_BUSY),
                        ~Exists(newer_decided_uploads(OuterRef('application_id'), OuterRef('doc_type'),
                                                      OuterRef('household_member'), None, OuterRef('id'))),
                        doc_type__in=('ic', 'parent_ic'), uploaded_at__gte=now - SERVICE_RETRY_WINDOW,
                        superseded_at__isnull=False, superseded_by_id__lt=F('id'),
                        superseded_by__superseded_at__isnull=True, read_plan__staged=True)
                .exclude(read_state=PENDING)
                .exclude(application__status__in=DECIDED_STATUSES)
                .order_by('vision_run_at'))
        return [d for d in rows if not is_sample_flagged(d) and (
            ic_second_opinion_deferred(d) if d.vision_name or d.vision_nric
            else d.vision_error == 'reprocess_failed' or is_ocr_service_error(d.vision_error))][:limit]
    except Exception:                   # the live re-reads must still run
        logger.exception('kept-out IC selection failed; the rest of the sweep continues')
        return []


def settle_busy_ics() -> int:
    """End the wait of live ICs of open cases still `pdf_render_busy` after the window `_unread_ics` gives them: the
    row becomes `pdf_gate_refused`, a fault of the file, so the student is asked for another. Returns how many.
    So does one that BEGAN busy (`BEGAN_BUSY`) and whose re-read crashed, or was killed over `REREAD_MARGIN` ago:
    it is settled, never read again. The code or the mark picks it, not the stored file type: the read knows a PDF by
    its bytes too, and only a PDF can be busy, so a photo has neither. A kept-out copy (`_kept_out_busy_ics`) is
    settled too: it stays kept out, and nothing is asked about it.

    The last word is one UPDATE on the document's own columns, with no join: a read, a marker or a replacement that
    lands after the look is checked again by the database and keeps its row. Any other error, a Google outage above
    all, is never touched. The card and the blockers are worked out from the row each time they are asked for; a
    question that waited for the read stays open (`after_busy_read`). Never raises: the sweep must still run.

    Audit fix 2.1a, step 3 (D2a): so is a copy held after the interview lock in an EMPTY place (no keeper, stamp
    'pending', `_held_after_lock`), only while the case is locked now and QC has not decided it. A settled copy that
    carries an after-lock stamp is stamped again (`_restamp_held`): its verdict becomes 'unreadable', and it stays
    held. Settling counts no try: the student sent nothing new, as for any kept-out copy."""
    try:
        from .. import refile_lock
        from ..family import DECIDED_STATUSES
        from ..ic_busy_questions import after_busy_read
        from .decline import CASE_CLOSED_STATES
        from .reprocess_sweep import REPROCESS_ATTEMPTED
        now = timezone.now()
        kept_out = Q(superseded_at__isnull=False, superseded_by_id__lt=F('id'), read_plan__staged=True)
        held = Q(superseded_at__isnull=False, superseded_by__isnull=True, read_plan__staged=True,
                 **{f'read_plan__{refile_lock.AFTER_LOCK}__verdict': 'pending'})
        unfinished = Q(vision_fields__has_key=BEGAN_BUSY) & (
            Q(vision_error='reprocess_failed')
            | Q(vision_error=REPROCESS_ATTEMPTED, vision_run_at__lt=now - REREAD_MARGIN))
        busy = (ApplicantDocument.objects
                .filter(Q(vision_error=PDF_RENDER_BUSY) | unfinished, Q(superseded_at__isnull=True) | kept_out | held,
                        doc_type__in=('ic', 'parent_ic'),
                        vision_nric='', vision_name='', uploaded_at__lt=now - SERVICE_RETRY_WINDOW)
                .exclude(read_state='pending'))        # the read queue still owns it
        ids = list(busy.exclude(application__status__in=CASE_CLOSED_STATES).values_list('pk', flat=True))
        unlocked = [d.pk for d in busy.filter(held, pk__in=ids).select_related('application')
                    if d.application.status in DECIDED_STATUSES or not refile_lock.closed(d)]
        ids = [pk for pk in ids if pk not in unlocked]
        settled = busy.filter(pk__in=ids).update(vision_error=PDF_GATE_REFUSED) if ids else 0
        if settled:
            for doc in ApplicantDocument.objects.filter(pk__in=ids, vision_error=PDF_GATE_REFUSED):
                after_busy_read(doc.pk)
                if doc.superseded_at is not None:
                    _restamp_held(doc)
            logger.info('reprocess_unread_ic: %s busy IC(s) settled as refused after the retry window', settled)
        return settled
    except Exception:
        logger.exception('settling busy ICs failed; the sweep continues')
        return 0


def _kept_out_documents(errs, now, limit):
    """A2.8a (TD-393): in the room left, STAGED uploads our outage kept out of their slot
    (`upload_read.kept_out_by_outage`) — same types, same window and slip rules as the live ones.
    After the re-read the sweep judges each one (`run_service_retries`).
    A2.8a review: the query admits only what `kept_out_by_outage` keeps (a deferred read, not still
    queued, judged as STAGED), so older rows it would drop can never fill the batch; and only cases
    before QC accept (lead ruling A: `family.DECIDED_STATUSES` is Recommended or later) — a copy kept
    out on a decided case is left for the officer.
    A2.8a re-check: the rest of that rule is in the query too — no newer decided upload in the slot
    (`upload_read.newer_decided_uploads`, the one definition the Python check also asks) and no stored
    fields (`deferred_by_us`) — so a row the Python check drops can never age into the batch's places.
    A2.8a third check: a copy a re-read reslotted (salary_slip → epf) is asked of its keeper's slot too."""
    if limit <= 0:
        return []
    try:
        from django.db.models import Exists, OuterRef
        from ..family import DECIDED_STATUSES
        from ..results_review import SLIP_REQUEST_CODE
        from ..upload_read import PENDING, kept_out_by_outage, newer_decided_uploads
        def no_newer(slot_type):           # its own slot, and its keeper's (a re-read reslotted it)
            return ~Exists(newer_decided_uploads(OuterRef('application_id'), OuterRef(slot_type),
                                                 OuterRef('household_member'), OuterRef('request_code'),
                                                 OuterRef('id')))
        no_fields = (Q(vision_fields__fields__isnull=True) | Q(vision_fields__fields=None)
                     | Q(vision_fields__fields={}) | Q(vision_fields__fields=[]))
        rows = (ApplicantDocument.objects.select_related('superseded_by')
                .filter(errs, no_fields, no_newer('doc_type'), no_newer('superseded_by__doc_type'),
                        doc_type__in=SERVICE_RETRY_TYPES,
                        superseded_at__isnull=False, superseded_by__isnull=False, superseded_by_id__lt=F('id'),
                        superseded_by__superseded_at__isnull=True,
                        vision_fields__student_verdict='review_manually', read_plan__staged=True)
                .exclude(read_state=PENDING)
                .exclude(application__status__in=DECIDED_STATUSES)
                .exclude(request_code=SLIP_REQUEST_CODE)
                .filter(~Q(vision_fields__has_key=RETRY_UNTIL)
                        | Q(vision_fields__service_retry_until__gt=int(now.timestamp())))
                .order_by('vision_fields_run_at')[:limit])
        return [d for d in rows if kept_out_by_outage(d)]
    except Exception:                   # the live re-reads must still run
        logger.exception('kept-out retry selection failed; the rest of the sweep continues')
        return []


def _judge_if_kept_out(doc, err):
    """TD-393: a STAGED copy whose re-read is no longer ours to finish (it read, or the read now
    says something about the file) is judged as the upload would have judged it. Never raises.
    An IC's error is Google's own free text or our busy renderer: while that is our side, it waits too.
    Audit fix 2.1a, step 3 (D2a): a copy held after the interview lock that still waits is stamped again
    (``_restamp_held``)."""
    if doc.superseded_at is None:
        return
    if err == 'reprocess_failed' or is_ai_service_error(err) or (
            doc.doc_type in ('ic', 'parent_ic') and is_ocr_service_error(err)):
        _restamp_held(doc)
        return
    try:
        from ..upload_read import judge_reread_copy
        judge_reread_copy(doc)
    except Exception:
        logger.exception('judging the re-read kept-out document %s failed', doc.id)


def _restamp_held(doc):
    """Audit fix 2.1a, step 3 (D2a): a staged copy held after the interview lock (``refile_lock`` stamp) whose re-read
    still failed on our side. The re-read changed its read time, so the stamp no longer belongs to the row
    (``refile_lock.stamped``) and every reader would fall back to the base rules. Stamped again on the row as it is
    now, it stays 'pending': still held, no try counted, read again next hour. Only on a case locked now (a stamp is
    never written before the lock). Never raises: the sweep must still run."""
    try:
        from .. import refile_lock
        row = ApplicantDocument.objects.select_related('application').filter(pk=doc.pk).first()
        plan = row.read_plan if row is not None and isinstance(row.read_plan, dict) else {}
        if (row is not None and row.superseded_at is not None and plan.get('staged')
                and refile_lock.AFTER_LOCK in plan and refile_lock.closed(row)):
            refile_lock.stamp(row)
    except Exception as exc:            # TD-1097: a fixed sentence and ids only, the class of the error, no trace
        logger.error('stamping the held document %s again failed; the sweep continues: %s', doc.id,
                     type(exc).__name__)


#: #374 / ruling 2A: stamped on a row before its approval re-read, so the sweep tries each ONCE (a paid read);
#: a read that lands rebuilds `vision_fields` and drops it. After one try only an officer's Re-run reads it.
#: (`APPROVAL_TRIED` is defined in `income_declaration` since 2026-11-03 — its legacy-stamp window reads it.)
#: The payslip families whose read must carry the approval fields: informal / declaration (ruling 2A), and
#: `govt` — #374's declaration forms were scored govt before salary_doc 1.2.0 and must be re-scored.
_APPROVAL_SLIP_FAMILIES = ('informal', 'declaration', 'govt')


def approval_unchecked_documents(limit, use_cursor=True):
    """#374 / owner ruling 2A (2026-10-28): live income documents on open cases whose stored read PREDATES
    the approver fields — every `income_support_doc`, and a payslip read as informal / declaration / govt —
    so the hourly sweep re-reads them even if the lead's manual re-read misses one; until then they count
    for nothing and the family is told "still checking". Only a row that HAS a read (the never-read half
    of the sweep owns the rest), never one this sweep already tried (`APPROVAL_TRIED`) — unless its approval
    IMAGE read failed on our side and its 72-hour window (`income_declaration.APPROVAL_UNTIL`) is still open;
    never once that window has closed (the officer checks it by eye). Oldest first.
    The re-read is the cockpit's Re-run core (`_reread`): a failed read never replaces the stored one,
    and TD-407 keeps a stored genuineness score the re-read did not freshly replace. Never raises."""
    if limit <= 0:
        return []
    try:
        from django.db.models.fields.json import KT
        from django.db.models.functions import Lower, Trim
        from .decline import CASE_CLOSED_STATES
        from ..closure import POST_AWARD_STATUSES
        from ..income_declaration import SIGNATURE_MARKS, STAMP_MARKS, approval_unchecked
        # Owner ruling 2026-11-03 (#53): a signature-needing document (a support document, or a declaration
        # form in the payslip slot) read before `has_signature` whose mark is a STAMP is unchecked again
        # (`income_declaration._signature_unknown`) — picked once, like the rest. Matched on the mark / family
        # lower-cased and trimmed, as Python reads them; never on a case at or past award (it keeps the
        # judgement it was awarded on); and re-checked in Python below (`approval_unchecked`).
        stamped_unsigned = ((Q(doc_type='income_support_doc')
                             | Q(doc_type='salary_slip', approval_seen='declaration'))
                            & Q(approval_mark__in=[m for m in STAMP_MARKS if m not in SIGNATURE_MARKS])
                            & ~Q(vision_fields__fields__has_key='has_signature')
                            & ~Q(application__status__in=POST_AWARD_STATUSES))
        never_asked = ((Q(doc_type='income_support_doc')
                        | Q(doc_type='salary_slip', vision_fields__authenticity__doc_seen__in=_APPROVAL_SLIP_FAMILIES))
                       & ~Q(vision_fields__fields__has_key='has_stamp_or_signature'))
        rows = (ApplicantDocument.objects
                .annotate(approval_mark=Lower(Trim(KT('vision_fields__fields__has_stamp_or_signature'))),
                          approval_seen=Lower(Trim(KT('vision_fields__authenticity__doc_seen'))))
                .filter(never_asked | stamped_unsigned,
                        superseded_at__isnull=True, vision_fields__has_key='fields')
                # Round 3 (TD-390's window): an approval IMAGE read that failed on our side is retried every
                # run while its window is open, whatever the once-only stamp says; never after it closes.
                .exclude(Q(vision_fields__has_key=APPROVAL_TRIED)
                         & ~Q(vision_fields__approval_read_until__gt=int(timezone.now().timestamp())))
                .exclude(vision_fields__has_key='approval_read_error',
                         vision_fields__approval_read_until__lte=int(timezone.now().timestamp()))
                .exclude(application__status__in=CASE_CLOSED_STATES))
        after = _approval_cursor() if use_cursor else None
        ordered = rows.order_by('uploaded_at', 'id')
        picked = list(ordered.filter(Q(uploaded_at__gt=after[0]) | Q(uploaded_at=after[0], id__gt=after[1]))[:limit]
                      ) if after else []
        rows = picked or ordered[:limit]      # nothing after the cursor: wrap to the start
        return [d for d in rows if isinstance((d.vision_fields or {}).get('fields'), dict) and d.vision_fields['fields']
                and ('has_stamp_or_signature' not in d.vision_fields['fields'] or approval_unchecked(d))]
    except Exception:                   # the rest of the sweep must still run
        logger.exception('approval re-read selection failed; the sweep continues')
        return []


#: A2.2: where the last run stopped among the approval re-reads (`uploaded_at` ISO, id). In the shared cache
#: (the DatabaseCache), so no migration; losing it only restarts at the oldest, which is the old behaviour.
APPROVAL_CURSOR_KEY = 'reprocess_ic:approval_cursor'


def _approval_cursor():
    try:
        from datetime import datetime
        from django.core.cache import cache
        raw = cache.get(APPROVAL_CURSOR_KEY)
        return (datetime.fromisoformat(raw[0]), int(raw[1])) if raw else None
    except Exception:
        return None


def approval_cursor_save(reached, stopped):
    """After a run that STOPPED on its time budget, remember the last approval re-read it reached
    (``reached``: those documents, in order); after a run that finished, forget it (start at the oldest)."""
    try:
        from django.core.cache import cache
        if not stopped:
            cache.delete(APPROVAL_CURSOR_KEY)
        elif reached:
            last = reached[-1]
            cache.set(APPROVAL_CURSOR_KEY, (last.uploaded_at.isoformat(), last.id), None)
    except Exception:
        logger.exception('approval cursor not saved; the next run restarts at the oldest')


def _reread_ic(doc):
    """TD-390: re-run the MyKad read (Vision OCR + the second opinion). Stamps the run time BEFORE
    reading so a killed read moves to the back of the queue; `vision.run_vision_for_document` never
    lets a failed second opinion replace a read one already completed. Returns the second opinion's
    error while it is still owed, else the read's own error ('' when it recovered), or None for a removed row.

    An IC that read NOTHING also carries the marker of ``reprocess_sweep`` while it is read: a read that kills
    the process leaves it there, and ``_unread_ics`` does not pick it again. ``BEGAN_BUSY`` is stamped with it, or
    taken off: a crashed re-read of a busy IC is still one; an IC that failed at Google since is not, unless it is
    a kept-out copy, which the sweep finds by that mark."""
    from ..vision import run_vision_for_document
    from .reprocess_sweep import REPROCESS_ATTEMPTED
    before = doc.vision_error if not (doc.vision_name or doc.vision_nric) else ''
    held = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    busy = before == PDF_RENDER_BUSY or (
        BEGAN_BUSY in held and (before == 'reprocess_failed' or doc.superseded_at is not None))

    def unmark(error):
        if before and ApplicantDocument.objects.filter(
                pk=doc.pk, vision_error=REPROCESS_ATTEMPTED).update(vision_error=error):
            doc.vision_error = error
    doc.vision_run_at = timezone.now()
    if before:
        doc.vision_error = REPROCESS_ATTEMPTED
    remark = busy != (BEGAN_BUSY in held)
    if remark:
        doc.vision_fields = {k: v for k, v in held.items() if k != BEGAN_BUSY} | ({BEGAN_BUSY: True} if busy else {})
    # One UPDATE, so "is the row still there" and the stamp are one step: no row means the student removed the document
    # after the sweep picked it, and it must not be read. A column with nothing to stamp keeps its value (``F``).
    if not ApplicantDocument.objects.filter(pk=doc.pk).update(
            vision_run_at=doc.vision_run_at, vision_error=doc.vision_error if before else F('vision_error'),
            vision_fields=doc.vision_fields if remark else F('vision_fields')):
        return None
    try:
        result = run_vision_for_document(doc)
    except Exception:
        unmark('reprocess_failed')
        raise
    unmark(before)
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    return vf.get(IC_SECOND_OPINION_ERROR) or result.get('error') or ''


def _reread(doc):
    """Re-read one document through the Re-run core; return the error the new read stored ('' when
    it recovered), or None when the row is gone. Stamps the window and the read time BEFORE reading."""
    if doc.doc_type in ('ic', 'parent_ic'):
        return _reread_ic(doc)
    from ..reextract import reextract_document
    now = timezone.now()
    until = doc.vision_fields.get(RETRY_UNTIL) or int((now + SERVICE_RETRY_WINDOW).timestamp())
    doc.vision_fields = {**doc.vision_fields, RETRY_UNTIL: until, APPROVAL_TRIED: int(now.timestamp())}
    doc.vision_fields_run_at = now
    if not ApplicantDocument.objects.filter(pk=doc.pk).update(vision_fields=doc.vision_fields, vision_fields_run_at=now):
        return None                     # removed since it was picked: not read (as in `_reread_ic`)
    # A2.8a review: a kept-out copy's re-read runs the upload read's reslot step too; a live deferred copy
    # and an approval re-read are not reslotted (re-check), as before. Audit fix 2.1 (S2): it files an EPF sent for
    # the proof ask as the upload does, asked before the read, and settles the move after it (``refile_lock``).
    # Review rounds 2 (F2) and 3 (M1): a re-read that failed on our side and came back with no result decides nothing,
    # so it never undoes a move: the paper stays as it is, 'pending', and the next hour's sweep reads it again. A move
    # it made before the lock is still marked as settled there, so it stands after the lock (``settle_move``).
    from .. import refile_lock
    from ..read_errors import deferred_by_us
    reslot = doc.superseded_at is not None
    sent_type, asked = refile_lock.sent_as(doc.application, doc) if reslot else (doc.doc_type, False)
    reextract_document(doc, reslot=reslot, epf_asked=asked)
    if reslot:
        refile_lock.settle_move(doc, sent_type, asked, read_failed=deferred_by_us(doc.vision_fields))
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    if is_ai_service_error(vf.get('error')) and RETRY_UNTIL not in vf:   # still down: keep the window
        doc.vision_fields = {**vf, RETRY_UNTIL: until}
        doc.save(update_fields=['vision_fields'])
    elif not vf.get('error'):
        _keep_approval_tried(doc, int(now.timestamp()))
    return vf.get('error') or ''


def _keep_approval_tried(doc, stamp):
    """A landed re-read rebuilds `vision_fields` and drops `APPROVAL_TRIED`. When `read_approval` returned early and
    wrote no `has_stamp_or_signature` (a government payslip, a known bank's statement in the support slot), the
    sweep would pick the document every hour, a paid read each time. Put the marker back: refresh the row, change only
    that key, and only if the row is still the read we saw (a newer read keeps its own vision_fields)."""
    row = ApplicantDocument.objects.filter(pk=doc.pk).first()
    vf = row.vision_fields if row is not None and isinstance(row.vision_fields, dict) else None
    fields = vf.get('fields') if vf else None
    if (not isinstance(fields, dict) or 'has_stamp_or_signature' in fields or APPROVAL_TRIED in vf
            or vf.get('error') or 'approval_read_error' in vf):
        return
    ApplicantDocument.objects.filter(pk=row.pk, vision_fields_run_at=row.vision_fields_run_at).update(
        vision_fields={**vf, APPROVAL_TRIED: stamp})


def _ocr_is_down(doc, err) -> bool:
    """Our own Vision read of this IC failed (not the second opinion, not a fault of the file, and not our PDF
    renderer being busy: Vision was never asked, and one slow file must not hold up the rest for 72 hours)."""
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    return (doc.doc_type in ('ic', 'parent_ic') and not vf.get(IC_SECOND_OPINION_ERROR)
            and err != PDF_RENDER_BUSY and is_ocr_service_error(err))


def run_service_retries(docs, deadline=None, out=None):
    """Re-read ``docs`` in order → ``(scanned, processed, errored)``. Skips the batch while Gemini
    reads are down, and stops at the first document that still fails on our side. A2.2: past
    ``deadline`` (a ``time.monotonic()`` value) it stops between documents and sets ``out['stopped']``
    and ``out['reached']`` (how many it got through)."""
    import time
    from .outage import gemini_reads_down
    if not docs or gemini_reads_down():
        return 0, 0, 0
    scanned = processed = errored = 0
    for doc in docs:
        if deadline is not None and time.monotonic() >= deadline:
            if out is not None:
                out.update(stopped=True, reached=scanned)
            break
        scanned += 1
        try:
            err = _reread(doc)
        except Exception:               # one document must not stop the sweep
            logger.exception('service-error re-read failed for document %s', doc.id)
            err = 'reprocess_failed'
        if err is None:                 # removed since it was picked: nothing was read
            continue
        _judge_if_kept_out(doc, err)
        if err:
            errored += 1
        else:
            processed += 1
        if is_ai_service_error(err) or _ocr_is_down(doc, err):
            break                       # still down — the rest wait for the next run, unbilled
    return scanned, processed, errored
