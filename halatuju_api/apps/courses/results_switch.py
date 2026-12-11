"""The STPM / higher → SPM switch (pre-U sprint, owner decision B, 2026-11-26).

`ProfileUpdateSerializer._never_demote_held_results` keeps a profile on the tertiary results it
holds, whatever a write claims — a stale browser must never demote a student. That guard stays for
EVERY write. The one door through it is a write that carries ALL of:

* ``clear_held_results: true`` — sent only by the onboarding sync after the student said "Yes,
  continue with SPM" on /onboarding/exam-type AND then saved their SPM grades (the sign-in door
  never sends it, `resultsSync.signInResultsFields`);
* ``results_exam_type: 'spm'`` and non-empty SPM ``grades`` in the same payload.

Then the held STPM / Matriculation / Asasi / Diploma results are cleared IN THE ATTRS (so they win
over a stale browser copy riding in the same sync), before the serializer's bookkeeping, and the
guard reads the switch as a profile that no longer holds tertiary results. A flag with no SPM
grades beside it clears nothing. Leaving midway sends nothing, so nothing changes.

⚠ A STUDENT WITH A SUBMITTED CASE THAT RESTS ON THE HELD RESULTS IS REFUSED (400
``held_results_locked``; owner ruling 11 Dec 2026, Data Safety S3). Until Submit she may switch,
with the warning: a draft (an application never submitted) never locks. "Submitted" is S1's test
(`profile_sync_rule.submitted_q`: ``first_submitted_at``, ``profile_completed_at`` or a status only a
submitted case reaches). A submitted case locks until it ENDS: withdrawn, expired, or rejected and
not reopened. A CLOSED one locks only when it was ever awarded (review round 1, the lead's decision,
the same award test as the student delete; `locking_q`), and a REOPENED rejected one locks (still 'rejected', with ``decision_reopened_at`` set, `services/decline`;
it is about to be decided again, round 2). The verdict, the officer's case page and the documents
were all built on the held results, and they must never change silently. Moving UP (SPM to STPM or
the third route) is not a clear and is never locked.
`held_results_locked` is served on GET /profile/ so the dialog says so instead of offering the
switch, and the F8 clear below reads the same rule; this module is the rule, the web only reads it.

⚠ THE CLEARED RESULTS STAY CLEARED (review round 1, `ignore_stale_held_resend`). After the switch
the profile holds SPM only, but another device — or this one, when the sync's answer was lost —
still has the old STPM / third-route copies and its next sync sends them again. On an SPM-only
profile those fields are DROPPED unless the same write records that exam as completed
(``results_exam_type`` = 'stpm', or the third-route kind): a genuine move back still saves.

⚠ BUT A STALE BROWSER STILL RECORDS THAT EXAM AS COMPLETED (review round 2). The switch stamps
``held_results_cleared_at``; the STPM / third-route forms store when they were completed and both
sync doors send it as ``results_completed_at``. On a stamped profile a tertiary completion (with its
exam, list and results) is DROPPED unless it was completed after the stamp, so an older device can
never put the cleared results back, and a real move back made after the switch saves. A profile
never switched has no stamp, and nothing changes for it.

⚠ THE STPM <-> THIRD-ROUTE CLEAR HAS THE SAME LOCK (Data Safety S3, F8; `keep_locked_results`).
Completing the Matriculation / Asasi / Diploma form clears the STPM results, and completing the STPM
form clears the third route's (`ProfileUpdateSerializer._one_higher_qualification`, owner rulings D11/D13). Neither
is the deliberate, warned switch above; both used to run with no lock, so a Matric save could wipe the
STPM results an application rests on. Now, when the clear would take STORED results off a profile
whose submitted case rests on them (`held_results_locked`, the same rule): a deliberate save (a page save, `PUT /profile/`)
is refused like the switch (400 ``held_results_locked``), and the sign-in resend or an unmarked old
bundle keeps the stored results by dropping the write's results completion (a resend never 400s the
whole sync). Without such a case (a draft only, or every case ended), or with nothing stored to wipe,
both clears run as before, and so does the warned switch to SPM.
"""
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from .blank_guard import overwrites_with_blank

