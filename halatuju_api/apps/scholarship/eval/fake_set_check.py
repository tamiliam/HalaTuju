"""Run the FREE rule checks over the fake set (TD-FAKE-SET, waves 1-2) and print PASS / FAIL per file.

Reads ``fixtures/fake_set/manifest.json`` (made by `make_fake_set`). For every file it runs the free checks that
apply to its document type - the real functions in `apps.scholarship`, nothing re-implemented: the PDF text gate
(`pdf_pages.pdf_text_layer`, `first_page_drawn`), the SPM slip parser and its under-read guards
(`academic_engine.parse_spm_slip`), the EPF / TNB / STR label parsers (`doc_parse`, `doc_parse_tnb`,
`str_application_page`), the offer reader (`offer_parse.diagnose`) with the IC guards (`offer_ic`), and the
signature scores (`genuineness`). A check "reads" a file (True) or refuses / flags it (False).

Per file the manifest holds ``expected``: what each check did when the set was recorded (``--record``).
 * clean copy: a check that already refuses it is listed in ``clean_not_read`` (that check proves nothing
   for the type; e.g. a check that needs a field the invented layout does not carry).
 * edited copy: CAUGHT when some check that reads the clean copy refuses it; else MISSED - a finding, written
   down in the manifest as expected "missed". No live check is changed to catch a miss.
PASS = the file behaves as recorded (clean copy read by the checks that read it; a recorded catch still caught;
a recorded miss still missed). FAIL = anything moved - a live change made a check weaker or stronger, or a fixture
changed. No Gemini, no Vision, no network, no paid call. (The paid run, eval_genuineness_38, needs the owner's yes
and is not wired in here.)

Run (from halatuju_api):  python -m apps.scholarship.eval.fake_set_check [--record] [--fast]
"""
import json
import os
import sys
from pathlib import Path

FAKE_DIR = Path(__file__).resolve().parent / 'fixtures' / 'fake_set'
_PASSING = ('genuine', 'suspect')    # a signature band that still reads the page as the type (not 'not_type')


def _slip_word_boxes(data):
    """Word dicts (text, cx, cy, h) for the slip parser, from the PDF's own text runs and places."""
    from pypdf import PdfReader
    import io
    out = []

    def visit(text, cm, tm, font, size):
        x, y = tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5]
        for tok in text.split():
            at = text.index(tok)
            out.append({'text': tok, 'cx': x + (at + len(tok) / 2) * size * 0.5, 'cy': 842 - y, 'h': size})

    PdfReader(io.BytesIO(data)).pages[0].extract_text(visitor_text=visit)
    return out


def _sig(doc_type, band=_PASSING):
    def run(data, text):
        from apps.scholarship.genuineness.results_doc import signature_genuineness
        return signature_genuineness(text, doc_type=doc_type)['status'] in band
    return run


def _gate(data, text):
    from apps.scholarship import pdf_pages
    return bool(pdf_pages.first_page_drawn(data)) and bool(text.strip())


def _spm(data, text):
    from apps.scholarship.academic_engine import parse_spm_slip
    return parse_spm_slip(_slip_word_boxes(data)) is not None


def _label(doc_type):
    def run(data, text):
        from apps.scholarship.doc_parse import parse_by_labels
        return parse_by_labels(doc_type, text) is not None
    return run


def _epf(data, text):
    """The statement parses AND its contribution table reads whole (shares make each total; no 'unknown')."""
    from apps.scholarship.doc_parse import parse_by_labels
    out = parse_by_labels('epf', text)
    return bool(out) and out.get('contribution_status') in ('has', 'zero')


def _tnb(data, text):
    from apps.scholarship.doc_parse_tnb import parse_tnb_photo
    return parse_tnb_photo(text) is not None


def _offer(data, text):
    from apps.scholarship.offer_parse import diagnose
    return diagnose(text, text)['locked'] is not None


def _plain_ic(text, value_re):
    import re
    from apps.scholarship.offer_ic import plausible_ic
    m = re.search(value_re, text)
    return bool(m) and plausible_ic(m.group(1))


def _ic_spm(data, text):
    return _plain_ic(text, r'(\d{6}-\d{2}-\d{4})')


def _ic_offer(data, text):
    return _plain_ic(text, r'\((\d{12})\)')


def _str_source(data, text):
    from apps.scholarship.doc_parse import parse_by_labels
    out = parse_by_labels('str', text)
    return bool(out) and out.get('source_type') not in ('unknown', None)


def _bc(data, text):
    """The BC parses AND the child's own IC is confirmed by the printed date of birth (else it is left blank)."""
    from apps.scholarship.doc_parse import parse_by_labels
    out = parse_by_labels('birth_certificate', text)
    return bool(out) and bool(out.get('bc_child_nric'))


def _ic_bc(data, text):
    from apps.scholarship.doc_parse import parse_by_labels
    from apps.scholarship.offer_ic import plausible_ic
    out = parse_by_labels('birth_certificate', text) or {}
    ics = [out.get(k) for k in ('bc_child_nric', 'bc_father_nric', 'bc_mother_nric')]
    return all(ics) and all(plausible_ic(i) for i in ics)


def _leaver(data, text):
    from apps.scholarship.doc_parse import parse_by_labels
    return parse_by_labels('school_leaving_cert', text) is not None


def _ic_leaver(data, text):
    from apps.scholarship.doc_parse import parse_by_labels
    from apps.scholarship.offer_ic import plausible_ic
    out = parse_by_labels('school_leaving_cert', text) or {}
    return plausible_ic(out.get('nric'))


