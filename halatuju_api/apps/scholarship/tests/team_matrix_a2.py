"""TD-965 A2 follow-ups (owner, 12 Dec 2026: a page's actions answer to that page's own permission): the
access-matrix cells for `test_team_tables_matrix.py`. Kept here so the matrix file does not grow.

- Two NEW routes, the Invitations page's Mentor tab (`AdminMentorInvitationActionView`,
  `POST admin/mentors/<id>/resend/` and `/revoke/`): Invitations Change (`invitations.edit`) + same org. Before,
  the two actions rode `admin/mentors/<id>/<action>/` (`AdminMentorActionView`); that route now takes the Team
  page's actions only (its probe, action `x`, stays 404 for everyone). An inviter (a super, an organisation
  admin) passes the door (Resend 400, Revoke 200); everybody else is refused there (403). Nobody else gains.
- Team -> Emails -> Admin emails (`GET admin/admin-emails/`) asks the Team page's View (`team.view`), as the
  reviewer kinds beside it (`reviewers/system-emails/`) do; it asked `sources.view`. A shape whose preset holds
  `team.view` and not `sources.view` now reads it (403 -> 200).
"""

A2_INVITE_ACTIONS = tuple(f'POST api/v1/admin/mentors/<int:pk>/{a}/' for a in ('resend', 'revoke'))
A2_ADMIN_EMAILS = 'GET api/v1/admin/admin-emails/'
A2_EMAILS_SAME_AS = 'GET api/v1/admin/reviewers/system-emails/'
#: The shapes holding Invitations Change in the probe's organisation (a super, an organisation admin).
A2_INVITERS = ('super', 'org_admin', 'org_admin_mentor')


def a2_added_cells(shape):
    """`{probe: status}` the two new Invitations-page routes: an inviter passes the door and meets the probe's
    mentor, who has no login (T3): Resend 400, Revoke 200; everybody else is refused there (403)."""
    met = dict(zip(A2_INVITE_ACTIONS, (400, 200)))
    return {p: met[p] if shape in A2_INVITERS else 403 for p in A2_INVITE_ACTIONS}


def a2_moved_cells(row):
    """Admin emails reads as the reviewer kinds on the same tab: `team.view`."""
    return {A2_ADMIN_EMAILS: row[A2_EMAILS_SAME_AS]} if A2_EMAILS_SAME_AS in row else {}
