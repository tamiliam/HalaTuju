"""Today's FREE offer readers replayed on the cached OCR text (offer exact-read S2, 2026-11-01).

A HAND-RUN measurement, never a test: it reads the gitignored offer corpus (README.md) and writes
one gitignored cache per letter, `snapshots/<key>.replay.json`. It makes NO paid call — no Vision,
no Gemini — and writes nothing anywhere else. It prints keys, field names and counts, never a value.
Committed tests: `tests/test_offer_replay.py` (synthetic twins).

THE TEXT production would feed the readers (`vision.ocr_document_full`): a digital PDF's text layer
(all pages — the cache `<key>.ocr.txt` of meta `path: text_layer`); otherwise Vision on PAGE 1 only
(`pages[0].text` of `<key>.ocr.words.json`, meta `path: vision`); an earlier capture (meta
`path: earlier_vision`) is already page 1 only. `capture_ocr.py --corpus` makes these caches.

THE READERS, exactly as `vision._run_field_extraction_impl` runs them on that text:
  * `offer_exact.exact_read(text, from_text_layer, page1_layer, profile_nric)` (S5: the ONE entry point) — a
    LOCK (STPM / matriculation / polytechnic, the offer title and every required field read, no
    guard tripped, the IC kept by `offer_ic.guard_nric` against the profile IC in `context.json`) or
    None (production then asks Gemini). A digital PDF's page-1 layer (from the corpus PDF) is the
    identity's text. A lock is MERGED over the stored read as a production re-run does
    (`offer_exact.merge_over`: the parser's own keys whole, the dates merge-preserve).
  * `genuineness.assess('offer_letter', ocr_text=text)` — only when the text is not blank (a blank
    read is OUR failure → no signal), stored in production's `authenticity` shape.

THE CACHE `<key>.replay.json` — loadable by the scorer with `--read file:.replay.json`:
  fields         a lock: the merged read; a fallback: the STORED read, standing in for the Gemini
                 read the replay does not make (`replay.fields_source` says which)
  capture        `deterministic` (a lock) | `ai_stand_in` (a fallback: the stored read) | `no_text`
  authenticity   production's shape, or null (blank text)
  replay         outcome (locked | fallback | no_text), text_route, text_chars, detected_family,
                 empty_required, guard, parser_fields (the parser's own read, or null),
                 fields_source, offer_parser_version, genuineness_model_version; a PISMP letter
                 also ipg_campus_digest (the IPG list's digest, '-' when it was empty; TD-841)

THE FAMILY is the scorer's (`offer_read_check.offer_family`): the answer's `family` when an answer
names one, else from the stored read — so the known-format counts here match the scorer's.

THE KNOWN-FORMAT MISS REASON — for a letter whose family is a fixed format (STPM / matriculation /
polytechnic) that does not lock, one rule-based category (`miss_reason`):
  no_text           production's page has under 25 characters of text
  other             the text never names the family ("TINGKATAN ENAM" / "MATRIKULASI" /
                    "POLITEKNIK") — not the standard letter (a portal page, a slip, a scan of
                    something else)
  layout_variant    the family is named but the parser's issuer marker or the offer title is absent
                    (S5: a portal page / slip naming the family lands here); or the input is
                    a TEXT PDF (clean text) and a required field is empty or a guard tripped; or a
                    required field's anchor label is absent from the text (the letter is worded
                    differently)
  photo_ocr_noise   the input was read by Vision (photo / scanned PDF), the issuer was detected and
                    the failed field's anchor labels ARE in the text — the template matches, the
                    OCR'd values or their line order did not pair; or a guard tripped on Vision text
                    (guard `ic_guard`: the IC guard blanked the parser's IC, so it did not lock)

THE IPG CAMPUS LIST (TD-841) — the PISMP lane locks its campus only as one name of the catalogue's IPG
list (`offer_exact.ipg_campus_names`, live Institution rows IPG-*, which move with no version bump). The
report prints the list the run read as counts only (`campus_list_summary`: size, a 12-hex digest of the
sorted names, how many names can never lock), never a name. The list is read ONCE per run and every letter
uses it; ``--write`` puts its digest in each PISMP record's replay block (``ipg_campus_digest``), so
`offer_read_check` / `offer_failure_map` tell a measured campus from one that was not. Run without Django
(``python -I``: the apps are not loaded) the read is SKIPPED (`run_campus_list`; no traceback) and the list is
EMPTY: every PISMP letter then reads empty:campus, so the PISMP counts read "not measured" instead of counting
those refusals.

Usage:  python -I apps/scholarship/eval/offer_replay.py [--eval-dir DIR] [--write] [--json]
        (without --write it prints the counts and writes nothing)
"""
import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
_API_ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))      # halatuju_api/
if _API_ROOT not in sys.path:                  # run as a script with -I: reach the app package
    sys.path.insert(0, _API_ROOT)
