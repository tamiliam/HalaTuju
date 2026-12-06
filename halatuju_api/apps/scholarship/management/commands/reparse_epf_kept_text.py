"""TD-EPF-1 Path B: re-parse stored EPF statements from their KEPT OCR text with the current rules reader.

WHY. The EPF rules reader before 1.4.0 stored the member's IC in the employer box and lost the "000000000"
no-employer proof (TD-EPF-1). The reader is fixed (`doc_parse_epf.EPF_PARSER_VERSION` 1.4.0) but stored rows
still hold the old reads. Each read's OCR text is kept (`ocr_keep`), so the fix can be applied for free.

THE READ. The SAME code path a normal read runs (`vision.field_extraction.read_fields_offline`, which is
`_compute_field_read`: the labelled reader, the EPF contribution fallback, the parser stamp, the verdict, the
genuineness step), on the kept text, judged against the same names as `reextract_document`
(`reextract.supporting_read_context`). ZERO network or paid calls: the Storage fetch and the Gemini text read
are refused by the offline guard; Vision is never reached (the text is handed in). A doc whose normal read
would need one of them (e.g. a contribution table read 'unknown', which goes to Gemini; or a text the parser
does not recognise) is NOT read: it is counted as ``needs_paid``. So is a kept text that was cut at
`ocr_keep.MAX_CHARS` (it is not the text the reader saw).

THE WRITE. Only a deterministic read whose fields differ from the stored fields is written, through
`store_field_read` (the normal store: clobber guard, TD-407's kept genuineness score, ``vision_fields_run_at``).
The read replaces the keys a read owns (`READ_KEYS`); every other stored key (older pass markers and the
like) is kept. Each written row carries ``parser_version`` (the rules stamp, e.g. ``epf_parse <lane> 1.4.0``)
and the pass marker ``reparse_epf_2026_12``. Downstream facts (`epf_no_employer`, the EPF salary, the
occupation corroboration) are not stored: the engine reads them from ``vision_fields`` on demand, so the
write IS the engine update. No hand patch.

DECIDED CASES ARE NEVER TOUCHED: skipped at select time (`reextract_documents.left_out`: superseded rows,
in-programme slips, decided cases) and re-checked under a row lock at write time (`decided_now`). There is no
flag that includes them, so no stored verdict changes.

DRY RUN BY DEFAULT; ``--apply`` writes. CLOUD RUN JOB ONLY: refuses to start unless ``CLOUD_RUN_JOB`` is set
(never run against the live database from a laptop). OUTPUT BY CLASS ONLY: the document id, the employer
class (``ic_like``, ``nine_digit``, ``zeros``, ``blank``, ``other``), the no-employer check and whether the
salary figure changed. Never a digit of a stored value, a name or any text.

    python manage.py reparse_epf_kept_text                  # dry run, every EPF doc with kept text
    python manage.py reparse_epf_kept_text --ids 11,12      # dry run, those docs only
    python manage.py reparse_epf_kept_text --apply          # write (owner yes at run time only)
"""
import os
import re
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.scholarship import ocr_keep
from apps.scholarship.income_engine.salary_figures import _epf_monthly_salary, epf_no_employer
from apps.scholarship.management.commands.reextract_documents import decided_now, left_out, parse_ids
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.reextract import supporting_read_context
from apps.scholarship.vision.field_extraction import (
    _EX_KEPT, PaidCallRefused, read_fields_offline, store_field_read,
)

PASS_MARKER = 'reparse_epf_2026_12'
#: The ``vision_fields`` keys a read owns (`field_extraction._build_read_result`, the genuineness step, the
#: clobber guard's flag): a write replaces these. Every other stored key is kept.
READ_KEYS = frozenset({'fields', 'warnings', 'student_verdict', 'capture', 'error', 'service_error',
                       'stale_kept', 'authenticity'}) | frozenset(_EX_KEPT)

_ZEROS = '000000000'


def employer_class(fields) -> str:
    """The employer box as a CLASS only: ``zeros`` (the no-employer number), ``ic_like`` (12 digits),
    ``nine_digit``, ``blank`` or ``other``. Never the value."""
    raw = str((fields or {}).get('employer') or '').strip()
    if not raw:
        return 'blank'
    digits = re.sub(r'\D', '', raw)
    if digits == _ZEROS:
        return 'zeros'
    if len(digits) == 12:
        return 'ic_like'
    if len(digits) == 9 and len(digits) == len(re.sub(r'[\s:-]', '', raw)):
        return 'nine_digit'
    return 'other'


def _fields(vf) -> dict:
    f = vf.get('fields') if isinstance(vf, dict) else None
    return f if isinstance(f, dict) else {}


def _merged(prior, result) -> dict:
    """The row to store: the read's keys, every stored key a read does not own, and the pass marker."""
    prior = prior if isinstance(prior, dict) else {}
    kept = {k: v for k, v in prior.items() if k not in READ_KEYS and k != PASS_MARKER}
    return {**kept, **result, PASS_MARKER: True}


