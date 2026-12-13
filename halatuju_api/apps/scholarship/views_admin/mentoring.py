"""The scholar file's Mentoring tab (student maintenance Sprint 7b, 2026-11-01). The rules live in
`apps/scholarship/mentoring.py`; THIS module is the fence and the HTTP shapes:

- `AdminScholarMentoringView` — `GET admin/scholarship/scholars/<pk>/mentoring/`;
- `AdminScholarMentoringActionView` — `POST .../mentoring/assign/` `{mentor_id, reason, email_student, handover_note}`
  and `POST .../mentoring/end/` `{reason, handover_note}`, and (S7c) `POST .../mentoring/handle-concern/` — "Mark as
  handled": every open concern the mentor raised on this file (idempotent);
- `AdminScholarMentoringSessionsView` — `POST .../mentoring/sessions/` `{met_on, mode, minutes, notes,
  next_step}`.

⚠ WHO: the scholar file's own fence (`_ScholarsBase._file_for`: the `scholars` key since sprint S1;
another organisation's file, an unknown one or one with no file is 404, never 403; everyone without the
key is refused) AND the tab's own readers (`mentoring.may_read_mentoring`, writes `mentoring.may_act`:
the Mentors roster's people). A `scholars` holder without the tab's key is refused this tab (403). A
MENTOR (S1-h) reads the tab of their own current student, read-only (`can_act` false, nothing
assignable) and writes ONE thing here, a meeting (S6e part 1, the sessions POST: My students' own rule,
`mentor_desk.log_own_session`); never assign, end or mark handled. S6e part 1c (owner, 12 Dec 2026): the
same MENTOR PATH holds in the `scholars` scope — a key holder who is this scholar's current mentor reads the
tab (their keys' fuller answer where they have `mentoring.view`) and logs a meeting as a MENTOR entry, even
with `mentoring.edit`; a meeting with anyone else's scholar stays a staff entry. A closed file reads, and refuses
every write (409 `file_closed`). One class per url shape (lessons, Billing 2026-10-29).
"""
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from .. import mentor_desk, mentoring, mentoring_read
from ..models import Mentor
from .scholars import _ScholarsBase

_STATUS = {
    'forbidden': status.HTTP_403_FORBIDDEN,
    'not_found': status.HTTP_404_NOT_FOUND,
    'file_closed': status.HTTP_409_CONFLICT,
    'already_assigned': status.HTTP_409_CONFLICT,
    'conflict': status.HTTP_409_CONFLICT,
    'no_mentor': status.HTTP_409_CONFLICT,
}


def _mentoring_refusal(code):
    if code == 'not_found':
        return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
    return Response({'error': code, 'code': code}, status=_STATUS.get(code, status.HTTP_400_BAD_REQUEST))


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


class _MentoringBase(_ScholarsBase):
    def _mentoring_file(self, request, pk, *, mentor_may_write=False):
        """`(app, admin, error)`: the file's fence, then the Mentoring roles."""
        app, admin, err = self._file_for(request, pk, mentor_may_write=mentor_may_write)
        if err:
            return None, None, err
        # TD-498 (A1.10a): the tab's GET asks `mentoring.view`; every action `mentoring.edit`. A mentor's
        # GET (S1-h) passes; `_file_for` has already refused them every write but the meeting log
        # (S6e part 1: `mentor_may_write`, the sessions POST alone), which `mentor_desk` then judges.
        if self._as_mentor(admin):
            return app, admin, None
        safe = request.method in SAFE_METHODS
        if (mentoring.may_read_mentoring if safe else mentoring.may_act)(admin):
            return app, admin, None
        # S6e part 1c: a `scholars` holder who is THIS scholar's current mentor reads the tab and logs a meeting
        # (`mentor_may_write`, the sessions POST alone) as a mentor would; never assign, end or mark handled.
        if (safe or mentor_may_write) and self._mentor_path(admin, app.pk) is not None:
            return app, admin, None
        return None, None, self._deny_role()

    def _mentor_body(self, admin, app):
        """The tab for a MENTOR-ONLY caller (S6e part 1): names only, other meetings as date + how
        (`mentoring_read.file_payload(mentor_id=...)`), nothing to assign, end or mark handled, and
        `can_log_meeting` — their own meeting door (`AdminScholarMentoringSessionsView`), open while the
        file is in maintenance."""
        body = mentoring_read.file_payload(admin, app, names_only=True,
                                           mentor_id=self._mentor_path(admin, app.pk).mentor_id)
        body.update(can_act=False, assignable=[], can_log_meeting=not body['file_closed'])
        return body

    def _tab(self, admin, app):
        """The keys' answer where it gives more (`mentoring.view`), else the mentor's own (S6e part 1c)."""
        if self._as_mentor(admin) or not mentoring.may_read_mentoring(admin):
            return self._mentor_body(admin, app)
        return mentoring_read.file_payload(admin, app)


