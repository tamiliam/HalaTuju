"""
Saving the deeper application detail the student edits after shortlisting.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Data Safety S2 (11 Dec 2026): a blank never overwrites a saved answer (`_guard_blanks`).
"""
from ..family_copy import GUARDED_ROSTER_FIELDS, ROSTER_CLEARABLE
from .. import write_trace
from ..models import FundingNeed


_DEEPER_FIELDS = (
    'aspirations', 'plans', 'fears', 'justification',
    # "Your story" guided narrative fields (S2 redesign)
    'first_in_family', 'parents_occupation',
    # TD-061: siblings_studying boolean dropped; only the count remains (S15).
    'siblings_studying_count',
    'family_context', 'daily_life',
    # Income Check-1 wizard answers (Documents → Household income).
    'income_route', 'income_earner', 'income_working_members', 'income_declared',
    'income_nonearning', 'siblings_in_school', 'siblings_in_tertiary',
    # Family list P1: the sibling split. `family_roster_version` is NOT here: only
    # family.apply_split_marker sets it, from the "finished" count.
    'siblings_finished_tertiary', 'siblings_finished_away',
    # Structured family roster (redesign 2026-06) — the new inputs. first_in_family
    # + parents_occupation above are DERIVED from these on save (see below).
    'father_name', 'father_occupation', 'father_occupation_other',
    'mother_name', 'mother_occupation', 'mother_occupation_other',
    'other_family_members',
)


_PROFILE_ADDRESS_FIELDS = ('address', 'postal_code', 'city')

#: Data Safety S2 (F2): the story and roster answers a blank never overwrites once saved. The income
#: wizard's answers (income_*) and the sibling split keep their own rules and are not listed.
_GUARDED_DEEPER = (
    'aspirations', 'plans', 'fears', 'justification', 'first_in_family', 'parents_occupation',
    'siblings_studying_count', 'family_context', 'daily_life',
) + GUARDED_ROSTER_FIELDS
#: D2: the optional story answers a save may clear, only by naming them in ``clear_fields``
#: (completeness requires aspirations, plans, daily_life and fears; the parents' names and jobs).
_CLEARABLE_DEEPER = frozenset({'justification', 'family_context', 'siblings_studying_count'}) | ROSTER_CLEARABLE
#: F4: the funding-need answers, guarded the same way; only the note is optional.
_GUARDED_FUNDING = ('categories', 'programme_months', 'funding_note')
_CLEARABLE_FUNDING = frozenset({'funding_note'})


def _guard_blanks(application, data, clear):
    """Data Safety S2 (F2, F4): the deeper answers, the funding need and the address with every
    blank that would overwrite a saved answer dropped (`blank_guard.drop_blank_overwrites`), unless
    the field is optional and named in ``clear``. Returns (deeper, funding need or None, address,
    the clear set with the derived "other job" clears, which the profile copy must honour too)."""
    from apps.courses import public as courses_public
    blank_guard = courses_public.blank_guard
    deeper = {k: data[k] for k in _DEEPER_FIELDS if k in data}
    clear = clear | blank_guard.occupation_other_clears(application, deeper)
    blank_guard.drop_blank_overwrites(application, deeper, _GUARDED_DEEPER, _CLEARABLE_DEEPER, clear)
    fn_data = data.get('funding_need')
    if fn_data is not None:
        fn_data = dict(fn_data)
        blank_guard.drop_blank_overwrites(FundingNeed.objects.filter(application=application).first(),
                                          fn_data, _GUARDED_FUNDING, _CLEARABLE_FUNDING, clear)
    addr = {k: data[k] for k in _PROFILE_ADDRESS_FIELDS if k in data}
    blank_guard.drop_blank_overwrites(application.profile, addr, _PROFILE_ADDRESS_FIELDS)
    return deeper, fn_data, addr, clear


