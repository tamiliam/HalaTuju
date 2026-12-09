"""Structured family roster (the "About your family" redesign, 2026-06).

The student now enters a structured roster — Father/Mother (name + coded
profession) plus an optional pool of brother/sister/guardian (coded profession).
This module holds the profession taxonomy + the *pure* derivations that keep the
two legacy columns in sync as OUTPUTS (not inputs):

  - ``first_in_family``    → derived: True iff no sibling is in/through tertiary (``tertiary_ever``).
  - ``parents_occupation`` → derived: a human summary built from the roster.

Keeping the legacy columns populated means every downstream reader
(``profile_engine``, ``anomaly_engine``, ``submission_review``) keeps working with
no rewrite. NO Django imports here → safe to import from ``models.py`` for the
field ``choices``.

Profession codes are B40 / lower-M40 focused. The English label feeds the
sponsor-profile prompt + the officer summary; the frontend carries its own
en/ms/ta labels keyed by the same code (``lib/familyRoster.ts``).
"""
import re
from types import SimpleNamespace

# A person's NAME: letters + spaces + the connectors seen in Malaysian names — "/" (A/L, A/P, S/O,
# D/O), "@" (alias), initials (.), apostrophe (D'CRUZ), hyphen (NUR-AIN). NO digits — an IC / phone
# number typed into a name box is the exact error this guards (a father_name once stored as an IC).
# Mirrors lib/familyRoster.ts isValidPersonName — keep IN SYNC.
_PERSON_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z\s./@'-]*$")


def is_valid_person_name(name):
    """True when ``name`` is empty (required-ness is checked elsewhere) or a plausible person name
    with no digits. Rejects a bare IC / phone number in a name field."""
    t = (name or '').strip()
    return t == '' or bool(_PERSON_NAME_RE.match(t))


#: (code, English label). Grouped only by comment — Django choices are flat.
PROFESSION_CHOICES = (
    # Employed (formal)
    ('gov', 'Government / civil servant'),
    ('professional', 'Professional / executive (engineer, accountant, manager)'),
    ('teacher', 'Teacher / educator'),
    ('uniform', 'Armed forces / police'),
    ('healthcare', 'Nurse / healthcare staff'),
    ('factory', 'Factory / production operator'),
    ('technician', 'Technician (electrical / IT / machinery)'),
    ('clerk', 'Office / admin / clerk'),
    ('private', 'Private company employee (general)'),
    ('retail', 'Cashier / sales assistant'),
    ('storekeeper', 'Store clerk / shop / warehouse worker'),
    ('fnb', 'Food & beverage / restaurant staff'),
    ('security', 'Security guard'),
    ('cleaner', 'Cleaner / general worker'),
    ('maintenance', 'Maintenance / repair (handyman, plumber, electrician)'),
    ('plantation', 'Plantation / estate worker'),
    # Self-employed / informal
    ('hawker', 'Small trader / stall / hawker'),
    ('farmer', 'Farmer (paddy / vegetables)'),
    ('smallholder', 'Smallholder (rubber / oil palm)'),
    ('fisherman', 'Fisherman'),
    ('livestock', 'Livestock / poultry'),
    ('ehailing', 'E-hailing / delivery rider'),
    ('driver', 'Driver (taxi / bus / lorry)'),
    ('construction', 'Construction / labourer'),
    ('supervisor', 'Supervisor / foreman'),
    ('mechanic', 'Mechanic / workshop'),
    ('craft', 'Tailor / craft / home business'),
    ('hairdresser', 'Hairdresser / beauty / personal care'),
    ('tuition', 'Tuition / freelance teacher'),
    ('caregiver', 'Caregiver / domestic helper'),
    ('agent', 'Insurance / sales agent'),
    ('odd_jobs', 'Odd jobs / daily wage'),
    ('self_employed', 'Self-employed / freelance'),
    # Not working, has income (job-list split, owner 9 Dec 2026): earners, with the normal card
    ('retired_pension', 'Retired, gets a pension'),
    ('unable_allowance', 'Unable to work, gets an allowance (JKM / PERKESO)'),
    ('unemployed_recent', 'Unemployed, job ended in the last 12 months'),
    # Not working, no income: never earners, no card. The three old codes keep their stored value;
    # only their labels changed (no row is rewritten).
    ('homemaker', 'Homemaker'),
    ('retired', 'Retired, no pension'),
    ('unemployed', 'Unemployed for more than 12 months, no income'),
    ('unable', 'Unable to work, no allowance'),
    ('deceased', 'Passed away'),
    ('no_contact', 'Not in contact'),
    ('other', 'Other'),
)
PROFESSION_LABELS = dict(PROFESSION_CHOICES)
PROFESSION_CODES = frozenset(PROFESSION_LABELS)

