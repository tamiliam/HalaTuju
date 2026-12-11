"""Data Safety S1 v2 (owner, 10 Dec 2026; option B): the sign-in resend FILLS, never replaces.

`POST /profile/sync/` carries what a browser remembers (grades, STPM, MUET, gender and more). A
browser holding an old copy used to write it over what is on file, and could quietly change a
student's grades, and with them eligibility and merit. The same door is also the save button of
the onboarding results pages, so the web now says which caller it is (``sync_source``, never a
profile field: the view strips it before the serializer and nothing stores it):

* ``'signin'`` - the sign-in resend: FILL-ONLY ALWAYS, submitted or not (`filter_sync`): every
  fill-only field the server already holds is dropped; results move as a set. The one door is the
  MOVE UP (`_moves_up`): a tertiary completion over a server holding no tertiary results passes
  its results set (`MOVE_UP_FIELDS`) to the serializer's guards. On a FRESH profile (no results on
  file) a column still at its model default, and any exam declaration, counts as empty
  (`_fillable`), so a new student's first sign-in still brings in what she typed as a guest.
* ``'page'`` - a deliberate save on a page the student typed into: NO fill-only filter, after Submit
  too. Every serializer guard and lock still runs on it (quiz, name, school, family lists, the
  switch's lock, the no-demote and stale-resend rules, and the grade-map backstop
  `grade_map_backstop`, which runs for every source and for `PUT /profile/`).
* anything else or nothing - UNMARKED (an old cached web bundle): the option A rule below, the safe
  default: after Submit (`applies`) the sync may only fill a field that is EMPTY on the server.

`PUT /profile/` never passes through here.

THE TABLE (`RULES`) names EVERY field `ProfileUpdateSerializer` can write, and
`tests/test_profile_sync_rule.py` fails when a new serializer field has no entry:

* ``fill_only`` - kept once saved; filled only while the server holds nothing.
* ``own_guard`` - a field with its own rule that already decides what a resend may do, or a
  write-only signal that is never a column: the name (seed-only, in the view), the quiz
  (`quiz_signals.keep_saved`: an empty quiz never wipes a saved one; a retake with answers is the
  student's own act), the switch and completion signals (`clear_held_results` with its
  `held_results_locked` lock, `results_completed_at`, `stpm_koko_confirmed`) and the referral code
  (not a serializer field; `referral_links.apply_ref_code`, first touch only).

"EMPTY" (`is_empty`): ``None``, a blank or spaces-only string, ``{}`` and ``[]``. Nothing else.
⚠ A NON-NULL MODEL DEFAULT COUNTS AS SAVED: ``colorblind`` / ``disability`` (False),
``whatsapp_opt_in`` (True), ``nationality`` ('Warganegara') and ``exam_type`` ('spm') always hold a
value, and the row cannot tell a default from an answer, so after Submit the sync never changes them.
A stored 0 or False is an answer like any other.

A value equal to the saved one is DROPPED silently (writing it would change nothing, and leaving it
in would still run the serializer's bookkeeping on it, e.g. `_one_higher_qualification`); only a
DIFFERENT value is REFUSED and named in the ``profile_sync_kept`` log line (names only, never
values).

RESULTS MOVE AS A SET (`RESULTS_FIELDS`): if any results field is refused, every results field in
that payload is refused too, so the server never holds a half-new, half-old set.

UNMARKED ONLY - TWO DOORS STAY AS TODAY for the results set (the rest is still fill-only):
* the officer's Check-2 asks a student answers on an onboarding results page (`RESULTS_ASK_CODES`,
  the web's `ONBOARDING_ASKS`) - while one is OPEN on any of her applications the results fields
  are left to their own guards, so she can add STPM subjects, confirm her co-curriculum score or
  enter higher results as asked;
* the switch to SPM (`clear_held_results`), which has its own lock (`results_switch`).

"SUBMITTED" (`applies`): any application with `first_submitted_at` (kept through a send-back) OR
`profile_completed_at` (the column `first_submitted_at` came without a backfill, migration 0225, so
older submits carry only this) OR a status only a submitted case reaches (`SUBMITTED_STATUSES`, for
rows older than both stamps). Reached through the reverse relation, not an import (app-boundary
standard).
"""
import logging

