"""The scholar file's Mentoring tab (student maintenance Sprint 7b, 2026-11-01). The rules live in
`apps/scholarship/mentoring.py`; THIS module is the fence and the HTTP shapes:

- `AdminScholarMentoringView` — `GET admin/scholarship/scholars/<pk>/mentoring/`;
- `AdminScholarMentoringActionView` — `POST .../mentoring/assign/` `{mentor_id, reason, email_student}`
  and `POST .../mentoring/end/` `{reason}`, and (S7c) `POST .../mentoring/handle-concern/` — "Mark as
  handled": every open concern the mentor raised on this file (idempotent);
- `AdminScholarMentoringSessionsView` — `POST .../mentoring/sessions/` `{met_on, mode, minutes, notes,
  next_step}`.

⚠ WHO: the scholar file's own fence (`_ScholarsBase._file_for`: the `scholars` key since sprint S1;
another organisation's file, an unknown one or one with no file is 404, never 403; everyone without the
key is refused) AND the tab's own readers (`mentoring.may_read_mentoring`, writes `mentoring.may_act`:
the Mentors roster's people). A `scholars` holder without the tab's key is refused this tab (403). A
MENTOR (S1-h) reads the tab of their own current student, read-only (`can_act` false, nothing
assignable) and writes nothing here: they log meetings on My students. A closed file reads, and refuses
every write (409 `file_closed`). One class per url shape (lessons, Billing 2026-10-29).
"""
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from .. import mentoring, mentoring_read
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
    def _mentoring_file(self, request, pk):
        """`(app, admin, error)`: the file's fence, then the Mentoring roles."""
        app, admin, err = self._file_for(request, pk)
        if err:
            return None, None, err
        # TD-498 (A1.10a): the tab's GET asks `mentoring.view`; every action `mentoring.edit`. A mentor's
        # GET (S1-h) passes; `_file_for` has already refused them every write.
        if request.method in SAFE_METHODS and self._as_mentor(admin):
            return app, admin, None
        if not (mentoring.may_read_mentoring if request.method in SAFE_METHODS else mentoring.may_act)(admin):
            return None, None, self._deny_role()
        return app, admin, None


class AdminScholarMentoringView(_MentoringBase):
    """GET — the tab: `{current, history, meetings, asked_for_help, assignable, can_act, file_closed,
    email_switch_on}` (`mentoring_read.file_payload`). A mentor's is read-only: no actions, no picker."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._mentoring_file(request, pk)
        if err:
            return err
        as_mentor = self._as_mentor(admin)
        body = mentoring_read.file_payload(admin, app, names_only=as_mentor)
        if as_mentor:
            body.update(can_act=False, assignable=[])
        return Response(body)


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
        emailed = None
        try:
            if action == 'assign':
                raw = data.get('mentor_id')
                if isinstance(raw, bool) or not isinstance(raw, (int, str)) or not str(raw).isdigit():
                    return _mentoring_refusal('bad_request')
                mentor = Mentor.objects.filter(pk=int(raw)).first()
                email = data.get('email_student', True)
                _row, emailed = mentoring.assign(admin, app, mentor, reason=reason,
                                                 email_student=email is not False)
            elif action == 'end':
                mentoring.end(admin, app, reason=reason)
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
    bad_minutes / notes_required / too_long / before_assignment."""

    def post(self, request, pk):
        app, admin, err = self._mentoring_file(request, pk)
        if err:
            return err
        data = _data(request)
        try:
            mentoring.log_session(admin, app, met_on=data.get('met_on'), mode=data.get('mode'),
                                  minutes=data.get('minutes'), notes=data.get('notes', ''),
                                  next_step=data.get('next_step', ''))
        except mentoring.MentoringError as e:
            return _mentoring_refusal(e.code)
        return Response(mentoring_read.file_payload(admin, app), status=status.HTTP_201_CREATED)
