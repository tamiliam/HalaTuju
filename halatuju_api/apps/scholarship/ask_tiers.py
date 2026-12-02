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
front end, and (Income 2b) by the student's list view to hide a covered Useful twin, and by nothing
else: no verdict, stage, score, gate or hold reads it (a test pins that).
"""
from .check2_specs import DOC_TIERS, IMPORTANT, USEFUL

__all__ = ['IMPORTANT', 'USEFUL', 'weight_for', 'hide_covered_twins']


def weight_for(item):
    """``'useful'`` for a Check 2 document ask the approved table marks Useful; else ``'important'``."""
    if item.source == 'check2' and item.kind == 'doc' and DOC_TIERS.get(item.code) == USEFUL:
        return USEFUL
    return IMPORTANT


def _member(item):
    member = (item.params or {}).get('household_member')
    return member if isinstance(member, str) else ''


def hide_covered_twins(open_items):
    """Income Sprint 2b (owner item C): drop a Useful ask that an open Important ask already covers.

    A reviewer who asks by hand for a document (say the father's EPF) makes an Important officer
    ask, while the Check 2 Useful ask for the same document may still be open: the student would
    see the same document twice. So a Useful document ask is left out of the STUDENT's open list
    when an open Important document ask names the same ``doc_type`` and, if that ask names a
    household member, the same member. An Important ask with no member covers every Useful ask of
    its type. Order is kept.

    Display only, on the student's list: the item stays open in the database, the reviewer still
    sees both, and nothing here touches a verdict, a hold or reviewer assignment
    (``_NON_HOLDING_CODES`` is unchanged). Pass OPEN items only.
    """
    covers = [(i.doc_type, _member(i)) for i in open_items
              if i.kind == 'doc' and i.doc_type and weight_for(i) == IMPORTANT]
    if not covers:
        return list(open_items)

    def covered(item):
        if item.kind != 'doc' or weight_for(item) != USEFUL:
            return False
        return any(doc_type == item.doc_type and (not member or member == _member(item))
                   for doc_type, member in covers)

    return [i for i in open_items if not covered(i)]