#: The codes that never earn: no earner card, no payslip ask. The three "not working, has income"
#: codes of the job-list split (``retired_pension``, ``unable_allowance``, ``unemployed_recent``)
#: are NOT here: they earn like any worker (owner 9 Dec 2026).
NON_EARNING = frozenset({'homemaker', 'retired', 'unemployed', 'unable', 'deceased', 'no_contact'})

#: Benefit-drawing statuses (#117, owner 2026-07-14): the plain 'retired' ("Retired, no pension")
#: and 'unable' ("Unable to work, no allowance") codes. They sit in NON_EARNING (no card), but the
#: #117 safety net still asks once whether they draw something after all, and only on a YES asks for
#: the statement — the ask-first→proof pattern (#126). The has-income codes (``retired_pension``,
#: ``unable_allowance``) are not here: they already have a card. Also the set of roles owner ruling
#: "old b" keeps as on live on a case submitted before go-live (``family_earners.kept_as_live``).
BENEFIT_OCC = frozenset({'retired', 'unable'})

#: Job-list split (owner 9 Dec 2026): the one code whose old payslip may still count, for up to
#: ``income_engine.freshness.RECENTLY_UNEMPLOYED_SLIP_MONTHS`` months.
RECENTLY_UNEMPLOYED = 'unemployed_recent'

#: Self-employed / informal earners — the "Self-employed / informal" block above (own-account,
#: daily-wage, freelance). These typically have NO payslip and do NOT contribute to EPF, so the
#: income engine must NOT demand a salary slip / EPF from them (owner 2026-07-08, the #130
#: fisherman dead-end). Instead they get an ASK-FIRST clarify ("does he get a payslip / EPF, and
#: roughly what does he earn?") and the flexible income-support-doc path. This is the taxonomy's own
#: grouping — the single source of truth for "informal"; the soft failure mode (asking a question
#: instead of demanding a doc) is benign even for the borderline entries.
INFORMAL_OCC = frozenset({
    'hawker', 'farmer', 'smallholder', 'fisherman', 'livestock', 'ehailing', 'driver',
    'construction', 'supervisor', 'mechanic', 'craft', 'hairdresser', 'tuition', 'caregiver',
    'agent', 'odd_jobs', 'self_employed',
})

ROLE_CHOICES = (('brother', 'Brother'), ('sister', 'Sister'), ('guardian', 'Guardian'))
ROLE_LABELS = dict(ROLE_CHOICES)
ROLE_CODES = frozenset(ROLE_LABELS)

#: Hard cap on the optional member pool (mirrors the form).
MAX_OTHER_MEMBERS = 6

#: The structured roster columns shared by StudentProfile (the durable profile-level
#: home) and ScholarshipApplication (the per-application working copy). Same names on
#: both → they copy field-for-field. (family_context is Story-only, not mirrored.)
PROFILE_FAMILY_FIELDS = (
    'father_name', 'father_occupation', 'father_occupation_other',
    'mother_name', 'mother_occupation', 'mother_occupation_other',
    'other_family_members', 'siblings_in_school', 'siblings_in_tertiary',
    'siblings_finished_tertiary', 'siblings_finished_away', 'family_roster_version',
)

#: Application statuses where the scholarship decision is settled → the application's
#: family copy FREEZES (a later /profile edit no longer syncs into it).
DECIDED_STATUSES = frozenset({'recommended', 'awarded', 'active', 'maintenance', 'closed', 'rejected', 'withdrawn', 'expired'})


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


