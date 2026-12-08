"""GET / PUT /api/v1/admin/profile/ — a person's own name and, for a referral partner, its organisation's contact.

Moved VERBATIM out of `views_admin.py` at common profile S3 (2026-10-31), a moves-only split:
`views_admin.py` sat exactly at its `oversize_files` allowance (795 + 20), and S3 had to add a line
to it (the first sign-in on the activity list, `AdminRoleView`). The one change after the move is
the activity row a save writes (`staff_activity_hook`). `urls.py` routes here.

TD-946 (S6b, owner: Invite > Sign-in > Membership > Role): the door is SIGN-IN, never the label. A super,
or a signed-in row (`staff_permissions.may_hold_roles`: signed in, not archived); a never-signed-in invitee
of any kind (team, referral partner, source) is refused; its first `admin/role/` call stamps the sign-in,
then this opens.

TD-946 round 2 (owner option 1, 8 Dec 2026; `docs/decisions.md`): referral partners are NOT team members, so
no role, permission or switch decides the referral organisation's contact. It is written only by a super, or by
a REFERRAL PARTNER login (`role == 'partner'`) for its OWN referral organisation: `PartnerAdmin.org`, and only
while that row is an active platform referral partner (`referral_links.referral_partners`, never a tenant).
That is the ONE narrow exception to "referral fields are never access control": `org` opens this contact and
nothing else. The PUT only ever writes `admin.org`; the request names no organisation. An organisation admin
(a team member) may not. Anyone else sending a CHANGED value gets 403 `org_contact_not_allowed` and nothing is
written; an unchanged echo (compared stripped on both sides) passes. GET serves `may_edit_org_contact` (the
same rule) so the web draws the card editable or read-only without deriving it.
"""
from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response

from . import referral_links, staff_activity_hook, staff_permissions
from .models import PartnerAdmin, PartnerOrganisation
from .views_admin import PartnerAdminMixin

#: The request key -> the organisation column, for the contact this door writes.
CONTACT_FIELDS = (('org_contact_person', 'contact_person'), ('org_phone', 'phone'))
#: Too long for its column -> this refusal code (the widths are read from the models).
TOO_LONG = {'name': 'name_too_long', 'contact_person': 'contact_person_too_long', 'phone': 'phone_too_long'}


def _profile_refusal(code, http=400, error=None):
    return Response({'error': error or code, 'code': code}, status=http)


def may_write_org_contact(admin):
    """A super, or a referral partner login for its OWN referral organisation (round 2's one exception)."""
    if admin.is_super:
        return True
    return (admin.role == 'partner' and staff_permissions.may_hold_roles(admin) and admin.org_id is not None
            and referral_links.referral_partners().filter(pk=admin.org_id).exists())


def _text(data, key):
    """`(stripped text or None when absent, error)`. A number, list, object or bool is 400 `bad_request`."""
    if key not in data:
        return None, None
    value = data[key]
    if not isinstance(value, str):
        return None, _profile_refusal('bad_request')
    return value.strip(), None


def _width(model, field):
    return model._meta.get_field(field).max_length


def _read(admin, data):
    """`(name or None, {column: new value} the contact CHANGES, error)` — every check before any save."""
    if not isinstance(data, dict):
        return None, {}, _profile_refusal('bad_request')
    name, bad = _text(data, 'name')
    if bad:
        return None, {}, bad
    if name is not None and len(name) > _width(PartnerAdmin, 'name'):
        return None, {}, _profile_refusal(TOO_LONG['name'])
    org, contact = admin.org, {}
    for key, field in CONTACT_FIELDS:
        if data.get(key) is None:           # absent or null: not sent (as before)
            continue
        value, bad = _text(data, key)
        if bad:
            return None, {}, bad
        if value == ((getattr(org, field) or '') if org is not None else '').strip():
            continue                        # an unchanged echo (no organisation: only blank is unchanged)
        if org is None or not may_write_org_contact(admin):   # the permission refusal comes before any length 400
            return None, {}, _profile_refusal('org_contact_not_allowed', 403,
                           'Only the partner itself or a platform admin can change this contact.')
        if len(value) > _width(PartnerOrganisation, field):
            return None, {}, _profile_refusal(TOO_LONG[field])
        contact[field] = value
    return name, contact, None


class AdminProfileView(PartnerAdminMixin, APIView):
    """GET/PUT /api/v1/admin/profile/ - View/edit own admin profile."""
    source_partner_methods = ('get',)   # their own row; S3 gives a source its own profile write

    def _caller(self, request):
        """The caller when a super or signed in (TD-946: `may_hold_roles`, the one sign-in test), else None."""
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
            'may_edit_org_contact': admin.org_id is not None and may_write_org_contact(admin),
        })

    def put(self, request):
        admin = self._caller(request)
        if not admin:
            return Response({'error': 'Not an admin'}, status=403)

        # Every refusal comes BEFORE any save, so a refused request writes nothing (the name included).
        name, contact, bad = _read(admin, request.data)
        if bad:
            return bad

        changed = []    # S4 review L4: only what CHANGED is named
        with transaction.atomic():          # the name and the contact together, or neither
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
