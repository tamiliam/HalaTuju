"""
Writing the apply form back to the canonical profile, and the intake snapshot.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`. Then, on 2026-10-03
(TD-055), the guardians write-back became a merge (`merge_guardians`) instead of an overwrite.
"""
from django.utils import timezone

from apps.courses import public as courses_public

from .. import contact_change
from ..shortlisting import count_spm_a_grades

# Financial fields the apply form may collect/refresh. Their canonical home is
# the StudentProfile (HalaTuju onboarding doesn't gather income), so the form
# writes them back to the profile rather than duplicating them on the
# application — avoiding a clash on the hierarchy of truth.
# NOT `receives_jkm` (item D, 2026-12-03): the form no longer asks it, and need rests on income
# documents, not an unchecked tick. A cached old form may still post it; it is ignored here.
_PROFILE_WRITEBACK_FIELDS = (
    'household_income', 'household_size', 'receives_str',
)

# About Me + My Family scalar fields the apply form now edits inline and commits
# on submit (S9). Same write-back-to-profile rule as the financial fields. NRIC
# is intentionally excluded — it changes only via the validated claim path,
# never an unchecked write (see docs/decisions.md, soft-NRIC).
# ⚠ NOT `referral_source` (sources Sprint D, 2026-10-19): the "Who referred you?" answer belongs to
# the APPLICATION (`referral_code` / `source`, written at submit by `services/intake.py`); the
# profile's chip is the course-selector's `?ref=` code (`apps.courses.referral_links`), and writing
# the bursary answer there showed it to a referral partner's logins on their Source column.
_PROFILE_ABOUTME_FIELDS = (
    'name', 'school', 'preferred_state', 'contact_phone',
    'preferred_call_language',
    # Pre-U sprint (2026-11-26): where STPM / Matric / Asasi / Diploma was completed. Profile-only,
    # like `school` — never the pathway's `pre_u_institution` (the destination).
    'pre_u_studied_at',
)

# Per-application fields that genuinely belong on the ScholarshipApplication row.
_APP_FIELDS = (
    'intended_pathway', 'intends_tertiary_2026', 'consent_to_contact', 'form_data',
    # Plans + Support intake (Sprint 7); mentoring_candidate is coordinator-set, not collected here.
    'field_of_study', 'pathways_considered', 'top_choices', 'upu_status',
    'other_scholarships', 'other_scholarships_text',
    'help_university', 'help_scholarship', 'anything_else',
    # Plans redesign (context-aware step) — all optional/additive
    'pathway_certainty', 'chosen_pathway', 'pre_u_track', 'pre_u_institution',
    'chosen_programme', 'uncertainty_reasons', 'uncertainty_note',
    # Truthfulness declaration signature (declared_at stamped separately below)
    'declaration_name',
)


#: The two keys the apply form's My Family block owns on the FIRST guardian entry.
_APPLY_GUARDIAN_KEYS = ('name', 'phone')


def _same_name(a, b):
    return ' '.join(str(a or '').split()).casefold() == ' '.join(str(b or '').split()).casefold()


def merge_guardians(existing, incoming):
    """TD-055 (2026-10-03): the apply form's guardians list, MERGED onto the stored one.

    The form collects ONE parent/guardian — ``[{name, phone}]``, or ``[]`` when both boxes are
    blank — and used to REPLACE the whole stored list with it, so any other key on that entry
    (``relationship``, ``occupation``, ``income`` — the model's documented shape) and any second
    entry were thrown away. Now the form writes only what it owns:

    * a filled form replaces entry 0's ``name`` and ``phone`` and keeps every later entry; entry 0's
      other keys are kept ONLY when the form names the SAME person (names equal, ignoring case and
      surrounding space) — a different name is a different guardian, and carrying the old one's
      relationship, occupation or income onto them would be a false record (review F4);
    * a blanked form removes entry 0's ``name`` and ``phone``; the entry goes only if nothing else
      is left on it; later entries stay.

    ⚠ For every list the apply form can have written itself — ``[]`` or one ``{name, phone}`` —
    the stored answer is IDENTICAL to the old overwrite (pinned in ``test_guardians_merge.py``).
    It differs only where some other writer stored more."""
    if not isinstance(incoming, list) or (incoming and not isinstance(incoming[0], dict)):
        return incoming                     # not the form's shape: written as sent, as before
    existing = [dict(g) for g in (existing if isinstance(existing, list) else [])
                if isinstance(g, dict)]
    first = existing[0] if existing else {}
    rest = existing[1:]
    kept = {k: v for k, v in first.items() if k not in _APPLY_GUARDIAN_KEYS}
    if incoming:
        same = _same_name(first.get('name'), incoming[0].get('name'))
        return [{**(kept if same else {}), **incoming[0]}] + rest
    return ([kept] if kept else []) + rest


