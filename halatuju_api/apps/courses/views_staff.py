"""Staff accounts: invite, re-send, list, revoke / restore, and delete.

`AdminDeleteView` moved here from `views_admin.py` with the staff lifecycle sprint (2026-10-09): that
sprint changed what a delete does (the Supabase login goes too), so the view moved to its own module
rather than grow the big one.

`AdminInviteView`, `AdminResendView`, `AdminListView` and `AdminRevokeView` moved here VERBATIM from
`views_admin.py` (staff permissions Sprint 1, request #39, 2026-10-19), a moves-only split in its own
commit: `views_admin.py` is in the oversize ledger and a hotspot, sat at 1161 of its 1165 allowance,
and Sprint 1 changes the invite's "already exists" answer. Not a line of the four bodies was
reworded. Their helpers (`_staff_target_manageable`, `_record_invitation`, the role sets, the
welcome-email seam, ...) stay in `views_admin.py` — other callers read them there — and are imported
here under the same names. `urls.py` imports all five views from here. (The one line changed since
the move, in the next commit: the invite's 409 is built by `already_exists_answer`.)

⚠ The logger keeps the OLD module's name, so the `AUDIT staff_deleted` line reads exactly as it did.
⚠ A test that patches the welcome email for an INVITE patches `apps.courses.views_staff.
send_partner_welcome_email` (the name this module calls); `apps.scholarship.emails.
send_partner_welcome_email` still bites from either module, through the seam.
"""
import logging

from django.conf import settings
from django.db import DatabaseError, transaction
from rest_framework.response import Response
from rest_framework.views import APIView

from . import (referral_links, staff_archive, staff_gift, staff_invite_ceiling, staff_invitee, staff_membership,
               staff_reinvite, staff_tables)
from .staff_delete_rules import delete_fields, is_sole_org_admin, lock_org_admins_of, sole_org_admin_ids
from .staff_fence import intended_role, manageable_as_invited, may_suspend_or_delete
from .staff_permissions import LEGACY_LABELS, label_of
from .models import PartnerAdmin, PartnerOrganisation
from .views_admin import (PROGRAMME_STAFF_ROLES, _DELETABLE_ROLES,
                          PartnerAdminMixin, _invitation_dict, _invitations_grouped, _record_invitation,
                          _record_invitation_send, _staff_target_manageable,
                          scholarship_staff, send_partner_welcome_email, staff_mentor_leaves)

logger = logging.getLogger('apps.courses.views_admin')

#: The ONE answer for an address that belongs to somebody this caller cannot see on People: another
#: organisation's staff, a platform account (super, referral partner). It confirms nothing about
#: the other account — not its organisation, its role, its name or whether it is switched off.
NOT_INVITABLE = "This email address can't be invited. Ask HalaTuju support."

#: Team tables T2: the roles an Invitations holder may INVITE (one Admin, one Reviewer), each within their ceiling.
ORG_ADMIN_INVITABLE_ROLES = frozenset({'admin', 'reviewer'})


def _permission_chips(admin):
    """`custom` and what differs from the preset — People's permission chips (#39 Sprint 4)."""
    from . import staff_permissions
    added, removed = staff_permissions.preset_diff(admin)
    return {'custom': staff_permissions.is_custom(admin),
            'permissions_added': added, 'permissions_removed': removed}


def _listed_on_people(caller, target):
    """Whether ``caller`` already sees ``target`` on People — `AdminListView`'s own filter: a super
    lists every staff account; anyone else only their organisation's programme staff."""
    if caller.is_super:
        return True
    return (caller.owning_organisation_id is not None
            and target.owning_organisation_id == caller.owning_organisation_id
            and target.role in PROGRAMME_STAFF_ROLES
            and not target.is_super)


