"""Request #88 (owner go, 11 Dec 2026) — which payment-voucher check a stored salary-slip upload fails.

A diagnostic for named documents only. Per document it runs each salary_doc voucher check on the OCR text ALREADY
STORED (`ocr_keep.kept_texts`) and prints TRUE/FALSE per check, so the voucher rule can be widened where a real
voucher falls short. The command makes no AI call, reads no Storage, re-reads nothing and writes nothing: it runs
in ONE transaction marked READ ONLY on PostgreSQL (transaction-scoped, safe through the Supabase pooler) and rolled
back.

Output is the document id, the checks as true/false and, when an excluding word fires, WHICH word from the rule's
own fixed list (a keyword, never document text). It never prints, logs or saves the text, a name, an IC number, a
date or an amount.

    python manage.py voucher_marker_check --doc 123 [--doc 456 ...]     # at most 10 documents
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.scholarship import ocr_keep
from apps.scholarship.genuineness import salary_doc as sd
from apps.scholarship.models import ApplicantDocument

MAX_DOCS = 10
#: Every word the excluding check can fire on: only one of these is ever printed.
_NOT_WORDS = frozenset(sd._norm_fold_upper_alnum(w)
                       for w in set(sd._VOUCHER_NOT + sd._VOUCHER_AID + sd._VOUCHER_NOT_WAGE))


def checks(text) -> dict:
    """{check name: bool} for the voucher rule on ``text``, plus the excluding keyword (or ''). #88 v2a: on a multi-page
    read the checks run on the page that decided (a later voucher page, else page 1); the outcome on every page."""
    verdict = sd.salary_genuineness(text)
    text = sd.deciding_page(text) or sd.first_page(text)
    tn = sd._norm_fold_upper_alnum(text)
    not_hit = sd._VOUCHER_NOT_RE.search(tn)
    word = sd._norm_fold_upper_alnum(not_hit.group(0)) if not_hit else ''
    m = sd.score_family(text)
    return {
        'title': bool(sd._VOUCHER_TITLE_RE.search(tn)),
        'payee': bool(sd._VOUCHER_PAYEE_RE.search(tn)),
        'wage_desc': bool(sd._VOUCHER_DESC.search(tn)),
        'month_year': bool(sd._VOUCHER_MONTH.search(tn)),
        'amount': bool(sd._VOUCHER_AMOUNT.search(tn)),
        'excluding_word': bool(not_hit),
        'voucher_rule': sd.voucher_markers(tn),
        'wage_heading': sd.voucher_wage_heading(text),
        # Review round 2: what decides whether the voucher branch is reached at all (counts and labels only).
        'declaration': sd.is_declaration_text(text),
        'mykad': m['mykad'],
        'wage_labels': m['wage'],
        'statutory_words': m['statutory_words'],
        'voucher_aid': m['voucher_aid'],
        'voucher_deduction': m['voucher_deduction'],
        'status': verdict['status'],
        'family': verdict['family'],
        'word': word if word in _NOT_WORDS else ('<unlisted>' if word else ''),
    }


class Command(BaseCommand):
    help = 'Read-only: which voucher check named stored salary-slip uploads fail (true/false only).'

    def add_arguments(self, parser):
        parser.add_argument('--doc', type=int, action='append', required=True, help='a document id (repeat)')

    def handle(self, *args, **opts):
        ids = sorted(set(opts['doc']))
        if len(ids) > MAX_DOCS:
            raise CommandError(f'at most {MAX_DOCS} documents')
        with transaction.atomic():
            if connection.vendor == 'postgresql':
                with connection.cursor() as cur:
                    cur.execute('SET TRANSACTION READ ONLY')
            types = dict(ApplicantDocument.objects.filter(id__in=ids).values_list('id', 'doc_type'))
            texts = ocr_keep.kept_texts([i for i in ids if types.get(i) == 'salary_slip'])
            for i in ids:
                if i not in types:
                    self.stdout.write(f'doc {i}: not found')
                elif types[i] != 'salary_slip':
                    self.stdout.write(f'doc {i}: not a salary_slip upload (skipped)')
                elif not (texts.get(i) or '').strip():
                    self.stdout.write(f'doc {i}: no stored text')
                else:
                    c = checks(texts[i])
                    word = c.pop('word')
                    line = ' '.join(f'{k}={c[k]}' for k in c)
                    self.stdout.write(f'doc {i}: {line}' + (f' excluding_word_is={word}' if word else ''))
            texts = None
            transaction.set_rollback(True)
