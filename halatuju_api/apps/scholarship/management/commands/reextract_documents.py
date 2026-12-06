"""Bulk re-extract documents in batches with the CURRENT parsers.

Most supporting docs were read by Gemini before the deterministic capture layer
(2026-06-11), so they carry weaker reads (e.g. an offer letter whose IC was never
captured). This re-reads them with the current deterministic + Gemini parsers.

Self-batching: each run processes the NEXT `--limit` (default 20) docs that this pass
hasn't touched yet — marked by a flag written into ``vision_fields`` — so it can be
called repeatedly (cron-driven) and observed batch by batch. FORCES billable reads, so
it's run deliberately. Scope = the supporting + text doc types (ic/parent_ic already
store their read in dedicated columns; photos aren't OCR'd).

⚠ THE CRON ENDPOINT PASSES NO ARGUMENTS. To run a targeted pass on the live service, set
``REEXTRACT_DOC_TYPE`` (one doc type) and ``REEXTRACT_PASS`` (a NEW pass name, so those docs
become eligible again without re-sweeping the whole corpus), run the ``reextract-documents``
job repeatedly until it reports nothing left, then UNSET both.

FORCED OVERWRITE (Matric/Diploma M5, review SF7 of M4b): `bands.keep_stored_authenticity` (TD-407)
carries a stored genuineness block forward when a re-read gives no signal. For the Matriculation /
Diploma higher-results pages re-scored under the M4b rulings that is wrong: a page stored "not final"
or "genuine" under the old rule must take the NEW answer, `{}` ("not checked") included.
``--fresh-higher-authenticity`` (env ``REEXTRACT_FRESH_HIGHER_AUTH=1``) drops the stored block of
each `higher_results` doc whose kind is matric / diploma, IN MEMORY, just before its re-read — so the
fresh result stands. Nothing is saved until the re-read succeeds: a failed re-read is clobber-guarded
(`run_field_extraction_for_document`, no save), so the stored block survives it. Every other doc
type, and the STPM higher pages, keep TD-407 exactly as before.
"""
import os

from django.core.management.base import BaseCommand, CommandError

from apps.scholarship.family import DECIDED_STATUSES as DECIDED_STATUSES_FINAL
from apps.scholarship.management.commands.reread_academic_ocr import _acad_decided
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.reextract import add_preflight_argument, reextract_document, reread_preflight

# Bump this for a future re-extraction pass (e.g. after another parser change).
PASS_MARKER = 'reextract_2026_06'
#: The pass for a list-of-ids run (``--ids`` / ``REEXTRACT_IDS``): the semester-results re-read (Dec 2026).
#: It is a NEW key, so a row stamped by an older pass is picked again and one stamped here is not.
SEMESTER_PASS_MARKER = 'reextract_2026_12_semester'
#: A slip filed by the in-programme loop: a person reads it by hand and its evidence is locked.
IN_PROGRAMME = 'in_programme'
#: The higher-results kinds whose stored authenticity a forced pass replaces (M4b review SF7).
FRESH_AUTH_KINDS = ('matric', 'diploma')


def drop_higher_authenticity(doc) -> bool:
    """SF7: forget a Matriculation / Diploma higher-results doc's stored authenticity IN MEMORY (never
    saved here), so the re-read's own answer — `{}` included — replaces it. True when it dropped one."""
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    fields = vf.get('fields') if isinstance(vf.get('fields'), dict) else {}
    kind = (doc.results_kind or fields.get('results_kind_detected') or '').strip().lower()
    if doc.doc_type != 'higher_results' or kind not in FRESH_AUTH_KINDS or 'authenticity' not in vf:
        return False
    doc.vision_fields = {k: v for k, v in vf.items() if k != 'authenticity'}
    return True


def parse_ids(raw):
    """``--ids`` / ``REEXTRACT_IDS`` text -> a de-duplicated, ordered list of ints ('' -> [])."""
    try:
        got = [int(x) for x in str(raw).split(',') if x.strip()]
    except ValueError:
        raise CommandError('reextract: --ids takes comma-separated integers.')
    return list(dict.fromkeys(got))


#: Review r4 (Finding 6): a case in one of these statuses is decided even when its decision context is
#: empty. The final statuses (`family.DECIDED_STATUSES`: recommended, awarded, active, maintenance, closed,
#: rejected, withdrawn, expired) and, to be careful, 'interviewed' (the reviewer's full verdict is in,
#: awaiting QC).
DECIDED_STATUSES = DECIDED_STATUSES_FINAL | {'interviewed'}


def _decided_status(status) -> bool:
    return isinstance(status, str) and status in DECIDED_STATUSES


