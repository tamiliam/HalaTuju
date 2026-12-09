"""Request #88 Part 2, Rule 2 — re-chip the stored salary-slip uploads that salary_doc 1.4.0 reads as a payment
voucher (an informal payslip), from the OCR text ALREADY STORED. The command itself makes no AI call, reads no
Storage and re-reads nothing.

Selected: live (not superseded) `salary_slip` rows whose stored genuineness is `not_salary`. Per row, the 1.4.0
scorer (`salary_genuineness`, the fresh-read path: declaration check, MyKad reject, statutory rule, voucher rule)
runs on the stored OCR text (`ocr_keep.kept_texts`). Only Rule 1 moves a row: it is written only when the answer
is suspect/informal BY THE VOUCHER RULE, and only on an OPEN case. "Open" is the hourly sweep's own rule
(`services.read_retry.approval_unchecked_documents`: the case is not in `decline.CASE_CLOSED_STATES`); a voucher
on a closed case is counted on its own line and never written. A row already read by 1.4.0, a row with no stored
text and a row with no (parsable) model version are counted and never written.

What moves: ONLY `vision_fields['authenticity']` (the Type chip; the Name and IC chips are worked out from it when
served, so a wrong-type cap lifts). Everything else in `vision_fields` is kept. The command itself sends nothing
and re-runs no verdict. What FOLLOWS, as for any document change:
  * each moved document is an informal payslip that has never been asked its approval fields, so the hourly
    sweep (`reprocess_sweep`, `approval_unchecked_documents`) gives it ONE paid approval re-read (about 1 Vision
    + 2 Gemini calls); a test pins that the written row is selected;
  * the case's asks follow on its next open (`sync_resolution_items`), which can raise an ask and email the
    student. There is no pure ask planner, so the count reports the number of open cases touched as the UPPER
    BOUND for those knock-on ask emails.
Rule 4 (the date of a multi-month document) is not stored on the row, so there is nothing of it to re-apply here.

Modes (counts, application ids and document ids only: no names, NRIC, emails, amounts or document text):
    python manage.py rechip_salary_vouchers              # COUNT ONLY (read-only transaction, rolled back)
    python manage.py rechip_salary_vouchers --dry-run    # + one line per document (read-only, rolled back)
    python manage.py rechip_salary_vouchers --apply      # write open-case vouchers, one transaction, rows locked
Count and dry-run run in ONE transaction marked READ ONLY on PostgreSQL (transaction-scoped, never session-level:
safe through the Supabase pooler) and rolled back. Idempotent: a written row is no longer `not_salary`.
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.utils import timezone

from apps.scholarship import ocr_keep
from apps.scholarship.genuineness.salary_doc import MODEL_VERSION, salary_genuineness
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.services.decline import CASE_CLOSED_STATES
from apps.scholarship.vision.authenticity import _family_auth

NO_TEXT, UNKNOWN_MODEL = 'no stored text', 'unknown model'
ALREADY = f'already read by {MODEL_VERSION} (left as it is)'
COST_LINE = ('{n} documents on {m} open cases would move to informal; each then gets one paid approval re-read '
             'in the hourly sweep (about 1 Vision + 2 Gemini calls each)')


def _model_tuple(raw) -> tuple:
    try:
        return tuple(int(p) for p in str(raw or '').split('.')[:3])
    except ValueError:
        return ()


_FIXED_IN = _model_tuple(MODEL_VERSION)


def _auth(doc) -> dict:
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    a = vf.get('authenticity')
    return a if isinstance(a, dict) else {}


def in_scope(doc) -> bool:
    """A live salary-slip row stored `not_salary` (any model, the version is judged in `outcome`)."""
    return (doc.doc_type == 'salary_slip' and doc.superseded_at is None
            and _auth(doc).get('status') == 'not_salary')


def is_open(doc) -> bool:
    """The hourly approval sweep's own rule: the case is not in `CASE_CLOSED_STATES`."""
    return doc.application.status not in CASE_CLOSED_STATES


