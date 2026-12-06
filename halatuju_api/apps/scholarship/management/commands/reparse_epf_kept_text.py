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
`ocr_keep.MAX_CHARS` (it is not the text the reader saw), and a row whose stored read is ``mixed`` (Gemini
filled its contribution figures: a rules read would drop them; it keeps its old employer box and is
reported on its own line).

THE WRITE. Only a deterministic read stamped with the CURRENT `EPF_PARSER_VERSION` (else ``unstamped``) whose
fields differ from the stored fields is written, through `store_field_read` (the normal store: clobber guard,
TD-407's kept genuineness score, ``vision_fields_run_at``). Like the normal store, the read REPLACES the
stored record: read-retry state (``service_retry_until``, ``approval_reread_at``) and any other left-over key
is dropped; only the pass markers and ``sample_check_version`` (`_KEPT_KEYS`) are carried. A stored SAMPLE
flag (`sample_stamp.is_sample_flagged`) keeps its stored genuineness block: a text-only score never clears
it. Each written row carries ``parser_version`` (e.g. ``epf_parse <lane> 1.4.0``) and the pass marker
``reparse_epf_2026_12``. Downstream facts (`epf_no_employer`, the EPF salary, the occupation corroboration)
are not stored: the engine reads them from ``vision_fields`` on demand, so the write IS the engine update.
A write rebuilds ``student_verdict`` and ``authenticity``: each row prints both transitions, and the totals
count them.

DECIDED CASES ARE NEVER TOUCHED: skipped at select time (`reextract_documents.left_out`: superseded rows,
in-programme slips, decided cases) and re-checked at write time under row locks on the application and the
document (`decided_now`, ``superseded_at``). There is no flag that includes them.

DRY RUN BY DEFAULT; ``--apply`` writes. CLOUD RUN JOB ONLY: refuses to start unless ``CLOUD_RUN_JOB`` is set
(never run against the live database from a laptop). OUTPUT BY CLASS ONLY: the document id, the employer
class (``ic_like``, ``nine_digit``, ``zeros``, ``blank``, ``other``), the no-employer check, whether the
salary figure changed, the verdict and genuineness words (fixed lists), and the on/off state of the two
switches the read depends on. Never a digit of a stored value, a name or any text; an error prints its
class name only.

    python manage.py reparse_epf_kept_text                  # dry run, every EPF doc with kept text
    python manage.py reparse_epf_kept_text --ids 11,12      # dry run, those docs only
    python manage.py reparse_epf_kept_text --apply          # write (owner yes at run time only)
"""
import os
import re
from collections import Counter

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.scholarship import ocr_keep
from apps.scholarship.doc_parse_epf import EPF_PARSER_VERSION, RELAXED_SWITCH, _relaxed_on
from apps.scholarship.genuineness.bands import canonical_status, stored_authenticity
from apps.scholarship.genuineness.sample_stamp import is_sample_flagged
from apps.scholarship.income_engine.salary_figures import _epf_monthly_salary, epf_no_employer
from apps.scholarship.management.commands.reextract_documents import decided_now, left_out, parse_ids
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.reextract import supporting_read_context
from apps.scholarship.vision.field_extraction import PaidCallRefused, read_fields_offline, store_field_read

PASS_MARKER = 'reparse_epf_2026_12'
GENUINENESS_SWITCH = 'DOC_GENUINENESS_CHECK_ENABLED'
#: Stored keys a read does not make but this write carries: the pass markers (``reextract_2026_06``,
#: ``reextract_offers_2026_07b``, ...) and the sample check's stamp. Everything else a normal store would
#: drop (it replaces the whole record) is dropped too, read-retry state included.
_PASS_MARKER_RE = re.compile(r'^(?:reextract|reparse)_\w*20\d{2}_\d{2}\w*$')
_KEPT_KEYS = frozenset({'sample_check_version'})

#: The fixed word lists the output may print (anything else prints as ``other``).
VERDICT_WORDS = frozenset({'ok', 'name_mismatch', 'address_mismatch', 'incomplete', 'wrong_doc', 'unreadable',
                           'review_manually'})
AUTH_WORDS = frozenset({'genuine', 'suspect', 'not_epf'})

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


def verdict_word(vf) -> str:
    v = vf.get('student_verdict') if isinstance(vf, dict) else None
    if not v:
        return 'none'
    return v if isinstance(v, str) and v in VERDICT_WORDS else 'other'


def auth_word(auth) -> str:
    s = canonical_status((auth or {}).get('status'), 'epf') if isinstance(auth, dict) else ''
    if not s:
        return 'none'
    return s if s in AUTH_WORDS else 'other'


def _fields(vf) -> dict:
    f = vf.get('fields') if isinstance(vf, dict) else None
    return f if isinstance(f, dict) else {}


def _kept(k) -> bool:
    return k in _KEPT_KEYS or bool(_PASS_MARKER_RE.match(k))


def _merged(prior, result) -> dict:
    """The record to store: the read, the carried keys (`_kept`) and this pass's marker."""
    prior = prior if isinstance(prior, dict) else {}
    carried = {k: v for k, v in prior.items() if isinstance(k, str) and _kept(k) and k != PASS_MARKER}
    return {**carried, **result, PASS_MARKER: True}


def _on(flag) -> str:
    return 'on' if flag else 'off'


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

        self.counts, self.needs_paid = Counter(), Counter()
        self.employer, self.flips, self.verdicts, self.auths = Counter(), Counter(), Counter(), Counter()
        for doc in list(qs):        # a few hundred rows; listed first so no cursor stays open across the writes
            if doc.pk not in with_text:
                self.counts['no_kept_text'] += 1
                continue
            why = left_out(doc)
            if why:
                self.counts['skipped_decided' if why == 'decided_record' else f'skipped_{why}'] += 1
                continue
            self._one(doc, apply)

        self._totals(apply)

    def _paid(self, doc, why):
        self.needs_paid[why] += 1
        self.stdout.write(f'reparse_epf: doc{doc.pk} needs_paid ({why})')

    def _error(self, doc, e):
        self.counts['error'] += 1
        self.stdout.write(f'reparse_epf: doc{doc.pk} error {type(e).__name__}')

    def _one(self, doc, apply):
        prior = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
        if prior.get('capture') == 'mixed':        # Gemini filled the contribution figures: not ours to redo
            return self._paid(doc, 'mixed_capture')
        text = ocr_keep.kept_texts([doc.pk]).get(doc.pk) or ''
        if len(text) > ocr_keep.MAX_CHARS:          # cut when kept: not the text the reader saw
            return self._paid(doc, 'text_cut')
        try:
            result = read_fields_offline(doc, text=text, **supporting_read_context(doc))
        except PaidCallRefused as e:
            return self._paid(doc, str(e) if str(e) in ('gemini', 'storage') else 'other')
        except Exception as e:  # noqa: BLE001 — one broken doc never stops the pass; class name only
            return self._error(doc, e)
        if result.get('error') or result.get('capture') != 'deterministic':
            return self._paid(doc, 'not_deterministic')
        if not str(result.get('parser_version') or '').endswith(f' {EPF_PARSER_VERSION}'):
            self.counts['unstamped'] += 1
            self.stdout.write(f'reparse_epf: doc{doc.pk} unstamped')
            return None
        prior_auth = stored_authenticity(prior)
        if prior_auth and is_sample_flagged(doc):  # H9: a stored sample flag is never cleared by a text read
            result['authenticity'] = dict(prior_auth)

        old, new = _fields(prior), _fields(result)
        fresh_auth = result.get('authenticity')
        new_auth = fresh_auth if isinstance(fresh_auth, dict) else prior_auth     # the store keeps it (TD-407)
        change = {
            'employer': f'{employer_class(old)}->{employer_class(new)}',
            'no_employer': f'{epf_no_employer(old)}->{epf_no_employer(new)}',
            'verdict': f'{verdict_word(prior)}->{verdict_word(result)}',
            'auth': f'{auth_word(prior_auth)}->{auth_word(new_auth)}',
        }
        salary_changed = _epf_monthly_salary(old) != _epf_monthly_salary(new)
        was = str(prior.get('capture') or 'none')
        was = was if was in ('deterministic', 'ai', 'none') else 'other'
        line = (f'reparse_epf: doc{doc.pk} employer {change["employer"]} | no_employer {change["no_employer"]} '
                f'| salary_changed {"yes" if salary_changed else "no"} | verdict {change["verdict"]} '
                f'| auth {change["auth"]} | was {was}')
        if new == old:
            self.counts['unchanged'] += 1
            self.stdout.write(line + ' | unchanged')
            return None
        if not apply:
            self._count_change(change)
            self.counts['would_write'] += 1
            self.stdout.write(line + ' | would_write')
            return None
        try:
            outcome = self._write(doc, prior, result)
        except Exception as e:  # noqa: BLE001 — one failed write never stops the pass; class name only
            return self._error(doc, e)
        if outcome == 'written':
            self._count_change(change)
        self.counts['skipped_decided' if outcome == 'decided_at_write' else outcome] += 1
        self.stdout.write(line + f' | {outcome}')
        return None

    def _count_change(self, change):
        self.employer[change['employer']] += 1
        a, b = change['no_employer'].split('->')
        if a != b:
            self.flips[change['no_employer']] += 1
        self.verdicts[change['verdict']] += 1
        self.auths[change['auth']] += 1

    @staticmethod
    def _write(doc, prior, result) -> str:
        """Write one row under row locks (the application, then the document): refused when its case was
        decided since it was picked, when it was superseded since, or when its stored read changed since this
        run read it (another read landed: leave it be)."""
        with transaction.atomic():
            ScholarshipApplication.objects.select_for_update().filter(pk=doc.application_id).first()
            row = ApplicantDocument.objects.select_for_update().get(pk=doc.pk)
            if decided_now(row):
                return 'decided_at_write'
            if row.superseded_at is not None:
                return 'superseded_at_write'
            current = row.vision_fields if isinstance(row.vision_fields, dict) else {}
            if current != prior:
                return 'changed_since_read'
            store_field_read(row, _merged(current, result))
        return 'written'

    def _totals(self, apply):
        w = self.stdout.write
        w(f'reparse_epf: {"APPLY" if apply else "DRY RUN (nothing written; --apply to write)"}')
        w(f'reparse_epf: switches {RELAXED_SWITCH}={_on(_relaxed_on())} '
          f'{GENUINENESS_SWITCH}={_on(getattr(settings, GENUINENESS_SWITCH, False))}')
        for k in sorted(set(self.counts) - {'skipped_decided'}):
            w(f'reparse_epf: {k}={self.counts[k]}')
        for label, c in (('employer', self.employer), ('verdict', self.verdicts), ('auth', self.auths)):
            for k in sorted(c):
                w(f'reparse_epf: {label} {k}: {c[k]}')
        w(f"reparse_epf: no_employer flips False->True: {self.flips['False->True']}, "
          f"True->False: {self.flips['True->False']}")
        changed = sum(n for k, n in self.verdicts.items() if k.split('->')[0] != k.split('->')[1])
        w(f'reparse_epf: student verdicts changed: {changed} '
          f'({"written" if apply else "would be written"}; decided cases skipped)')
        w(f'reparse_epf: needs_paid={sum(self.needs_paid.values())} '
          + ' '.join(f'{k}={self.needs_paid[k]}' for k in sorted(self.needs_paid)))
        w(f"reparse_epf: needs_paid mixed-capture: {self.needs_paid['mixed_capture']} "
          '(still hold the old employer box)')
        w(f"reparse_epf: skipped_decided={self.counts['skipped_decided']}")
