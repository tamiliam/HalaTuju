"""Data Safety S1 v2: a save never wipes a whole GROUP of stored grades by leaving it out.

THE DELETION PATH (confirmed in the web code, 10 Dec 2026): a results page that mounted before the
server profile reached the browser shows the 4 compulsory SPM grades and BLANK stream / elective
slots. The form lets the student save with only the compulsory four, and that 4-key map used to
replace the stored 8: every stream and elective grade was gone, and with it eligibility and merit.

THE RULE (`keep_stored_groups`, ONE home; runs in `ProfileUpdateSerializer.validate` FIRST, so it
covers `POST /profile/sync/` from every source AND `PUT /profile/`, and every later rule - the switch
to SPM's clear, one higher qualification at a time, the stale-resend drops - still has the last
word). Each grade map has a protected group:

* ``grades`` and ``spm_prereq_grades`` (SPM): the subjects OUTSIDE the four compulsory ones
  (`SPM_CORE_KEYS`: stream / aliran and electives);
* ``stpm_grades``: the subjects other than Pengajian Am (`stpm_subjects.PENGAJIAN_AM`).

If the incoming map is NOT EMPTY and carries NONE of the protected group while the stored map holds
some, the stored protected entries are merged back in (the incoming core / PA grades still win).
If the incoming map carries ANY protected key, it replaces as typed: a deliberate swap or drop of one
subject (STPM 4 -> 3 included) still saves. So does a ``spm_prereq_grades`` saved beside a
``spm_stream`` other than the stored one (review round 1): the SPM block deletes the old stream's
grades when the stream changes, and they must not come back under the new stream.

THE MAIN SPM ``grades`` MAP (review rounds 1 and 2): the grades page deletes the old stream's
grades on a stream change and saves the stream list it holds, ``[]`` when no new stream subject is
graded yet; the server keeps no stream column for this map. So when the STORED ``stream_subjects``
names the stream, a page save, an unmarked sync and PUT write the map as typed: merging there would
bring removed stream grades back into SPM course eligibility. When the stored list is EMPTY (a
legacy row: the page shows blank stream slots and filters those grades out, so a core-only save
is the blank-section wipe), the map is backstopped from every source. The sign-in resend is
always backstopped. An EMPTY map is a deliberate whole clear (the existing
demotion door, `_never_demote_held_results`; the forms never send one) and passes as typed.

THE LISTS THAT NAME THE GROUP stay with it: when a map's group is merged back, an EMPTY
``stream_subjects`` / ``elective_subjects`` (beside ``grades``) or ``spm_elective_subjects`` /
``spm_stream`` (beside ``spm_prereq_grades``) in the same write is dropped, so the stored lists stand
and merit keeps reading the same stream (an empty stream list sends it back to a guess).

`SPM_CORE_KEYS` mirrors the web's `SPM_PREREQ_COMPULSORY` / `subjects.ts` ``core: true``; the test
`tests/test_grade_map_backstop.py` reads that file and fails on any difference.
"""
from .profile_sync_rule import SIGNIN, is_empty
from .stpm_subjects import PENGAJIAN_AM

#: The four compulsory SPM subjects, profile keys (web `subjects.ts`; pinned by the drift test).
SPM_CORE_KEYS = frozenset({'bm', 'eng', 'math', 'hist'})

#: Backstopped on the sign-in resend, else only while the stored stream list is empty (module note).
_SIGNIN_ONLY = frozenset({'grades'})
#: field -> (is this key in the PROTECTED group?, the lists that name that group, the stream column)
_MAPS = {
    'grades': (lambda k: k not in SPM_CORE_KEYS, ('stream_subjects', 'elective_subjects'), None),
    'spm_prereq_grades': (lambda k: k not in SPM_CORE_KEYS, ('spm_elective_subjects', 'spm_stream'),
                          'spm_stream'),
    'stpm_grades': (lambda k: k != PENGAJIAN_AM, (), None),
}


def _stream_changed(instance, attrs, stream):
    """The same write picks ANOTHER stream: the old stream's grades were removed on purpose."""
    if stream is None or is_empty(attrs.get(stream)):
        return False
    return attrs[stream] != (getattr(instance, stream, None) or '')


def _carried(value):
    """A key counts as sent only with a grade beside it."""
    return value not in (None, '')


def removed_subjects(field, clear, source=None):
    """The subjects of ``field`` the save named as removed (``'<map>:<subject>'`` entries); none on
    the sign-in resend. Also read by the held-results lock (`results_switch.keep_locked_on_blank`)."""
    if source == SIGNIN:
        return frozenset()
    prefix = field + ':'
    return frozenset(name[len(prefix):] for name in clear if name.startswith(prefix))


def keep_stored_groups(instance, attrs, source=None, clear=frozenset()):
    """Merge back a stored protected group the incoming map left out (see the module note).
    ``source`` is the sync marker (`profile_sync_rule.source_of`; None for PUT). ``clear`` is the
    save's explicit clear flag (Data Safety S2, owner D2): an entry ``'<map>:<subject>'`` is a
    deliberate removal of that one subject (the last elective included), so it is not merged back;
    the map's other stored subjects still are (review round 1: never a whole map). Never on the
    sign-in resend. Changes ``attrs`` in place; returns the names of the maps it merged into."""
    if instance is None or getattr(instance, 'pk', None) is None:
        return []
    merged = []
    for field, (protected, companions, stream) in _MAPS.items():
        removed = removed_subjects(field, clear, source)
        incoming = attrs.get(field)
        stored = getattr(instance, field, None)
        if not isinstance(incoming, dict) or not incoming or not isinstance(stored, dict) \
                or (field in _SIGNIN_ONLY and source != SIGNIN
                    and not is_empty(getattr(instance, 'stream_subjects', None))):
            continue
        if any(protected(k) and _carried(v) for k, v in incoming.items()) \
                or _stream_changed(instance, attrs, stream):
            continue                                  # the group was sent, or a new stream: as typed
        kept = {k: v for k, v in stored.items() if protected(k) and _carried(v) and k not in removed}
        if not kept:
            continue
        attrs[field] = {**incoming, **kept}           # no protected grade was sent to lose
        merged.append(field)
        for name in companions:
            if name in attrs and is_empty(attrs[name]):
                attrs.pop(name)
    return merged