def has_pathway(obj):
    """True if any pathway field carries data (used to decide prefill direction)."""
    return bool(
        getattr(obj, 'chosen_pathway', '') or getattr(obj, 'pathway_certainty', '')
        or getattr(obj, 'pathways_considered', None) or getattr(obj, 'pre_u_track', '')
    )


def occupation_label(code, other=''):
    """English label for a profession code; for 'other', the typed text (fallback 'Other')."""
    if code == 'other':
        return (other or '').strip() or 'Other'
    return PROFESSION_LABELS.get(code or '', '')


# ── The sibling split (family list P1, 2026-12) ─────────────────────────────────────────────────
# Version 1 (``family_roster_version`` empty or 1, every row saved before P1): ``siblings_in_tertiary``
# means "in college or university, now or before", and every counted sibling lives at home.
# Version 2 (a save that carries ``siblings_finished_tertiary``): ``siblings_in_tertiary`` means
# "in college NOW"; ``siblings_finished_tertiary`` holds those who finished, and
# ``siblings_finished_away`` how many of those no longer live at home. Old rows are never
# rewritten or re-asked. Read the counts only through the three helpers below.

#: The roster version a save writes when it carries the "finished" count.
ROSTER_VERSION_SPLIT = 2

SPLIT_AWAY_ERROR = 'The number who moved out cannot be more than the number who finished.'
MEMBER_NAME_MISSING = 'Enter the name (as in IC) of each family member you add.'
MEMBER_NAME_BAD = 'Enter the name as printed on the IC — letters only, not the IC number.'
FAMILY_EMPTY = 'Your family details cannot be left empty. Fill in at least one parent or family member.'


def roster_version(obj):
    """1 (the old meaning) unless the row was saved with the split."""
    return getattr(obj, 'family_roster_version', None) or 1


def _sibling_count(obj, field):
    return getattr(obj, field, None) or 0


def finished_tertiary(obj):
    """Siblings who finished college or university. Always 0 on version 1 (the old count
    folded them into ``siblings_in_tertiary``)."""
    if roster_version(obj) < ROSTER_VERSION_SPLIT:
        return 0
    return _sibling_count(obj, 'siblings_finished_tertiary')


def tertiary_ever(obj):
    """Siblings in or through tertiary education — the first-in-family count. Version 1: the
    "now or before" count. Version 2: now + finished. A sibling who moved out still counts."""
    return _sibling_count(obj, 'siblings_in_tertiary') + finished_tertiary(obj)


def siblings_at_home(obj):
    """Siblings counted in the household. Version 1: school + tertiary, as before P1. Version 2:
    school + now + finished - moved out, never below 0 (owner: a sibling who finished and moved
    out is not part of the household). The moved-out number subtracted is never more than the
    finished number (an empty one reads 0), so it can never take away a sibling who still studies."""
    school = _sibling_count(obj, 'siblings_in_school')
    now = _sibling_count(obj, 'siblings_in_tertiary')
    if roster_version(obj) < ROSTER_VERSION_SPLIT:
        return school + now
    finished = finished_tertiary(obj)
    away = min(_sibling_count(obj, 'siblings_finished_away'), finished)
    return max(0, school + now + finished - away)


def apply_split_marker(data):
    """On a save that carries a "finished" count: mark the row version 2 and default moved out to 0
    when the payload leaves it out. An empty (null) "finished" clears moved out too (cleared, not
    refused). A save without the "finished" key leaves the version and moved out as they are (a
    version 1 save stays version 1). Mutates and returns ``data``."""
    if 'siblings_finished_tertiary' not in data:
        return data
    if data['siblings_finished_tertiary'] is None:
        data['siblings_finished_away'] = None
        return data
    data['family_roster_version'] = ROSTER_VERSION_SPLIT
    if data.get('siblings_finished_away') is None:
        data['siblings_finished_away'] = 0
    return data