class Command(BaseCommand):
    help = ('TD-EPF-1 Path B: re-parse EPF statements from their kept OCR text with the current rules reader. '
            'Dry run unless --apply. Cloud Run job only. No network or paid call.')

    def add_arguments(self, parser):
        parser.add_argument('--ids', default=None,
                            help='Comma-separated document ids: only these (still subject to every skip rule).')
        parser.add_argument('--apply', action='store_true',
                            help='Write the changed rows. Without it nothing is written (owner yes at run time).')

    def handle(self, *args, **opts):
        if not os.environ.get('CLOUD_RUN_JOB'):
            raise CommandError('reparse_epf: refused, CLOUD_RUN_JOB is not set. This command runs only as a '
                               'Cloud Run job (release-decisions args override, docs/deployment.md), never '
                               'locally.')
        apply = bool(opts.get('apply'))
        ids = parse_ids(opts['ids']) if opts.get('ids') is not None else None

        qs = ApplicantDocument.objects.filter(doc_type='epf').select_related('application').order_by('id')
        if ids is not None:
            qs = qs.filter(pk__in=ids)
        with_text = ocr_keep.ids_with_kept_text(qs.values_list('id', flat=True))

        counts, transitions, flips, needs_paid = Counter(), Counter(), Counter(), Counter()
        for doc in list(qs):        # a few hundred rows; listed first so no cursor stays open across the writes
            if doc.pk not in with_text:
                counts['no_kept_text'] += 1
                continue
            why = left_out(doc)
            if why:
                counts['skipped_decided' if why == 'decided_record' else f'skipped_{why}'] += 1
                continue
            self._one(doc, apply, counts, transitions, flips, needs_paid)

        self._totals(apply, counts, transitions, flips, needs_paid)

    def _one(self, doc, apply, counts, transitions, flips, needs_paid):
        text = ocr_keep.kept_texts([doc.pk]).get(doc.pk) or ''
        if len(text) > ocr_keep.MAX_CHARS:          # cut when kept: not the text the reader saw
            needs_paid['text_cut'] += 1
            self.stdout.write(f'reparse_epf: doc{doc.pk} needs_paid (text_cut)')
            return
        prior = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
        try:
            result = read_fields_offline(doc, text=text, **supporting_read_context(doc))
        except PaidCallRefused as e:
            seam = str(e) if str(e) in ('gemini', 'storage') else 'other'
            needs_paid[seam] += 1
            self.stdout.write(f'reparse_epf: doc{doc.pk} needs_paid ({seam})')
            return
        except Exception as e:  # noqa: BLE001 — one broken doc never stops the pass; class name only
            counts['error'] += 1
            self.stdout.write(f'reparse_epf: doc{doc.pk} error {type(e).__name__}')
            return
        if result.get('error') or result.get('capture') != 'deterministic':
            needs_paid['not_deterministic'] += 1
            self.stdout.write(f'reparse_epf: doc{doc.pk} needs_paid (not_deterministic)')
            return

        old, new = _fields(prior), _fields(result)
        old_cls, new_cls = employer_class(old), employer_class(new)
        old_none, new_none = epf_no_employer(old), epf_no_employer(new)
        salary_changed = _epf_monthly_salary(old) != _epf_monthly_salary(new)
        was = str(prior.get('capture') or 'none')
        was = was if was in ('deterministic', 'mixed', 'ai', 'none') else 'other'
        line = (f'reparse_epf: doc{doc.pk} employer {old_cls} -> {new_cls} | no_employer {old_none} -> '
                f'{new_none} | salary_changed {"yes" if salary_changed else "no"} | was {was}')
        if new == old:
            counts['unchanged'] += 1
            self.stdout.write(line + ' | unchanged')
            return
        if not apply:
            self._count_change(old_cls, new_cls, old_none, new_none, transitions, flips)
            counts['would_write'] += 1
            self.stdout.write(line + ' | would_write')
            return
        outcome = self._write(doc, prior, result)
        if outcome == 'written':
            self._count_change(old_cls, new_cls, old_none, new_none, transitions, flips)
        counts['skipped_decided' if outcome == 'decided_at_write' else outcome] += 1
        self.stdout.write(line + f' | {outcome}')

    @staticmethod
    def _count_change(old_cls, new_cls, old_none, new_none, transitions, flips):
        transitions[f'{old_cls}->{new_cls}'] += 1
        if old_none != new_none:
            flips[f'{old_none}->{new_none}'] += 1

    @staticmethod
    def _write(doc, prior, result) -> str:
        """Write one row under a row lock: refused when its case was decided since it was picked, or when its
        stored read changed since this run read it (another read landed: leave it be)."""
        with transaction.atomic():
            row = ApplicantDocument.objects.select_for_update().get(pk=doc.pk)
            if decided_now(row):
                return 'decided_at_write'
            current = row.vision_fields if isinstance(row.vision_fields, dict) else {}
            if current != prior:
                return 'changed_since_read'
            store_field_read(row, _merged(current, result))
        return 'written'

    def _totals(self, apply, counts, transitions, flips, needs_paid):
        w = self.stdout.write
        w(f'reparse_epf: {"APPLY" if apply else "DRY RUN (nothing written; --apply to write)"}')
        for k in sorted(set(counts) - {'skipped_decided'}):
            w(f'reparse_epf: {k}={counts[k]}')
        for k in sorted(transitions):
            w(f'reparse_epf: employer {k}: {transitions[k]}')
        w(f"reparse_epf: no_employer flips False->True: {flips['False->True']}, "
          f"True->False: {flips['True->False']}")
        w(f'reparse_epf: needs_paid={sum(needs_paid.values())} '
          + ' '.join(f'{k}={needs_paid[k]}' for k in sorted(needs_paid)))
        w(f"reparse_epf: skipped_decided={counts['skipped_decided']}")
        w('reparse_epf: stored verdicts changed: 0 (decided cases skipped)')