def already_exists_answer(caller, existing):
    """The 409 an invite answers when the address already has a staff account (request #39 S1).

    It used to say "Admin with this email already exists" to everybody, which told an org_admin
    that an address was in use SOMEWHERE and nothing they could act on. Now:

    - **the caller can already see them on People** (same organisation; or any account, for a
      super) → `already_on_team`, with their name and preset, and where to go. It names nothing
      the caller's own People page does not already show.
    - **anyone else** → `not_invitable` with ONE fixed sentence (`NOT_INVITABLE`). Another
      organisation's colleague, a super, a referral partner: all the same answer, so it cannot be
      used to learn which organisation an address belongs to (the S1 door list's question).

    Somebody listed but NOT manageable by the caller (`_staff_target_manageable` — a fellow
    organisation admin) is named, but never sent to People, where there is nothing they can do:
    "… Ask HalaTuju support to change this." (review fix 6).

    A student's or sponsor's own login is not a staff account and never reaches here: it is still
    invited on the already-registered 201 path — lead ruling 2026-10-19 (a person with a student
    login may legitimately become staff; the inviter learns only that the address has a HalaTuju
    login, which is pre-existing, accepted behaviour). The sentences are served; the web adds none.
    """
    if existing is None or existing.is_archived or not _listed_on_people(caller, existing):   # M1a
        return Response({'error': NOT_INVITABLE, 'code': 'not_invitable'}, status=409)
    role = 'super' if existing.is_super else existing.role
    # S6c (TD-663): a leftover retired label reads as its successor, Admin or Reviewer.
    label = dict(PartnerAdmin.ROLE_CHOICES).get(label_of(role), role)
    name = existing.name
    if caller.is_super:
        org = existing.owning_organisation.name if existing.owning_organisation_id else 'no organisation'
        where = f'{name} already has a staff account ({label}, {org}).'
    elif existing.is_active:
        where = f'{name} is already on your team as {label}.'
    else:
        where = f'{name} is on your team as {label}, but switched off.'
    if not _staff_target_manageable(caller, existing):
        then = 'Ask HalaTuju support to change this.'
    elif existing.is_active:
        then = f'To change what they can do, open People → {name}.'
    else:
        then = f'To bring them back, open People → {name}.'
    return Response({'error': f'{where} {then}', 'code': 'already_on_team', 'name': name,
                     'preset': role, 'is_active': existing.is_active}, status=409)


