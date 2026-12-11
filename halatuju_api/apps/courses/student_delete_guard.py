"""Data Safety S3 (F6, owner decision D3 = refuse, 28 Nov 2026; owner ruling 11 Dec 2026): a student
with a live submitted case, or with a case that was EVER AWARDED, cannot be deleted.

`StudentAdminDetailView.delete` used to run a bare ``student.delete()``. An application's ``profile``
is SET_NULL, so the delete left every submitted case without its student: the officer's page, the
verdict, the documents and any money all pointed at nobody.

1. A LIVE SUBMITTED CASE blocks (`live_submitted_cases`), and the super admin is told to close or
   withdraw it first. "Submitted" is the test the codebase already uses (`profile_sync_rule.submitted_q`,
   Data Safety S1): ``first_submitted_at`` set, ``profile_completed_at`` set, or a status only a
   submitted case reaches (`SUBMITTED_STATUSES`). A send-back case keeps ``first_submitted_at`` and so
   is still protected. The case stops blocking once it has ENDED: closed, withdrawn or expired, and
   rejected while the decision is not reopened (a reopened rejection is about to be decided again;
   `services/decline`, the same reading as `results_switch`).

2. A case that was EVER AWARDED blocks whatever its status now (`awarded_cases`, owner ruling 11 Dec
   2026): closing or withdrawing it does not release the student, because the award, the agreement
   and any money must keep a student to point at. The codebase has TWO signs of an award that
   disagree, and the guard blocks on EITHER (it fails closed; the filter lives beside the count's
   answer, `closure.award_ever_made_q`, reached through `apps.scholarship.public`):
   * `closure.ever_awarded_q`, the ONE answer to "was this student
     awarded" on the gift cards: awarded, active or in maintenance now, or closed after funding began
     (``active_at``). It leaves out an award that fell through;
   * ``awarded_at``, stamped once when a funder commits (`sponsorship/offers.py`, `stamp_first`) and
     never cleared, so it outlives a fallen-through award (`award_revert.revert_to_pool` keeps it);
     `staff_lifecycle._ended_past_the_award` reads it for the same reason.
   ``active_at`` (funded once, never cleared) is read beside them, so a funded case that later ended
   any other way still blocks.

A case that blocks on neither (withdrawn, expired, rejected, or closed without an award) keeps its
row: the delete only clears its ``profile`` link, as before.
"""
from .profile_sync_rule import submitted_q

CODE = 'student_has_submitted_case'
MESSAGE = ('This student has a submitted scholarship case. Close or withdraw the case first, '
           'then delete the student.')

AWARDED_CODE = 'student_has_awarded_case'
AWARDED_MESSAGE = ('This student has a scholarship case that was awarded. The case must keep its '
                   'student, so the student cannot be deleted.')

#: Statuses after which a case no longer blocks the delete (rejected is handled on its own below).
ENDED_STATUSES = frozenset({'closed', 'withdrawn', 'expired'})


def live_submitted_cases(profile):
    """The student's applications that are submitted (or later) and not ended."""
    return (profile.scholarship_applications.filter(submitted_q())
            .exclude(status__in=ENDED_STATUSES)
            .exclude(status='rejected', decision_reopened_at__isnull=True))


def awarded_cases(profile):
    """The student's applications that were ever awarded, on either sign (see the module note;
    the filter's home is `closure.award_ever_made_q`)."""
    from apps.scholarship.public import award_ever_made_q
    return profile.scholarship_applications.filter(award_ever_made_q())


def delete_refusal(profile):
    """The 409 body when ``profile`` may not be deleted now, else None. An award answers first: no
    close or withdrawal would release it."""
    if profile is None or getattr(profile, 'pk', None) is None:
        return None
    if awarded_cases(profile).exists():
        return {'error': AWARDED_MESSAGE, 'code': AWARDED_CODE}
    if live_submitted_cases(profile).exists():
        return {'error': MESSAGE, 'code': CODE}
    return None
