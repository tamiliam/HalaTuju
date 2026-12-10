"""
The ending and maintenance choice lists of `ScholarshipApplication`.

Moved here VERBATIM from `models/applications.py` (family list, 2026-12-08) so that file, at its
size allowance, has room again. Moves only: `ScholarshipApplication` still carries every list as
the same class attribute (`ScholarshipApplication.REJECTION_CATEGORIES` and the rest resolve
exactly as before), and no field, no `choices` value, no `Meta` was touched, so
`makemigrations --check` reports no changes. See `__init__.py`.
"""

# Rejection bucket — WHY/WHEN an application ended at status='rejected'. Pre-shortlist
# rejections (merit/need/ineligible) are set automatically by the engine at submit; the
# post-shortlist ones (interview/contractual/incomplete) are set by an admin action. Drives
# which decline email is sent and whether the Review & actions panel stays visible (only the
# pre-shortlist buckets hide it — those applicants were never reviewed; 'incomplete' KEEPS the
# panel so the recorded reason/who/when of an irreversible reject stays auditable on the case).
# Anything NOT in emails._DECLINE_TEMPLATES (ineligible, contractual, incomplete) gets the
# generic warm decline (FAIL_*) — deliberate for 'incomplete': the 'interview' copy opens
# "thank you for COMPLETING your application", which is false for a student who never did.
REJECTION_CATEGORIES = [
    ('merit', 'Did not meet the academic/merit floor'),       # engine: academic floor
    ('need', 'Did not meet the financial-need criteria'),     # engine: income test
    ('ineligible', 'Out of scope / ineligible'),              # engine: consent/intent/IPTS gate
    ('interview', 'Reviewed but not selected'),               # admin: post-shortlist decline
    ('contractual', 'Failed post-award contractual steps'),   # admin: post-accept decline
    ('incomplete', 'Did not complete the application'),       # org_admin: drop a stuck shortlisted applicant
    ('pre_interview', 'Rejected before interview'),           # #75: at Awaiting review, no reviewer
]
# #75: the main reason for a reject before interview (services/pre_interview.py). Internal only.
REJECTION_REASONS = [(c, c) for c in ('not_b40', 'not_government_institution', 'results_too_low',
                                      'programme_requirements', 'not_responsive', 'other')]

# Closure bucket — WHY an application reached status='closed' (manual close; closure.py has the
# table by stage). Positive: 'graduated'/'completed'; negative: 'withdrawn'/'lapsed'/'terminated'/'stalled'.
CLOSURE_REASONS = [
    ('graduated', 'Graduated — completed the programme'),
    ('completed', 'Completed the contractual support period'),
    ('withdrawn', 'Withdrawn by the student'),
    ('lapsed', 'Lapsed — support stopped (fell away)'),
    ('terminated', 'Terminated for cause'),
    ('stalled', 'No movement — closed by an officer'),
]

# Post-award S5: the operational sub-state WITHIN status='maintenance' (the funded
# recurring loop). An admin lifecycle overlay, distinct from the sponsor-facing
# ACADEMIC band (`pool.derive_progress_state`, derived from semester results):
#   on_track       — funded, in good standing (default)
#   probation      — at-risk (poor result / concern); support continues but flagged
#   on_hold        — paused (a tranche release is BLOCKED until resumed)
#   ready_to_close — support fulfilled / final result in; the S6 manual close reads this
# Only meaningful while IN MAINTENANCE (`maintenance_scope.is_in_maintenance`); 'on_track' otherwise.
MAINTENANCE_SUBSTATES = [
    ('on_track', 'On track'),
    ('probation', 'Probation (at-risk)'),
    ('on_hold', 'On hold (paused)'),
    ('ready_to_close', 'Ready to close'),
]
