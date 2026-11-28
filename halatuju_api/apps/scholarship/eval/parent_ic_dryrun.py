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

WHAT IT CANNOT REPLAY
  * the name check: it needs the parent's reference names (the family roster and the parent's own
    income proof), which the corpus does not hold. So the name is reported as information only
    (the free name against the stored one), never as accepted.
  * the member sex check: the corpus does not hold the card's member tag.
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
        out.append({'text': text, 'stored_nric': stored.get('vision_nric') or '',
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
    return {'counts': dict(c), 'to_ai_by_check': dict(failures)}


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
