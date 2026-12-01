"""Income Sprint 2: the tier of an Action Centre item, Important or Useful (owner-approved 2 Dec 2026).

The owner's three document tiers (income roadmap, amendment point 6): Required documents are asked
in Check 1 and block Submit (not here); every Check 2 document ask is either Important (a firm tone,
shown first) or Useful (a light tone, shown after, muted and folded, left out of the student's
progress bar). The approved table is ``docs/plans/income/income_s2_tier_table.md``.

Computed on read, never stored (no migration). The rule:

- a Check 2 document ask reads its tier from ``check2_specs.DOC_TIERS`` (table section A);
- a system ticket (table section B, and the reviewer-only document tickets) is Important;
- an officer's request (table section C) is Important, whatever document it names;
- every question (a clarify, a confirm, an explanation) is Important: questions keep today's place.

The tier changes the tone, the order and the fold ONLY. It is read by the serializer for the
front end and by nothing else: no verdict, stage, score, gate or hold reads it (a test pins that).
"""
from .check2_specs import DOC_TIERS, IMPORTANT, USEFUL

__all__ = ['IMPORTANT', 'USEFUL', 'weight_for']


def weight_for(item):
    """``'useful'`` for a Check 2 document ask the approved table marks Useful; else ``'important'``."""
    if item.source == 'check2' and item.kind == 'doc' and DOC_TIERS.get(item.code) == USEFUL:
        return USEFUL
    return IMPORTANT
