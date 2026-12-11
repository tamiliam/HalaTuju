"""Data Safety S2 (roadmap F2-F5, F10, F16; owner decision D2 = A, 11 Dec 2026): a blank never
overwrites a saved answer.

THE RULE, ONE HOME (`keep_unless_blank`): in a normal save, a BLANK incoming value (``None``, a
blank or spaces-only string, ``{}`` or ``[]``; `profile_sync_rule.is_empty`, the S1 definition)
never replaces a saved non-blank one. A real new value still wins, and so does a 0 or a False: those
are answers, not blanks. The rule only REFUSES writes; it never writes anything itself, so data
already stored reads exactly as before.

DELIBERATE CLEARING (D2): only an OPTIONAL field can be cleared, and only when the payload names it
in its explicit clear flag (``clear_fields``, a list of field names; never a column). A required
field cannot be cleared by a blank at all: the student changes it to another real value instead. A
clear flag naming a required field is ignored. Each door lists its own optional fields.

Derived clears need no flag: an ``*_occupation_other`` text stops applying when the same write
(or the saved row) gives that parent an occupation other than ``'other'``
(`occupation_other_clears`); a new pathway, or turning uncertain, lets the answers that hung on the
old choice go (`pathway_clears`). Readers only show the text beside ``'other'``
(`family.occupation_label`).

Used by: `PUT /profile/` (`views/profile.py`), the story/details PATCH (`scholarship.services.details`),
the two-way family roster and pathway copies (`scholarship.family_copy`), the school guard
(`results_switch.keep_stored_on_blank`) and, for the grade maps, the backstop's clear
(`grade_map_backstop.keep_stored_groups`).
"""
from .profile_sync_rule import is_empty

#: The explicit clear flag's payload key (write-only, never a column).
CLEAR_KEY = 'clear_fields'

#: The parent occupation codes whose free-text "other" box depends on them.
_OCCUPATION_OTHER = {'father_occupation_other': 'father_occupation',
                     'mother_occupation_other': 'mother_occupation'}


def overwrites_with_blank(saved, incoming):
    """True when writing ``incoming`` would replace the saved non-blank answer with a blank."""
    return is_empty(incoming) and not is_empty(saved)


def keep_unless_blank(saved, incoming):
    """The value to store: ``incoming``, unless it is blank and ``saved`` is not (then ``saved``)."""
    return saved if overwrites_with_blank(saved, incoming) else incoming


def requested_clears(data):
    """The field names the explicit clear flag in ``data`` asks to clear, as a frozenset (``data`` is
    not changed: the serializers declare the flag write-only and drop it). A missing or malformed
    flag asks for nothing."""
    raw = data.get(CLEAR_KEY) if hasattr(data, 'get') else None
    if hasattr(data, 'getlist') and isinstance(raw, str):
        raw = data.getlist(CLEAR_KEY)                 # a form-encoded QueryDict repeats the key
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return frozenset()
    return frozenset(name for name in raw if isinstance(name, str))


def occupation_other_clears(stored, data):
    """The ``*_occupation_other`` fields whose blank may pass: the parent's occupation, as this write
    leaves it, is not ``'other'``, so the free text no longer applies. A BLANK incoming occupation is
    refused by the guard, so it counts as the stored one (review round 1: a blank job must not take
    the saved "other" text with it)."""
    out = set()
    for other, code in _OCCUPATION_OTHER.items():
        saved = getattr(stored, code, '')
        occupation = keep_unless_blank(saved, data[code]) if code in data else saved
        if (occupation or '') != 'other':
            out.add(other)
    return frozenset(out)


#: The pathway answers that depend on the chosen pathway / on being certain (`PathwayPicker` blanks
#: them when the student changes her choice, review round 1).
_PATHWAY_DEPENDANTS = ('pre_u_track', 'pre_u_institution', 'chosen_programme')
_CERTAIN_DEPENDANTS = ('chosen_pathway', 'chosen_programme')


def pathway_clears(stored, data):
    """The pathway fields whose blank may pass because the student changed what they hang on, in the
    same write: a NEW non-blank ``chosen_pathway`` lets its track, place and programme go; a
    ``pathway_certainty`` turning to ``'uncertain'`` lets the chosen pathway and programme go. A real
    change always goes through (owner rule); a stale blank alone still never does."""
    out = set()
    new_pathway = data.get('chosen_pathway')
    if not is_empty(new_pathway) and new_pathway != getattr(stored, 'chosen_pathway', None):
        out.update(_PATHWAY_DEPENDANTS)
    if data.get('pathway_certainty') == 'uncertain' \
            and getattr(stored, 'pathway_certainty', None) != 'uncertain':
        out.update(_CERTAIN_DEPENDANTS)
    return frozenset(out)


def drop_blank_overwrites(stored, data, fields, clearable=(), clear=()):
    """Remove from ``data`` every field of ``fields`` whose blank would overwrite the value saved on
    ``stored``, unless the field is OPTIONAL (in ``clearable``) AND named in ``clear``. Changes
    ``data`` in place; returns the refused field names (names only, for tests and log lines)."""
    if stored is None:
        return ()
    allowed = frozenset(clearable) & frozenset(clear)
    refused = []
    for field in fields:
        if field in data and field not in allowed \
                and overwrites_with_blank(getattr(stored, field, None), data[field]):
            data.pop(field)
            refused.append(field)
    return tuple(refused)