from apps.scholarship import offer_parse
from apps.scholarship import offer_parse_pismp as pismp
from apps.scholarship.offer_exact import exact_read, ipg_campus_names, merge_over, page1_text_layer
from apps.scholarship.eval import offer_read_check as orc
from apps.scholarship.genuineness import assess
from apps.scholarship.genuineness.bands import stored_status
from apps.scholarship.genuineness.results_doc import MODEL_VERSION

REPLAY_SUFFIX = '.replay.json'
MIN_TEXT = 25
KNOWN = orc.KNOWN_FORMAT_FAMILIES
MISS_REASONS = ('no_text', 'photo_ocr_noise', 'layout_variant', 'other')
NOT_MEASURED = 'not measured'
CAMPUS_NOT_MEASURED = ('not measured: the IPG campus list is empty (no catalogue read), so every PISMP letter '
                       'reads empty:campus (TD-841)')
_FAMILY_WORD = {'stpm': r'TINGKATAN\s+ENAM', 'matriculation': r'MATRIKULASI',
                'polytechnic': r'POLITEKNIK'}
#: The label each required field is anchored on, per family (what `offer_parse` reads it from).
_ANCHORS = {
    'stpm': {'candidate_name': r'^\s*NAMA\b', 'candidate_nric': r'KAD\s*PENGENALAN|\d{6}[- ]?\d{2}',
             'intake': r'\bTAHUN\s+20\d{2}', 'programme': r'TINGKATAN\s+ENAM'},
    'matriculation': {'candidate_name': r'\b(?:BIN|BINTI|A\s*/\s*[LP])\b',
                      'candidate_nric': r'\bK\s*/\s*P\b|\d{6}[- ]?\d{2}', 'intake': r'\bSESI\b',
                      'programme': r'MATRIKULASI'},
    'polytechnic': {'candidate_name': r'\(\s*\d{6}', 'candidate_nric': r'\d{6}[- ]?\d{2}',
                    'intake': r'\bSESI', 'programme': r'^\s*PROGRAM\s*:?\s*$'},
}


# ── The text production reads ────────────────────────────────────────────────────────────────
def _read_cache(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding='utf-8') as fh:
        return json.load(fh) if path.endswith('.json') else fh.read()


def production_text(snap, key):
    """(text, route): route is text_layer | vision | earlier_vision | none (no cache)."""
    meta = _read_cache(os.path.join(snap, key + '.ocr.meta.json')) or {}
    route = meta.get('path') or 'none'
    if route == 'vision':
        pages = (_read_cache(os.path.join(snap, key + '.ocr.words.json')) or {}).get('pages') or []
        return ((pages[0].get('text') or '') if pages else ''), route
    if route in ('text_layer', 'earlier_vision'):
        return _read_cache(os.path.join(snap, key + '.ocr.txt')) or '', route
    return '', 'none'


def input_kind3(eval_dir, key, route):
    """photo | scanned_pdf | text_pdf | unknown — the letter file plus how its text was read."""
    kind = orc.input_kind(eval_dir, key)
    if kind == 'pdf':
        return 'text_pdf' if route == 'text_layer' else 'scanned_pdf'
    return kind