def outcome(doc, text):
    """(the new family label, the new stored authenticity or None). Only a voucher re-chip carries one."""
    version = _model_tuple(_auth(doc).get('model_version'))
    if not version:
        return UNKNOWN_MODEL, None
    if version >= _FIXED_IN:
        return ALREADY, None                            # already read by this model: nothing to do
    if not (text and text.strip()):
        return NO_TEXT, None
    sg = salary_genuineness(text)
    family = sg.get('family') or 'none'
    if (sg.get('status'), family) != ('suspect', 'informal') or not (sg.get('markers') or {}).get('voucher'):
        return f'not_salary -> {family}', None          # not Rule 1: counted, never written
    auth = _family_auth(sg)
    auth['rescored'] = {'by': 'rechip_salary_vouchers', 'basis': 'stored_ocr_text',
                        'from_model_version': _auth(doc).get('model_version'), 'at': timezone.now().isoformat()}
    return f'not_salary -> {family}', auth


def voucher_candidates():
    qs = ApplicantDocument.live(ApplicantDocument.objects.filter(
        doc_type='salary_slip', vision_fields__authenticity__status='not_salary'))
    docs = (qs.select_related('application')
            .only('id', 'doc_type', 'superseded_at', 'vision_fields', 'application_id', 'application__status')
            .order_by('id'))
    return [d for d in docs if in_scope(d)]


def survey():
    """Read-only: [(doc, label, auth, open)] for every candidate. Writes nothing."""
    docs = voucher_candidates()
    texts = ocr_keep.kept_texts([d.id for d in docs]) if docs else {}
    return [(doc, *outcome(doc, texts.get(doc.id)), is_open(doc)) for doc in docs]


def _write_rechips(ids):
    """Write every id in ONE transaction, each row re-fetched under a lock and re-judged (open case, in scope,
    still a voucher). Returns the count."""
    written = 0
    with transaction.atomic():
        texts = ocr_keep.kept_texts(ids)
        rows = (ApplicantDocument.objects.select_for_update(of=('self',)).select_related('application')
                .filter(pk__in=ids).order_by('id'))
        for doc in rows:
            if not (in_scope(doc) and is_open(doc)):
                continue
            _, auth = outcome(doc, texts.get(doc.id))
            if auth is None:
                continue
            doc.vision_fields = dict(doc.vision_fields, authenticity=auth)
            doc.save(update_fields=['vision_fields'])
            written += 1
    return written


def _read_only_survey():
    with transaction.atomic():
        if connection.vendor == 'postgresql':
            with connection.cursor() as cur:
                cur.execute('SET TRANSACTION READ ONLY')
        rows = survey()
        transaction.set_rollback(True)
    return rows


class Command(BaseCommand):
    help = ('Request #88 Part 2: re-chip stored not_salary salary slips that are payment vouchers (informal) '
            'from stored OCR text, on open cases only. Count only by default (read-only); --dry-run lists ids '
            '(read-only); --apply writes. The command itself makes no AI call, sends nothing and re-runs no '
            'verdict; each moved document then gets one paid approval re-read in the hourly sweep, and the '
            "case's asks follow on its next open.")

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true',
                          help='List each document id and application id with old -> new family (read-only).')
        mode.add_argument('--apply', action='store_true',
                          help='Write the open-case voucher re-chips in one transaction.')

    def handle(self, *args, **opts):
        rows = survey() if opts['apply'] else _read_only_survey()
        counts, rechip, closed, cases = Counter(), [], [], set()
        for doc, label, auth, open_case in rows:
            counts[label] += 1
            if auth is not None and open_case:
                rechip.append(doc.id)
                cases.add(doc.application_id)
            elif auth is not None:
                closed.append(doc.id)
            if opts['dry_run']:
                say = (' (re-chip)' if open_case else ' (closed case, never written)') if auth is not None \
                    else ' (left as it is)'
                self.stdout.write(f'  document {doc.id} (application {doc.application_id}): {label}{say}')
        mode = 'APPLY' if opts['apply'] else ('DRY-RUN' if opts['dry_run'] else 'COUNT ONLY')
        self.stdout.write(f'rechip_salary_vouchers: {mode}; model {MODEL_VERSION}; selected={len(rows)} '
                          f're-chip={len(rechip)}')
        for label, n in sorted(counts.items()):
            self.stdout.write(f'  {label}: {n}')
        self.stdout.write('  ' + COST_LINE.format(n=len(rechip), m=len(cases)))
        self.stdout.write(f'  open cases affected (upper bound for knock-on ask emails, on each case\'s next '
                          f'open): {len(cases)}')
        self.stdout.write(f'  vouchers on closed cases (never written): {len(closed)}')
        if opts['apply']:
            self.stdout.write(f'  written={_write_rechips(rechip) if rechip else 0}')
        else:
            self.stdout.write('  nothing written (read-only; --apply to write)')
