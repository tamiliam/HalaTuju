"""Read-only band-shift report for request #90 Phase 2 (P2a): what the key document v1.1 cards would
change, before any of it goes live. Key document: halatuju_api/docs/card-points-system.html.

Old side: today's bands (``fact_bands(build_verdict(app))``) and today's gate (``consent_blockers(app)``).
New side: the shadow cards (``card_chips.shadow_scores`` -> ``card_points``) and the shadow gate
(``card_blocks.shadow_consent_blockers``). Identity, Academic and Pathway only (Income is P2f).

Per card it prints an old x new band count matrix, split into open cases (``profile_completed_at`` IS
NULL) and submitted cases. Open: how many gain or lose a block, by reason code, with the two new blocks
(owner rulings Q2 and Q3: every red card blocks) counted on their own lines, and every open Academic
Rule not met on its own line. Submitted: how many have a changed card, and the lines
``submitted_added_blocks=N`` and ``submitted_lost_blocks=M`` (a submitted case's shadow list must equal
today's list exactly); the command exits 1 when N or M > 0 (a submitted student blocked anew, or freed
from a block today's gate keeps, must never happen). Both parts: the Academic cards that are Probable only because Name carries
weight 2 on a slip whose printed IC our read does not keep (``slip_ic_not_captured``).

PRIVACY: counts and application ids only. Never a name, an IC, an email, a phone or document text.
READ-ONLY: ONE read-only transaction, always rolled back, with every write, storage and AI door shut
(``eval.offer_s4_dry_run.read_only_rollback``). Stored reads only: no re-extraction, no paid call.

    python manage.py band_shift_report                  # --counts (the default): every case
    python manage.py band_shift_report --ids 5,19,28    # just these, one line per case and card
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q

from apps.scholarship.card_blocks import (ACADEMIC_RULE_NOT_MET, CARDS, CARD_BLOCK_CODES, NEW_BLOCKS,
                                          old_card_blocked)
from apps.scholarship.fact_bands import BANDS, PROBABLE, RULE_NOT_MET, UNVERIFIABLE

WAITING = 'waiting'   # report display only, never stored, never a band (ruling Q4)

_STPM = 'stpm'


def compare_case(app) -> dict:
    """One case, old side against new side. Reads only; the caller holds the read-only transaction."""
    from apps.scholarship.card_blocks import shadow_consent_blockers
    from apps.scholarship.card_chips import shadow_scores
    from apps.scholarship.document_snapshot import snapshot_unless_open
    from apps.scholarship.fact_bands import fact_bands
    from apps.scholarship.services import consent_blockers
    from apps.scholarship.verdict_engine import build_verdict
    with snapshot_unless_open(app):
        verdict = build_verdict(app)
        old_bands = fact_bands(verdict)
        old_codes = list(consent_blockers(app))
        scores = shadow_scores(app, verdict)
        # Normalised as the live ``_offer_blocks`` reads it (review r1 nit 4).
        pathway = (getattr(app, 'chosen_pathway', '') or '').strip().lower()
        stpm_red = pathway == _STPM and bool(scores.get('pathway', {}).get('type_red'))
        new_codes = shadow_consent_blockers(app, scores, old_codes, stpm_offer_type_red=stpm_red)
        unguarded = shadow_consent_blockers(_Open(), scores, old_codes, stpm_offer_type_red=stpm_red)
    acad = scores.get('academic') or {}
    return {'id': app.id, 'submitted': app.profile_completed_at is not None,
            'old_bands': {c: old_bands.get(c) for c in CARDS},
            'new_bands': {c: _shown_band(scores.get(c)) for c in CARDS},
            'old_codes': old_codes, 'new_codes': new_codes, 'unguarded_codes': unguarded,
            'slip_ic_name_shift': _shown_band(acad) == PROBABLE and bool(acad.get('slip_ic_name_shift'))}


def _shown_band(score):
    """The new band as the report shows it: 'waiting' (a display word, ruling Q4) when a document is still
    being read and the card is not red anyway; None when the card is not asked for."""
    if not score:
        return None
    if score.get('waiting') and score['band'] not in (UNVERIFIABLE, RULE_NOT_MET):
        return WAITING
    return score['band']


class _Open:
    """A stand-in with no submit stamp: what the cards would block WITHOUT the after-submit guard."""
    profile_completed_at = None


def _new_blocked(codes, card):
    return any(c.startswith(card + '_') for c in codes if c in CARD_BLOCK_CODES)


def band_shift_tally(cases) -> dict:
    """The counts of the report, from ``compare_case`` rows. Pure."""
    t = {'cases': 0, 'open': 0, 'submitted': 0,
         'matrix': {(card, part): Counter() for card in CARDS for part in ('open', 'submitted')},
         'gain': Counter(), 'lose': Counter(), 'gain_reason': Counter(), 'lose_reason': Counter(),
         'new_block': {c: [] for c in NEW_BLOCKS}, 'academic_rule_not_met': [], 'changed': Counter(),
         'would_block': 0, 'added_ids': [], 'lost_ids': [], 'name_shift': {'open': [], 'submitted': []}}
    for row in cases:
        part = 'submitted' if row['submitted'] else 'open'
        t['cases'] += 1
        t[part] += 1
        if row.get('slip_ic_name_shift'):
            t['name_shift'][part].append(row['id'])
        if part == 'open' and ACADEMIC_RULE_NOT_MET in row['new_codes']:
            t['academic_rule_not_met'].append(row['id'])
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
            if any(_new_blocked(row['unguarded_codes'], c) and not old_card_blocked(row['old_codes'], c)
                   for c in CARDS):
                t['would_block'] += 1
    return t


def _tally_open_card(t, row, card):
    was, now = old_card_blocked(row['old_codes'], card), _new_blocked(row['new_codes'], card)
    if now and not was:
        t['gain'][card] += 1
        for code in row['new_codes']:
            if code in CARD_BLOCK_CODES and code.startswith(card + '_'):
                t['gain_reason'][code] += 1
                if code in NEW_BLOCKS:
                    t['new_block'][code].append(row['id'])
    elif was and not now:
        t['lose'][card] += 1
        for code in row['old_codes']:
            if code in _old_codes_of(card):
                t['lose_reason'][code] += 1


def _old_codes_of(card):
    from apps.scholarship.card_blocks import OLD_CARD_CODES
    return OLD_CARD_CODES[card]


def render_report(t) -> list:
    """The report lines: counts and application ids only."""
    lines = [f"band_shift_report key document v1.1 (request #90) cases={t['cases']} open={t['open']} "
             f"submitted={t['submitted']}"]
    heads = BANDS + (WAITING, '-')
    for (card, part), m in t['matrix'].items():
        lines.append(f"[{card}] {part}: old (rows) x new (columns): " + ' '.join(heads))
        for old in heads:
            cells = [m.get((old, new), 0) for new in heads]
            if any(cells):
                lines.append(f"  {old:<13}" + ' '.join(f"{n:>5}" for n in cells))
    lines.append('open gain_block ' + _key_counts(t['gain'], CARDS))
    lines.append('open lose_block ' + _key_counts(t['lose'], CARDS))
    lines.append('open gain_block_by_reason ' + _key_counts(t['gain_reason'], sorted(t['gain_reason'])))
    lines.append('open lose_block_by_reason ' + _key_counts(t['lose_reason'], sorted(t['lose_reason'])))
    for code, ids in t['new_block'].items():
        lines.append(f"open {NEW_BLOCKS[code]} ({code})={len(ids)} ids=" + _comma_ids(ids))
    ids = t['academic_rule_not_met']
    lines.append(f"open {ACADEMIC_RULE_NOT_MET}={len(ids)} ids=" + _comma_ids(ids))
    for part, ids in t['name_shift'].items():
        lines.append(f"{part} academic_probable_not_certain_name_weight_2_slip_ic_not_captured={len(ids)} ids="
                     + _comma_ids(ids))
    lines.append('submitted changed_card ' + _key_counts(t['changed'], CARDS))
    lines.append(f"submitted_would_block_without_guard={t['would_block']}")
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
    """--ids: one line per case and card (id, card, old band, new band, blocked old / new)."""
    part = 'submitted' if row['submitted'] else 'open'
    return [f"{row['id']}\t{part}\t{card}\t{row['old_bands'].get(card) or '-'}\t"
            f"{row['new_bands'].get(card) or '-'}\told_block={int(old_card_blocked(row['old_codes'], card))}"
            f"\tnew_block={int(_new_blocked(row['new_codes'], card))}" for card in CARDS]


class Command(BaseCommand):
    help = "Band-shift report for the key document v1.1 cards (read-only; counts and ids only)."

    def add_arguments(self, parser):
        parser.add_argument('--counts', action='store_true', help='Counts only (the default).')
        parser.add_argument('--ids', default='', help='Comma-separated application ids: just these.')
        parser.add_argument('--allow-sqlite', action='store_true', help=argparse.SUPPRESS)

    def handle(self, *args, **opts):
        from apps.scholarship.eval.offer_s4_dry_run import read_only_rollback
        from apps.scholarship.models import ScholarshipApplication
        ids = [int(x) for x in (opts['ids'] or '').split(',') if x.strip()]
        rows, errors = [], []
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
        if ids:
            for row in rows:
                for line in case_lines(row):
                    self.stdout.write(line)
        t = band_shift_tally(rows)
        for line in render_report(t):
            self.stdout.write(line)
        self.stdout.write(f"errors={len(errors)}" + (' ' + ','.join(errors) if errors else ''))
        if t['added_ids'] or t['lost_ids']:
            sys.exit(1)