class AdminDeleteView(PartnerAdminMixin, APIView):
    """DELETE /api/v1/admin/admins/<id>/ — remove a staff account that never started.

    ⚠ **REVOKE IS THE NORMAL ANSWER; THIS IS THE NARROW ONE.** Owner, 2026-09-09: an admin *"should
    only be deleted if they are not doing any work"*. Once somebody has done something, the record
    of who did it has to keep meaning something — so they are revoked, for ever, and this refuses.

    ⚠ **THE GUARD IS A FOOTPRINT, NOT THE DATABASE'S OWN PROTECTIONS**, and the difference is not
    academic. A `PaymentRun` stores its author as `created_by`, an EMAIL STRING with no foreign key:
    on production one admin had made 25 of the 27 runs and signed 8, and a foreign-key rule would
    have declared her safe to delete and left 25 runs naming an address with nobody behind it. See
    `apps.scholarship.staff_footprint`.

    ⚠ **REVIEWERS AND QC TOO, SINCE D6 (Sprint T2, 2026-11-08)** (`_DELETABLE_ROLES`), reversing the
    2026-09-09 "admins only": under the same footprint test, so a reviewer a student's case has passed
    through (held, reviewed, interviewed, QC'd, mentored) is still only ever revoked.

    ⚠ **THE LOGIN GOES TOO, BEFORE THE ROW** (2026-10-09). The row is the only record of which
    Supabase login is ours; deleting it and leaving the login made a re-invite of the same address
    take the "already registered" path and email no password — which happened to a real invitee.
    `staff_lifecycle.plan_login_retirement` decides (only when the login is ours and unused) and
    `retire_login` acts once the row is gone. If Supabase cannot be READ nothing is deleted (502);
    if the removal itself fails after the row is gone, that is logged at ERROR and the leftover
    unused login is adopted by the next invite of the address (`staff_lifecycle.adoptable_login`).
    The account's `Invitation` rows are deleted with it (`Invitation.partner_admin` is CASCADE).

    Refusals are separated on purpose: 404 for a row this caller may not touch (no existence leak),
    400 for a role that is never deletable, and **409 with the counts** when there is work — so the
    screen can say *what* is stopping it rather than greying a button for no visible reason.
    """

    def delete(self, request, admin_id):
        admin = self.get_admin(request)
        if not staff_tables.may_manage_team(admin):   # M3b G1 + TD-965 A2: the powers or Team Change
            return Response({'error': 'Super admin access required'}, status=403)
        staff_footprint, staff_lifecycle = scholarship_staff()

        # ⚠ LOCKED, RE-CHECKED, ROW FIRST, LOGIN LAST (review M2). The row is locked and every
        # refusal re-read on the locked copy, so work landing between the list and the click still
        # refuses; the login is only PLANNED inside the transaction (a read), and removed after the
        # row is gone — so a failed row delete can never leave a row naming a deleted login.
        try:   # M1a: 403 `self`, and `{"archive": true}` for a person with records (`staff_archive`)
            return (staff_archive.before_delete(admin, admin_id, request.data)
                    or self._delete_locked(admin, admin_id, staff_footprint, staff_lifecycle))
        except DatabaseError as exc:
            logger.error('staff delete of %s failed in the database; nothing was removed (%s)',
                         admin_id, type(exc).__name__)   # TD-862: class only, no traceback
            return Response({'error': 'Could not delete them just now. Nothing was removed; try '
                             'again.', 'code': 'delete_failed'}, status=503)

    def _delete_locked(self, admin, admin_id, staff_footprint, staff_lifecycle):
        with transaction.atomic():
            lock_org_admins_of(admin_id)   # T2 review: two supers, one org's two org admins, at once
            target = PartnerAdmin.objects.select_for_update().filter(id=admin_id).first()   # TD-965 R2: + roleless only
            if target is None or not manageable_as_invited(admin, target) or not may_suspend_or_delete(admin, target):
                return Response({'error': 'Admin not found'}, status=404)
            if target.is_super:
                return Response({'error': 'Cannot delete a super admin', 'code': 'not_deletable'},
                                status=400)
            if target.role not in _DELETABLE_ROLES:
                return Response({'error': 'Only a programme staff account can be deleted',
                                 'code': 'not_deletable'}, status=400)
            if is_sole_org_admin(target, lock=True):   # T2 review N4: the guard Revoke has
                return Response({'error': 'last_org_admin', 'code': 'last_org_admin'}, status=400)
            if groups := staff_tables.groups_to_leave(target):    # M2c (owner R2): Delete only from "No group"
                return staff_archive.in_a_group_refusal(target.name, groups)
            work = staff_footprint.footprint(target)
            if work:
                return Response({'error': f'{target.name} has work on record and can only be '
                                 'revoked.', 'code': 'has_work', 'work': work}, status=409)
            plan, account = staff_lifecycle.plan_login_retirement(target)
            if plan == 'failed':
                return Response({'error': 'Could not check their sign-in. Nothing was deleted; '
                                 'try again.', 'code': 'login_cleanup_failed'}, status=502)
            name, email, uid = target.name, target.email, target.supabase_user_id
            # S7d: a staff member who also mentors but never had a scholar (one who did has
            # `scholars_mentored` work above) — their mentor record is stamped deactivated first.
            staff_mentor_leaves(target, by=admin.email or '')
            staff_membership.erase_history(target)   # S6a: an erase takes their role rows (PROTECT)
            target.delete()
        login = staff_lifecycle.retire_login(uid, plan, account)
        logger.info('AUDIT staff_deleted by=%s target=%s email=%s login=%s',
                    admin.email, admin_id, email, login)
        # ⚠ SAID HONESTLY (review round 2, N3): the row is gone either way, but a login we meant to
        # remove or close may still be there. `retire_login` has logged it at ERROR with the UID.
        if login == 'failed':
            return Response({'message': f'{name} deleted, but their sign-in could not be removed '
                             '— tell support.', 'login': login})
        return Response({'message': f'{name} deleted.', 'login': login})