from django.core.exceptions import FieldDoesNotExist
from django.db.models import Q
from rest_framework.fields import BooleanField

logger = logging.getLogger(__name__)

FILL_ONLY = 'fill_only'
OWN_GUARD = 'own_guard'

#: The web's marker on `POST /profile/sync/` (see the module note); `source_of` reads it.
SIGNIN, PAGE, UNMARKED = 'signin', 'page', 'unmarked'
SOURCE_KEY = 'sync_source'

_FILL_ONLY_FIELDS = (
    # About her
    'gender', 'nationality', 'bumiputera', 'colorblind', 'disability', 'preferred_state',
    'preferred_call_language', 'school', 'angka_giliran', 'address', 'postal_code', 'city',
    'contact_email', 'contact_phone', 'whatsapp_opt_in',
    # Household and family (the sync never copies these to an application; a saved roster is kept)
    'household_income', 'household_size',
    'father_name', 'father_occupation', 'father_occupation_other',
    'mother_name', 'mother_occupation', 'mother_occupation_other',
    'other_family_members', 'siblings_in_school', 'siblings_in_tertiary',
    'siblings_finished_tertiary', 'siblings_finished_away',
    # Pathway / "Your Plans" and the pre-U institution attended
    'pathway_certainty', 'chosen_pathway', 'pre_u_track', 'pre_u_institution', 'chosen_programme',
    'pathways_considered', 'uncertainty_reasons', 'uncertainty_note', 'pre_u_studied_at',
    # Results (also `RESULTS_FIELDS` below)
    'grades', 'stream_subjects', 'elective_subjects', 'coq_score',
    'spm_prereq_grades', 'spm_elective_subjects', 'spm_stream',
    'exam_type', 'results_exam_type', 'completed_qualifications',
    'stpm_grades', 'stpm_cgpa', 'stpm_koko', 'muet_band',
    'higher_cgpa', 'higher_koko', 'higher_institution_type',
)
_OWN_GUARD_FIELDS = (
    'name', 'student_signals', 'clear_held_results', 'results_completed_at', 'stpm_koko_confirmed',
    'referral_source',
    # Data Safety S2 (D2): the explicit clear flag; only a page save's grade-map clear is honoured
    # (`grade_map_backstop.keep_stored_groups`), never the sign-in resend's.
    'clear_fields',
    # Review round 2: the new web's family marker (write-only; the family rule reads it).
    'family_split_client',
)

#: ONE entry per field the sync can write. The guard test holds it to `ProfileUpdateSerializer`.
RULES = {**{f: FILL_ONLY for f in _FILL_ONLY_FIELDS}, **{f: OWN_GUARD for f in _OWN_GUARD_FIELDS}}

#: What eligibility and merit read: refused together (see the module note).
RESULTS_FIELDS = frozenset({
    'grades', 'stream_subjects', 'elective_subjects', 'coq_score',
    'spm_prereq_grades', 'spm_elective_subjects', 'spm_stream',
    'exam_type', 'results_exam_type', 'completed_qualifications',
    'stpm_grades', 'stpm_cgpa', 'stpm_koko', 'muet_band',
    'higher_cgpa', 'higher_koko', 'higher_institution_type',
})

#: The Check-2 asks answered on an onboarding results page (`stpm_asks.GRADES_CODE`,
#: `stpm_asks.KOKO_CODE`, `higher_owed.DECLARE_ASK_CODE`; the test holds the three to their homes).
RESULTS_ASK_CODES = ('stpm_grades_incomplete', 'stpm_koko_confirm', 'higher_results_declare_requested')

