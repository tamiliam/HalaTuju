"""OCR-15 phase 2 dry run: how many parent ICs would the free checks let stand, and are they right?

A HAND-RUN measurement, never a test, and FREE: it reads ONLY cached Vision text in the local,
gitignored corpus (``README.md``; real PII). No network, no Vision, no Gemini, no database, nothing
written. It prints COUNTS only: no name, no IC number, no key, no text. Committed tests:
``tests/test_parent_ic_dryrun.py`` (synthetic records).

WHAT IT RUNS (production code, never a copy of the rules)
  For each ``snapshots/parent_ic__<key>.ocr.txt``: the MyKad line-order read (``mykad._extract_nric``
  / ``_extract_name``; the layout read needs word boxes, which are not cached, and only ever adds
  name parts), then ``parent_ic_checks.number_failure`` against the student's number. The student's
  number is the stored read of that application's own card (``snapshots/ic__<app>__*.json``).
  Rules 1.2.0: then ``parent_ic_checks.corroboration_failure`` with the numbers the same
  application's birth certificate and income proofs carry (``_score_corroboration``: a lower and an
  upper bound, as the corpus holds no member tag), each source first kept only when it is genuine
  and its cached text is not the card's own (``_usable``; 1.2.1: a slip or EPF with no cached
  text only vetoes, as production).

WHAT IT CANNOT REPLAY
  * the name check: it needs the parent's reference names (the family roster and the parent's own
    income proof), which the corpus does not hold. So the name is reported as information only
    (the free name against the stored one), never as accepted.
  * the member sex check: the corpus does not hold the card's member tag.
  * the 1.2.0 same-file guard: the corpus holds no size or content type, so the corroboration
    UPPER bound still counts a same-image re-upload the text guard cannot tell apart.
  Both checks can only refuse more, so the accepted count here is an UPPER bound.

WHAT IT COMPARES WITH
  The AI's OWN stored answer (``vision_fields['ic_second_reading']['nric']``). On a parent card the
  AI never replaces the number, so the stored ``vision_nric`` IS the free read and proves nothing
  (part A review 1). A WRONG IC number is an accepted card whose 12 digits differ from the AI's.
  An accepted card with no stored second reading is counted apart, never as right. The gate: ZERO
  wrong IC numbers among the accepted cards that have one; with none, it is NOT MEASURABLE.
  ``vision_name`` is still the name the free name is set beside (information only).

Usage:  python -I apps/scholarship/eval/parent_ic_dryrun.py [--snap-dir DIR] [--json]
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
_API_ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))      # halatuju_api/
if _API_ROOT not in sys.path:                  # run as a script with -I: reach the app package
    sys.path.insert(0, _API_ROOT)

DEFAULT_SNAP_DIR = os.path.join(HERE, 'snapshots')


def _load_snapshot(path):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _app_of(key):
    """``parent_ic__a12__d34`` -> ``a12``; '' when the key has no application part."""
    parts = key.split('__')
    return parts[1] if len(parts) >= 3 else ''


def _snapshot_fields(path):
    snap = _load_snapshot(path)
    vf = snap.get('vision_fields') if isinstance(snap, dict) else None
    f = vf.get('fields') if isinstance(vf, dict) else None
    return f if isinstance(f, dict) else {}


def _source(path, doc_type, number):
    """One other document, IN MEMORY only: its number, whether its stored Layer-1 verdict is exactly
    'genuine' (the production ``stored_status`` / ``canonical_status``; none yet = not), and its
    cached text (the sibling ``.ocr.txt``; '' when none) for the 1.2.0 text guard."""
    from apps.scholarship.genuineness.bands import canonical_status, stored_status
    snap = _load_snapshot(path)
    vf = snap.get('vision_fields') if isinstance(snap, dict) else None
    text = ''
    try:
        with open(path[:-len('.json')] + '.ocr.txt', encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        pass
    return {'nric': number or '', 'text': text, 'type': doc_type,
            'genuine': canonical_status(stored_status(vf), doc_type) == 'genuine'}


def _other_documents(snap_dir, app):
    """The application's OTHER cached documents (``_source``). The corpus holds no member tag, so
    the birth certificate's father and mother numbers are kept apart and the income proofs (salary
    slip, EPF, STR) are pooled (their member is unknown)."""
    bc = {'father': [], 'mother': []}
    proofs = []
    if not app:
        return bc, proofs
    for p in sorted(glob.glob(os.path.join(snap_dir, f'birth_certificate__{app}__*.json'))):
        f = _snapshot_fields(p)
        bc['father'].append(_source(p, 'birth_certificate', f.get('bc_father_nric')))
        bc['mother'].append(_source(p, 'birth_certificate', f.get('bc_mother_nric')))
    for dt, key in (('salary_slip', 'nric'), ('epf', 'nric'), ('str', 'recipient_nric')):
        for p in sorted(glob.glob(os.path.join(snap_dir, f'{dt}__{app}__*.json'))):
            proofs.append(_source(p, dt, _snapshot_fields(p).get(key)))
    return bc, proofs


def records(snap_dir):
    """One dict per cached parent IC text: the text, the stored read and the student's number."""
    out = []
    for txt in sorted(glob.glob(os.path.join(snap_dir, 'parent_ic__*.ocr.txt'))):
        key = os.path.basename(txt)[:-len('.ocr.txt')]
        with open(txt, encoding='utf-8') as fh:
            text = fh.read()
        stored = _load_snapshot(os.path.join(snap_dir, f'{key}.json'))
        app = _app_of(key)
        own = sorted(glob.glob(os.path.join(snap_dir, f'ic__{app}__*.json'))) if app else []
        own_nrics = (_load_snapshot(p).get('vision_nric') or '' for p in own)
        student = next((n for n in own_nrics if n), '')
        second = (stored.get('vision_fields') or {}) if isinstance(stored, dict) else {}
        second = second.get('ic_second_reading') if isinstance(second, dict) else None
        bc, proofs = _other_documents(snap_dir, app)
        out.append({'bc': bc, 'proofs': proofs, 'text': text,
                    'stored_nric': stored.get('vision_nric') or '',
                    'second_nric': (second.get('nric') or '') if isinstance(second, dict) else '',
                    'stored_name': stored.get('vision_name') or '', 'student_nric': student})
    return out