def _leaver_sig(data, text):
    from apps.scholarship.genuineness.school_leaving_doc import school_leaving_genuineness
    return school_leaving_genuineness(text)['status'] in _PASSING


def _water(data, text):
    """The bill parses AND has a name, an address and a bill date (the three the officer chip relies on)."""
    from apps.scholarship.doc_parse import parse_by_labels
    out = parse_by_labels('water_bill', text)
    return bool(out) and all(out.get(k) for k in ('name', 'address', 'bill_date'))


def _water_sig(data, text):
    from apps.scholarship.genuineness.water_doc import water_genuineness
    return water_genuineness(text)['status'] in _PASSING


def _checks(doc_type):
    gate = [('pdf_text_gate', _gate)]
    return gate + {
        'spm_slip': [('spm_slip_parse', _spm), ('slip_signatures', _sig('results_slip')), ('ic_place_code', _ic_spm)],
        'epf_statement': [('epf_parse', _epf), ('epf_signatures', _sig('epf'))],
        'tnb_bill': [('tnb_photo_parse', _tnb), ('tnb_label_parse', _label('electricity_bill'))],
        'offer_letter': [('offer_diagnose', _offer), ('offer_signatures', _sig('offer_letter')),
                         ('ic_place_code', _ic_offer)],
        'birth_certificate': [('bc_parse', _bc), ('bc_signatures', _sig('birth_certificate')),
                              ('ic_place_code', _ic_bc)],
        'school_leaving_cert': [('leaver_parse', _leaver), ('leaver_signatures', _leaver_sig),
                                ('ic_place_code', _ic_leaver)],
        'water_bill': [('water_parse', _water), ('water_signatures', _water_sig)],
        'str_page': [('str_parse', _str_source), ('str_signatures', _sig('str'))],
    }[doc_type]


def _plain_text(data):
    """Page 1's text as pypdf extracts it - what `pdf_text_layer` returns for these plain files (checked equal on
    every fixture), without starting the pdfium child that the live gate asks (3-5 s a file)."""
    import io
    from pypdf import PdfReader
    return (PdfReader(io.BytesIO(data)).pages[0].extract_text() or '').strip()


def run_file(entry, directory=FAKE_DIR, live_gate=True):
    """``{check name: True (read) / False (refused or flagged)}`` for one manifest entry. A check that raises
    is a refusal (False), never a crash. ``live_gate=False`` swaps the pdfium-backed text gate for pypdf's own text
    (the fast path the pytest uses for the edited files; the clean files still run the live gate there)."""
    from apps.scholarship import pdf_pages
    data = (directory / entry['pdf']).read_bytes()
    text = pdf_pages.pdf_text_layer(data) if live_gate else _plain_text(data)
    out = {}
    for name, fn in _checks(entry['doc_type']):
        if name == 'pdf_text_gate' and not live_gate:
            out[name] = bool(text.strip())
            continue
        try:
            out[name] = bool(fn(data, text))
        except Exception:
            out[name] = False
    return out


def _outcome(entry, results, parent_results):
    if entry['clean_parent'] is None:
        return 'clean', sorted(k for k, v in results.items() if not v)
    broken = sorted(k for k, v in results.items() if not v and parent_results.get(k))
    return ('caught' if broken else 'missed'), broken


def write_expected(directory=FAKE_DIR):
    """Write ``expected`` into the manifest: per-check results, the outcome, and (clean copies) clean_not_read."""
    path = directory / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    fresh = {e['id']: run_file(e, directory) for e in manifest['files']}
    for e in manifest['files']:
        parent = fresh.get(e['clean_parent'], {})
        outcome, names = _outcome(e, fresh[e['id']], parent)
        e['expected'] = {'checks': fresh[e['id']], 'outcome': outcome,
                         ('clean_not_read' if outcome == 'clean' else 'caught_by'): names}
    path.write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8')


def run_all(directory=FAKE_DIR, live_gate=True):
    """Compare a fresh run with the manifest. Returns (rows, counts); a row is (id, 'PASS'/'FAIL', outcome, detail)."""
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    fresh = {e['id']: run_file(e, directory, live_gate) for e in manifest['files']}
    rows, counts = [], {'caught': 0, 'missed': 0, 'clean': 0, 'clean_not_read': 0}
    for e in manifest['files']:
        want = e['expected']
        got = fresh[e['id']]
        outcome, names = _outcome(e, got, fresh.get(e['clean_parent'], {}))
        ok = got == want['checks'] and outcome == want['outcome']
        counts[outcome] += 1
        if outcome == 'clean':
            counts['clean_not_read'] += len(names)
        detail = f"clean not read by: {', '.join(names)}" if outcome == 'clean' and names else \
            (f"caught by: {', '.join(names)}" if names else '')
        rows.append((e['id'], 'PASS' if ok else 'FAIL', outcome, detail))
    return rows, counts


def main(live_gate=True):
    rows, counts = run_all(live_gate=live_gate)
    for fid, verdict, outcome, detail in rows:
        print(f'{verdict}  {fid:36s} {outcome:7s} {detail}')
    print(f"caught {counts['caught']} / missed {counts['missed']} / clean files {counts['clean']} "
          f"(checks that do not read a clean copy: {counts['clean_not_read']})")
    return 1 if any(r[1] == 'FAIL' for r in rows) else 0


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'halatuju.settings.development')
    import django
    django.setup()
    if '--record' in sys.argv:
        write_expected()
    sys.exit(main('--fast' not in sys.argv))