def _start_trace(application, deeper, fn_data, addr):
    """Data Safety S4 (F17): watch what this save will write. Any failure here (a lookup query, a
    snapshot) is logged by class and gives an inert trace, so the save itself still runs whole."""
    from .. import family
    trace = write_trace.Trace(application, write_trace.DOOR_DETAILS, write_trace.SOURCE_PAGE)
    try:
        trace.watch(application, list(deeper) + ['first_in_family', 'parents_occupation'])
        if application.profile:
            trace.watch(application.profile, list(addr) + list(family.PROFILE_FAMILY_FIELDS),
                        prefix='profile.')
        if fn_data is not None:
            trace.watch(FundingNeed.objects.filter(application=application).first(), list(fn_data),
                        prefix='funding_need.',
                        getter=lambda: FundingNeed.objects.filter(application=application).first())
    except Exception as exc:
        write_trace.logger.warning('record_written trace setup failed: %s', type(exc).__name__)
        trace._dead = True
    return trace


def save_application_details(application, data):
    """Persist deeper-info fields, upsert funding-need, and sync address to profile.

    Address lives on the student profile (alongside preferred_state set during
    /apply), not on the application. The Story tab on /scholarship/application
    sends it here so the student saves everything with one button.
    """
    from .. import family
    from ..family_earners import earners_frozen
    from ..family_old_words import stored_parents_summary
    # Data Safety S2 (D2). Review round 2: the copy to the profile takes the same clear set as the
    # application, the derived "other job" clears included, so the two homes never diverge.
    deeper, fn_data, addr, clear = _guard_blanks(
        application, data, frozenset(data.get('clear_fields') or ()))
    # Data Safety S4 (F17): one trace row for this save (field names, never values).
    trace = _start_trace(application, deeper, fn_data, addr)
    if earners_frozen(application):     # family list P2, review round 1: a stamped list never
        deeper.pop('income_working_members', None)     # moves again; the browser's ticks are ignored
    # Normalise the optional member pool to a safe shape before persisting.
    if 'other_family_members' in deeper:
        deeper['other_family_members'] = family.clean_other_members(deeper['other_family_members'])
    family.apply_split_marker(deeper)   # a save carrying "finished" is version 2
    if deeper:
        for k, v in deeper.items():
            setattr(application, k, v)
        # The structured roster is now the INPUT; keep the two legacy columns
        # (first_in_family, parents_occupation) in sync as OUTPUTS so every
        # downstream reader (profile_engine, anomaly_engine, ledger) works unchanged.
        # Only takes over once the student has entered structured data — grandfathered
        # apps keep their existing free text / toggle until they re-enter.
        derived = []
        if family.has_structured_roster(application):
            application.first_in_family = family.derive_first_in_family(application)
            derived.append('first_in_family')
            # Owner ruling S4 = A: an old case keeps the old job words (family_old_words).
            summary = stored_parents_summary(application)
            if summary:
                application.parents_occupation = summary
                derived.append('parents_occupation')
        update_fields = list(dict.fromkeys(list(deeper.keys()) + derived)) + ['updated_at']
        application.save(update_fields=update_fields)
        # Mirror the roster back to the profile (the durable home) while the application
        # is still open, so /profile and the Story editor stay identical. Once the
        # application is decided its copy freezes and the profile is decoupled.
        if (application.profile
                and application.status not in family.DECIDED_STATUSES
                and any(k in deeper for k in family.PROFILE_FAMILY_FIELDS)):
            # A stale old page never overwrites a version 2 profile's split or members, and a
            # version 1 application never overwrites a version 2 profile's split.
            copy_fields = family.roster_fields_to_copy(data, application, application.profile)
            family.copy_family_roster(application, application.profile, copy_fields, clear)
            application.profile.save(update_fields=list(copy_fields))
    if fn_data is not None:
        FundingNeed.objects.update_or_create(application=application, defaults=fn_data)
    if addr and application.profile:
        for k, v in addr.items():
            setattr(application.profile, k, v)
        application.profile.save(update_fields=list(addr.keys()))
    trace.flush()
    return application
