"""Read-only band-shift report for request #90 Phase 2 (P2a): what the key document v1.1 cards would
change, before any of it goes live. Key document: halatuju_api/docs/card-points-system.html.

Bands (since P2b2): old side = the live ladder (``build_verdict`` with ``verdict_ladder.card_point_scores``
patched to nothing for that one call, ``live_ladder_verdict``); new side = the P2b2 cards
(``fact_bands(build_verdict(app))``). Gate: ``old_codes`` = the live gate (``consent_blockers(app)``); new
side = the shadow gate (``card_blocks.shadow_consent_blockers`` on ``card_chips.shadow_scores`` of the NEW
verdict). Since #90 P2c the live gate IS the card gate, so the "old gate" column is no longer an old side:
its card-block lines (open gain / lose block, the expected losses, the after-submit would-block count, the
--ids ``old_block``) are dropped and the report prints ``OLD_GATE_DROPPED`` saying why. The open card
blocks are counted from the gate itself (``open card_block``). Identity, Academic and Pathway only (Income
is P2f). Per case it also
counts the QC holds (an I/A/P fact the live QC floor ``fact_bands.floor_facts`` holds: status 'gap', or
Rule not met) gained or lost, open and submitted apart, and the offers whose ``offer_not_official`` went
from Rule not met to Can't verify.

Per card it prints an old x new band count matrix, split into open cases (``profile_completed_at`` IS
NULL) and submitted cases. Open: how many the gate holds on each card, by reason code, with the two new
blocks (owner rulings Q2 and Q3: every red card blocks) counted on their own lines, and every open Academic
Rule not met on its own line. Submitted: how many have
a changed card, and the lines ``submitted_added_blocks=N`` and ``submitted_lost_blocks=M`` (a submitted
case's shadow list must equal today's list exactly); the command exits 1 when N or M > 0 (a submitted
student blocked anew, or freed from a block today's gate keeps, must never happen), and when any case
raised an error (review r2 nit n2: an errored case is in no check; the submitted ones are listed by id).
Both parts: the Academic cards that are Probable only because Name
carries weight 2 on a slip whose printed IC our read does not keep (``slip_ic_not_captured``), and the
cases whose Academic card names a higher result owed after submit (``academic_owed_after_submit``, rulings
6-9: it costs the card nothing; ids only).

PRIVACY: counts and application ids only. Never a name, an IC, an email, a phone or document text.
READ-ONLY: ONE read-only transaction, always rolled back, with every write, storage and AI door shut
(``eval.offer_s4_dry_run.read_only_rollback``). Stored reads only: no re-extraction, no paid call.

    python manage.py band_shift_report                  # --counts (the default): every case
    python manage.py band_shift_report --ids 5,19,28    # just these, one line per case and card
    python manage.py band_shift_report --ic-weight-move # ONLY the idA section below (counts and ids)
    python manage.py band_shift_report --income-switch  # ONLY the Income switch section below

``--ic-weight-move`` (owner decision idA, 11 Dec): the Identity, Academic and Pathway card-points bands
with the OLD IC No weight move (Name takes the IC No weight for ANY grey or absent IC No) against the NEW
one (only when no IC number is printed or the tie cannot be checked, ``card_points._no_ic_number``). Per
card, the old -> new band pairs that changed, open and submitted apart, with the ids. Same read-only
transaction; it never sets exit 1.

``--income-switch`` (Sprint 3, P2f2c): the Income band of the LIVE rule (``eval.income_band_before``, a
report-only copy that goes when the sprint is live) against the card points' band. Per old -> new pair the
ids, the totals per band, then the cases that become Certain, the cases that become red with their reason
codes, and the cases that wait. Open and submitted apart; ids, codes and counts only. Same read-only
transaction; it never sets exit 1. The default report has no Income band (its Income part is the chips).
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from apps.scholarship.card_blocks import ACADEMIC_RULE_NOT_MET, CARDS, CARD_BLOCK_CODES, NEW_BLOCKS
from apps.scholarship.fact_bands import BANDS, PROBABLE, RULE_NOT_MET, UNVERIFIABLE

WAITING = 'waiting'   # report display only, never stored, never a band (ruling Q4)

_STPM = 'stpm'

#: #90 P2c fix round 2 (review r1 finding 1): the line that says why the old gate's card lines are gone.
OLD_GATE_DROPPED = ('old_gate_column=dropped reason: since #90 P2c the live consent gate reads the cards, so '
                    "today's gate is the card gate and its old per-document card codes are gone; the old gate "
                    'column is no longer comparable (open gain/lose block, expected losses, would-block and '
                    'old_block not printed)')


#: The Pathway caveat that was an award disqualifier on the live ladder (Rule not met) and is a red Type
#: under the P2b2 cards (Can't verify).
OFFER_NOT_OFFICIAL = 'offer_not_official'


def live_ladder_verdict(app):
    """``build_verdict`` as the live (pre-P2b2) ladder reads it: the card points switched off for this ONE
    call, so every I/A/P card takes ``verdict_ladder._ladder_band`` and carries no ``band`` key (``fact_bands``
    then reads it with ``LEGACY_DISQUALIFIERS``). The patch is undone on the way out, a raise included."""
    from unittest import mock

    from apps.scholarship import verdict_ladder
    from apps.scholarship.verdict_engine import build_verdict
    with mock.patch.object(verdict_ladder, 'card_point_scores', return_value={}):
        return build_verdict(app)


def _qc_held(verdict) -> list:
    """The I/A/P facts the live QC floor holds (``fact_bands.floor_facts``: status 'gap', or Rule not met
    whatever the status), in card order."""
    from apps.scholarship.fact_bands import floor_facts
    held = set(floor_facts(verdict))
    return [c for c in CARDS if c in held]


def _has_offer_not_official(verdict) -> bool:
    return any(isinstance(i, dict) and i.get('code') == OFFER_NOT_OFFICIAL
               for f in verdict or () if isinstance(f, dict) and f.get('fact') == 'pathway'
               for i in f.get('unresolved') or ())


def compare_case(app) -> dict:
    """One case, old side against new side. Reads only; the caller holds the read-only transaction.

    Bands: OLD = the live ladder (``live_ladder_verdict``), NEW = the P2b2 cards (``build_verdict``). Gate:
    ``old_codes`` = the live gate (the card gate since #90 P2c), ``new_codes`` = the shadow gate, the shadow
    scores built from the NEW verdict's rule codes (the submitted equality check reads both)."""
    from apps.scholarship.card_blocks import shadow_consent_blockers
    from apps.scholarship.card_chips import shadow_scores
    from apps.scholarship.document_snapshot import snapshot_unless_open
    from apps.scholarship.fact_bands import fact_bands
    from apps.scholarship.services import consent_blockers
    from apps.scholarship.verdict_engine import build_verdict
    with snapshot_unless_open(app):
        old_verdict = live_ladder_verdict(app)
        verdict = build_verdict(app)
        old_bands, new_bands = fact_bands(old_verdict), fact_bands(verdict)
        old_codes = list(consent_blockers(app))
        scores = shadow_scores(app, verdict)
        # Normalised as the live ``_offer_blocks`` reads it (review r1 nit 4).
        pathway = (getattr(app, 'chosen_pathway', '') or '').strip().lower()
        stpm_red = pathway == _STPM and bool(scores.get('pathway', {}).get('type_red'))
        new_codes = shadow_consent_blockers(app, scores, old_codes, stpm_offer_type_red=stpm_red)
    acad = scores.get('academic') or {}
    return {'id': app.id, 'submitted': app.profile_completed_at is not None,
            'old_bands': {c: old_bands.get(c) for c in CARDS},
            'new_bands': {c: new_bands.get(c) for c in CARDS},
            'old_held': _qc_held(old_verdict), 'new_held': _qc_held(verdict),
            OFFER_NOT_OFFICIAL: _has_offer_not_official(old_verdict),
            'old_codes': old_codes, 'new_codes': new_codes,
            'slip_ic_name_shift': _shown_band(acad) == PROBABLE and bool(acad.get('slip_ic_name_shift')),
            ACADEMIC_OWED_AFTER_SUBMIT: academic_owed_after_submit(verdict)}


#: Lead rulings 6-9 (#90 P2b2): a higher result owed after submit never costs the Academic card (it scores
#: the documents on file) and keeps its reason line. The report counts the cases whose Academic card
#: carries that line (``higher_owed.NOTE_CODE`` / ``UNDECLARED_NOTE_CODE``), open and submitted, ids only.
ACADEMIC_OWED_AFTER_SUBMIT = 'academic_owed_after_submit'


def academic_owed_after_submit(verdict) -> bool:
    """True when the live verdict's Academic fact names a higher result owed after submit. Report only."""
    from apps.scholarship.higher_owed import NOTE_CODE, UNDECLARED_NOTE_CODE
    owed = (NOTE_CODE, UNDECLARED_NOTE_CODE)
    for f in verdict or ():
        if isinstance(f, dict) and f.get('fact') == 'academic':
            return any(isinstance(i, dict) and i.get('code') in owed for i in f.get('unresolved') or ())
    return False


def _shown_band(score):
    """The new band as the report shows it: 'waiting' (a display word, ruling Q4) when a document is still
    being read and the card is not red anyway; None when the card is not asked for."""
    if not score:
        return None
    if score.get('waiting') and score['band'] not in (UNVERIFIABLE, RULE_NOT_MET):
        return WAITING
    return score['band']


def _new_blocked(codes, card):
    return any(c.startswith(card + '_') for c in codes if c in CARD_BLOCK_CODES)


def band_shift_tally(cases) -> dict:
    """The counts of the report, from ``compare_case`` rows. Pure."""
    t = {'cases': 0, 'open': 0, 'submitted': 0,
         'matrix': {(card, part): Counter() for card in CARDS for part in ('open', 'submitted')},
         'card_block': Counter(), 'card_block_reason': Counter(),
         'new_block': {c: [] for c in NEW_BLOCKS}, 'academic_rule_not_met': [], 'changed': Counter(),
         'added_ids': [], 'lost_ids': [], 'name_shift': {'open': [], 'submitted': []},
         'owed_after_submit': {'open': [], 'submitted': []},
         'qc_hold': {k: [] for k in QC_HOLD_KEYS}, OFFER_RNM_TO_CV: []}
    for row in cases:
        part = 'submitted' if row['submitted'] else 'open'
        t['cases'] += 1
        t[part] += 1
        _tally_qc_hold(t, row, part)
        if (row.get(OFFER_NOT_OFFICIAL) and row['old_bands'].get('pathway') == RULE_NOT_MET
                and row['new_bands'].get('pathway') == UNVERIFIABLE):
            t[OFFER_RNM_TO_CV].append(row['id'])
        if row.get('slip_ic_name_shift'):
            t['name_shift'][part].append(row['id'])
        if row.get(ACADEMIC_OWED_AFTER_SUBMIT):
            t['owed_after_submit'][part].append(row['id'])
        if part == 'open' and ACADEMIC_RULE_NOT_MET in row['new_codes']:
            t['academic_rule_not_met'].append(row['id'])
        if part == 'open':
            _tally_open_reasons(t, row)
        for card in CARDS:
            old, new = row['old_bands'].get(card), row['new_bands'].get(card)
            t['matrix'][(card, part)][(old or '-', new or '-')] += 1
            if part == 'submitted' and old != new:
                t['changed'][card] += 1
            if part == 'open':
                _tally_open_card(t, row, card)
        if part == 'submitted':
            # Review r1 finding 1: a submitted case's shadow list must equal today's exactly, so ANY code
            # added and ANY code lost is counted (not only the card codes).
            if any(c not in row['old_codes'] for c in row['new_codes']):
                t['added_ids'].append(row['id'])
            if any(c not in row['new_codes'] for c in row['old_codes']):
                t['lost_ids'].append(row['id'])
    return t


#: The QC-hold lines: a case where the live QC floor (``fact_bands.floor_facts``) holds some I/A/P fact on
#: one side and not on the other.
QC_HOLD_KEYS = ('submitted_new_qc_hold', 'submitted_lost_qc_hold', 'open_new_qc_hold', 'open_lost_qc_hold')
#: An offer carrying ``offer_not_official``: Rule not met on the live ladder, Can't verify on the P2b2 cards.
OFFER_RNM_TO_CV = 'offer_not_official_rule_not_met_to_cant_verify'


def _tally_qc_hold(t, row, part):
    held_old, held_new = set(row.get('old_held') or ()), set(row.get('new_held') or ())
    if held_new - held_old:
        t['qc_hold'][f'{part}_new_qc_hold'].append(row['id'])
    if held_old - held_new:
        t['qc_hold'][f'{part}_lost_qc_hold'].append(row['id'])


def _tally_open_card(t, row, card):
    """An open case the gate holds on this card (one of its card codes)."""
    if _new_blocked(row['new_codes'], card):
        t['card_block'][card] += 1


def _tally_open_reasons(t, row):
    """An open case's card codes, each once, with the two new blocks listed by id."""
    for code in dict.fromkeys(row['new_codes']):
        if code in CARD_BLOCK_CODES:
            t['card_block_reason'][code] += 1
            if code in NEW_BLOCKS:
                t['new_block'][code].append(row['id'])


def render_report(t) -> list:
    """The report lines: counts and application ids only."""
    lines = [f"band_shift_report live ladder vs P2b2 cards (request #90) cases={t['cases']} open={t['open']} "
             f"submitted={t['submitted']}"]
    heads = BANDS + (WAITING, '-')
    for (card, part), m in t['matrix'].items():
        lines.append(f"[{card}] {part}: old (rows) x new (columns): " + ' '.join(heads))
        for old in heads:
            cells = [m.get((old, new), 0) for new in heads]
            if any(cells):
                lines.append(f"  {old:<13}" + ' '.join(f"{n:>5}" for n in cells))
    lines.append(OLD_GATE_DROPPED)
    lines.append('open card_block ' + _key_counts(t['card_block'], CARDS))
    lines.append('open card_block_by_reason '
                 + _key_counts(t['card_block_reason'], sorted(t['card_block_reason'])))
    for code, ids in t['new_block'].items():
        lines.append(f"open {NEW_BLOCKS[code]} ({code})={len(ids)} ids=" + _comma_ids(ids))
    ids = t['academic_rule_not_met']
    lines.append(f"open {ACADEMIC_RULE_NOT_MET}={len(ids)} ids=" + _comma_ids(ids))
    for part, ids in t['name_shift'].items():
        lines.append(f"{part} academic_probable_not_certain_name_weight_2_slip_ic_not_captured={len(ids)} ids="
                     + _comma_ids(ids))
    for part, ids in t['owed_after_submit'].items():
        lines.append(f"{part} {ACADEMIC_OWED_AFTER_SUBMIT}={len(ids)} ids=" + _comma_ids(ids))
    for key, ids in t['qc_hold'].items():
        lines.append(f"{key}={len(ids)} ids=" + _comma_ids(ids))
    ids = t[OFFER_RNM_TO_CV]
    lines.append(f"{OFFER_RNM_TO_CV}={len(ids)} ids=" + _comma_ids(ids))
    lines.append('submitted changed_card ' + _key_counts(t['changed'], CARDS))
    if t['added_ids']:
        lines.append('submitted_added_block_ids=' + ','.join(str(i) for i in t['added_ids']))
    lines.append(f"submitted_added_blocks={len(t['added_ids'])}")
    if t['lost_ids']:
        lines.append('submitted_lost_block_ids=' + ','.join(str(i) for i in t['lost_ids']))
    lines.append(f"submitted_lost_blocks={len(t['lost_ids'])}")
    return lines


def _comma_ids(ids):
    return ','.join(str(i) for i in ids)


def _key_counts(counter, keys):
    return ' '.join(f"{k}={counter.get(k, 0)}" for k in keys) or '(none)'


def case_lines(row) -> list:
    """--ids: one line per case and card (id, card, old band, new band, blocked by the gate). No old_block
    since #90 P2c (``OLD_GATE_DROPPED``)."""
    part = 'submitted' if row['submitted'] else 'open'
    return [f"{row['id']}\t{part}\t{card}\t{row['old_bands'].get(card) or '-'}\t"
            f"{row['new_bands'].get(card) or '-'}\tnew_block={int(_new_blocked(row['new_codes'], card))}"
            for card in CARDS]


# ── request #90 P2f1: the INCOME-CHIP section (key document v1.2), counts only ──────────────────────────
_COLOURS = ('green', 'amber', 'red', 'grey', '-')
_IF_EARNER = '(if this parent is the earner)'


def income_case(app) -> dict:
    """One case's income chips: per income document, today's chip colour against the v1.2 colour, per chip
    key. Stored reads through the OFFICER serializer (review r1 S4: the old column is what the officer sees
    today), via the ``card_chips`` pass-through, inside the caller's read-only transaction. Returns
    ``{'id', 'submitted', 'cells': Counter((doc_type, key, old, new))}``; '-' = no chip.
    Report only: it changes no chip, no band and no block."""
    from apps.scholarship.card_chips_income import (INCOME_DOC_TYPES, _officer_serializer, income_chip_rows,
                                                    income_doc_payload)
    from apps.scholarship.document_snapshot import live_docs, snapshot_unless_open
    cells = Counter()
    s = _officer_serializer()
    with snapshot_unless_open(app):
        for dt in INCOME_DOC_TYPES:
            for doc in live_docs(app, dt):
                rows = income_chip_rows(income_doc_payload(doc, s))
                old, new = dict(rows['old']), dict(rows['new'])
                for key in list(old) + [k for k in new if k not in old]:
                    cells[(dt, key, old.get(key, '-'), new.get(key, '-'))] += 1
    return {'id': app.id, 'submitted': app.profile_completed_at is not None, 'cells': cells}


def income_tally(cases) -> dict:
    """``{(doc_type, part, key): Counter((old, new))}`` from ``income_case`` rows, open and submitted apart.
    Pure."""
    t = {}
    for row in cases:
        part = 'submitted' if row['submitted'] else 'open'
        for (dt, key, old, new), n in row['cells'].items():
            t.setdefault((dt, part, key), Counter())[(old, new)] += n
    return t


def render_income(t) -> list:
    """The income-chip lines: an old (rows) x v1.2 (columns) colour matrix per document type, part and chip
    key, in the order of the income document types. Counts only.

    Review r2 S-B: the payload serves no declared earner, so a birth certificate is counted for BOTH parents;
    its ``relationship_mother`` / ``relationship_father`` keys are labelled "(if this parent is the earner)"
    so the counts are not read as two real Relationship chips (needs a served field: the declared earner)."""
    from apps.scholarship.card_chips_income import INCOME_DOC_TYPES
    lines = ['income_chips key document v1.2 (request #90 P2f1): old chip colour (rows) x v1.2 chip colour '
             '(columns): ' + ' '.join(_COLOURS)]
    order = {dt: i for i, dt in enumerate(INCOME_DOC_TYPES)}
    for dt, part, key in sorted(t, key=lambda k: (order.get(k[0], 99), k[1] != 'open', k[2])):
        m = t[(dt, part, key)]
        label = f"{key} {_IF_EARNER}" if key.startswith('relationship_') else key
        lines.append(f"[income {dt}] {part} {label}:")
        for old in _COLOURS:
            cells = [m.get((old, new), 0) for new in _COLOURS]
            if any(cells):
                lines.append(f"  {old:<6}" + ' '.join(f"{n:>5}" for n in cells))
    return lines


# ── owner decision idA (11 Dec): the IC No weight move, old rule against new, counts and ids only ─────────
def _pre_ida_no_ic_number(rows, ic_key, track=None, no_ic_flag=False) -> bool:
    """The rule before idA: ANY grey (or absent) IC No moved its weight onto Name (whatever the track,
    the reason or the entry flags)."""
    row = next((r for r in rows if r[0] == ic_key), None)
    return row is None or row[1] == 'unknown'


def ic_weight_move_case(app) -> dict:
    """One case's I/A/P card-points bands under the old and the new IC No weight move. Stored reads only,
    inside the caller's read-only transaction; the old rule is patched in for ONE call."""
    from unittest import mock

    from apps.scholarship import card_points
    from apps.scholarship.card_chips import card_scores, verdict_rule_codes
    from apps.scholarship.verdict_engine import build_verdict
    codes = verdict_rule_codes(build_verdict(app))
    new = card_scores(app, codes)
    # The old side reuses the rule codes of the NEW-rule verdict. Safe: card_scores reads only the pathway /
    # course rule codes and higher_results_missing, which come from the rules, never from a card-points band
    # (the codes the ladder adds from a band, e.g. ic_low_confidence, are not read), so only the bands differ.
    with mock.patch.object(card_points, '_no_ic_number', _pre_ida_no_ic_number):
        old = card_scores(app, codes)
    return {'id': app.id, 'submitted': app.profile_completed_at is not None,
            'old': {c: (old.get(c) or {}).get('band') for c in CARDS},
            'new': {c: (new.get(c) or {}).get('band') for c in CARDS}}


def render_ic_weight_move(cases) -> list:
    """``[idA] <card> <part> <old> -> <new>: N ids=...`` per changed pair, then the totals. Pure."""
    pairs = {}
    for row in cases:
        part = 'submitted' if row['submitted'] else 'open'
        for card in CARDS:
            old, new = row['old'].get(card), row['new'].get(card)
            if old != new:
                pairs.setdefault((card, part, old or '-', new or '-'), []).append(row['id'])
    lines = ['ic_weight_move owner decision idA: card-points band, old IC No weight move -> new']
    for (card, part, old, new), ids in sorted(pairs.items()):
        lines.append(f"[idA] {card} {part} {old} -> {new}: {len(ids)} ids=" + _comma_ids(ids))
    changed = {i for ids in pairs.values() for i in ids}
    lines.append(f"ic_weight_move_cases={len(cases)} changed={len(changed)}")
    return lines


class Command(BaseCommand):
    help = "Band-shift report: live ladder vs P2b2 cards (read-only; counts and ids only)."

    def add_arguments(self, parser):
        parser.add_argument('--counts', action='store_true', help='Counts only (the default).')
        parser.add_argument('--ids', default='', help='Comma-separated application ids: just these.')
        parser.add_argument('--allow-sqlite', action='store_true', help=argparse.SUPPRESS)
        parser.add_argument('--ic-weight-move', action='store_true',
                            help='Only the idA section: I/A/P bands, old vs new IC No weight move.')
        parser.add_argument('--income-switch', action='store_true',
                            help='Only the Income switch section: the live Income band vs the card points.')

    def handle(self, *args, **opts):
        from apps.scholarship.eval.offer_s4_dry_run import read_only_rollback
        from apps.scholarship.models import ScholarshipApplication
        ids = [int(x) for x in (opts['ids'] or '').split(',') if x.strip()]
        if opts.get('ic_weight_move'):
            return self._ic_weight_move(ids, opts)
        if opts.get('income_switch'):
            return self._income_switch(ids, opts)
        rows, errors, submitted_errors = [], [], []
        income_rows, income_failed = [], []     # P2f1: the income chips, apart (never the exit code)
        with read_only_rollback(allow_sqlite=opts['allow_sqlite']):
            qs = ScholarshipApplication.objects.filter(
                Q(status='shortlisted') | Q(profile_completed_at__isnull=False))
            if ids:
                qs = qs.filter(id__in=ids)
            for app in qs.select_related('profile').order_by('id'):
                try:
                    with transaction.atomic():    # a savepoint: one bad case never poisons the next
                        rows.append(compare_case(app))
                except Exception as exc:   # one bad case never stops the report; the class only, no text
                    errors.append(f"{app.id}:{type(exc).__name__}")
                    if app.profile_completed_at is not None:
                        submitted_errors.append(app.id)
                try:
                    with transaction.atomic():    # its own savepoint: never touches the checks above
                        income_rows.append(income_case(app))
                except Exception as exc:   # id and class only (review r1 S9); never sets the exit code
                    income_failed.append(f"{app.id}:{type(exc).__name__}")
        if ids:
            for row in rows:
                for line in case_lines(row):
                    self.stdout.write(line)
        t = band_shift_tally(rows)
        for line in render_report(t):
            self.stdout.write(line)
        self.stdout.write(f"errors={len(errors)}" + (' ' + ','.join(errors) if errors else ''))
        # Review r2 nit n2: an errored case is in none of the checks above, so a submitted one is named and
        # any error fails the run.
        self.stdout.write(f"submitted_errors={len(submitted_errors)} ids=" + _comma_ids(submitted_errors))
        # P2f1: the income-chip section comes AFTER every existing line, so those lines are unchanged.
        for line in render_income(income_tally(income_rows)):
            self.stdout.write(line)
        self.stdout.write(f"income_chip_failed={len(income_failed)} ids=" + _comma_ids(income_failed))
        if t['added_ids'] or t['lost_ids'] or errors:
            sys.exit(1)

    def _ic_weight_move(self, ids, opts):
        """The idA section alone."""
        self._section('ic_weight_move', ic_weight_move_case, render_ic_weight_move, ids, opts)

    def _income_switch(self, ids, opts):
        """The Income switch section alone (its old side is report only: ``eval.income_band_before``)."""
        from apps.scholarship.eval.income_band_before import income_switch_case, render_income_switch
        self._section('income_switch', income_switch_case, render_income_switch, ids, opts)

    def _section(self, name, case, render, ids, opts):
        """One section alone (read-only, one rolled-back transaction); never sets the exit code."""
        from apps.scholarship.eval.offer_s4_dry_run import read_only_rollback
        from apps.scholarship.models import ScholarshipApplication
        rows, failed = [], []
        with read_only_rollback(allow_sqlite=opts['allow_sqlite']):
            qs = ScholarshipApplication.objects.filter(
                Q(status='shortlisted') | Q(profile_completed_at__isnull=False))
            if ids:
                qs = qs.filter(id__in=ids)
            for app in qs.select_related('profile').order_by('id'):
                try:
                    with transaction.atomic():
                        rows.append(case(app))
                except Exception as exc:   # id and class only
                    failed.append(f"{app.id}:{type(exc).__name__}")
        for line in render(rows):
            self.stdout.write(line)
        self.stdout.write(f"{name}_failed={len(failed)} ids=" + _comma_ids(failed))