# ── The readers ──────────────────────────────────────────────────────────────────────────────
def page1_of(eval_dir, key, route):
    """The page-1 text production hands the Exact read's identity (`offer_exact`): a digital PDF's
    page-1 layer, read from the corpus's own PDF (free); '' for a Vision read (its text IS page 1)."""
    if route != 'text_layer':
        return ''
    path = os.path.join(eval_dir, 'fixtures', 'offer_letter', key + '.pdf')
    if not os.path.exists(path):
        return ''
    with open(path, 'rb') as fh:
        return page1_text_layer(fh.read(), 'application/pdf')


def page1_layout_of(eval_dir, key, route):
    """Page 1's LAYOUT text (`pdf_rules_pages.pdf_page1_layout`) for a text-layer letter whose page-1 layer carries
    the UMS title (`is_ums`) or whose whole text `offer_parse.family_of` reads as UiTM (OCR-13); '' otherwise (OCR-first S1). This matches `offer_exact.exact_offer_read` only
    as if the ua:UMS lane were ON: production derives the layout only with the lane on, and only when the
    whole text is the UMS family (`offer_parse.family_of`; S1c). `diagnose` reads the layout only for that
    family, so a government letter carrying the UMS title is still read as before here."""
    if route != 'text_layer':
        return ''
    path = os.path.join(eval_dir, 'fixtures', 'offer_letter', key + '.pdf')
    if not os.path.exists(path):
        return ''
    from apps.scholarship.offer_parse_university import is_ums
    from apps.scholarship.pdf_pages import pdf_text_layer
    from apps.scholarship.pdf_rules_pages import pdf_page1_layout
    with open(path, 'rb') as fh:
        data = fh.read()
    page1 = page1_text_layer(data, 'application/pdf')
    if not page1.strip():
        return ''
    lanes = ('uitm', 'uum', 'um', 'upsi', 'unimas', 'uthm', 'ukm', 'utem', 'usm', 'umk', 'unisza', 'umpsa', 'unimap', 'pismp')
    lane = offer_parse.family_of(pdf_text_layer(data)) in lanes   # as `offer_exact`: the whole text
    return pdf_page1_layout(data) if is_ums(page1.upper()) or lane else ''


def page_texts_of(eval_dir, key, route):
    """Each page's VISIBLE text (`pdf_rules_pages.pdf_rules_page_texts`, as `offer_exact` reads it) for the same letters
    `page1_layout_of` gives a layout (a text-layer PDF whose page-1 layer carries the UMS title); None otherwise."""
    if not page1_layout_of(eval_dir, key, route):
        return None
    from apps.scholarship.pdf_pages import MAX_LAYER_PAGES
    from apps.scholarship.pdf_rules_pages import pdf_rules_page_texts
    with open(os.path.join(eval_dir, 'fixtures', 'offer_letter', key + '.pdf'), 'rb') as fh:
        return pdf_rules_page_texts(fh.read(), MAX_LAYER_PAGES)


def blank_page2_of(eval_dir, key, page_texts) -> bool:
    """OCR-14b-3: `offer_exact.blank_page2_excused` for a letter `page_texts_of` gave page texts, as
    `offer_exact.exact_offer_read` decides it (the lane read from the whole text layer); False otherwise."""
    if not page_texts:
        return False
    from apps.scholarship.offer_exact import _lane_module, blank_page2_excused
    from apps.scholarship.pdf_pages import pdf_text_layer
    with open(os.path.join(eval_dir, 'fixtures', 'offer_letter', key + '.pdf'), 'rb') as fh:
        data = fh.read()
    return blank_page2_excused(_lane_module(offer_parse.family_of(pdf_text_layer(data))), data, page_texts)


