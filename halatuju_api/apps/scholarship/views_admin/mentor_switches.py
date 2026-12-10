"""EVERY mentor's ONE Mentor switch, "Mentor assigned students" (`mentor.assigned`, part 3b), on the ONE Mentors door (S6d, owner Q6; part 3, owner 10 Dec 2026: "Mentor
is a role, like reviewer, like admin. There is only one category: mentors."). The switch rules live in
`apps/courses/staff_permissions.py` (the leaf) and the ONE write in `mentor_switches_admin.change_mentor_switches`;
this module is the fence and the HTTP shape:

- `switches_box` — the Mentor box on `GET admin/mentors/<id>/` as `switches`: `{keys, held, may_change}` for a
  login on Mentors (a mentor login, or staff on other tables too), else null.
- `switches_history` — the "Changes" card beside it as `history`: the Team editor's own rows
  (`staff._permission_history`), served only with a box.
- `AdminMentorSwitchesView` — `PATCH admin/mentors/<id>/switches/` `{mentor_switches: [the keys to be ON],
  dry_run?}` → 200 `{id, admin_id, dry_run, changed, mentor_switches, affected_scholars}`.

⚠ WHO: the Mentors page's ACTING fence (`_MentorsBase._target`): `invitations.edit` (a super, or an organisation
admin; else 403), and a mentor this caller manages (a super: any; an organisation admin: their own
organisation's; else 404, never 403). Nobody changes their own switches here (`own_permissions`); staff on other
tables also pass the Team editor's rule (`not_editable`, part 3b). The Team editor
(`AdminStaffPermissionsView`) serves and accepts no Mentor switch.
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
    """The Mentor box of a login on Mentors: `{keys, held}` (`msa.mentor_editor`) plus `may_change` (true only where
    `_MentorsBase._target` passes and the write would: an active login that is not the caller's own, and staff
    on other tables only where the Team editor's rule allows, `spa.may_edit`, part 3b). None for no
    login or a login not on Mentors (a revoked one, a stopped mentor)."""
    from .. import mentor_invite
    from .. import mentor_switches_admin as msa
    from .. import staff_permissions_admin as spa
    if login is None:
        return None
    box = msa.mentor_editor(login)
    if box is None:
        return None
    may = (mentor_invite.may_invite(caller) and mentor_invite.manageable(caller, mentor)
           and login.is_active and login.pk != caller.pk and (login.is_mentor or spa.may_edit(login, caller)))
    return {**box, 'may_change': bool(may)}


def switches_history(caller, login, box):
    """The "Changes" card under the box: the Team editor's rows and shape (`staff._permission_history`: the
    target's current organisation only, a super's address never to an organisation). Only beside a box: a viewer
    shown no box is shown no history (`[]`). The Mentors door's own scope already excludes an archived login."""
    from .staff import _permission_history
    return _permission_history(login, caller) if box is not None else []


class AdminMentorSwitchesView(_MentorsBase):
    """PATCH admin/mentors/<id>/switches/ `{mentor_switches, dry_run?}`. Refusals: 403 not super / org_admin, or
    `own_permissions`; 404 another organisation's, an archived or an unknown mentor; 400 `bad_request`,
    `unknown_permission`, `not_editable`, `not_active` (a revoked login), `not_a_mentor` (a stopped mentor); 409
    `has_scholars` (`affected_scholars`) and `not_stored` (keys that are not a list, or another key would move)."""

    def patch(self, request, pk):
        from .. import mentor_switches_admin as msa
        from .. import staff_permissions_admin as spa
        admin, mentor, login, err = self._target(request, pk)
        if err:
            return err
        if login is None:
            return _error('not_found', status.HTTP_404_NOT_FOUND)
        body = request.data if isinstance(request.data, dict) else None
        if body is None or 'mentor_switches' not in body or set(body) - _BODY:
            return _error('bad_request', status.HTTP_400_BAD_REQUEST,
                          'mentor_switches must be a list of switch names.')
        dry_run = body.get('dry_run') is True
        try:
            target, plan = msa.change_mentor_switches(login.pk, body['mentor_switches'], by=admin,
                                                      dry_run=dry_run)
        except spa.PermissionChangeRefused as refused:
            return Response({'error': refused.message, 'code': refused.code, **refused.extra},
                            status=refused.status)
        if not dry_run and plan['changed']:
            logger.info('AUDIT mentor_switches_changed mentor=%s target=%s before=%s after=%s by=%s', mentor.pk,
                        target.pk, ','.join(plan['before']) or '-', ','.join(plan['after']) or '-', admin.pk)
        return Response({'id': mentor.pk, 'admin_id': target.pk, 'dry_run': dry_run, 'changed': plan['changed'],
                         'mentor_switches': plan['after'], 'affected_scholars': plan['affected_scholars']})
