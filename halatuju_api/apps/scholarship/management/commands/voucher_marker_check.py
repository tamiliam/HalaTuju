"""Request #88 (owner go, 11 Dec 2026) — which payment-voucher check a stored salary-slip upload fails.

A diagnostic for named documents only. Per document it runs each salary_doc voucher check on the OCR text ALREADY
STORED (`ocr_keep.kept_texts`) and prints TRUE/FALSE per check, so the voucher rule can be widened where a real
voucher falls short. The command makes no AI call, reads no Storage, re-reads nothing and writes nothing: it runs
in ONE transaction marked READ ONLY on PostgreSQL (transaction-scoped, safe through the Supabase pooler) and rolled
back.

A multi-page read prints one line per page, each page checked on its own, and the page that decided (#88 n88a).

Output is the document id, the checks as true/false and, when an excluding word fires, WHICH word from the rule's
own fixed list (a keyword, never document text). It never prints, logs or saves the text, a name, an IC number, a
date or an amount.

    python manage.py voucher_marker_check --doc 123 [--doc 456 ...]     # at most 10 documents
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.scholarship import ocr_keep
from apps.scholarship.genuineness import (salary_doc as sd, salary_voucher as sv, salary_voucher_after as sva,
                                          salary_voucher_dates as svd)
from apps.scholarship.genuineness.results_doc import _norm_fold_upper_alnum
from apps.scholarship.models import ApplicantDocument

MAX_DOCS = 10
#: Every word the excluding check can fire on: only one of these is ever printed.
_NOT_WORDS = frozenset(_norm_fold_upper_alnum(w)
                       for w in set(sv._VOUCHER_NOT + sv._VOUCHER_AID + sv._VOUCHER_NOT_WAGE))


def checks(text) -> dict:
    """{check name: bool} for the voucher rule on ONE page's ``text``, plus the excluding keyword (or '')."""
    verdict = sd.salary_genuineness(text)
    tn = _norm_fold_upper_alnum(text)
    not_hit = sv._VOUCHER_NOT_RE.search(tn)
    word = _norm_fold_upper_alnum(not_hit.group(0)) if not_hit else ''
    m = sd.score_family(text)
    return {
        'title': bool(sv._VOUCHER_TITLE_RE.search(tn)),
        'payee': bool(sv._VOUCHER_PAYEE_RE.search(tn)),
        'wage_desc': sv._wage_described(text),
        'month_year': bool(sva._VOUCHER_MONTH.search(tn)) or any(True for _d in svd._date_first(svd._voucher_lines(text))),
        'amount': bool(sv._VOUCHER_AMOUNT.search(tn)),
        'excluding_word': bool(not_hit),
        'voucher_rule': sv.voucher_markers(text),
        'wage_month': svd.wage_line_month(text) is not None,
        'wage_heading': sv.voucher_wage_heading(text),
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
                    pages = texts[i].split(sd.PAGE_BREAK)
                    for n, page in enumerate(pages, 1):
                        c = checks(page)
                        word = c.pop('word')
                        line = ' '.join(f'{k}={c[k]}' for k in c)
                        at = f' page {n}' if len(pages) > 1 else ''
                        self.stdout.write(f'doc {i}{at}: {line}' + (f' excluding_word_is={word}' if word else ''))
                    if len(pages) > 1:
                        r = sd.salary_genuineness(texts[i])
                        self.stdout.write(f'doc {i}: pages={len(pages)} decided_by_page={r["markers"].get("page", 1)} '
                                          f'status={r["status"]} family={r["family"]}')
            texts = None
            transaction.set_rollback(True)