class AdminInviteView(PartnerAdminMixin, APIView):
    """POST /api/v1/admin/invite/ — invite staff. A platform super may add any staff role
    (incl. a new organisation admin = add-tenant); an invitations.edit holder may add programme staff
    (reviewer/admin) to their OWN org within their ceiling (P2, staff_invite_ceiling). S6c: a retired label (`finance` / `qc`) is 400
    `role_not_invitable` for a super."""

    def post(self, request):
        admin = self.get_admin(request)
        if not admin:
            return Response({'error': 'Admin access required'}, status=403)
        # Who may invite: the PLATFORM super (any staff role incl. a new org admin), OR (P2, TD-964, owner 12 Dec
        # 2026) an `invitations.edit` holder inviting programme staff into their OWN org, within their ceiling.
        caller_super = admin.is_super
        caller_in_org = not caller_super and staff_invite_ceiling.may_invite_staff(admin)   # was `manage_team`
        if not (caller_super or caller_in_org):
            return Response({'error': 'Super admin access required'}, status=403)

        email = request.data.get('email', '').strip().lower()
        name = request.data.get('name', '').strip()
        org_id = request.data.get('org_id')
        new_org_name = request.data.get('new_org_name', '').strip()
        new_org_code = request.data.get('new_org_code', '').strip().lower()

        # Roles this caller may grant. A super may create any staff role including a new
        # ORGANISATION admin (add-tenant); an org_admin may add only programme staff to
        # their own org (never partner/super/org_admin — no privilege escalation).
        if caller_super:
            invitable = {'admin', 'partner', 'reviewer', 'org_admin'}   # S6c: never a retired label
        else:
            # Team tables T2: an Admin or a Reviewer (S6c: never a retired label); P2: only a role whose start
            # keys the caller holds (`staff_invite_ceiling`), so one past the ceiling is 403 `role_not_allowed`.
            invitable = staff_invite_ceiling.invitable(admin, ORG_ADMIN_INVITABLE_ROLES)
        role = request.data.get('role', 'reviewer')
        if role not in invitable:
            if caller_super and role in LEGACY_LABELS:
                # S6c (TD-663): a retired label is refused plainly, never quietly turned into a Reviewer (an
                # org admin's answer is unchanged: 403 `role_not_allowed`, below).
                return Response({'error': 'That role is retired. Invite an Admin or a Reviewer and give them '
                                          'switches on Team.', 'code': 'role_not_invitable'}, status=400)
            if caller_super:
                role = 'reviewer'   # forgiving default (unchanged super behaviour)
            else:
                return Response({'error': 'You cannot grant that role.', 'code': 'role_not_allowed'}, status=403)

        if not email or not name:
            return Response({'error': 'email and name are required'}, status=400)

        # TD-335: a switched-off invitee who never signed in is invited AGAIN (`staff_reinvite`).
        reuse = PartnerAdmin.objects.filter(email__iexact=email).order_by('id').first()  # any case
        exists = already_exists_answer(admin, reuse)   # request #39: says only what People shows
        if reuse is not None and not staff_reinvite.may_reuse(admin, reuse, as_inviter=True):
            return exists

        # ── Resolve the referral org (`org`, partner only) + the B40 tenant fence
        #    (`owning_organisation`). The two are DISTINCT: referral ≠ ownership. ──
        org = None
        owning_org = None
        if caller_in_org:
            # A non-super's invites ALWAYS land in the caller's own organisation; any org
            # inputs are ignored (role already restricted to reviewer/admin above).
            owning_org = admin.owning_organisation
            if owning_org is None:
                return Response({'error': 'Your account is not bound to an organisation.',
                                 'code': 'no_owning_org'}, status=400)
        elif role == 'partner':
            # A REFERRAL partner (a platform concept — roadshow orgs of the course selector),
            # scoped to their referral org's students. No B40 tenant access (owning_org stays None).
            # Sources Sprint B: only onto a REFERRAL-PARTNER row, never a tenant or a source.
            org, refusal = referral_links.partner_invite_org(
                org_id, new_org_code, new_org_name,
                request.data.get('contact_person', ''), request.data.get('org_phone', ''))
            if refusal:
                return Response({'error': referral_links.INVITE_REFUSALS[refusal], 'code': refusal},
                                status=404 if refusal == 'org_not_found' else 400)
        elif role == 'org_admin':
            # A5 — a super installs a new organisation's ADMIN, creating/selecting its TENANT
            # (the owning_organisation, NOT the referral `org`) and switching the scholarship
            # module on. This is the thin add-tenant slice of the superadmin portal.
            if new_org_name and new_org_code:
                owning_org, _ = PartnerOrganisation.objects.get_or_create(
                    code=new_org_code,
                    defaults={
                        'name': new_org_name,
                        'contact_person': request.data.get('contact_person', ''),
                        'phone': request.data.get('org_phone', ''),
                        'module_scholarship': True,
                    },
                )
            elif org_id:
                try:
                    owning_org = PartnerOrganisation.objects.get(id=org_id)
                except PartnerOrganisation.DoesNotExist:
                    return Response({'error': 'Organisation not found'}, status=404)
            if owning_org is None:
                return Response({'error': 'A tenant organisation is required.', 'code': 'tenant_required'}, status=400)
            # Sources Sprint B: never turns a referral partner or a source's old row into a tenant.
            refusal = referral_links.tenant_invite_refusal(
                owning_org, new=bool(new_org_name and new_org_code))
            if refusal:
                return Response({'error': referral_links.INVITE_REFUSALS[refusal], 'code': refusal},
                                status=400)
            if not owning_org.module_scholarship:
                owning_org.module_scholarship = True
                owning_org.save(update_fields=['module_scholarship'])
        else:
            # A super inviting a B40 staff role (admin/reviewer/qc) → bind to org #1 (BrightPath)
            # for the access fence. super stays global (NULL). (Per-org staff picker is future.)
            # A1.3 review: one home with the gift picker (`staff_gift.reviewer_gift_choices`).
            owning_org = staff_gift.staff_invite_org(admin)
        # TD-501 (A1.3) + multi-gift: a reviewer invite names its gifts (a list; [] = every gift).
        gifts, refusal = staff_gift.for_invite(request.data, role, owning_org)
        if refusal:
            # TD-543: a refused invite-time gift choice leaves a line. The admin's id and the code only.
            logger.info('AUDIT staff_invite_gifts_refused by_id=%s code=%s',
                        admin.id, (getattr(refusal, 'data', None) or {}).get('code', ''))
            return refusal

        service_role_key = getattr(settings, 'SUPABASE_SERVICE_ROLE_KEY', '')
        supabase_url = getattr(settings, 'SUPABASE_URL', '')

        if not service_role_key or not supabase_url:
            return Response({'error': 'Supabase service role key not configured'}, status=500)

        # The THREE account branches (Google / a fresh temp password / already registered) live in
        # `staff_reinvite.provision_for_invite`; row + invitation record are ONE transaction (`staff_invitee`).
        made, inv, record_failed = staff_invitee.provision_and_record(
            _record_invitation, reuse, admin, email=email, name=name, role=role, org=org,
            owning_org=owning_org, gifts=gifts)   # ONE transaction; credential_issued rules live there
        if made.error == 'not_reusable':
            return exists
        if made.error:
            return Response({'error': 'Failed to create the partner account'}, status=502)
        if record_failed:
            return Response({'error': 'Could not record the invitation. Nothing was created.',
                             'code': 'invite_record_failed'}, status=502)
        google, already_registered = made.google, made.already_registered

        # The email is the ONLY carrier of the temp password, so a failed send strands the
        # invitee — report it instead of swallowing it, and the UI tells the owner to Resend.
        if google:
            emailed = send_partner_welcome_email(email, name, role, temp_password=None, google=True,
                                                 ref=(f'invitation {inv.pk}' if inv else None),
                                                 org=(inv.organisation_id if inv else owning_org))
        else:
            emailed = send_partner_welcome_email(email, name, role, temp_password=made.temp_password,
                                                 ref=(f'invitation {inv.pk}' if inv else None),
                                                 org=(inv.organisation_id if inv else owning_org))
        _record_invitation_send(inv, emailed, actor=admin)
        if role in staff_gift.GIFT_SCOPED_ROLES:
            # TD-543: the gifts chosen on the invite form get the same audit shape as a later set-gifts.
            logger.info('AUDIT reviewer_invite_gifts by_id=%s invitation=%s new=%s', admin.id,
                        inv.pk if inv else None, ','.join(g.code for g in gifts) or '(every gift)')

        if google:
            message = f'{name} added — they sign in with Google ({email}).'
        elif already_registered:
            message = (f'{name} already has an account — access granted. They can sign in as they '
                       f'always do.')
        else:
            message = f'Account created. Sign-in details emailed to {email}.'
        if not emailed:
            message = f'{name} was added, but the email could not be sent. Use Resend to try again.'
        body = {
            'message': message,
            'org': (org or owning_org).name if (org or owning_org) else None,
            'role': role,
            'already_registered': already_registered,
            'emailed': emailed,
        }
        if google:
            body['google'] = True
        return Response(body, status=201)


