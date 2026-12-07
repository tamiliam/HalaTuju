"""GET / PUT /api/v1/admin/profile/ — a staff member's own name and, for an organisation admin, the contact.

Moved VERBATIM out of `views_admin.py` at common profile S3 (2026-10-31), a moves-only split:
`views_admin.py` sat exactly at its `oversize_files` allowance (795 + 20), and S3 had to add a line
to it (the first sign-in on the activity list, `AdminRoleView`). The one change after the move is
the activity row a save writes (`staff_activity_hook`). `urls.py` routes here.

TD-946 (S6b, owner: Invite > Sign-in > Membership > Role): the door is MEMBERSHIP, never the label. A
super, or a member (`staff_permissions.may_hold_roles`: signed in, not archived); a never-signed-in invitee
of any label is refused (its first `admin/role/` call makes it a member, then this opens). The referral
organisation's contact (name, phone) is written only by a super or a member holding an open `org_admin`
membership (`staff_membership.roles_of`) for THAT organisation (`owning_organisation` is `org`). Anyone else
sending a CHANGED value gets 403 `org_contact_not_allowed` and nothing is written; an unchanged echo passes.
"""
from rest_framework.views import APIView
from rest_framework.response import Response

from . import staff_activity_hook, staff_membership, staff_permissions
from .views_admin import PartnerAdminMixin


def _may_write_org_contact(admin):
    """A super, or a member who is an organisation admin of the referral org by stored membership."""
    if admin.is_super:
        return True
    return (staff_permissions.may_hold_roles(admin) and admin.org_id is not None
            and admin.owning_organisation_id == admin.org_id
            and staff_membership.ORG_ADMIN in staff_membership.roles_of(admin))


def _contact_changes(admin, data):
    """The org contact fields the request CHANGES, as {field: new value}; absent or equal values are left out."""
    org = admin.org
    if org is None:
        return {}
    out = {}
    for key, field in (('org_contact_person', 'contact_person'), ('org_phone', 'phone')):
        value = data.get(key)
        if value is not None and str(value).strip() != (getattr(org, field) or ''):
            out[field] = str(value).strip()
    return out


class AdminProfileView(PartnerAdminMixin, APIView):
    """GET/PUT /api/v1/admin/profile/ - View/edit own admin profile."""
    source_partner_methods = ('get',)   # their own row; S3 gives a source its own profile write

    def _caller(self, request):
        """The caller when a super or a MEMBER (TD-946: `may_hold_roles`, the one member test), else None."""
        admin = self.get_admin(request)
        if admin is None or not (admin.is_super or staff_permissions.may_hold_roles(admin)):
            return None
        return admin

    def get(self, request):
        admin = self._caller(request)
        if not admin:
            return Response({'error': 'Not an admin'}, status=403)

        return Response({
            'id': admin.id,
            'name': admin.name,
            'email': admin.email,
            'is_super_admin': admin.is_super,
            'org_name': admin.org.name if admin.org else None,
            'org_contact_person': admin.org.contact_person if admin.org else None,
            'org_phone': admin.org.phone if admin.org else None,
        })

    def put(self, request):
        admin = self._caller(request)
        if not admin:
            return Response({'error': 'Not an admin'}, status=403)

        # TD-946: refused BEFORE any save, so a refused request writes nothing (the name included).
        contact = _contact_changes(admin, request.data)
        if contact and not _may_write_org_contact(admin):
            return Response({'error': "Only an organisation admin can change the organisation's contact.",
                             'code': 'org_contact_not_allowed'}, status=403)

        changed = []    # S4 review L4: only what CHANGED is named
        name = request.data.get('name', '').strip()
        if name:
            changed += ['name'] if name != admin.name else []
            admin.name = name
            admin.save(update_fields=['name'])

        if contact:
            for field, value in contact.items():
                setattr(admin.org, field, value)
            admin.org.save(update_fields=list(contact))
            changed.append('organisation')

        # Common profile S3: on the person's own activity list (best-effort; never raises).
        if changed:
            staff_activity_hook.record(admin, 'profile_updated', meta={'fields': changed})
        return Response({'message': 'Profile updated'})