from .exam_questions import THIRD_ROUTE, is_tertiary
from .profile_sync_rule import open_submitted_q
from .student_delete_guard import awarded_q

#: What the switch clears — every results field the guard protects a tertiary holder by, the
#: STPM co-curriculum ask's marker, and the pre-U institution they completed (a fact about
#: results they no longer hold on file). `spm_prereq_grades` and `muet_band` stay: both are
#: valid for an SPM student.
CLEARED = {
    'stpm_grades': {}, 'stpm_cgpa': None, 'stpm_koko': None, 'stpm_koko_unconfirmed': None,
    'higher_cgpa': None, 'higher_koko': None, 'higher_institution_type': '',
    'completed_qualifications': ['spm'], 'exam_type': 'spm', 'pre_u_studied_at': '',
}

_STPM_FIELDS = ('stpm_grades', 'stpm_cgpa', 'stpm_koko', 'stpm_koko_confirmed')
_HIGHER_FIELDS = ('higher_cgpa', 'higher_koko', 'higher_institution_type')


LOCKED_CODE = 'held_results_locked'
#: The reviewer note kinds an unlocked profile-side clear leaves (review round 1, finding 5;
#: `scholarship.results_route.note_profile_switch`). 'only_spm' is the spm-only door's own kind.
SPM_SWITCHED = 'only_spm'
ROUTE_SWITCHED = 'switched_route'
LOCKED_MESSAGE = 'Your application uses the results you hold; contact us to change them.'


def locking_q():
    """An application that locks (see the module note): a submitted case still open
    (`profile_sync_rule.open_submitted_q`), or a CLOSED case that was ever awarded
    (`student_delete_guard.awarded_q`; review round 1, the lead's decision: a closed case is decided
    by the award test alone, so one closed without an award never locks)."""
    return open_submitted_q() | (Q(status='closed') & awarded_q())


def case_locked(application):
    """True when this one application locks (`locking_q`): the compulsory-document guard and the
    results doors read it (review round 1, findings 2 and 8)."""
    if application is None or getattr(application, 'pk', None) is None:
        return False
    return type(application).objects.filter(pk=application.pk).filter(locking_q()).exists()


def held_results_locked(profile):
    """True when the student has a case that still rests on their held results (owner ruling 11 Dec
    2026, see the module note): a draft never locks; an ended case does not."""
    if profile is None or getattr(profile, 'pk', None) is None:
        return False
    return profile.scholarship_applications.filter(locking_q()).exists()