def parser_diagnosis(text, route='vision', page1_layer='', profile_nric='', page1_layout='', page_texts=None,
                     blank_page2=False, profile_name='', campuses=None):
    """Why the Exact read locks or not — {detected, titled, empty_required, guard, locked, fields}.
    The parser's own walk (`offer_parse.diagnose`), then `offer_exact.exact_read` as production derives
    its inputs (a text-layer ``route`` reads the identity from ``page1_layer``): guard `no_page1_layer`
    when that page has none, `ic_guard` when the IC guard refuses the parser's IC. Never a copy of the rules.
    A PISMP text layer gives both walks the same closed IPG campus list (TD-841): ``campuses`` (the run's list,
    read once), or, when None, a read of it now."""
    from_layer = route == 'text_layer'
    pismp_layer = from_layer and offer_parse.family_of(text) == 'pismp'
    campuses = (ipg_campus_names() if campuses is None else tuple(campuses)) if pismp_layer else ()
    d = offer_parse.diagnose(text, page1_layer if from_layer else None, page1_layout if from_layer else '',
                             page_texts if from_layer else None, blank_page2=bool(blank_page2) and from_layer,
                             ipg_campuses=campuses)
    ex = exact_read(text, from_text_layer=from_layer, page1_layer=page1_layer, profile_nric=profile_nric,
                    page1_layout=page1_layout, page_texts=page_texts, blank_page2=blank_page2,
                    profile_name=profile_name, ipg_campuses=campuses)   # UMS C2: as production
    guard = ('no_page1_layer' if from_layer and not (page1_layer or '').strip() and d['locked'] else
             d['guard'] or ('ic_guard' if d['locked'] and ex is None else None))
    return {'detected': d['family'], 'titled': d['titled'], 'empty_required': d['empty_required'],
            'guard': guard, 'locked': ex is not None, 'fields': ex['fields'] if ex else None,
            'rules_lane': (ex or {}).get('rules_lane') or ''}


def replay_letter(text, route, stored_fields, profile_nric='', page1_layer='', page1_layout='', page_texts=None,
                  blank_page2=False, profile_name='', campuses=None):
    """The replay record for one letter (see the module docstring)."""
    stored_fields = stored_fields if isinstance(stored_fields, dict) else {}
    usable = len((text or '').strip()) >= MIN_TEXT
    diag = (parser_diagnosis(text, route, page1_layer, profile_nric, page1_layout, page_texts, blank_page2,
                             profile_name, campuses)
            if usable else
            {'detected': '', 'titled': False, 'empty_required': [], 'guard': None, 'locked': False,
             'fields': None})
    if diag['locked']:
        outcome, capture, source = 'locked', 'deterministic', 'parser_merged_over_stored'
        fields = merge_over(stored_fields, diag['fields'], diag.get('rules_lane') or '')
    else:
        outcome = 'fallback' if usable else 'no_text'
        capture = 'ai_stand_in' if usable else 'no_text'
        source, fields = 'stored_stand_in', dict(stored_fields)
    return {
        'fields': fields, 'capture': capture, 'authenticity': authenticity_of(text),
        'replay': {'outcome': outcome, 'text_route': route, 'text_chars': len(text or ''),
                   'detected_family': diag['detected'] or None, 'titled': diag['titled'],
                   'empty_required': diag['empty_required'], 'guard': diag['guard'],
                   'parser_fields': diag['fields'], 'fields_source': source,
                   'offer_parser_version': offer_parse.PARSER_VERSION,
                   'genuineness_model_version': MODEL_VERSION},
    }


def authenticity_of(text):
    """Production's stored `authenticity` for an offer (vision.py offer branch), or None."""
    if not (text or '').strip():
        return None
    auth = assess('offer_letter', ocr_text=text)
    if not (auth and auth.get('status')):
        return None
    status = 'suspect' if auth['status'] == 'unrecognised' else auth['status']
    out = {'status': status, 'reason': auth.get('reason', ''),
           'doc_seen': auth.get('type') or auth.get('doc_seen', '')}
    if 'probability' in auth:
        out.update({'probability': auth['probability'], 'present': auth['present'],
                    'missing': auth['missing'], 'model_version': auth.get('model_version')})
    return out


