"""Request #88 Part 2, Rule 2 — re-chip the stored salary-slip uploads that salary_doc 1.4.0 reads as a payment
voucher (an informal payslip), from the OCR text ALREADY STORED. No AI call, no Storage access, no re-read.

Selected: live (not superseded) `salary_slip` rows whose stored genuineness is `not_salary` from a model OLDER
than 1.4.0. Per row, the 1.4.0 scorer (`salary_genuineness`, the fresh-read path: declaration check, MyKad reject,
statutory rule, voucher rule) runs on the stored OCR text (`ocr_keep.kept_texts`). Only Rule 1 moves a row: it is
written only when the answer is suspect/informal BY THE VOUCHER RULE. Any other answer is counted and left alone.
Rows with no stored text, or no (parsable) model version, are counted and never written.

What moves: ONLY `vision_fields['authenticity']` (the Type chip; the Name and IC chips are worked out from it when
served, so a wrong-type cap lifts). Everything else in `vision_fields` is kept. It does NOT run the verdict,
re-score anything else, sync asks or send email. Rule 4 (the date of a multi-month document) is not stored on
the row, so there is nothing of it to re-apply here.

Modes (no personal data in any of them: no names, NRIC, amounts or document text):
    python manage.py rechip_salary_vouchers              # COUNT ONLY: counts by old -> new family
    python manage.py rechip_salary_vouchers --dry-run    # + one line per document: id, old -> new family
    python manage.py rechip_salary_vouchers --apply      # write, in one transaction, rows re-checked under lock
Idempotent: a written row is no longer `not_salary`, so a second run selects nothing.
"""
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.scholarship import ocr_keep
from apps.scholarship.genuineness.salary_doc import MODEL_VERSION, salary_genuineness
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.vision.authenticity import _family_auth

NO_TEXT, UNKNOWN_MODEL = 'no stored text', 'unknown model'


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


def outcome(doc, text):
    """(the new family label, the new stored authenticity or None). Only a voucher re-chip carries one."""
    version = _model_tuple(_auth(doc).get('model_version'))
    if not version:
        return UNKNOWN_MODEL, None
    if version >= _FIXED_IN:
        return 'not_salary', None                       # already read by this model: nothing to do
    if not (text and text.strip()):
        return NO_TEXT, None
    sg = salary_genuineness(text)
    family = sg.get('family') or 'none'
    if (sg.get('status'), family) != ('suspect', 'informal') or not (sg.get('markers') or {}).get('voucher'):
        return family, None                             # not Rule 1: counted, never written
    auth = _family_auth(sg)
    auth['rescored'] = {'by': 'rechip_salary_vouchers', 'basis': 'stored_ocr_text',
                        'from_model_version': _auth(doc).get('model_version'), 'at': timezone.now().isoformat()}
    return family, auth


def voucher_candidates():
    qs = ApplicantDocument.live(ApplicantDocument.objects.filter(
        doc_type='salary_slip', vision_fields__authenticity__status='not_salary'))
    docs = qs.only('id', 'doc_type', 'superseded_at', 'vision_fields').order_by('id')
    return [d for d in docs if in_scope(d)]


def _write_rechips(ids):
    """Write every id in ONE transaction, each row re-fetched under a lock and re-judged. Returns the count."""
    written = 0
    with transaction.atomic():
        texts = ocr_keep.kept_texts(ids)
        for doc in ApplicantDocument.objects.select_for_update().filter(pk__in=ids).order_by('id'):
            if not in_scope(doc):
                continue
            _, auth = outcome(doc, texts.get(doc.id))
            if auth is None:
                continue
            doc.vision_fields = dict(doc.vision_fields, authenticity=auth)
            doc.save(update_fields=['vision_fields'])
            written += 1
    return written


class Command(BaseCommand):
    help = ('Request #88 Part 2: re-chip stored not_salary salary slips that are payment vouchers (informal) '
            'from stored OCR text. Count only by default; --dry-run lists ids; --apply writes. No AI call.')

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument('--dry-run', action='store_true', help='List each document id with old -> new family.')
        mode.add_argument('--apply', action='store_true', help='Write the voucher re-chips in one transaction.')

    def handle(self, *args, **opts):
        docs = voucher_candidates()
        texts = ocr_keep.kept_texts([d.id for d in docs]) if docs else {}
        counts, rechip = Counter(), []
        for doc in docs:
            family, auth = outcome(doc, texts.get(doc.id))
            counts[family] += 1
            if auth is not None:
                rechip.append(doc.id)
            if opts['dry_run']:
                say = ' (re-chip)' if auth is not None else ' (left as it is)'
                self.stdout.write(f'  document {doc.id}: not_salary -> {family}{say}')
        mode = 'APPLY' if opts['apply'] else ('DRY-RUN' if opts['dry_run'] else 'COUNT ONLY')
        self.stdout.write(f'rechip_salary_vouchers: {mode}; model {MODEL_VERSION}; selected={len(docs)} '
                          f're-chip={len(rechip)}')
        for family, n in sorted(counts.items()):
            self.stdout.write(f'  not_salary -> {family}: {n}')
        if opts['apply']:
            self.stdout.write(f'  written={_write_rechips(rechip) if rechip else 0}')
        else:
            self.stdout.write('  nothing written (--apply to write)')