def sibling_split_error(data, stored=None):
    """'' when the moved-out count fits, else ``SPLIT_AWAY_ERROR``. Reads the payload merged with
    the stored row; a payload that carries "finished" without "moved out" means 0 moved out. A save
    that touches neither count is not judged, so an odd stored row never blocks an unrelated save."""
    if 'siblings_finished_tertiary' not in data and 'siblings_finished_away' not in data:
        return ''
    if 'siblings_finished_tertiary' in data:
        finished = data['siblings_finished_tertiary']
    else:
        finished = getattr(stored, 'siblings_finished_tertiary', None)
    if data.get('siblings_finished_away') is not None:
        away = data['siblings_finished_away']
    elif 'siblings_finished_tertiary' in data:
        away = 0
    else:
        away = getattr(stored, 'siblings_finished_away', None)
    if away is None:
        return ''
    return SPLIT_AWAY_ERROR if (away < 0 or away > (finished or 0)) else ''


def _member_name(member):
    name = member.get('name')
    return name.strip() if isinstance(name, str) else ''      # never the text "True" or "5"


def _nameless_members(members):
    # The same count on both sides, NOT through the cleaner (review round 3): the profile door stores
    # the list as sent, so a row with no occupation yet is a member too (stored: an old one; sent: an
    # added one). P2 review round 1 (doors): EVERY row with no text name counts - no role filter, no
    # cap - as that door also keeps an odd-case role ("Brother"), an unknown role and a 7th row.
    if not isinstance(members, list):
        return 0
    return sum(1 for m in members if isinstance(m, dict) and not _member_name(m))


def new_member_name_error(raw, stored_members=None):
    """'' when the member list passes the name rule, else the message. A name, when given, must be
    text and a person's name (``is_valid_person_name``). Entries saved before names were asked may
    stay nameless; an ADDED entry needs one — the payload may not hold more nameless entries than
    the stored list did (``_nameless_members``, occupation or not)."""
    if not isinstance(raw, list):
        return ''
    for member in raw:
        if isinstance(member, dict) and ((member.get('name') is not None and not isinstance(
                member['name'], str)) or not is_valid_person_name(_member_name(member))):
            return MEMBER_NAME_BAD
    return MEMBER_NAME_MISSING if _nameless_members(raw) > _nameless_members(stored_members) else ''


def is_new_family_client(data):
    """THE test, on every door, of a save from the web that knows the split (P1): ONLY the
    ``siblings_finished_tertiary`` key (null too), which the web live before P1 never sends.
    CONTRACT: the new web sends it on EVERY save that carries any family field (the stored value,
    null until answered). A member ``name`` key proves nothing: the old profile page sends the
    member list back as it was served, names and all (review round 2)."""
    return 'siblings_finished_tertiary' in data


#: The split counts and the marker (version 1 reads them otherwise), and with the members, what a
#: stale OLD web page may not change on a version 2 row (lead ruling, review round 1).
SPLIT_COUNT_KEYS = ('siblings_in_tertiary', 'siblings_finished_tertiary', 'siblings_finished_away',
                    'family_roster_version')
SPLIT_KEYS = SPLIT_COUNT_KEYS + ('other_family_members',)


def _old_echo_on_split_row(data, row):
    # The live old web resends siblings_in_tertiary and the member list (as served, or edited
    # without names) on EVERY save: on a version 2 row those are stale echoes, never edits.
    return row is not None and roster_version(row) >= ROSTER_VERSION_SPLIT \
        and not is_new_family_client(data)


def roster_fields_to_copy(data, src, dst):
    """The roster fields a two-way copy from ``src`` may write onto ``dst`` after the save ``data``:
    all, except that an old-web save never overwrites a version 2 row's split counts or members,
    and a lower roster version never overwrites a higher one's split counts or marker."""
    skip = (SPLIT_KEYS if _old_echo_on_split_row(data, dst)
            else SPLIT_COUNT_KEYS if roster_version(src) < roster_version(dst) else ())
    return tuple(f for f in PROFILE_FAMILY_FIELDS if f not in skip)


#: The roster values whose emptiness decides ``has_structured_roster``.
_FILLED_KEYS = ('father_name', 'father_occupation', 'mother_name', 'mother_occupation',
                'other_family_members')