def miss_reason(family, text, record, kind):
    """One of MISS_REASONS for a known-format letter that did not lock (rules in the docstring)."""
    rp = record['replay']
    if rp['outcome'] == 'no_text':
        return 'no_text'
    up = (text or '').upper()
    if not re.search(_FAMILY_WORD.get(family, r'(?!)'), up):
        return 'other'
    if not rp['detected_family'] or not rp.get('titled', True):
        return 'layout_variant'
    if kind == 'text_pdf':
        return 'layout_variant'
    if rp['guard']:
        return 'photo_ocr_noise'
    anchors = _ANCHORS.get(rp['detected_family'], {})
    for field in rp['empty_required']:
        pat = anchors.get(field)
        if pat and not re.search(pat, up, re.MULTILINE):
            return 'layout_variant'
    return 'photo_ocr_noise'


# ── The run ──────────────────────────────────────────────────────────────────────────────────
def replay_corpus(eval_dir, write=False, campuses=None):
    """Per key: {key, family, kind, stored_capture, record, reason}. Writes the caches on `write`. ``campuses``: the
    IPG list (None reads it once here); every letter uses it and a PISMP record carries its digest (TD-841)."""
    snap = os.path.join(eval_dir, 'snapshots')
    context = orc.read_json_file(os.path.join(eval_dir, 'context.json')) or {}
    campuses = tuple(ipg_campus_names() if campuses is None else campuses)
    digest = campus_list_summary(campuses)['digest']
    out = []
    for key in orc.offer_keys(eval_dir):
        vf = orc.stored_vision_fields(eval_dir, key)
        text, route = production_text(snap, key)
        page_texts = page_texts_of(eval_dir, key, route)
        record = replay_letter(text, route, vf.get('fields'),
                               profile_nric=(context.get(key) or {}).get('profile_nric') or '',
                               profile_name=(context.get(key) or {}).get('profile_name') or '',
                               page1_layer=page1_of(eval_dir, key, route),
                               page1_layout=page1_layout_of(eval_dir, key, route),
                               page_texts=page_texts, blank_page2=blank_page2_of(eval_dir, key, page_texts),
                               campuses=campuses)
        answer, problems = orc._read_answer(eval_dir, key)   # the family, as the scorer takes it
        family = orc.offer_family(vf, answer if isinstance(answer, dict) and not problems else None)
        if 'pismp' in (family, record['replay']['detected_family']):
            record['replay']['ipg_campus_digest'] = digest    # TD-841 review r2: the list this read ran against
        kind = input_kind3(eval_dir, key, route)
        reason = (miss_reason(family, text, record, kind)
                  if family in KNOWN and record['replay']['outcome'] != 'locked' else None)
        if write:
            with open(os.path.join(snap, key + REPLAY_SUFFIX), 'w', encoding='utf-8') as f:
                json.dump(record, f, ensure_ascii=False, indent=1, sort_keys=True)
        out.append({'key': key, 'family': family, 'kind': kind,
                    'stored_capture': str(vf.get('capture') or 'none'), 'record': record,
                    'reason': reason, 'stored_status': stored_status(vf) or 'unscored'})
    return out


def run_campus_list() -> tuple:
    """The IPG list a `main` run uses (TD-841), read ONCE. When the Django apps are not loaded (a plain ``python -I``
    run) the catalogue cannot be read, so the read is SKIPPED: the list is empty ("campus not measured"), with no
    database touch and no logged traceback. With the apps loaded, `ipg_campus_names` reads it."""
    try:
        from django.apps import apps
    except ImportError:
        return ()
    return ipg_campus_names() if apps.ready else ()