class AdminScholarMentoringView(_MentoringBase):
    """GET — the tab: `{current, history, meetings, asked_for_help, assignable, can_act, file_closed,
    email_switch_on}` (`mentoring_read.file_payload`). A mentor's is read-only: no actions, no picker."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._mentoring_file(request, pk)
        if err:
            return err
        return Response(self._tab(admin, app))


class AdminScholarMentoringActionView(_MentoringBase):
    """POST .../mentoring/assign/ and .../mentoring/end/ — 200 with the tab's payload (plus
    `emailed` on an assign). Refusals as `mentoring.MentoringError` codes: 403 forbidden; 404;
    409 file_closed / already_assigned / conflict / no_mentor; 400 mentor_not_found /
    mentor_inactive / mentor_switched_off (S6d 3b) / own_application / mentor_not_in_gift (I4) / too_long /
    bad_request."""
    ACTIONS = ('assign', 'end', 'handle-concern')

    def post(self, request, pk, action):
        if action not in self.ACTIONS:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        app, admin, err = self._mentoring_file(request, pk)
        if err:
            return err
        data = _data(request)
        reason = data.get('reason', '')
        note = data.get('handover_note', '')     # S6e: for the next mentor, on Change / End
        emailed = None
        try:
            if action == 'assign':
                raw = data.get('mentor_id')
                if isinstance(raw, bool) or not isinstance(raw, (int, str)) or not str(raw).isdigit():
                    return _mentoring_refusal('bad_request')
                mentor = Mentor.objects.filter(pk=int(raw)).first()
                email = data.get('email_student', True)
                _row, emailed = mentoring.assign(admin, app, mentor, reason=reason, handover_note=note,
                                                 email_student=email is not False)
            elif action == 'end':
                mentoring.end(admin, app, reason=reason, handover_note=note)
            else:
                mentoring.handle_concern(admin, app)
        except mentoring.MentoringError as e:
            return _mentoring_refusal(e.code)
        payload = mentoring_read.file_payload(admin, app)
        if action == 'assign':
            payload['emailed'] = emailed
        return Response(payload)


class AdminScholarMentoringSessionsView(_MentoringBase):
    """POST .../mentoring/sessions/ — log a meeting with the CURRENT mentor. 201 with the tab's
    payload. Refusals: 403; 404; 409 file_closed / no_mentor; 400 bad_date / future_date / bad_mode /
    bad_minutes / notes_required / too_long / before_assignment.

    S6e part 1 (My students merged into Scholars): a MENTOR-ONLY caller logs here with My students' own
    write (`mentor_desk.log_own_session`: their CURRENT scholar, re-checked under the lock; `concern: true`
    is "I am worried about this student"), and gets their own tab back (`_mentor_body`). The switch off
    ("Mentor assigned students") is 403 before any lookup; another mentor's scholar or an ended
    assignment is 404. Admins with `mentoring.edit` are unchanged (`mentoring.log_session`).
    A MENTOR LOGIN is opted in (`mentor_methods`, owner-approved review M1, 11 Dec; declared in
    `test_mentor_desk.TestTheMentorMethodsAreTheListedOnes`): the POST alone, never a GET here. Only the
    fields My students' form sends are read (met_on, mode, minutes, notes, next_step, a literal `concern:
    true`); who logged it, the mentor and the assignment come from the lock, never from the body."""
    mentor_methods = ('post',)

    def post(self, request, pk):
        app, admin, err = self._mentoring_file(request, pk, mentor_may_write=True)
        if err:
            return err
        data = _data(request)
        # S6e part 1c (owner condition 2): a meeting with one's OWN current scholar is a MENTOR entry, in either
        # scope (`log_own_session`: logged_by_mentor, the concern tick); with anyone else's, a staff entry.
        if self._mentor_path(admin, app.pk) is not None:
            try:
                mentor_desk.log_own_session(
                    admin, pk, met_on=data.get('met_on'), mode=data.get('mode'), minutes=data.get('minutes'),
                    notes=data.get('notes', ''), next_step=data.get('next_step', ''),
                    concern=data.get('concern') is True)
            except mentoring.MentoringError as e:
                return _mentoring_refusal(e.code)
            # A race: ended (or changed) between the write and this read, the meeting is saved and nothing
            # of the file is served (My students' own answer, kept when its door was removed in S6e 1c).
            self._mentee_rows = None          # re-read: the write may have raced an End
            if self._mentor_path(admin, pk) is None:
                return Response({'saved': True}, status=status.HTTP_201_CREATED)
            return Response(self._tab(admin, app), status=status.HTTP_201_CREATED)
        try:
            mentoring.log_session(admin, app, met_on=data.get('met_on'), mode=data.get('mode'),
                                  minutes=data.get('minutes'), notes=data.get('notes', ''),
                                  next_step=data.get('next_step', ''))
        except mentoring.MentoringError as e:
            return _mentoring_refusal(e.code)
        return Response(mentoring_read.file_payload(admin, app), status=status.HTTP_201_CREATED)