def score_parent_reads(recs, today):
    """Counts only. ``accepted`` = every replayable number check passed (the name check cannot
    run here, see the module docstring)."""
    from apps.scholarship.vision.mykad import _extract_name, _extract_nric
    from apps.scholarship.vision.names import name_match
    from apps.scholarship.vision.parent_ic_checks import number_failure, twelve_digits
    c = Counter()
    failures = Counter()
    for r in recs:
        c['docs'] += 1
        nric = _extract_nric(r['text'])
        name = _extract_name(r['text'], nric)
        why = number_failure(nric, r['text'], student_nric=r['student_nric'], member='', name=name,
                             today=today)
        if why:
            c['to_ai'] += 1
            failures[why] += 1
            continue
        c['accepted'] += 1
        # Part A review 1: the stored number on a parent card IS the free read (the AI never
        # replaces it), so only the AI's own stored answer is an independent truth.
        stored = twelve_digits(r.get('second_nric', ''))
        if not stored:
            c['accepted_no_second_reading'] += 1
        elif stored != twelve_digits(nric):
            c['wrong_number'] += 1
        else:
            c['right_number'] += 1
        if not r['stored_name'].strip():
            c['name_stored_blank'] += 1
        else:
            c[f"name_{name_match(name, r['stored_name'])}"] += 1   # match / partial / mismatch
        _score_corroboration(c, r, nric, stored)
    return {'counts': dict(c), 'to_ai_by_check': dict(failures)}


def _usable(c, source, card_text):
    """1.2.0 guards the corpus allows: GENUINE only (none yet = not), and not the card's own text
    nor a page showing a MyKad face (the production ``text_like``): 'use', else ''. 1.2.1: a slip
    or EPF with no cached text (``needs_kept_text``) is 'veto' (it can refuse, never corroborate).
    The same-file guard (size and content type) cannot run: the corpus holds neither."""
    from apps.scholarship.vision.parent_ic_checks import card_face_markers, needs_kept_text, text_like
    if not source.get('genuine'):
        c['corr_dropped_not_genuine'] += 1
        return ''
    if text_like(source.get('text') or '', same_as=card_text or '',
                 markers=card_face_markers(source.get('type') or '')):
        c['corr_dropped_card_text'] += 1
        return ''
    if needs_kept_text(source.get('type') or '') and not (source.get('text') or '').strip():
        c['corr_dropped_no_text'] += 1
        return 'veto'
    return 'use'


