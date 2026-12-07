"""GET /api/v1/admin/waiting-to-reply/ — the invitees who have not signed in yet (S6b-2c, owner Q4).

Invite > Sign-in > Membership > Role. An invitee is a staff row that has never signed in (`first_seen_at`
NULL) and is not archived: not a member, holding no role. This lists each with the role they were INVITED to
(`staff_fence.intended_role`: the open invitation's, else the latest's; never the bare `member` label), the
invitation's status (`invitations.status_of`: `invited`, `no_reply`, `expired`, `revoked`), and when it was
sent and expires (`views_admin._invitation_dict`).

Scope: a super sees every organisation's; an organisation admin (or any holder of the roster door) only their
OWN organisation's. `manageable` is `staff_fence.manageable_as_invited`: a super's org_admin invitee is
listed to an organisation admin but NOT manageable by them.

⚠ QUERY COUNT IS FLAT: one query for the rows, ONE for every row's invitations (`_invitations_grouped`);
the intended role and the fence read that preload, never a query per row (`test_s6b2c_waiting_to_reply`).
"""
from rest_framework.response import Response
from rest_framework.views import APIView

from . import staff_tables
from .models import PartnerAdmin
from .staff_fence import intended_role, manageable_as_invited
from .views_admin import PartnerAdminMixin, _invitation_dict, _invitations_grouped, _scholarship_staff_modules


class WaitingToReplyView(PartnerAdminMixin, APIView):

    def get(self, request):
        admin = self.get_admin(request)
        if not staff_tables.opens_door(admin, 'team_roster'):   # the staff list's own door
            return Response({'error': 'Super admin access required'}, status=403)
        rows = (PartnerAdmin.objects.filter(first_seen_at__isnull=True, archived_at__isnull=True)
                .exclude(role__in=(*PartnerAdmin.NOT_STAFF_ROLES, 'super'))
                .select_related('owning_organisation').order_by('-created_at', '-pk'))
        if not admin.is_super:
            rows = rows.filter(owning_organisation_id=admin.owning_organisation_id)
            if admin.owning_organisation_id is None:   # fix F5: never `IS NULL` (every org-less invitee)
                rows = rows.none()
        rows = [a for a in rows if not a.is_super]
        grouped = _invitations_grouped(rows)
        # Q4 (fix F3): a row leaves only when NONE of its invitations is open (`invitations.is_open`, through the
        # ONE staff seam, on the same preload): an older open one under a newer cancelled one is what sign-in
        # joins (`invitations.joinable_invitation`), so the row stays and shows that open invitation.
        is_open = _scholarship_staff_modules()[4].is_open
        rows = [a for a in rows if not grouped.get(a.id) or any(is_open(i) for i in grouped[a.id])]
        data = []
        for a in rows:
            invs = grouped.get(a.id, [])
            shown = next((i for i in invs if is_open(i)), invs[0] if invs else None)
            data.append({
                'id': a.id, 'name': a.name, 'email': a.email, 'is_active': a.is_active,
                'intended_role': intended_role(a, invitations=invs),
                'invitation': _invitation_dict(shown),
                'owning_org_id': a.owning_organisation_id,
                'owning_org_name': a.owning_organisation.name if a.owning_organisation else None,
                'created_at': a.created_at.isoformat(),
                'manageable': manageable_as_invited(admin, a, invs),
            })
        return Response({'waiting': data})