def _decided(doc) -> bool:
    """A decided case: a recorded decision context (``_acad_decided``) OR a decided status."""
    return _acad_decided(doc) or _decided_status(getattr(getattr(doc, 'application', None), 'status', None))


def decided_now(doc) -> bool:
    """Whether the document's case is decided in the database NOW: a recorded decision context or a decided
    status (a case can be decided while a job runs, so the write-time check reads fresh, not the row picked
    earlier). Shared with `reparse_epf_kept_text` (TD-EPF-1 Path B)."""
    row = (ScholarshipApplication.objects.filter(pk=doc.application_id)
           .values_list('ai_verdict_context', 'status').first())
    if row is None:
        return False
    ctx, status = row
    return (isinstance(ctx, dict) and bool(ctx)) or _decided_status(status)



def left_out(doc, include_decided=False) -> str:
    """The reason this row is not read, or '' when it is eligible. Superseded rows are not the current
    document; in-programme slips are hand-read and locked; decided cases (``_decided``: a decision
    context or a decided status) keep their evidence fingerprint (see ``_acad_decided``)."""
    if doc.superseded_at is not None:
        return 'superseded'
    if doc.request_code == IN_PROGRAMME:
        return IN_PROGRAMME
    if not include_decided and _decided(doc):
        return 'decided_record'
    return ''


def _on_pass_reason(doc, marker) -> str:
    """Why a row already stamped on this pass is not read again: it ERRORED on it, or it was read."""
    mark = (doc.vision_fields or {}).get(marker) if isinstance(doc.vision_fields, dict) else None
    return 'errored_on_this_pass' if mark == 'error' else 'already_on_this_pass'


def _select(qs, ids, unprocessed, include_decided, stop_at, marker=''):
    """``(counts by state, batch, [(id, reason)] left out)``. With ``ids``: exactly those, in order, each
    one classified. Without: a sweep in id order that stops once ``stop_at`` rows are chosen (None = scan all)."""
    counts, batch, skipped = {}, [], []
    if ids is not None:
        found = {d.pk: d for d in qs.filter(pk__in=ids)}
        for i in ids:
            doc = found.get(i)
            why = 'not_found_or_out_of_scope' if doc is None else (
                left_out(doc, include_decided) or ('fresh' if unprocessed(doc) else _on_pass_reason(doc, marker)))
            counts[why] = counts.get(why, 0) + 1
            if why == 'fresh':
                batch.append(doc)
            else:
                skipped.append((i, why))
        return counts, batch, skipped
    for doc in qs.iterator():
        why = left_out(doc, include_decided)
        if why:
            counts[why] = counts.get(why, 0) + 1
        elif unprocessed(doc):
            batch.append(doc)
        if stop_at is not None and len(batch) >= stop_at:
            break
    return counts, batch, skipped


def _read_one(doc, fresh_auth):
    """Re-read one document: ``(ok, summary before, summary after)``. Never raises."""
    before = _summary(doc)   # snapshot the prior read BEFORE we overwrite it
    stamps_before = (doc.vision_fields_run_at, doc.vision_run_at)
    ok = True
    try:
        if fresh_auth and drop_higher_authenticity(doc):
            before += ' auth=dropped'
        reextract_document(doc)
        doc.refresh_from_db()
        after = _summary(doc)
        # The clobber guard keeps a stored read (and skips the save) when the
        # re-run itself failed — no timestamp advances. Treat that as an ERROR
        # of THIS run (old data safely kept), not a completed re-extraction.
        if (doc.vision_fields_run_at, doc.vision_run_at) == stamps_before:
            ok = False
            after = f'STALE-KEPT [{after}] (re-run failed; stored read preserved)'
    except Exception as e:  # noqa: BLE001 — mark + report so a broken doc never wedges the pass
        ok = False
        after = f'ERROR {type(e).__name__}'   # class only: a message may quote document text
        doc.refresh_from_db()
    return ok, before, after


def _yn(value) -> str:
    return 'yes' if value else 'no'


def _summary(doc) -> str:
    """A compact digest of what a read holds, as PRESENCE flags only (``name=yes ic=no``): the job
    log must never carry a name, an IC, a date of birth or any other value read from a document."""
    vf = doc.vision_fields or {}
    f = vf.get('fields') or {}
    cap = _yn(vf.get('capture'))
    dt = doc.doc_type
    if dt == 'offer_letter':
        return f"ic={_yn(f.get('candidate_nric'))} name={_yn(f.get('candidate_name'))}"
    if dt == 'birth_certificate':
        return (f"child={_yn(f.get('bc_child_name'))} ic={_yn(f.get('bc_child_nric'))} "
                f"dob={_yn(f.get('bc_child_dob'))} mother={_yn(f.get('bc_mother_name'))}")
    if dt == 'results_slip':
        return f"name={_yn(f.get('slip_name') or f.get('name'))} cap={cap}"
    if dt == 'school_leaving_cert':
        auth = (vf.get('authenticity') or {}).get('status')
        mk = (vf.get('authenticity') or {}).get('markers') or {}
        return (f"name={_yn(f.get('name'))} kel={_yn(f.get('kelakuan'))} "
                f"auth={_yn(auth)} labels={_yn(mk.get('labels'))}")
    if dt in ('salary_slip', 'epf', 'str', 'water_bill', 'electricity_bill'):
        return f"name={_yn(f.get('name') or f.get('str_recipient'))} cap={cap}"
    return f"cap={cap}"