def sync_profile_fields(profile, data):
    """
    Write the form's financial + About Me/My Family fields back to the canonical
    profile (commit-on-submit, S9). Only keys that are present and non-None
    overwrite (the form may legitimately omit a field that is already on the
    profile), and a blank never overwrites a saved answer (Data Safety S2 review round 2,
    `blank_guard.overwrites_with_blank`: a half-loaded form's empty phone, state, name or call
    language keeps the stored one; a real new value still wins). Parent/guardian details land in the ``guardians`` JSON list. The
    "Who referred you?" answer is NOT written to the profile at all (sources Sprint D,
    2026-10-19 — neither the chip nor the retired ``source`` column, and never
    ``referred_by_org``): it is the application's own. NRIC is never written here — claim path only.
    Returns the fields actually changed.
    """
    if profile is None:
        return []
    updated = []
    old_phone = profile.contact_phone
    # #67 scope 3 (D3): once the IC lock is on, the form may change the name only to the card's
    # own — anything else keeps the stored name, silently (the rest of the form still syncs).
    # Scope 3b (E6): an accepted locked name that is the card's words is stored tidied.
    from .. import identity
    for field in _PROFILE_WRITEBACK_FIELDS + _PROFILE_ABOUTME_FIELDS:
        if field in data and data[field] is not None:
            value = data[field]
            if field in ('school', 'pre_u_studied_at') and not str(value).strip():
                continue    # a blank school never overwrites a stored one (nor sets a blank)
            if courses_public.blank_guard.overwrites_with_blank(getattr(profile, field, None), value):
                continue    # Data Safety S2 review round 2: the same rule as every other door
            if field == 'name':
                if not identity.name_change_allowed(profile, value):
                    continue
                value = identity.student_name_to_store(profile, value)
            if getattr(profile, field, None) != value:
                setattr(profile, field, value)
                updated.append(field)

    # Parent/guardian name + phone live in the guardians JSON list — MERGED, never replaced (TD-055).
    if 'guardians' in data and data['guardians'] is not None:
        merged = merge_guardians(profile.guardians, data['guardians'])
        if profile.guardians != merged:
            profile.guardians = merged
            updated.append('guardians')

    # Changing the contact phone invalidates any prior verification (mirrors PUT /profile/). Data
    # Safety S3 (F5): only a different number, not the same one formatted another way.
    if 'contact_phone' in updated and contact_change.phone_changed(old_phone, profile.contact_phone):
        profile.contact_phone_verified = False
        updated.append('contact_phone_verified')

    if updated:
        profile.save(update_fields=list(dict.fromkeys(updated)) + ['updated_at'])

    return updated


def build_intake_snapshot(profile, app_data):
    """
    Freeze what the applicant declared at submit time — profile-derived academic
    + financial values plus the per-application fields. This is immutable audit
    evidence, NOT the live source of truth (the profile remains canonical).
    """
    p = profile
    return {
        'captured_at': timezone.now().isoformat(),
        'profile': {
            'name': getattr(p, 'name', '') if p else '',
            'school': getattr(p, 'school', '') if p else '',
            'pre_u_studied_at': getattr(p, 'pre_u_studied_at', '') if p else '',
            'preferred_state': getattr(p, 'preferred_state', '') if p else '',
            'contact_phone': getattr(p, 'contact_phone', '') if p else '',
            'preferred_call_language': getattr(p, 'preferred_call_language', '') if p else '',
            'guardians': getattr(p, 'guardians', []) if p else [],
            # THIS submit's answer (sources Sprint C/D) — the request's, never the profile's chip,
            # where a `?ref=` code sits; `services/intake.py` stores the same value on the row.
            'referral_source': (app_data.get('referral_source') or '')[:50],
            'exam_type': getattr(p, 'exam_type', '') if p else '',
            'grades': getattr(p, 'grades', {}) if p else {},
            'stpm_cgpa': courses_public.stpm_cgpa_of(p),     # CGPA sprint C2: the figure the gate used (grades first)
            'stpm_koko': getattr(p, 'stpm_koko', None) if p else None,   # C2: the merit's co-curriculum
            # Third results route S2a: what was declared for Matriculation / Asasi / Diploma, and
            # the results held at submit (the "highest completed" rule's answer then).
            'higher_cgpa': getattr(p, 'higher_cgpa', None) if p else None,
            'higher_koko': getattr(p, 'higher_koko', None) if p else None,
            'higher_institution_type': getattr(p, 'higher_institution_type', '') if p else '',
            'completed_qualifications': list(getattr(p, 'completed_qualifications', None) or [])
                                        if p else [],
            'results_held': courses_public.results_held(p) if p else '',
            'spm_a_count': count_spm_a_grades(courses_public.spm_grades_for(p)),   # tertiary: SPM prereq only (#62)
            'household_income': getattr(p, 'household_income', None) if p else None,
            'household_size': getattr(p, 'household_size', None) if p else None,
            'receives_str': bool(getattr(p, 'receives_str', False)) if p else False,
            'receives_jkm': bool(getattr(p, 'receives_jkm', False)) if p else False,
        },
        'application': {
            'intended_pathway': app_data.get('intended_pathway', ''),
            'intends_tertiary_2026': app_data.get('intends_tertiary_2026', True),
            'consent_to_contact': app_data.get('consent_to_contact', False),
            'form_data': app_data.get('form_data', {}),
            'field_of_study': app_data.get('field_of_study', ''),
            'pathways_considered': app_data.get('pathways_considered', []),
            'top_choices': app_data.get('top_choices', []),
            'upu_status': app_data.get('upu_status', ''),
            'other_scholarships': app_data.get('other_scholarships', []),
            'other_scholarships_text': app_data.get('other_scholarships_text', ''),
            'help_university': app_data.get('help_university', ''),
            'help_scholarship': app_data.get('help_scholarship', ''),
            'anything_else': app_data.get('anything_else', ''),
            # Plans redesign (context-aware step)
            'pathway_certainty': app_data.get('pathway_certainty', ''),
            'chosen_pathway': app_data.get('chosen_pathway', ''),
            'pre_u_track': app_data.get('pre_u_track', ''),
            'pre_u_institution': app_data.get('pre_u_institution', ''),
            'chosen_programme': app_data.get('chosen_programme', {}),
            'uncertainty_reasons': app_data.get('uncertainty_reasons', []),
            'uncertainty_note': app_data.get('uncertainty_note', ''),
        },
    }
