"""Data Safety S1 (owner decision A, 10 Dec 2026): after Submit, the sign-in sync FILLS, never replaces.

`POST /profile/sync/` carries what a browser remembers (grades, STPM, MUET, gender and more). A
browser holding an old copy used to write it over what is on file, and could quietly change a
submitted student's grades, and with them eligibility and merit. Once the student has SUBMITTED
an application (`applies`), the sync may only fill a field that is EMPTY on the server
(`filter_sync`); a saved value is kept. Before any Submit nothing changes. `PUT /profile/` is not
touched: it is the student's own deliberate edit and never passes through here.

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

TWO DOORS STAY AS TODAY for the results set (the rest of the payload is still fill-only):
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

from django.db.models import Q
from rest_framework.fields import BooleanField

logger = logging.getLogger(__name__)

FILL_ONLY = 'fill_only'
OWN_GUARD = 'own_guard'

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


def applies(profile):
    """True once any of the student's applications has been submitted (see the module note)."""
    if profile is None or getattr(profile, 'pk', None) is None:
        return False
    return profile.scholarship_applications.filter(
        Q(first_submitted_at__isnull=False) | Q(profile_completed_at__isnull=False)
        | Q(status__in=SUBMITTED_STATUSES)).exists()


def _results_ask_open(profile):
    return profile.scholarship_applications.filter(
        resolution_items__status='open', resolution_items__code__in=RESULTS_ASK_CODES).exists()


def _is_switch(data):
    try:
        return data.get('clear_held_results') in BooleanField.TRUE_VALUES
    except TypeError:            # an unhashable value is no switch (the serializer refuses it)
        return False


def filter_sync(profile, data):
    """``(data, refused_names)``: ``data`` without the fill-only fields the server already holds
    (see the module note). Only ever REMOVES keys; never writes. Before any Submit, unchanged."""
    if not applies(profile):
        return data, []
    results_free = _is_switch(data) or _results_ask_open(profile)
    refused = []
    for field in list(data.keys()):
        if RULES.get(field) != FILL_ONLY or (results_free and field in RESULTS_FIELDS):
            continue
        saved = getattr(profile, field, None)
        if is_empty(saved):
            continue                              # nothing on file: the sync may fill it
        if data[field] != saved:
            refused.append(field)
        data.pop(field)
    if any(f in RESULTS_FIELDS for f in refused):      # never when `results_free`: none was refused
        for field in [f for f in data.keys() if f in RESULTS_FIELDS]:
            refused.append(field)
            data.pop(field)
    return data, sorted(set(refused))


def log_kept(refused):
    """The ONE log line of a sync that refused anything: field NAMES only, never a value."""
    if refused:
        logger.info('profile_sync_kept fields=%s', ','.join(refused))
