"""The public face of the scholarship app, for the OTHER apps (audit A3.13, RD-04, TD-414).

The courses app reaches back into scholarship for a short list of things (the programme and
document models, the family copy rules, the WhatsApp and e-mail senders, the platform constants).
Before this module each of those was imported from whichever scholarship file held it. This
facade is the one door; a scholarship file behind it may move without courses noticing. It is the
mirror of `apps/courses/public.py` (A3.12).

Rules:
- Re-export only. Nothing here computes, so the facade adds no behaviour. A re-exported name is the
  SAME object as the one in its home module (`public.whatsapp is apps.scholarship.whatsapp`).
- A test that replaces a name patches it where the CALLER looks it up. Modules are re-exported as
  modules, so `mock.patch('apps.scholarship.whatsapp.send_otp')` still lands on the object courses
  calls.
- Callers import from here INSIDE a function, never at module level: this module loads the
  scholarship models, and the back-edge must not run at app-load (the code-standards budget
  `courses_to_scholarship_module_level_imports` stays 0).
- Sprint F2 package 2: `views_admin` and the reports app now come through here too (staff rules,
  invitations, usage, the Gemini cascade message).
"""
from . import (
    birth_state, constants, contact_change, emails, gemini, identity, invitations, mentoring, staff_footprint,
    staff_lifecycle, staff_mentor, staff_permissions_admin, staff_work, usage, whatsapp, write_trace,
)
from .closure import award_ever_made_q
from .results_route import note_profile_switch
from .criteria import StoredTreeRefused
from .family_copy import GUARDED_ROSTER_FIELDS, PATHWAY_CLEARABLE, ROSTER_CLEARABLE
from .family import (
    DECIDED_STATUSES,
    PROFILE_FAMILY_FIELDS,
    PROFILE_PATHWAY_FIELDS,
    apply_split_marker,
    copy_family_roster,
    copy_pathway,
    derive_first_in_family,
    family_save_errors,
    has_structured_roster,
    roster_fields_to_copy,
    tidy_member_names,
)
from .models import ApplicantDocument, Invitation, Programme
from .reviewer_onboarding import reviewer_profile_complete
from .services.offer_sync import is_complete_submission, revert_if_profile_incomplete

__all__ = [
    'ApplicantDocument', 'DECIDED_STATUSES', 'GUARDED_ROSTER_FIELDS', 'Invitation',
    'PATHWAY_CLEARABLE', 'PROFILE_FAMILY_FIELDS',
    'PROFILE_PATHWAY_FIELDS', 'Programme', 'apply_split_marker', 'birth_state', 'constants',
    'contact_change',
    'copy_family_roster', 'copy_pathway', 'derive_first_in_family', 'emails', 'award_ever_made_q',
    'note_profile_switch',
    'family_save_errors', 'gemini', 'has_structured_roster', 'identity', 'invitations',
    'is_complete_submission',
    'mentoring', 'revert_if_profile_incomplete', 'ROSTER_CLEARABLE', 'roster_fields_to_copy',
    'StoredTreeRefused', 'reviewer_profile_complete',
    'staff_footprint', 'staff_lifecycle', 'staff_mentor', 'staff_permissions_admin', 'staff_work',
    'tidy_member_names', 'usage', 'whatsapp', 'write_trace',
]