class AdminResendView(PartnerAdminMixin, APIView):
    """POST /api/v1/admin/admins/<id>/resend/ - Re-send a partner's sign-in details.

    The reason this exists: the old Supabase invite link expired after 24 hours and there was NO
    way to send another one (this view's sibling 409s on an existing PartnerAdmin, and Supabase
    refuses to re-invite an address that already has an auth user), so a partner who missed the
    window was stuck — which is exactly what happened on 2026-07-10. Resending is safe now
    because the email carries no token: we simply rotate the temporary password and re-send it.
    """

    def post(self, request, admin_id):
        admin = self.get_admin(request)   # P2 (TD-964): `invitations.edit` (a super holds every key), then the fence
        target = PartnerAdmin.objects.filter(id=admin_id).first() if staff_invite_ceiling.may_invite_staff(admin) else None
        # S6b: ONE fence (`staff_invitee.resend_refusal`), served by the Invitations list as `may_resend`: 403 no
        # key; 404 not found or not manageable (no existence probe); 400 switched off; 400 signed in (TD-440); 409
        # no OPEN staff invitation (fix A5 + review R5: a revoked or accepted one is never reissued).
        refused = staff_invitee.resend_refusal(admin, target)
        if refused:
            return staff_invitee.resend_refused(refused, target)
        # A login we did not make (no UID; or a UID `get_admin` linked from the person's own
        # Google or existing login — TD-440) is never reset: `reissue_credential` answers no
        # password and the "sign in as you always do" note is re-sent. Otherwise a fresh temp
        # password AND a fresh TTL clock (shared with the source and mentor Resends).
        # A bare invitee's role is its OPEN invitation's (a refresh keeps it); one withdrawn since the fence: 409.
        role = intended_role(target, open_only=True)
        if not role:
            return staff_invitee.resend_refused('no_intended_role', target)
        temp_password, err = staff_reinvite.reissue_credential(target)
        if err == 'not_configured':
            return Response({'error': 'Supabase service role key not configured'}, status=500)
        if err:
            return Response({'error': 'Failed to reset the password'}, status=502)

        # ⚠ A RE-SEND REFRESHES THE INVITATION, IT DOES NOT START A NEW ONE. `create_or_refresh`
        # finds the open row and moves ONE clock — the same clock the temp-password TTL just reset
        # above. Two clocks would let this screen say "still valid" about a password the login gate
        # already refuses. `credential_issued` reflects what THIS send did: a target with no UID is
        # sent no password, so it stays false and the screen says "no reply" rather than "expired".
        try:   # S6b-2c: a failed record is a 502 before any email
            inv = _record_invitation(target, role, target.owning_organisation,
                                     invited_by=admin, credential_issued=bool(temp_password))
        except staff_invitee.RECORD_ERRORS:   # logged; fix F4: a reissued password is already dead, say so
            return staff_invitee.resend_record_failed(temp_password)
        emailed = send_partner_welcome_email(
            target.email, target.name, role, temp_password=temp_password,
            ref=(f'invitation {inv.pk}' if inv else None),
            org=(inv.organisation_id if inv else target.owning_organisation_id),
        )
        _record_invitation_send(inv, emailed, 'send failed', actor=admin)
        if not emailed:
            return Response({'error': 'Failed to send the email', 'emailed': False}, status=502)
        return Response({
            'message': f'Sign-in details re-sent to {target.email}.',
            'emailed': True,
        })