class Command(BaseCommand):
    help = 'Re-extract supporting documents in batches (default 20) with the current parsers.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=0,
                            help='Docs to process this run (default 20; with --ids, all those listed).')
        parser.add_argument('--doc-type', default='',
                            help='Restrict the pass to ONE doc type (e.g. school_leaving_cert) — a '
                                 'targeted, cheap re-extraction (calibration / a single-type rollout) '
                                 'instead of the whole supporting-doc corpus.')
        parser.add_argument('--pass-marker', default='',
                            help='Name this pass (default: PASS_MARKER). A NEW name makes docs '
                                 'eligible again without disturbing the standing pass — which is '
                                 'how a single-type re-read after a parser change is run.')
        parser.add_argument('--retry-errors', action='store_true',
                            help="Also re-attempt docs whose last run FAILED (marked 'error'). "
                                 "Default runs skip them so one broken doc can't wedge the pass.")
        parser.add_argument('--fresh-higher-authenticity', action='store_true',
                            help='M5 (M4b review SF7): a Matriculation / Diploma higher-results re-read '
                                 'REPLACES its stored authenticity with the fresh result ({} included), '
                                 'instead of TD-407 keeping it. Env door: REEXTRACT_FRESH_HIGHER_AUTH=1.')
        parser.add_argument('--ids', default=None,
                            help='Comma-separated document ids: work on exactly these (still subject to the '
                                 'left-out rules: superseded, in_programme, decided_record). Each id left '
                                 'out is reported with its reason. An empty list does nothing. Uses the '
                                 'pass SEMESTER_PASS_MARKER unless --pass-marker / REEXTRACT_PASS names '
                                 'one. Env door: REEXTRACT_IDS.')
        parser.add_argument('--include-decided', action='store_true',
                            help='Also re-read documents of decided applications: a recorded decision '
                                 'context, or a decided status (recommended, awarded, active, maintenance, '
                                 'closed, rejected, withdrawn, expired, interviewed). Default: skipped as '
                                 'decided_record; a new vision_fields key moves their evidence fingerprint.')
        parser.add_argument('--dry-run', action='store_true',
                            help='Count by state and list what would be read: no read, no AI call, no write.')
        add_preflight_argument(parser)

    def handle(self, *args, **opts):
        dry_run = bool(opts.get('dry_run'))
        if not dry_run:                                  # a dry run reads nothing, so needs no flags
            reread_preflight(self, opts)                 # TD-407: never re-read without the service's flags
        from apps.scholarship.views import SUPPORTING_NAME_CHECK_TYPES, TEXT_READ_DOC_TYPES
        # ``ic`` is deliberately OUTSIDE the default scope but reachable with an explicit
        # --doc-type. The original exclusion ("ic/parent_ic already store their read in
        # dedicated columns") was true when written and stopped being the whole truth once ICs
        # gained a GENUINENESS model, which lands in vision_fields like everything else — and
        # from 2026-07-29 that verdict decides whether an identity locks. Production carries 36
        # cards read before the model existed, which can never lock until they are scored.
        # Kept opt-in rather than folded into the default sweep because an IC read costs a
        # multimodal call per card and should be a deliberate act, not a side-effect of a
        # routine supporting-doc pass.
        types = sorted(SUPPORTING_NAME_CHECK_TYPES | TEXT_READ_DOC_TYPES)
        targeted_only = {'ic'}
        # ⚠ THE CRON ENDPOINT PASSES NO ARGUMENTS, so a flag alone can never be used in
        # production (TD-234). The env vars are the door: set them on the service, run the
        # job, then UNSET them — the same shape as PARTNER_EMAIL_RESET_KINDS.
        only = (opts.get('doc_type') or os.environ.get('REEXTRACT_DOC_TYPE') or '').strip()
        if only:
            if only not in set(types) | targeted_only:
                self.stderr.write(f"reextract: --doc-type '{only}' is not re-extractable "
                                  f"({', '.join(sorted(set(types) | targeted_only))}).")
                return
            types = [only]
        raw_ids = opts.get('ids')
        if raw_ids is None:
            raw_ids = os.environ.get('REEXTRACT_IDS', '').strip() or None
        ids = parse_ids(raw_ids) if raw_ids is not None else None
        # A list of ids is never capped by the default batch size (it would quietly drop listed ids).
        limit = max(1, opts['limit']) if opts.get('limit') else (None if ids is not None else 20)
        retry_errors = opts['retry_errors']
        include_decided = bool(opts.get('include_decided'))
        marker = (opts.get('pass_marker') or os.environ.get('REEXTRACT_PASS')
                  or (SEMESTER_PASS_MARKER if ids is not None else PASS_MARKER)).strip()
        fresh_auth = bool(opts.get('fresh_higher_authenticity')) or (
            os.environ.get('REEXTRACT_FRESH_HIGHER_AUTH', '').strip().lower() in ('1', 'true', 'yes'))
        from django.conf import settings
        if fresh_auth and not getattr(settings, 'DOC_GENUINENESS_CHECK_ENABLED', False):
            raise CommandError('reextract: --fresh-higher-authenticity needs DOC_GENUINENESS_CHECK_ENABLED '
                               '(with it off the re-read scores nothing, so dropping a score would lose it).')

        # Filter "not yet processed this pass" in Python — a JSON-key `.exclude()` mishandles
        # rows where the key (or the whole vision_fields) is absent (SQL NULL semantics).
        # Code-health S2 #5b: an errored doc is marked 'error' (not True) — the pass advances
        # past it (no wedge), but it stays visibly failed and a --retry-errors run picks it
        # back up, instead of being silently stuck on the weak read forever.
        def unprocessed(doc):
            mark = (doc.vision_fields or {}).get(marker)
            return not mark or (retry_errors and mark == 'error')

        qs = ApplicantDocument.objects.filter(doc_type__in=types).select_related('application').order_by('id')
        counts, batch, skipped_ids = _select(qs, ids, unprocessed, include_decided,
                                             None if dry_run else limit, marker)
        counts['fresh'] = len(batch)
        self.stdout.write(f'reextract: pass={marker} ' + ' '.join(f'{k}={counts[k]}' for k in sorted(counts)))
        for i, why in skipped_ids:
            self.stdout.write(f'reextract: id {i} left out: {why}')
        cut = 0
        if limit is not None:
            cut = len(batch) - limit if ids is not None and len(batch) > limit else 0
            # A list of ids cut by a smaller --limit is never silent. The cut counts the FRESH listed ids (the
            # ``fresh=`` count: listed, found and not left out above), never every listed id. Counts only.
            if cut:
                self.stdout.write(f'reextract: --limit {limit} left out {cut} of the {len(batch)} fresh ids '
                                  f'({len(ids)} listed; not read this run)')
            batch = batch[:limit]
        if dry_run:
            for doc in batch:
                self.stdout.write(f'reextract: DRY RUN would read doc{doc.id} {doc.doc_type}')
            self.stdout.write('reextract: DRY RUN: nothing read, no AI call, nothing written. '
                              f'would_read={len(batch)}')
            return
        if not batch:
            self.stdout.write('reextract: nothing left — every supporting doc is on the current pass.')
            return

        done = errors = 0
        for doc in batch:
            if not include_decided and decided_now(doc):    # decided since it was picked: leave it be
                self.stdout.write(f'reextract: doc{doc.id} left out: decided_record')
                continue
            ok, before, after = _read_one(doc, fresh_auth)
            # Mark the doc so the next run advances: True = re-extracted on this pass;
            # 'error' = attempted + failed (skipped by default, re-attempted with
            # --retry-errors). Never stamp a failure as done (#5b).
            vf = doc.vision_fields or {}
            vf[marker] = True if ok else 'error'
            doc.vision_fields = vf
            doc.save(update_fields=['vision_fields'])
            done += 1
            if not ok:
                errors += 1
            self.stdout.write(f'app#{doc.application_id} doc{doc.id} {doc.doc_type}: [{before}] -> [{after}]')

        remaining = sum(
            1 for d in ApplicantDocument.objects.filter(doc_type__in=types, superseded_at__isnull=True)
            .exclude(request_code=IN_PROGRAMME).select_related('application')
            if unprocessed(d) and (ids is None or d.pk in ids)
            and (include_decided or not _decided(d)))
        error_total = sum(
            1 for d in ApplicantDocument.objects.filter(doc_type__in=types).only('vision_fields', 'doc_type')
            if (d.vision_fields or {}).get(marker) == 'error')
        self.stdout.write(
            f'reextract: processed {done} ({errors} errors this run), {remaining} remaining, '
            f'{error_total} marked error total — re-attempt those with --retry-errors.'
            + (f' {cut} fresh ids left out by --limit.' if cut else ''))