def _roster_writes(data, stored, copy_to):
    """The filled-roster values the save ``data`` writes onto the application it is judged on: the
    application door's own (the member list as the cleaner will store it), or, with ``copy_to``, the
    profile door's copy (every field ``roster_fields_to_copy`` lets through, sent or as stored on the
    profile, as ``copy_family_roster`` writes them; no family field sent, no copy)."""
    if copy_to is None:
        writes = {f: data[f] for f in _FILLED_KEYS if f in data}
        if 'other_family_members' in writes:
            writes['other_family_members'] = clean_other_members(writes['other_family_members'])
        return writes
    if not any(f in data for f in PROFILE_FAMILY_FIELDS):
        return {}
    copied = roster_fields_to_copy(data, stored, copy_to)
    return {f: data.get(f, getattr(stored, f, None)) for f in _FILLED_KEYS if f in copied}


def family_emptied_error(app, writes):
    """``FAMILY_EMPTY`` when ``writes`` ({field: value}; a field not in it stays as stored) would
    take the FILLED family list of a submitted application (``profile_completed_at`` set) to an
    empty one, else ''. P2 review round 1 (doors): an emptied list sent the case back to the stored
    ticks. Before submit, or on a list never filled, nothing is judged; a profile has no submit."""
    if getattr(app, 'profile_completed_at', None) is None or not has_structured_roster(app):
        return ''
    after = SimpleNamespace(**{f: writes.get(f, getattr(app, f, None)) for f in _FILLED_KEYS})
    return '' if has_structured_roster(after) else FAMILY_EMPTY


def family_save_errors(data, stored=None, copy_to=None):
    """THE family rule for every door (application details, profile PUT, profile sync), read against
    the saved row ``stored`` (or None). First, on a version 2 row, an old-web save loses its
    ``SPLIT_KEYS`` (removed from ``data``; every other field still saves). Then returns
    ``{field: [message]}``, empty when it passes: the moved-out check, the member-name rule only on
    a save from a new client (``is_new_family_client``), and for every client the emptied-list rule
    (``family_emptied_error``) on the application ``stored``, or on ``copy_to``, the open application
    the profile PUT copies the roster to."""
    if _old_echo_on_split_row(data, stored):
        for key in SPLIT_KEYS:
            data.pop(key, None)
    errors = {}
    split = sibling_split_error(data, stored)
    if split:
        errors['siblings_finished_away'] = [split]
    if 'other_family_members' in data and is_new_family_client(data):
        named = new_member_name_error(data['other_family_members'],
                                      getattr(stored, 'other_family_members', None))
        if named:
            errors['other_family_members'] = [named]
    emptied = family_emptied_error(stored if copy_to is None else copy_to,
                                   _roster_writes(data, stored, copy_to))
    if emptied:
        errors.setdefault('other_family_members', [emptied])
    return errors


def tidy_member_names(members):
    """Profile door (it stores the member list as sent): trim each entry's ``name`` and cap it at
    200 characters, as ``clean_other_members`` does; a blank or non-text name is dropped. Nothing
    else changes. Returns the tidied list (a non-list is returned as it is)."""
    if not isinstance(members, list):
        return members
    out = []
    for member in members:
        if isinstance(member, dict) and 'name' in member:
            name = _member_name(member)[:200]
            member = {k: v for k, v in member.items() if k != 'name'}
            if name:
                member['name'] = name
        out.append(member)
    return out


def derive_first_in_family(application):
    """First-in-family is a CONSEQUENCE, not a self-declared toggle: True iff no
    sibling is in or through tertiary education (``tertiary_ever``: on version 1 the
    "now or before" count; on version 2 "now" plus "finished", moved out or not)."""
    return tertiary_ever(application) == 0


def has_structured_roster(application):
    """True once the student has entered ANY structured roster value — the signal
    that the derived ``parents_occupation`` summary should take over from any legacy
    free text (grandfathered apps keep their free text until they re-enter)."""
    if (application.father_occupation or application.mother_occupation
            or application.father_name or application.mother_name):
        return True
    return bool(application.other_family_members)