def _score_corroboration(c, r, nric, ai_number):
    """1.2.0, through the production ``corroboration_failure``, after ``_usable`` drops a source
    that is not genuine or reads as the card's own page. No member tag in the corpus, so:
    LOWER bound = the birth certificate's number for the sex the card's last digit gives (odd
    father, even mother) only; UPPER bound = that plus any pooled income proof that carries the
    read's exact number (a proof that differs may be the other parent's, so it is not held against
    the read here; the production code only ever reads that member's own proofs). The upper bound
    also counts a same-image re-upload the text guard cannot see (no size or content type here)."""
    from apps.scholarship.vision.parent_ic_checks import (corroboration_failure, sex_of_number,
                                                         twelve_digits)
    digits = twelve_digits(nric)
    side = (r.get('bc') or {}).get('father' if sex_of_number(digits) == 'M' else 'mother') or []
    bc = [(s['nric'], _usable(c, s, r['text'])) for s in side]
    same = [(s['nric'], _usable(c, s, r['text'])) for s in (r.get('proofs') or [])
            if twelve_digits(s['nric']) == digits]
    for bound, pairs in (('lower', bc), ('upper', bc + same)):
        why = corroboration_failure(nric, [n for n, use in pairs if use == 'use'],
                                    [n for n, use in pairs if use == 'veto'])
        if why:
            c[f'corr_{bound}_{why}'] += 1
            continue
        c[f'corr_{bound}_accepted'] += 1
        if not ai_number:
            c[f'corr_{bound}_no_second_reading'] += 1
        elif ai_number != digits:
            c[f'corr_{bound}_wrong_number'] += 1
        else:
            c[f'corr_{bound}_right_number'] += 1


def print_parent_report(s):
    c = s['counts']
    print('OCR-15 parent IC dry run (cached text only; counts only)')
    print(f"  parent IC texts:            {c.get('docs', 0)}")
    print(f"  accepted by number checks:  {c.get('accepted', 0)}   (upper bound: the name and member checks are not replayable)")
    print(f"  sent to the AI:             {c.get('to_ai', 0)}")
    for why, n in sorted(s['to_ai_by_check'].items()):
        print(f'    {why:22} {n}')
    print('  among the accepted:')
    print(f"    right IC number:          {c.get('right_number', 0)}")
    print(f"    WRONG IC number:          {c.get('wrong_number', 0)}")
    print(f"    no AI second reading:     {c.get('accepted_no_second_reading', 0)}   (not compared)")
    print(f"    free name vs stored name: match {c.get('name_match', 0)}, partial {c.get('name_partial', 0)},"
          f" mismatch {c.get('name_mismatch', 0)}, stored blank {c.get('name_stored_blank', 0)}"
          '   (information: the name check needs the roster)')
    compared = c.get('right_number', 0) + c.get('wrong_number', 0)
    gate = ('NOT MEASURABLE (no accepted card has an AI second reading)' if not compared
            else 'MET' if c.get('wrong_number', 0) == 0 else 'NOT MET')
    print(f'  GATE (zero wrong IC numbers among accepted, against the AI reading): {gate}')
    print('  1.2.0 corroboration (a separate, genuine document carries the same 12 digits; name check still not replayed):')
    print(f"    sources dropped: not genuine (or no verdict yet) {c.get('corr_dropped_not_genuine', 0)},"
          f" a slip or EPF with no text {c.get('corr_dropped_no_text', 0)},"
          f" the card's own text or a MyKad face {c.get('corr_dropped_card_text', 0)}")
    print('    the same-file guard (size and content type) cannot run here, so the UPPER bound still'
          ' counts a same-image re-upload whose text the text guard cannot tell apart')
    for bound in ('lower', 'upper'):
        print(f"    {bound}: accepted {c.get(f'corr_{bound}_accepted', 0)}"
              f" (right {c.get(f'corr_{bound}_right_number', 0)},"
              f" WRONG {c.get(f'corr_{bound}_wrong_number', 0)},"
              f" no AI reading {c.get(f'corr_{bound}_no_second_reading', 0)}),"
              f" no source {c.get(f'corr_{bound}_no_corroboration', 0)},"
              f" disagrees {c.get(f'corr_{bound}_corroboration_mismatch', 0)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--snap-dir', default=DEFAULT_SNAP_DIR)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'halatuju.settings.development')
    import django
    django.setup()
    s = score_parent_reads(records(args.snap_dir), date.today())
    if args.json:
        print(json.dumps(s, indent=2, sort_keys=True))
    else:
        print_parent_report(s)
    return 0


if __name__ == '__main__':          # pragma: no cover — a hand-run measurement
    sys.exit(main())