class AdminListView(PartnerAdminMixin, APIView):
    """GET /api/v1/admin/admins/ — list staff. Super sees ALL; an org_admin or (matrix
    2026-07-15) an Admin-General sees only the non-super programme staff in their OWN
    organisation. Admin-General is READ-ONLY here — invite/resend/revoke stay super/org_admin."""

    def get(self, request):
        admin = self.get_admin(request)
        # A1.10a (TD-497): its own door. TD-965 review round 1 (owner 13 Dec 2026): Team View alone, `team.view`
        # (was + `mentoring.view`); mentor rows are not filtered. The org fence below is unchanged.
        if not staff_tables.opens_door(admin, 'team_roster'):
            return Response({'error': 'Super admin access required'}, status=403)

        # ⚠ A SOURCE USER IS NOT STAFF (source sign-in S1, C3), so not even a super's roster lists one;
        # the org list below already narrows to PROGRAMME_STAFF_ROLES. S2 gives sources their own list.
        admins = (staff_membership.annotate(PartnerAdmin.objects).select_related('org', 'owning_organisation', 'mentor').filter(archived_at=None)
                  .exclude(role__in=PartnerAdmin.NOT_STAFF_ROLES).order_by('-created_at'))   # + mentors (S7a)
        if not admin.is_super:
            # ⚠ **SEEING IS NOT MANAGING (2026-09-09).** This used to filter the LIST by
            # `_ORG_ADMIN_MANAGEABLE_ROLES`, so an org_admin could not see the OTHER org_admins of
            # their own organisation at all. That is the right rule for acting on somebody and the
            # wrong one for listing them: when Organisation → People took over the roster from
            # Invitations (which fences on the invitation's organisation, not on role) the owner's
            # two fellow organisation admins simply vanished from the console. Everyone in the
            # tenant is listed; `manageable` below says who may be acted on, and
            # `_staff_target_manageable` still refuses at every write endpoint.
            org = admin.owning_organisation_id   # S6b F2: an org-less non-super lists nobody, never `IS NULL`
            admins = (admins.filter(owning_organisation_id=org, role__in=PROGRAMME_STAFF_ROLES).exclude(role='super')
                      if org is not None else admins.none())
        grouped = _invitations_grouped(admins := list(admins))   # ONE query
        # TD-965 R2 (owner: Invitations opens to nobody new): without its keys (`invitations_page`), no row of a
        # never-signed-in invitee (O1: they live on Invitations) and no `invitation` / `intended_role` field.
        if not (invites_seen := staff_tables.opens_door(admin, 'invitations_page')):
            admins = [a for a in admins if a.first_seen_at is not None or not grouped.get(a.id)]
        invites = {pk: invs[0] for pk, invs in grouped.items()}
        # Dormancy threshold per ROW, not per page (Org Config Sprint C): a super's list spans
        # organisations, and each person reads as dormant by THEIR org's `admin_dormant_days`.
        # The FE (`invitations.standingOf`) uses the served number; its constant is only the
        # fallback for a payload predating this field. Cached per org id.
        from . import org_config
        staff_footprint, staff_lifecycle = scholarship_staff()
        # Common profile S2: each person's photo. Never the phone on a group table (O9, O16; the person page has
        # it); a super's platform screens (Organisations, Partners) ask for theirs with `?phones=1`.
        cards, phones = staff_lifecycle.team_cards(admins), admin.is_super and request.GET.get('phones') == '1'
        # Team tables T2: each row's tables, each table's own keys, and where Remove is accepted.
        seats = staff_lifecycle.team_table_fields(admin, admins)
        _dormant_cache = {}
        # Sprint T2: every person's footprint in ONE query, not one per row; T2 review N4, the sole org admins.
        works, sole = staff_footprint.footprints(admins), sole_org_admin_ids(admin, admins)

        def _dormant_for(a):
            org_id = a.owning_organisation_id
            if org_id not in _dormant_cache:
                _dormant_cache[org_id] = org_config.value(
                    a.owning_organisation, 'admin_dormant_days')
            return _dormant_cache[org_id]

        data = []
        for a in admins:
            data.append({
                'id': a.id,
                'name': a.name,
                'email': a.email,
                'is_super_admin': a.is_super,
                'role': 'super' if a.is_super else a.role,
                'is_active': a.is_active,
                'org_name': a.org.name if a.org else None,
                # Tenant binding (access boundary): which organisation an org_admin runs (the Add-tenant
                # list), and the sole-org-admin state (hide Revoke). NOT the referral org above.
                'owning_org_id': a.owning_organisation_id,
                'owning_org_name': a.owning_organisation.name if a.owning_organisation else None,
                'created_at': a.created_at.isoformat(),
                # ⚠ Pause, as `AdminReviewerListView._reviewer_dict` serves it: without it the two tables
                # disagreed about who had stepped back (2026-08-03, stored-field-with-no-surface).
                'paused': a.paused_at is not None,
                'paused_at': a.paused_at.isoformat() if a.paused_at else None,
                # ⚠ A NULL `first_seen_at` means "never signed in": a pending invitee, NOT working staff
                # (owner's rule, 2026-12-01). It is not an accusation: the person may simply not have been
                # asked yet. `last_seen_at` stays "not recorded" for rows that predate the column.
                'first_seen_at': a.first_seen_at.isoformat() if a.first_seen_at else None,
                'last_seen_at': a.last_seen_at.isoformat() if a.last_seen_at else None,
                'dormant_days': _dormant_for(a),
                # ⚠ MAY THIS CALLER ACT ON THIS ROW? Everyone in the tenant is LISTED; only some
                # may be revoked. Computed by the same `_staff_target_manageable` the write
                # endpoints enforce, so the screen cannot offer a button the server will refuse.
                'manageable': manageable_as_invited(admin, a, grouped.get(a.id, [])),
                # ⚠ AND MAY THEY BE DELETED? A staff row is deletable only when it belongs to an
                # admin-shaped role AND has never done any recorded work — see
                # `staff_footprint`, and `AdminDeleteView` for why a footprint rather than the
                # database's own protections. `work` says what stops it, so the screen can name
                # the reason instead of hiding a button for no visible cause. T2 review: `delete_never`
                # (no Delete drawn) and `revocable` (the toggle) by the same rules (`staff_delete_rules`).
                **delete_fields(admin, a, work=works.get(a.id, {}), sole=sole, invitations=grouped.get(a.id, [])),
                # Request #39 Sprint 4: People's permission chips (`custom` = a saved set; the diff from the preset).
                **_permission_chips(a),
                # The invitation behind this person, and how far it got, computed server-side (as `_reviewer_dict` /
                # `reviewerTable.ts`). TD-965 R2: only to a reader of Invitations (`invites_seen`).
                **({'invitation': _invitation_dict(invites.get(a.id)),
                    'intended_role': intended_role(a, open_only=True, invitations=grouped.get(a.id, []))
                    if a.first_seen_at is None else None} if invites_seen else {}),
                **seats[a.id],
                'photo_url': cards[a.id]['photo_url'], **({'phone': cards[a.id]['phone']} if phones else {}),
            })
        return Response({'admins': data})