def earning_members(application):
    """Member roles in the roster whose profession EARNS income — the prefill default
    for the income wizard's "who is working" select (Phase-2-lite harmonisation, so the
    student doesn't re-name the same people). Roles use the income wizard's vocabulary:
    father / mother / guardian / brother / sister."""
    out = []
    if application.father_occupation and application.father_occupation not in NON_EARNING:
        out.append('father')
    if application.mother_occupation and application.mother_occupation not in NON_EARNING:
        out.append('mother')
    for member in (application.other_family_members or []):
        if not isinstance(member, dict):
            continue
        role, occ = member.get('role', ''), member.get('occupation', '')
        if role in ('guardian', 'brother', 'sister') and occ and occ not in NON_EARNING and role not in out:
            out.append(role)
    return out


def _roster_occupations(application, member):
    """The occupation codes the family details hold for *member* — one for father/mother, every
    matching entry of the pool for guardian/brother/sister. ``None`` when the details do not list
    the member at all (father/mother: no name AND no occupation; others: no entry of that role)."""
    if member in ('father', 'mother'):
        name = (getattr(application, f'{member}_name', '') or '').strip()
        occ = (getattr(application, f'{member}_occupation', '') or '').strip()
        return [occ] if (name or occ) else None
    found = [(m.get('occupation', '') or '').strip()
             for m in (getattr(application, 'other_family_members', None) or [])
             if isinstance(m, dict) and m.get('role') == member]
    return found or None


def parents_occupation_summary(application):
    """Build the legacy ``parents_occupation`` free-text from the structured roster,
    so the sponsor-profile prompt + officer view keep working. Returns '' when nothing
    structured is set (caller then leaves any existing free text untouched)."""
    parts = []
    if application.father_occupation:
        lbl = occupation_label(application.father_occupation, application.father_occupation_other)
        if lbl:
            parts.append(f'Father: {lbl}')
    if application.mother_occupation:
        lbl = occupation_label(application.mother_occupation, application.mother_occupation_other)
        if lbl:
            parts.append(f'Mother: {lbl}')
    for member in (application.other_family_members or []):
        if not isinstance(member, dict):
            continue
        role = ROLE_LABELS.get(member.get('role', ''), '')
        lbl = occupation_label(member.get('occupation', ''), member.get('occupation_other', ''))
        if role and lbl:
            parts.append(f'{role}: {lbl}')
    return '; '.join(parts)


def clean_other_members(raw):
    """Validate/normalise the member pool to a list of {role, occupation,
    occupation_other?, name?} dicts with known codes. Drops malformed entries; caps length.
    The name (family list P1) is kept trimmed, at most 200 characters, when given.
    Pure — used by the serializer."""
    out = []
    if not isinstance(raw, list):
        return out
    for member in raw[:MAX_OTHER_MEMBERS]:
        if not isinstance(member, dict):
            continue
        role = member.get('role', '')
        occ = member.get('occupation', '')
        if not (isinstance(role, str) and isinstance(occ, str)) \
                or role not in ROLE_CODES or occ not in PROFESSION_CODES:
            continue
        entry = {'role': role, 'occupation': occ}
        other = str(member.get('occupation_other', '') or '').strip()[:120]
        if occ == 'other' and other:
            entry['occupation_other'] = other
        name = _member_name(member)[:200]
        if name:
            entry['name'] = name
        out.append(entry)
    return out


def form_guardians_shape(value):
    """The apply form's ``guardians``: ``[]`` or exactly ``[{name: str, phone: str}]`` — nothing else
    (request #26, second review C). A crafted ``[[], {...}]`` used to pass, and every screen reads
    entry 0 as the parent while `bursary.guarantor_phone_for` reads the first entry WITH a phone,
    so the PIN target could be hidden from every reader. A validator on the serializer field."""
    from django.core.exceptions import ValidationError
    if value == []:
        return
    ok = (isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict)
          and set(value[0]) == {'name', 'phone'}
          and all(isinstance(value[0][k], str) for k in ('name', 'phone')))
    if not ok:
        raise ValidationError('guardians must be [] or [{"name": ..., "phone": ...}].')
