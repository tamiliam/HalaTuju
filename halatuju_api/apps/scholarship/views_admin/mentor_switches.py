"""A MENTOR-ONLY login's two Mentor switches, on the Mentors page's own door (S6d, owner Q6, lead ruling (b),
9 Dec 2026). The switch rules live in `apps/courses/staff_permissions.py` (the leaf) and the ONE write in
`staff_permissions_admin.change_mentor_switches`; this module is the fence and the HTTP shape:

- `switches_box` — the Mentor box on `GET admin/mentors/<id>/` as `switches`: `{keys, held, may_change}` for a
  mentor-only login on Mentors, else null. Read by the staff editor's own helper (`spa.mentor_editor`).
- `AdminMentorSwitchesView` — `PATCH admin/mentors/<id>/switches/` `{mentor_switches: [the keys to be ON],
  dry_run?}` → 200 `{id, admin_id, dry_run, changed, mentor_switches}`.

⚠ WHO: the Mentors page's ACTING fence (`_MentorsBase._target`): `invitations.edit` (a super, or an organisation
admin; else 403), and a mentor this caller manages (a super: any; an organisation admin: their own
organisation's; else 404, never 403). A mentor holds no such door, so nobody changes their own switches here.
⚠ A STAFF mentor answers 400 `staff_mentor`: their switches are on the Team Permissions tab
(`AdminStaffPermissionsView`), under the staff fence, which this module never widens.
"""
import logging

from rest_framework import status
from rest_framework.response import Response

from .mentors import _MentorsBase
from .source_users import _error

# ⚠ THE PACKAGE'S name, never `__name__` — an audit line must stay on the scrape metric (H11).
logger = logging.getLogger('apps.scholarship.views_admin')

_BODY = {'mentor_switches', 'dry_run'}


def switches_box(caller, mentor, login):
    """The mentor-only login's Mentor box: the staff editor's `{keys, held}` plus `may_change` (true only where
    `_MentorsBase._target` passes and the write would: an active login that is not the caller's own). None for
    a staff mentor (the Team Permissions tab shows theirs), no login, or a login not on Mentors."""
    from .. import mentor_invite
    from .. import staff_permissions_admin as spa
    if login is None or not login.is_mentor:
        return None
    box = spa.mentor_editor(login)
    if box is None:
        return None
    may = (mentor_invite.may_invite(caller) and mentor_invite.manageable(caller, mentor)
           and login.is_active and login.pk != caller.pk)
    return {**box, 'may_change': bool(may)}


class AdminMentorSwitchesView(_MentorsBase):
    """PATCH admin/mentors/<id>/switches/ `{mentor_switches, dry_run?}`. Refusals: 403 not super / org_admin;
    404 another organisation's, an archived or an unknown mentor; 400 `staff_mentor`, `bad_request`,
    `unknown_permission`, `not_active` (a revoked login), `not_a_mentor` (a stopped mentor); 409 `not_stored`
    (the one write value refused: keys that are not a list, or another key would move)."""

    def patch(self, request, pk):
        from .. import staff_permissions_admin as spa
        admin, mentor, login, err = self._target(request, pk)
        if err:
            return err
        if login is None:
            return _error('not_found', status.HTTP_404_NOT_FOUND)
        if login.is_staff_mentor:
            return _error('staff_mentor', status.HTTP_400_BAD_REQUEST,
                          "A staff member's Mentor switches are on their Permissions tab.")
        body = request.data if isinstance(request.data, dict) else None
        if body is None or 'mentor_switches' not in body or set(body) - _BODY:
            return _error('bad_request', status.HTTP_400_BAD_REQUEST,
                          'mentor_switches must be a list of switch names.')
        dry_run = body.get('dry_run') is True
        try:
            target, plan = spa.change_mentor_switches(login.pk, body['mentor_switches'], by=admin,
                                                      dry_run=dry_run)
        except spa.PermissionChangeRefused as refused:
            return Response({'error': refused.message, 'code': refused.code, **refused.extra},
                            status=refused.status)
        if not dry_run and plan['changed']:
            logger.info('AUDIT mentor_switches_changed mentor=%s target=%s before=%s after=%s by=%s', mentor.pk,
                        target.pk, ','.join(plan['before']) or '-', ','.join(plan['after']) or '-', admin.pk)
        return Response({'id': mentor.pk, 'admin_id': target.pk, 'dry_run': dry_run, 'changed': plan['changed'],
                         'mentor_switches': plan['after']})
