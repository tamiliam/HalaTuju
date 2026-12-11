"""Data Safety S3 (F6, owner decision D3 = refuse, 28 Nov 2026): a student with a live submitted case
cannot be deleted.

`StudentAdminDetailView.delete` used to run a bare ``student.delete()``. An application's ``profile``
is SET_NULL, so the delete left every submitted case without its student: the officer's page, the
verdict, the documents and any money all pointed at nobody. The super admin is now told to close or
withdraw the case first.

"Submitted" is the test the codebase already uses (`profile_sync_rule.applies`, Data Safety S1):
``first_submitted_at`` set, ``profile_completed_at`` set, or a status only a submitted case reaches
(`SUBMITTED_STATUSES`). A send-back case keeps ``first_submitted_at`` and so is still protected.

The case no longer blocks once it has ENDED, which is what "close or withdraw it first" asks for:
closed, withdrawn or expired, and rejected while the decision is not reopened (a reopened rejection
is about to be decided again; `services/decline`, the same reading as `results_switch`). The ended
case keeps its row: the delete only clears its ``profile`` link, as before.
"""
from django.db.models import Q

from .profile_sync_rule import SUBMITTED_STATUSES

CODE = 'student_has_submitted_case'
MESSAGE = ('This student has a submitted scholarship case. Close or withdraw the case first, '
           'then delete the student.')

#: Statuses after which a case no longer blocks the delete (rejected is handled on its own below).
ENDED_STATUSES = frozenset({'closed', 'withdrawn', 'expired'})


def live_submitted_cases(profile):
    """The student's applications that are submitted (or later) and not ended."""
    submitted = (Q(first_submitted_at__isnull=False) | Q(profile_completed_at__isnull=False)
                 | Q(status__in=SUBMITTED_STATUSES))
    return (profile.scholarship_applications.filter(submitted)
            .exclude(status__in=ENDED_STATUSES)
            .exclude(status='rejected', decision_reopened_at__isnull=True))


def delete_refusal(profile):
    """The 409 body when ``profile`` may not be deleted now, else None."""
    if profile is None or getattr(profile, 'pk', None) is None:
        return None
    if not live_submitted_cases(profile).exists():
        return None
    return {'error': MESSAGE, 'code': CODE}
