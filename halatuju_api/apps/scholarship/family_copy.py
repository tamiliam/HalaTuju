"""The family roster and pathway columns shared by StudentProfile and ScholarshipApplication, and
their two-way copies (`copy_family_roster`, `copy_pathway`).

Moved whole out of `family.py` (Data Safety S2, 11 Dec 2026; that file was at the 600-line cap),
which re-exports every name, so `family.copy_pathway` and the rest keep working. A MOVE ONLY in
this commit. No Django imports, like `family.py`.
"""


#: The structured roster columns shared by StudentProfile (the durable profile-level
#: home) and ScholarshipApplication (the per-application working copy). Same names on
#: both → they copy field-for-field. (family_context is Story-only, not mirrored.)
PROFILE_FAMILY_FIELDS = (
    'father_name', 'father_occupation', 'father_occupation_other',
    'mother_name', 'mother_occupation', 'mother_occupation_other',
    'other_family_members', 'siblings_in_school', 'siblings_in_tertiary',
    'siblings_finished_tertiary', 'siblings_finished_away', 'family_roster_version',
)


def copy_family_roster(src, dst, fields=PROFILE_FAMILY_FIELDS):
    """Copy the structured roster fields (all, or ``fields`` from ``roster_fields_to_copy``) between
    a StudentProfile and a ScholarshipApplication (same field names). Pure — the caller saves dst."""
    for field in fields:
        setattr(dst, field, getattr(src, field))


#: The pathway / "Your Plans" columns shared by StudentProfile (profile-level home) and
#: ScholarshipApplication (per-application working copy). Same names → copy field-for-field.
PROFILE_PATHWAY_FIELDS = (
    'pathway_certainty', 'chosen_pathway', 'pre_u_track', 'pre_u_institution',
    'chosen_programme', 'pathways_considered', 'uncertainty_reasons', 'uncertainty_note',
)


#: ``chosen_programme.source`` values set by the OFFER / OFFICER pipeline (autofill, the
#: student's own offer confirmation, an officer repair, or an interview correction). Such a value
#: is authoritative — a plain /profile edit must never wipe it (the #117 clobber: the student's
#: profile carried an empty chosen_programme, an unrelated pre-U-track edit fired the two-way sync,
#: and ``copy_pathway`` blindly overwrote the app's offer-confirmed programme with ``{}``). A
#: student-picked chosen_programme carries none of these sources.
CONFIRMED_CP_SOURCES = frozenset({
    'offer_letter_auto', 'offer_letter_confirmed', 'repair_chosen_programme', 'officer_interview',
})


#: The pathway fields the OFFER / OFFICER pipeline writes onto an APPLICATION as well as the
#: student — ``confirm_pathway`` and ``autofill_pathway_from_offer`` set all three off the offer
#: letter. The profile is the student's own declaration and is NOT refreshed when that happens, so
#: it is routinely empty for a student who applied uncertain — and the two-way sync then copied
#: those blanks straight over the offer's reading (request #7, 2026-08-01: #119 had her Form-6
#: stream and college filled correctly on confirm, then blanked by an unrelated /profile edit ten
#: days later; #32 was blanked FOUR MINUTES BEFORE she confirmed, so the confirm itself read '').
#: Same clobber the #117 fix caught for ``chosen_programme`` — it guarded one field of eight.
#: A non-empty profile value still wins: the student may correct their own track or school.
OFFER_WRITTEN_PATHWAY_FIELDS = ('chosen_pathway', 'pre_u_track', 'pre_u_institution')


def _cp_is_populated(cp):
    """True when a chosen_programme dict actually names a programme (course / institution)."""
    return bool(isinstance(cp, dict)
                and (cp.get('course_name') or cp.get('course_id') or cp.get('institution')))


def _should_overwrite_chosen_programme(src_cp, dst_cp):
    """Guard for the two-way sync's ``chosen_programme`` copy. Never let an empty value clobber a
    populated one, and never let a plain (student-sourced) value overwrite an offer/officer-confirmed
    one. Any other case (populating a blank, or a like-for-like refresh) copies normally."""
    if not _cp_is_populated(src_cp):
        return False                                   # an empty source can't overwrite anything
    if not _cp_is_populated(dst_cp):
        return True                                    # nothing to protect on the destination
    dst_src = (dst_cp.get('source') if isinstance(dst_cp, dict) else '') or ''
    src_src = (src_cp.get('source') if isinstance(src_cp, dict) else '') or ''
    if dst_src in CONFIRMED_CP_SOURCES and src_src not in CONFIRMED_CP_SOURCES:
        return False                                   # keep the confirmed programme
    return True


def _keep_same_course_institution(src_cp, dst_cp):
    """The ``chosen_programme`` to write when the copy goes ahead. When both sides name the SAME
    non-empty ``course_id`` and src carries no institution but dst does, a NEW dict is returned
    with dst's ``institution`` (and ``institution_id``, when src has none) laid over src — the
    catalogue fill (``sync_institution_from_catalogue``) writes the APPLICATION only, so a blank on
    the profile is a gap, not a correction. A different course, or src's own institution, copies
    src unchanged. Matches on ``course_id`` only, never ``course_name``. src is never mutated."""
    if not (isinstance(src_cp, dict) and isinstance(dst_cp, dict)):
        return src_cp
    src_cid = str(src_cp.get('course_id') or '').strip()
    if not src_cid or src_cid != str(dst_cp.get('course_id') or '').strip():
        return src_cp                                  # a new course — its old place goes with it
    if str(src_cp.get('institution') or '').strip():
        return src_cp                                  # she named a place herself
    dst_inst = str(dst_cp.get('institution') or '').strip()
    if not dst_inst:
        return src_cp
    merged = {**src_cp, 'institution': dst_cp['institution']}
    if (str(dst_cp.get('institution_id') or '').strip()
            and not str(src_cp.get('institution_id') or '').strip()):
        merged['institution_id'] = dst_cp['institution_id']
    return merged


def copy_pathway(src, dst):
    """Copy the pathway fields between a StudentProfile and a ScholarshipApplication (they share
    field names). ``chosen_programme`` is copied through a provenance guard so a student profile
    edit can't wipe an offer/officer-confirmed programme (#117), and the three pathway fields the
    offer pipeline also writes are protected from an EMPTY source for the same reason (request #7).
    A copy of the SAME course keeps dst's institution when src has none (owner 2026-10-31, app
    #408: the catalogue fill on the application was erased by an unrelated /profile save).
    Pure — the caller saves dst.

    Direction-agnostic: it runs profile→application on a /profile edit and application→profile when
    a new application is created, and "a blank never erases a value" is right in both."""
    for field in PROFILE_PATHWAY_FIELDS:
        if field == 'chosen_programme':
            src_cp = getattr(src, 'chosen_programme', None)
            dst_cp = getattr(dst, 'chosen_programme', None)
            if _should_overwrite_chosen_programme(src_cp, dst_cp):
                dst.chosen_programme = _keep_same_course_institution(src_cp, dst_cp)
            # else: keep dst's populated/confirmed value untouched
        elif (field in OFFER_WRITTEN_PATHWAY_FIELDS
                and not (getattr(src, field, '') or '').strip()
                and (getattr(dst, field, '') or '').strip()):
            continue        # a blank declaration never erases what the offer letter established
        else:
            setattr(dst, field, getattr(src, field))
