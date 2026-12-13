"""The mentor ACTIONS door, `POST admin/mentors/<id>/<action>/` (moved verbatim from `mentors.py`, which sat at
the 600-line standard; moves only, TD-965 A2 follow-up). Re-exported by the package root, as before."""
import logging

from rest_framework import status
from rest_framework.response import Response

from apps.courses import public as courses_public

from .mentors import _MentorsBase, mentor_rows
from .source_users import _error

# ⚠ THE PACKAGE'S name, never `__name__` — an audit line must stay on the scrape metric (H11).
logger = logging.getLogger('apps.scholarship.views_admin')

#: TD-965 review round 2 (owner: Team Change suspends and deletes only a member who holds no role): the actions
#: that switch a mentor login off or back on. A mentor holds a role, so a `team.edit`-alone holder gets 404 on these
#: (`staff_fence.may_suspend_or_delete`); their Remove (to "No group") and a staff mentor's Stop / Resume stay open.
ENDS = ('deactivate', 'reactivate')


class AdminMentorActionView(_MentorsBase):
    """POST admin/mentors/<id>/<action>/ — `resend` (invited only: 400 `already_joined` /
    `not_active`), `revoke` (invited only: withdraws the invitation, switches the login off, kills
    the emailed password, stamps the mentor inactive), `deactivate` (any not-inactive mentor; never a
    delete; 409 `has_scholars` with `scholars_now` while they mentor anybody — owner O18, TD-606, the
    staff Revoke's body) and `reactivate` (inactive only: 400 `active`; a never-signed-in mentor is sent the
    invitation again). 200 the row + `emailed`; 404 an unknown action or another organisation's
    mentor; 500 `not_configured`; 502 `reset_failed` / `send_failed`."""
    ACTIONS = ('resend', 'revoke', 'deactivate', 'reactivate', 'stop', 'resume', 'remove')   # M1a: + remove
    # TD-965 A2 follow-up: `resend` / `revoke` are routed to `AdminMentorInvitationActionView` (Invitations
    # Change); this door (Team Change) answers the Team page's actions.
    STAFF_ACTIONS = ('stop', 'resume')   # S7d: the only two that act on a staff mentor

    def post(self, request, pk, action):
        from .. import mentor_invite
        if action not in self.ACTIONS:
            return _error('not_found', status.HTTP_404_NOT_FOUND)
        admin, mentor, login, err = self._target(request, pk)
        if err:
            return err
        if action in ENDS and not courses_public.may_suspend_or_delete(admin, login):
            return _error('not_found', status.HTTP_404_NOT_FOUND)   # TD-965 R2: Team Change never ends a mentor
        staff = login is not None and login.is_staff_mentor
        if staff != (action in self.STAFF_ACTIONS):
            return _error('staff_mentor' if staff else 'not_staff', status.HTTP_400_BAD_REQUEST)
        if staff:
            return self._staff_action(admin, mentor, login, action)
        if action == 'remove':
            return self._remove_login(request, admin, mentor, login)
        emailed = None
        if action == 'resend':
            emailed, refusal = mentor_invite.resend_invite(admin, mentor, login)
        elif action == 'reactivate':
            _, emailed, refusal = mentor_invite.reactivate(admin, mentor, login)
        elif action == 'revoke':
            _, refusal = mentor_invite.revoke_invite(admin, mentor, login)
        else:
            n, refusal = mentor_invite.deactivate(admin, mentor, login)
            if refusal == 'has_scholars':                 # O18: nothing ended, nothing switched off
                return _has_scholars(login, n)
        if refusal in ('already_joined', 'not_active', 'active', 'no_login', 'not_arrived',
                       'staff_mentor'):   # M1b review: made staff after the read above
            return _error(refusal, status.HTTP_400_BAD_REQUEST)
        if refusal == 'not_configured':
            return _error('not_configured', status.HTTP_500_INTERNAL_SERVER_ERROR,
                          'Supabase service role key not configured')
        if refusal:
            return _error('reset_failed', status.HTTP_502_BAD_GATEWAY, 'Failed to reset the password')
        logger.info('AUDIT mentor_%s mentor=%s account=%s emailed=%s by=%s', action, mentor.pk,
                    login.pk if login else '-', emailed, admin.email or '')
        row = {**mentor_rows(admin, [mentor])[0], 'manageable': self.manageable(admin, mentor)}   # this page's
        if action == 'resend' and not emailed:
            return Response({**row, 'emailed': False, 'error': 'Failed to send the email',
                             'code': 'send_failed'}, status=status.HTTP_502_BAD_GATEWAY)
        return Response({**row, 'emailed': emailed})

    def _staff_action(self, admin, mentor, login, action):
        """S7d: "Stop mentoring" / "Mentor again" for a staff member — no email, their login untouched.
        400 `not_active` (already stopped), `active` (not stopped), `not_eligible` (Mentor again for a
        revoked login or a role that may not mentor)."""
        from .. import staff_mentor
        if action == 'stop':
            ended, refusal = staff_mentor.stop(admin, mentor, login)
        else:
            ended, refusal = 0, staff_mentor.resume(admin, mentor, login)
        if refusal == staff_mentor.HAS_SCHOLARS:      # M1a (owner O5): nothing ended
            return _has_scholars(login, ended)
        if refusal:
            return _error(refusal, status.HTTP_400_BAD_REQUEST)
        return Response({**mentor_rows(admin, [mentor])[0], 'emailed': None, 'ended': ended})

    def _remove_login(self, request, admin, mentor, login):
        """M1a: Remove a MENTOR LOGIN from Mentors, its only group — so only with ``{to_no_group: true}``
        (400 `last_table` without it), and it stays on as "No group" (`staff_mentor.remove_mentor_login`)."""
        from .. import staff_mentor
        body = request.data if isinstance(request.data, dict) else {}
        if body.get('to_no_group') is not True:
            return _error('last_table', status.HTTP_400_BAD_REQUEST)
        n, refusal = staff_mentor.remove_mentor_login(admin, mentor, login)
        if refusal == staff_mentor.HAS_SCHOLARS:
            return _has_scholars(login, n)
        if refusal:
            return _error(refusal, status.HTTP_400_BAD_REQUEST)
        return Response({**mentor_rows(admin, [mentor])[0], 'emailed': None, 'becomes_member': True})


def _has_scholars(login, n):
    from .. import staff_mentor
    # M1b review: a Mentor has no name of its own (`mentoring.mentor_name` reads this same login), so a
    # missing login or a blank name reads "This mentor", never a sentence that starts with a space.
    name = (login.name if login is not None else '') or 'This mentor'
    return Response(staff_mentor.has_scholars_body(name, n), status=status.HTTP_409_CONFLICT)


class AdminMentorInvitationActionView(AdminMentorActionView):
    """POST admin/mentors/<id>/resend/ and admin/mentors/<id>/revoke/ — the INVITATIONS page's Mentor tab
    (`MentorRoster`: Resend, and Cancel = revoke). TD-965 A2 follow-up (owner, 12 Dec 2026: a page's actions
    answer to that page's own permission): Invitations Change (`mentor_invite.may_invite`, else 403) and a mentor
    of the caller's own organisation (`mentor_invite.manageable`; a super any; else 404). Routed before
    `<action>/`, so these two never reach the Team page's door; the Team page never calls them. Fixed by the
    route, never by a client flag (`_MentorsBase.on_team_page`)."""
    on_team_page = False
    ACTIONS = ('resend', 'revoke')