#: Statuses only a submitted case reaches (rows older than both stamps). NOT submitted / shortlisted
#: / expired (never submitted) nor rejected / withdrawn (either way): a stamp decides those. The
#: test holds this split to `ScholarshipApplication.STATUS_CHOICES`.
SUBMITTED_STATUSES = ('profile_complete', 'interviewing', 'interviewed', 'recommended', 'awarded',
                      'active', 'maintenance', 'closed')


def is_empty(value):
    """True for None, a blank string, {} and []. A bool or a number (0 included) is a saved value."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (dict, list, tuple)):
        return len(value) == 0
    return False


def submitted_q():
    """The ONE "submitted" filter on applications (see the module note). `applies`, the student
    delete guard and the held-results lock (`results_switch.held_results_locked`) all read it."""
    return (Q(first_submitted_at__isnull=False) | Q(profile_completed_at__isnull=False)
            | Q(status__in=SUBMITTED_STATUSES))


#: Statuses after which a submitted case has ENDED (rejected is read on its own: it ends only while
#: the decision is not reopened). A closed case is decided by the award test alone (review round 1).
ENDED_STATUSES = ('closed', 'withdrawn', 'expired')


def open_submitted_q():
    """A submitted case that has not ended (owner ruling 11 Dec 2026): `submitted_q`, less closed,
    withdrawn, expired, and rejected while ``decision_reopened_at`` is unset. The student delete
    guard and the held-results lock both read it."""
    return (submitted_q() & ~Q(status__in=ENDED_STATUSES)
            & ~Q(status='rejected', decision_reopened_at__isnull=True))


def applies(profile):
    """True once any of the student's applications has been submitted (see the module note)."""
    if profile is None or getattr(profile, 'pk', None) is None:
        return False
    return profile.scholarship_applications.filter(submitted_q()).exists()


def _results_ask_open(profile):
    return profile.scholarship_applications.filter(
        resolution_items__status='open', resolution_items__code__in=RESULTS_ASK_CODES).exists()


def _is_switch(data):
    try:
        return data.get('clear_held_results') in BooleanField.TRUE_VALUES
    except TypeError:            # an unhashable value is no switch (the serializer refuses it)
        return False


def source_of(data):
    """Pop the ``sync_source`` marker off ``data`` (never stored) and name the caller: 'signin',
    'page', or 'unmarked' for anything else or nothing."""
    marker = data.pop(SOURCE_KEY, None)
    return marker if isinstance(marker, str) and marker in (SIGNIN, PAGE) else UNMARKED


#: The results a profile can hold; with none of them on file the profile is FRESH (see `_fillable`).
_RESULTS_ON_FILE = ('grades', 'spm_prereq_grades', 'stpm_grades', 'stpm_cgpa', 'higher_cgpa')


def _is_fresh(profile):
    return all(is_empty(getattr(profile, f, None)) for f in _RESULTS_ON_FILE)


def _model_default(profile, field):
    try:
        return profile._meta.get_field(field).get_default()
    except FieldDoesNotExist:
        return None


#: What a profile DECLARES about its exam. With no results on file behind them they protect
#: nothing, so a fresh profile's sign-in may change them (review round 1, "partly fresh").
_DECLARATIONS = ('exam_type', 'results_exam_type', 'completed_qualifications')

#: The results set a sign-in MOVE UP carries (`_moves_up`): every results field but the SPM ones,
#: which stay fill-only (and their refusal no longer takes the move up with it).
MOVE_UP_FIELDS = RESULTS_FIELDS - {'grades', 'stream_subjects', 'elective_subjects', 'coq_score'}


def _fillable(profile, field, saved, fresh):
    """Nothing on file. For a FRESH profile under the sign-in marker, a column still at its model
    default counts as nothing too (GET /profile/ creates the row with ``exam_type='spm'``,
    ``nationality``, ``whatsapp_opt_in`` and the rest at their defaults before the sign-in resend
    arrives), and so does an exam declaration (`_DECLARATIONS`) with no results behind it: a new
    student's first sign-in must still bring in what she typed as a guest."""
    return is_empty(saved) or (fresh and (field in _DECLARATIONS
                                          or saved == _model_default(profile, field)))


