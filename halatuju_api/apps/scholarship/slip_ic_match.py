"""TD-1044 part B: the IC number a results slip or a higher result prints, against the student's own IC.

The stored read carries the IC in ``vision_fields['fields']['nric']`` and, on a read the slip IC reader
(``slip_ic``, part A) took part in, its stamp (``slip_ic.STAMP_KEY``) and the source of the number
(``slip_ic.SOURCE_KEY``: ``'parser'`` the exam parser read it, ``'label'`` the one IC printed next to its
label, ``'only'`` the one IC printed with no label near it, ``''`` no single IC found).

`slip_ic_colour` answers ``(colour, reason)``, colour ``'green'`` / ``'grey'`` / ``'red'``, under the lead's
rulings (16 Dec 2026):

1. Only a STAMPED read is trusted. An unstamped read (every older read, even an older SPM certificate or
   STPM read that holds an IC) is grey, as before part B (``'not_stamped'``).
2. Source ``'parser'`` or ``'label'``: the same number is green (``'match'``); 2 or more digits apart is red
   (``'mismatch'``).
3. Source ``'only'``: the same number is green; any other number is grey (``'only_differs'``): an unlabelled
   number may be someone else's on the page, never proof of a wrong person.
4. Exactly one digit apart (any source) is grey (``'one_digit'``): a misread by us must not punish her.
5. A stamped read with no IC is grey (``'no_ic'``).

Two more greys keep a misread from ever reading red: no IC on her profile to compare (``'no_ref'``), and a
number that is not 12 digits on either side (``'not_whole'``). An unknown source is grey too
(``'not_stamped'``: a source this module does not know is not trusted). Digits only are compared: a parser
IC may be 12 digits with no dashes, a pick is ``xxxxxx-xx-xxxx``.

`slip_ic_status` turns the colour into the engine word the academic checks serve beside it (``nric_status``:
'match' / 'mismatch' / '' for grey). Pure: no database, no storage, no logging (an IC number is personal
data; nothing here returns or prints the number).
"""
from .slip_ic import SOURCE_KEY, STAMP_KEY

GREEN, GREY, RED = 'green', 'grey', 'red'

#: The sources whose differing number is a wrong person (ruling 2); 'only' never is (ruling 3).
_LABELLED = frozenset({'parser', 'label'})
_KNOWN_SOURCES = _LABELLED | {'only', ''}
_STAMP_PREFIX = 'slip_ic '
_ENGINE_WORD = {GREEN: 'match', RED: 'mismatch', GREY: ''}


def _stamped(vf) -> bool:
    stamp = vf.get(STAMP_KEY)
    return isinstance(stamp, str) and stamp.startswith(_STAMP_PREFIX) and vf.get(SOURCE_KEY) in _KNOWN_SOURCES


def slip_ic_colour(vision_fields, applicant_nric) -> tuple:
    """``(colour, reason)`` of a results document's IC against the student's own (rulings above)."""
    from .vision.names import _canonical_nric, nric_close, nric_match   # lazy: vision imports higher_results
    vf = vision_fields if isinstance(vision_fields, dict) else {}
    if not _stamped(vf):
        return GREY, 'not_stamped'
    fields = vf.get('fields') if isinstance(vf.get('fields'), dict) else {}
    read = str(fields.get('nric') or '').strip()
    own = str(applicant_nric or '').strip()
    if not read:
        return GREY, 'no_ic'
    if not own:
        return GREY, 'no_ref'
    if len(_canonical_nric(read)) != 12 or len(_canonical_nric(own)) != 12:
        return GREY, 'not_whole'
    if nric_match(read, own):
        return GREEN, 'match'
    if nric_close(read, own):
        return GREY, 'one_digit'
    if vf.get(SOURCE_KEY) in _LABELLED:
        return RED, 'mismatch'
    return GREY, 'only_differs'


def slip_ic_status(vision_fields, applicant_nric) -> dict:
    """``{'nric_status', 'nric_reason'}`` for an academic check: the engine word ('match' / 'mismatch' /
    '' for grey) and the reason of `slip_ic_colour`."""
    colour, reason = slip_ic_colour(vision_fields, applicant_nric)
    return {'nric_status': _ENGINE_WORD[colour], 'nric_reason': reason}