def apply_spm_switch(instance, attrs):
    """Honour ``clear_held_results`` (always popped: never a column) — see the module note.
    Returns True when the clear was applied to ``attrs``."""
    confirmed = attrs.pop('clear_held_results', False)
    if not confirmed or instance is None or getattr(instance, 'pk', None) is None:
        return False
    if (attrs.get('results_exam_type') or '').strip().lower() != 'spm' or not attrs.get('grades'):
        return False
    if held_results_locked(instance):
        raise serializers.ValidationError(
            {'clear_held_results': [serializers.ErrorDetail(LOCKED_MESSAGE, code=LOCKED_CODE)]})
    attrs.update({k: (dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
                  for k, v in CLEARED.items()})
    attrs['held_results_cleared_at'] = timezone.now()   # the stamp a stale browser is read against
    return True


def switch_note(instance, kind):
    """What the reviewer note records for a profile-side clear, read off the STORED profile before
    the write: the results held and the overall CGPA (the spm-only door's own fields)."""
    from .exam_questions import overall_cgpa, results_held
    return {'kind': kind, 'cleared': results_held(instance), 'cgpa': overall_cgpa(instance)}


def route_clear_note(instance, wiped):
    """The note for the one-higher-qualification clear of ``wiped``, or None when nothing stored
    was cleared (an unsaved profile, or no ``wiped`` results on file)."""
    if instance is None or getattr(instance, 'pk', None) is None or not _stored(instance, wiped):
        return None
    return switch_note(instance, ROUTE_SWITCHED)


def keep_stored_on_blank(instance, attrs, switched):
    """A blank school never wipes a stored one (the /profile page and the sign-in sync both send
    `school` whatever it holds); a first school, or a change to another non-blank one, passes.
    Pre-U sprint: the same for `pre_u_studied_at` (as the apply write-back has), except the switch
    to SPM's own clear of it (``switched``)."""
    for field in ('school', 'pre_u_studied_at'):      # Data Safety S2: on the one shared helper
        if field == 'pre_u_studied_at' and switched:
            continue
        if field in attrs and overwrites_with_blank(getattr(instance, field, ''), attrs[field]):
            attrs.pop(field)


def _holds_spm_only(instance):
    """The state the switch leaves: completed SPM only, and no STPM / third-route results on file."""
    if instance is None or getattr(instance, 'pk', None) is None:
        return False
    if list(getattr(instance, 'completed_qualifications', None) or []) != ['spm']:
        return False
    return (not (getattr(instance, 'stpm_grades', None) or {})
            and getattr(instance, 'stpm_cgpa', None) is None
            and getattr(instance, 'higher_cgpa', None) is None)


def _drop_stale_completion(instance, attrs):
    """On a switched (stamped) profile, a tertiary completion not made after the stamp is dropped,
    with its exam, list and results (see the module note). ``results_completed_at`` (never a column)
    is always popped."""
    completed_at = attrs.pop('results_completed_at', None)
    stamp = getattr(instance, 'held_results_cleared_at', None) if instance is not None else None
    if stamp is None or not is_tertiary(attrs.get('results_exam_type')):
        return
    if completed_at is not None and completed_at > stamp:
        return
    _drop_tertiary_completion(attrs)


def _drop_tertiary_completion(attrs):
    """Drop a write's tertiary completion: its exam, list and results (the stored ones stand)."""
    for f in ('results_exam_type', 'completed_qualifications') + _STPM_FIELDS + _HIGHER_FIELDS:
        attrs.pop(f, None)
    if is_tertiary(attrs.get('exam_type')):
        attrs.pop('exam_type')


def _stored(instance, route):
    """True when ``instance`` holds ``route``'s results on file ('stpm' or 'third')."""
    if route == 'stpm':
        return (bool(getattr(instance, 'stpm_grades', None) or {})
                or getattr(instance, 'stpm_cgpa', None) is not None)
    return getattr(instance, 'higher_cgpa', None) is not None


def keep_locked_results(instance, attrs, wiped, quiet):
    """F8 (see the module note): asked before the one-higher-qualification clear takes ``wiped``
    ('stpm' or 'third') off the profile. Returns True when the clear must NOT run: the stored results
    of ``wiped`` are kept and the write's results completion is dropped (``quiet``: the sign-in
    resend, an unmarked old bundle). A deliberate save is refused instead (400). False otherwise."""
    if instance is None or getattr(instance, 'pk', None) is None or not _stored(instance, wiped):
        return False
    if not held_results_locked(instance):
        return False
    if not quiet:
        raise serializers.ValidationError(
            {'results_exam_type': [serializers.ErrorDetail(LOCKED_MESSAGE, code=LOCKED_CODE)]})
    _drop_tertiary_completion(attrs)
    return True


#: The stored results a blank may not wipe while the lock holds (`keep_locked_on_blank`): every
#: results field the verdict, eligibility or merit reads (review round 2, finding 1: the SPM maps,
#: MUET, the co-curriculum score, the results marker and the completed list, beside the STPM and
#: third-route fields of round 1; a blank `exam_type` is refused as "not a valid choice" before
#: this runs). Left out on purpose: the subject lists (`stream_subjects`,
#: `elective_subjects`, `spm_elective_subjects`, `spm_stream`), which a stream change on the grades
#: page empties deliberately; the grade-map backstop already keeps them beside a merged-back group.
_LOCKED_RESULT_FIELDS = (
    'grades', 'spm_prereq_grades', 'muet_band', 'coq_score', 'results_exam_type',
    'completed_qualifications', 'stpm_grades', 'stpm_cgpa', 'stpm_koko') + _HIGHER_FIELDS
#: The grade maps whose single blank subjects the lock keeps (review round 2, finding 2).
_LOCKED_GRADE_MAPS = ('grades', 'spm_prereq_grades', 'stpm_grades')


def _blank_subjects(instance, attrs, source, clear):
    """{map: [subject]} - each subject the write sends BLANK where a grade is stored, less a subject
    the save names as removed (S2's ``'<map>:<subject>'`` marker, never on the sign-in resend: the
    backstop's own rule, `grade_map_backstop.removed_subjects`)."""
    from .grade_map_backstop import removed_subjects
    out = {}
    for field in _LOCKED_GRADE_MAPS:
        incoming, stored = attrs.get(field), getattr(instance, field, None)
        if not isinstance(incoming, dict) or not isinstance(stored, dict):
            continue
        removed = removed_subjects(field, clear, source)
        keys = [k for k, v in incoming.items() if v in (None, '') and stored.get(k) not in (None, '')
                and k not in removed]
        if keys:
            out[field] = keys
    return out


def keep_locked_on_blank(instance, attrs, source=None, clear=frozenset()):
    """Review round 1 (finding 1): while the lock holds (`held_results_locked`), a BLANK sent for a
    stored results field (`_LOCKED_RESULT_FIELDS`) is DROPPED and the stored value stands, from every
    source (S2's "a blank never overwrites"). Without it an empty ``stpm_grades`` with a null
    ``stpm_cgpa``, an empty SPM ``grades`` or a null ``muet_band`` cleared the results a submitted
    case rests on, round the refused switch. Review round 2 (finding 2): a blank for ONE subject of
    a grade map (``{'PA': ''}``, merged by the backstop into an otherwise full map) keeps that
    subject's stored grade. A subject the page names as removed (``clear``, S2 rule 4) still goes,
    and a real new grade still wins: only blanks are touched. ``source`` is the sync marker (None for
    PUT). The deliberate switch to SPM is refused by `apply_spm_switch` before this runs."""
    if instance is None or getattr(instance, 'pk', None) is None:
        return
    blanks = [f for f in _LOCKED_RESULT_FIELDS
              if f in attrs and overwrites_with_blank(getattr(instance, f, None), attrs[f])]
    subjects = _blank_subjects(instance, {k: v for k, v in attrs.items() if k not in blanks},
                               source, clear)
    if not (blanks or subjects) or not held_results_locked(instance):
        return
    for f in blanks:
        attrs.pop(f)
    for field, keys in subjects.items():
        stored = getattr(instance, field)
        attrs[field] = {**attrs[field], **{k: stored[k] for k in keys}}


def ignore_stale_held_resend(instance, attrs):
    """Drop a stale tertiary completion on a switched profile (above); then, on an SPM-only
    profile, drop incoming STPM / third-route results unless this write records that exam as
    completed (see the module note). The SPM fields, `spm_prereq_grades` and `muet_band` are never
    touched."""
    _drop_stale_completion(instance, attrs)
    if not _holds_spm_only(instance):
        return
    recorded = (attrs.get('results_exam_type') or '').strip().lower()
    if recorded != 'stpm':
        for f in _STPM_FIELDS:
            attrs.pop(f, None)
    if recorded not in THIRD_ROUTE:
        for f in _HIGHER_FIELDS:
            attrs.pop(f, None)
