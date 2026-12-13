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

3. EVERY DELETE PATH ASKS IT (review round 1, finding 3): a ``pre_delete`` receiver on
   `StudentProfile` (`connect`, from `CoursesConfig.ready`) raises `StudentDeleteRefused` for a
   protected student, so the Django admin's delete page, its bulk action, a queryset delete and a
   shell all stop, not only the API view (which still answers its 409 body first). The receiver runs
   inside the delete's own transaction, so the check and the delete are one unit.
"""
from django.db.models import ProtectedError
from django.db.models.signals import pre_delete

from .profile_sync_rule import open_submitted_q

CODE = 'student_has_submitted_case'
MESSAGE = ('This student has a submitted scholarship case. Close or withdraw the case first, '
           'then delete the student.')

AWARDED_CODE = 'student_has_awarded_case'
AWARDED_MESSAGE = ('This student has a scholarship case that was awarded. The case must keep its '
                   'student, so the student cannot be deleted.')


def live_submitted_cases(profile):
    """The student's applications that are submitted (or later) and not ended
    (`profile_sync_rule.open_submitted_q`)."""
    return profile.scholarship_applications.filter(open_submitted_q())


def awarded_q():
    """Ever awarded, on either sign (see the module note; the filter's home is
    `closure.award_ever_made_q`). The held-results lock reads it too (`results_switch`)."""
    from apps.scholarship.public import award_ever_made_q
    return award_ever_made_q()


def awarded_cases(profile):
    """The student's applications that were ever awarded."""
    return profile.scholarship_applications.filter(awarded_q())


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


class StudentDeleteRefused(ProtectedError):
    """A delete of a protected student (see the module note). A `ProtectedError`, so the Django
    admin and any caller that already handles a protected row read it the same way."""

    def __init__(self, profile, refusal):
        super().__init__(refusal['error'], {profile})
        self.refusal = refusal


def _refuse_protected(sender, instance, **kwargs):
    refusal = delete_refusal(instance)
    if refusal:
        raise StudentDeleteRefused(instance, refusal)


def connect():
    """Hook the guard onto every `StudentProfile` delete (idempotent: one ``dispatch_uid``).

    ⚠ CALLERS ASK `delete_refusal` FIRST (review round 2, item 5). This receiver is the backstop,
    not the answer: it raises inside ``Collector.delete``'s own atomic block, so inside an OUTER
    ``transaction.atomic()`` the whole outer transaction is marked for rollback (catching the
    error there does not save it; later queries fail with ``TransactionManagementError``). Any code
    that deletes a student inside a wider transaction must check ``delete_refusal(profile)`` before
    ``delete()``, as `views_admin.PartnerStudentDetailView.delete` does."""
    from .models import StudentProfile
    pre_delete.connect(_refuse_protected, sender=StudentProfile,
                       dispatch_uid='data_safety_s3_student_delete_guard')