def campus_list_summary(names):
    """TD-841: the closed IPG campus list a run read, as counts only (never a name). ``count``: names;
    ``digest``: the first 12 hex of sha256 over the sorted one-spaced, upper-cased names (the form
    `offer_parse_pismp._campus_listed` compares), so two runs on the same list print the same digest
    (`offer_read_check.EMPTY_CAMPUS_DIGEST` for an empty list); ``cannot_lock``: names that can never lock their
    campus (`cannot_lock`; before ua:PISMP goes on, the dry run must show 0 on the live list);
    ``pismp_campus``: 'measured', or NOT_MEASURED when the list is empty."""
    keys = sorted(pismp._one_space(n or '').upper() for n in names or ())
    return {'count': len(keys),
            'digest': (hashlib.sha256('\n'.join(keys).encode('utf-8')).hexdigest()[:12] if keys
                       else orc.EMPTY_CAMPUS_DIGEST),
            'cannot_lock': sum(1 for k in keys if cannot_lock(k, keys)),
            'pismp_campus': 'measured' if keys else NOT_MEASURED}


def cannot_lock(name, names) -> bool:
    """TD-841 review r2: True when the listed ``name`` (one-spaced, upper-cased) can never lock its campus as the
    lane checks a TEMPAT PENGAJIAN value: it fails the lane's shape (`offer_parse_pismp._CAMPUS`), or its campus
    part fails `_campus_ok`, or it is not exactly ONE name of ``names`` (`_campus_listed`: a duplicate row, or the
    leading words of a longer listed name)."""
    m = pismp._CAMPUS.match(name)
    return not (m and pismp._campus_ok(m.group(1)) and pismp._campus_listed(name, names))


def campus_list_line(c):
    """The one report line for `campus_list_summary` (counts and the digest only)."""
    return (f"IPG campus list (TD-841): {c['count']} names | digest {c['digest']} | cannot lock "
            f"{c['cannot_lock']} | PISMP campus: " + (c['pismp_campus'] if c['count'] else CAMPUS_NOT_MEASURED))


def _by(rows, dim):
    table = {}
    for r in rows:
        table.setdefault(str(r[dim]), Counter())[r['record']['replay']['outcome']] += 1
    return {g: dict(sorted(c.items())) for g, c in sorted(table.items())}


def replay_summary(rows, campus=None):
    """Counts only — never a value. ``campus``: `campus_list_summary` of the IPG list (None reads it now). With an
    empty list the PISMP row of ``by_family`` reads {NOT_MEASURED: letters} and the PISMP letters are left out of
    ``stored_deterministic_not_locked`` (``pismp_not_measured`` counts them): each would be an empty:campus refusal
    the run caused, not the parser (TD-841)."""
    campus = campus if campus is not None else campus_list_summary(ipg_campus_names())
    measured = campus['pismp_campus'] == 'measured'
    pismp_rows = [r for r in rows if r['family'] == 'pismp']
    by_family = _by(rows, 'family')
    if not measured and pismp_rows:
        by_family['pismp'] = {NOT_MEASURED: len(pismp_rows)}
    kfa = [r for r in rows if r['family'] in KNOWN and r['stored_capture'] == 'ai']
    kfa_locked = [r for r in kfa if r['record']['replay']['outcome'] == 'locked']
    status = Counter((r['stored_status'], (r['record']['authenticity'] or {}).get('status') or 'no_signal')
                     for r in rows)
    return {
        'letters': len(rows),
        'ipg_campus_list': campus, 'pismp_not_measured': 0 if measured else len(pismp_rows),
        'outcome': dict(sorted(Counter(r['record']['replay']['outcome'] for r in rows).items())),
        'by_family': by_family, 'by_input_kind': _by(rows, 'kind'),
        'text_route': dict(sorted(Counter(r['record']['replay']['text_route'] for r in rows).items())),
        'stored_capture_vs_today': dict(sorted(Counter(
            f"{r['stored_capture']}->{r['record']['replay']['outcome']}" for r in rows).items())),
        'known_format_ai': {
            'total': len(kfa), 'lock_today': len(kfa_locked),
            'lock_today_by_family': dict(sorted(Counter(r['family'] for r in kfa_locked).items())),
            'not_locked_reason': dict(sorted(Counter(r['reason'] for r in kfa if r['reason']).items())),
            'not_locked_reason_by_family': {f: dict(sorted(Counter(
                r['reason'] for r in kfa if r['reason'] and r['family'] == f).items()))
                for f in KNOWN},
            'not_locked_reason_by_input_kind': {k: dict(sorted(Counter(
                r['reason'] for r in kfa if r['reason'] and r['kind'] == k).items()))
                for k in sorted({r['kind'] for r in kfa})},
        },
        'genuineness_stored_vs_today': {f'{a}->{b}': n for (a, b), n in sorted(status.items())},
        # Stored as an Exact read, but today's parser on today's text defers it — why.
        'stored_deterministic_not_locked': dict(sorted(Counter(
            f"{r['family']} {r['kind']}: " + (f"guard {r['record']['replay']['guard']}"
                                              if r['record']['replay']['guard'] else
                                              'empty ' + ','.join(r['record']['replay']['empty_required'])
                                              if r['record']['replay']['empty_required'] else
                                              r['record']['replay']['outcome'])
            for r in rows if r['stored_capture'] == 'deterministic'
            and r['record']['replay']['outcome'] != 'locked' and (measured or r['family'] != 'pismp')).items())),
    }