class AdminRevokeView(PartnerAdminMixin, APIView):
    """PATCH /api/v1/admin/admins/<id>/revoke/ - Revoke or restore admin access."""

    def patch(self, request, admin_id):
        admin = self.get_admin(request)
        if not staff_tables.may_manage_team(admin):   # M3b G1 + TD-965 A2: the powers or Team Change
            return Response({'error': 'Super admin access required'}, status=403)
        if str(admin_id) == str(admin.pk):   # M1a (O10, owner): no self-suspend
            return Response({'error': 'You cannot suspend your own account.', 'code': 'self'}, status=403)

        # S7d review fix 2: the row is LOCKED for the whole revoke / restore, so an "Add a staff member
        # as mentor" (which locks it too) lands either wholly before — and `staff_mentor_leaves` stamps
        # its mentor — or after, when it sees the login off and refuses.
        with transaction.atomic():
            staff_archive.lock_mentor_of(admin_id)   # O18: the Mentor first (the lock order); the count is final
            lock_org_admins_of(admin_id)   # T2 review: the org's org admins first, in id order
            target = PartnerAdmin.objects.select_for_update().filter(id=admin_id).first()
            erased = []
            response = self._revoke_locked(request, admin, target, erased)
        if erased:   # S6b-2c: an erased invitee's login goes after the commit; a failure is said, as Delete says it
            staff_invitee.retire_after_erase(response, *erased[0])
        return response

    def _revoke_locked(self, request, admin, target, erased):
        if target is None or not manageable_as_invited(admin, target) or not may_suspend_or_delete(admin, target):
            # 404 for a missing row OR a target outside this caller's remit (cross-org / super; TD-965 R2: Team Change, a
            # target holding a role: Suspend and Restore only a roleless member).
            return Response({'error': 'Admin not found'}, status=404)

        if target.is_super:
            return Response({'error': 'Cannot revoke super admin'}, status=400)

        action = request.data.get('action')
        # Last-org-admin protection (matrix 2026-07-15): never revoke the SOLE active
        # org_admin of a tenant — it would strand the organisation with no administrator.
        # (Only a super reaches this branch: _staff_target_manageable refuses an org_admin
        # caller a same-tier org_admin target.) Restore is unaffected.
        if action == 'revoke' and is_sole_org_admin(target, lock=True):   # Delete refuses it too (N4)
            return Response({'error': 'last_org_admin', 'code': 'last_org_admin'}, status=400)
        if action == 'revoke' and (done := staff_invitee.erase_locked(admin, target)) is not None:
            if done.error:   # S6b-2c (owner Q2): a never-signed-in invitee is DELETED; None = anyone else
                transaction.set_rollback(True)
                return staff_archive.refusal(target.name, done)
            erased.append((done.uid, done.plan, done.account))
            return Response({'message': f'{target.name} access revoked', 'deleted': True})
        if action == 'revoke':
            refused = staff_archive.has_scholars_refusal(target)   # O18 (owner): refuse, never end
            if refused:
                return refused
            target.is_active = False
            target.save(update_fields=['is_active'])
            # S7d: a staff member who also mentors stops mentoring with the revoke (O18: nobody is mentored
            # by now, so the mentor is only stamped deactivated). A later Restore does NOT bring it back.
            staff_mentor_leaves(target, by=admin.email or '')
            return Response({'message': f'{target.name} access revoked'})
        elif action == 'restore':
            # Sources Sprint D review: a `partner` login comes back only onto an ACTIVE referral
            # partner — else revoke → unmark → restore would bypass the unmark's login refusal.
            if target.role == 'partner' and not referral_links.referral_partners().filter(
                    pk=target.org_id).exists():
                return Response({'error': referral_links.INVITE_REFUSALS['not_a_referral_partner'],
                                 'code': 'not_a_referral_partner'}, status=400)
            target.is_active = True
            target.save(update_fields=['is_active'])
            return Response({'message': f'{target.name} access restored'})
        else:
            return Response({'error': 'action must be "revoke" or "restore"'}, status=400)