#: Tertiary RESULTS on file (STPM or the third route). Any one of them means "no move up".
_TERTIARY_ON_FILE = ('stpm_grades', 'stpm_cgpa', 'stpm_koko', 'higher_cgpa', 'higher_koko',
                     'higher_institution_type')


def _completed_after_stamp(profile, data):
    """No switch stamp, or this completion (`results_completed_at`, sent with a tertiary
    completion by the web's `resultsSyncFields`) is LATER than it. Missing or unreadable = stale."""
    stamp = getattr(profile, 'held_results_cleared_at', None)
    if stamp is None:
        return True
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    raw = data.get('results_completed_at')
    from datetime import datetime
    try:
        when = raw if isinstance(raw, datetime) else (
            parse_datetime(raw) if isinstance(raw, str) else None)
    except ValueError:
        when = None
    if when is None:
        return False
    if timezone.is_naive(when):
        when = timezone.make_aware(when)
    return when > stamp


def _moves_up(profile, data):
    """The sign-in MOVE UP (S2b round 2, finding B; the web's `browserMovesUp`): the browser
    completed a TERTIARY results form (STPM or the third route), the server holds no tertiary
    results, and no switch to SPM came after that completion. The web's sign-in door sends that
    set on purpose; it is the student's new results, not a stale copy. The serializer's guards
    (no-demote, the switch's stamp, the shut third route, one higher qualification) still judge it.

    Review round 2: "holds no tertiary results" is checked on the RESULTS themselves
    (`_TERTIARY_ON_FILE`), not only `results_held`, so a legacy row recorded 'spm' with STPM grades
    on file is no move up; and a completion not later than the switch stamp is stale. When this
    says no, every results field is fill-only again."""
    from .exam_questions import is_tertiary, results_held
    recorded = data.get('results_exam_type')
    return (isinstance(recorded, str) and is_tertiary(recorded)
            and not is_tertiary(results_held(profile))
            and all(is_empty(getattr(profile, f, None)) for f in _TERTIARY_ON_FILE)
            and _completed_after_stamp(profile, data))


def filter_sync(profile, data, source=UNMARKED):
    """``(data, refused_names)``: ``data`` without the fill-only fields the server already holds
    (see the module note). Only ever REMOVES keys; never writes. 'page': unchanged; unmarked
    before any Submit: unchanged; 'signin': fill-only whatever the stage, no door open."""
    if source == PAGE or (source != SIGNIN and not applies(profile)):
        return data, []
    if source != SIGNIN and (_is_switch(data) or _results_ask_open(profile)):
        free = RESULTS_FIELDS                       # unmarked: the two doors
    elif source == SIGNIN and _moves_up(profile, data):
        free = MOVE_UP_FIELDS                       # sign-in: the move up
    else:
        free = frozenset()
    fresh = source == SIGNIN and _is_fresh(profile)
    refused = []
    for field in list(data.keys()):
        if RULES.get(field) != FILL_ONLY or field in free:
            continue
        saved = getattr(profile, field, None)
        if _fillable(profile, field, saved, fresh):
            continue                              # nothing on file: the sync may fill it
        if data[field] != saved:
            refused.append(field)
        data.pop(field)
    if any(f in RESULTS_FIELDS for f in refused):      # the set, less what a door left free
        for field in [f for f in data.keys() if f in RESULTS_FIELDS and f not in free]:
            refused.append(field)
            data.pop(field)
    return data, sorted(set(refused))


def log_kept(refused, source=UNMARKED):
    """The ONE log line of a sync that refused anything: the source and field NAMES only, never a
    value."""
    if refused:
        logger.info('profile_sync_kept source=%s fields=%s', source, ','.join(refused))