def print_summary(s, wrote):
    print(f"Offer letters - today's free readers replayed on the cached text | letters: {s['letters']}"
          f" | caches {'written' if wrote else 'NOT written (add --write)'}")
    print(campus_list_line(s['ipg_campus_list']))
    print('outcome: ' + '  '.join(f'{k} {v}' for k, v in s['outcome'].items()))
    if s['pismp_not_measured']:
        print(f"  ({s['pismp_not_measured']} PISMP letter(s) are in these counts as fallback: campus not measured)")
    print('text route: ' + '  '.join(f'{k} {v}' for k, v in s['text_route'].items()))
    for label in ('by_family', 'by_input_kind'):
        print(f'\n{label}  (locked / fallback / no_text)')
        for g, c in s[label].items():
            if NOT_MEASURED in c:
                print(f'  {g:<18} {c[NOT_MEASURED]} letter(s), {CAMPUS_NOT_MEASURED}')
                continue
            print(f"  {g:<18} {c.get('locked', 0):>4} {c.get('fallback', 0):>9} {c.get('no_text', 0):>8}")
    print('\nstored capture -> today: ' + '  '.join(f'{k} {v}' for k, v in s['stored_capture_vs_today'].items()))
    k = s['known_format_ai']
    print(f"\nknown format, stored read by AI: {k['total']} | lock today: {k['lock_today']} "
          + ' '.join(f'({f} {n})' for f, n in k['lock_today_by_family'].items()))
    print('  not locked, by reason: ' + '  '.join(f'{r} {n}' for r, n in k['not_locked_reason'].items()))
    for f, c in k['not_locked_reason_by_family'].items():
        print(f'    {f:<15} ' + '  '.join(f'{r} {n}' for r, n in c.items()))
    for kd, c in k['not_locked_reason_by_input_kind'].items():
        print(f'    {kd:<15} ' + '  '.join(f'{r} {n}' for r, n in c.items()))
    print('\ngenuineness, stored -> today: '
          + '  '.join(f'{k} {v}' for k, v in s['genuineness_stored_vs_today'].items()))
    print('\nstored as an Exact read, today deferred to Gemini:')
    for k, v in s['stored_deterministic_not_locked'].items():
        print(f'  {v:>4}  {k}')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--eval-dir', default=orc.DEFAULT_EVAL_DIR)
    ap.add_argument('--write', action='store_true', help='write snapshots/<key>.replay.json')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    if not orc.offer_keys(args.eval_dir):
        print(f'No offer letters in {args.eval_dir} - this measurement needs the local corpus.')
        return 2
    campuses = run_campus_list()      # TD-841: read ONCE; the letters and the report use the same list
    s = replay_summary(replay_corpus(args.eval_dir, write=args.write, campuses=campuses),
                       campus_list_summary(campuses))
    if args.json:
        print(json.dumps(s, indent=1, sort_keys=True))
    else:
        print_summary(s, args.write)
    return 0


if __name__ == '__main__':
    sys.exit(main())
