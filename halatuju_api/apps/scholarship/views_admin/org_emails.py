"""The email templates an officer authors: partner (source) emails and sponsor emails.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.
"""
from django.db.models import Count, Max
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from ..models import Sponsor
from .. import sponsor_comms as sponsor_comms_mod

from apps.courses import staff_tables

from .base import _AdminBase

from .sources import _SourcesBase, _source_application_counts


def _partner_email_dict(tpl, last=None, platform=False):
    """One partner-email template as the admin screen sees it: the wording, its switch, the
    placeholders it may use, and when it last went out."""
    from .. import partner_comms
    from ..models import PartnerEmailTemplate
    return {
        'kind': tpl.kind,
        'enabled': bool(tpl.enabled),
        # Who receives it. Every row on this screen but one goes to the partner ORGANISATION, and
        # the exception (request #3) goes to the STUDENT — a difference the screen must state
        # rather than leave a reader to infer from the wording. It also explains why the platform
        # partner-comms switch does not silence that row.
        'to_student': tpl.kind in PartnerEmailTemplate.STUDENT_KINDS,
        # Request #10: a third audience. Our own volunteers, edited on Organisation → Reviewers.
        # Like `to_student` this comes from the SERVER, never from the front end's kind list, so
        # the "who gets this" label cannot drift from the rule that decides who actually does.
        'to_reviewer': tpl.kind in PartnerEmailTemplate.REVIEWER_KINDS,
        'subject': tpl.subject,
        'body': tpl.body,
        'placeholders': sorted(partner_comms.PLACEHOLDERS.get(tpl.kind, set())),
        # TD-966, whose wording this is: 'own' = the organisation's own copy; 'default' = the platform
        # default it falls back to (its first save makes its own copy); 'platform' = a super editing
        # the default itself, which every organisation without a copy sends.
        'wording': ('platform' if platform else
                    'own' if tpl.pk is not None and tpl.organisation_id is not None else 'default'),
        'updated_by_email': tpl.updated_by_email or '',
        'updated_at': tpl.updated_at.isoformat() if tpl.updated_at else None,
        'last_sent_at': last['sent_at'].isoformat() if last and last.get('sent_at') else None,
        'last_sent_orgs': (last or {}).get('orgs', 0),
    }


#: The page each non-Sources email family answers to: (read gate, write gate), each door named as a literal.
_FAMILY_DOORS = {
    'invite': (lambda a: staff_tables.opens_door(a, 'invitations_read'),
               lambda a: staff_tables.opens_door(a, 'invitations')),
    'reviewer': (lambda a: staff_tables.opens_door(a, 'team_view'),
                 lambda a: staff_tables.opens_door(a, 'team_edit')),
}


def _wording_admin(view, request, family):
    """`(admin, error)` — the gate for the email wording (TD-966, owner 8 Dec 2026). The INVITATION
    kinds live on Organisation -> Invitations -> Emails, so they answer to that page: a read asks `invitations.view`,
    a write `invitations.edit`. TD-965 A2: the REVIEWER kinds live on Team -> Emails: a read asks `team.view`, a
    write `team.edit` (Organisation admin powers bring it). Every other kind keeps the
    Sources doors (`_SourcesBase`)."""
    if family not in _FAMILY_DOORS:
        return view._sources_admin(request)
    admin = view.get_admin(request)
    if not admin:
        return None, view._deny()
    allowed = _FAMILY_DOORS[family][request.method not in SAFE_METHODS](admin)   # powers bring `team.edit`
    if not allowed:
        return None, view._deny_role()
    return admin, None


def _wording_org(view, request, admin):
    """`(organisation id or None, error)` — WHOSE wording this request reads and writes (TD-966).

    Anybody but a super: always their OWN organisation (the same-organisation fence; another
    organisation's `?org=` is 404, as `_org_narrowing` answers). An organisation-less one has no copy
    to read or write: 404. A super names the organisation with `?org=<code>`; with none named they
    read and write the PLATFORM DEFAULT, which only a super may edit (owner, 12 Dec 2026)."""
    org, err = view._org_narrowing(request, admin)
    if err:
        return None, err
    if admin.is_super:
        # Only a TENANT organisation keeps its own wording (the rule org-scoped staff live under);
        # a referral partner named in `?org=` is the same 404 as an unknown code. The row's own
        # manager answers, so no courses model is imported across the app boundary.
        if org is not None and not type(org).objects.tenants().filter(pk=org.pk).exists():
            return None, Response({'error': 'not_found', 'code': 'not_found'},
                                  status=status.HTTP_404_NOT_FOUND)
        return (org.pk if org else None), None
    own = getattr(admin, 'owning_organisation_id', None)
    if not own:
        return None, Response({'error': 'not_found', 'code': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
    return own, None


class AdminPartnerEmailsView(_SourcesBase):
    """GET .../admin/scholarship/partner-emails/ — the five partner-email templates plus who can
    currently receive one.

    `qualifying` is the honest answer to "if I switch this on, who hears about it?" — the screen
    states it rather than looking as though it works. Today, on prod, it is EMPTY: nine referral
    partners, none with a contact email on file.
    """
    def get(self, request):
        family = (request.GET.get('family') or '').strip()
        admin, err = _wording_admin(self, request, family)
        if err:
            return err
        from django.conf import settings as _settings
        from .. import partner_comms, partner_templates
        from ..models import PartnerEmailLog, PartnerEmailTemplate
        # TD-966: the wording is the caller's ORGANISATION's (its copy, else the platform default);
        # a super reads `?org=`'s, or the platform default with none named.
        org_id, err = _wording_org(self, request, admin)
        if err:
            return err
        by_kind = partner_templates.templates_for(org_id)
        # Sources Sprint B (2026-10-18): the sources, their counts and the send log are the
        # CALLER'S ORGANISATION'S only (a super: every organisation's, or `?org=`'s). The
        # Invitations tab is not a Sources surface: it is served no source and no send log.
        if family in _FAMILY_DOORS:      # TD-965 A2: nor is Team -> Emails (the reviewer kinds)
            sources = None
        else:
            sources, err = self._sources_in_scope(request, admin)
            if err:
                return err
        last = {}
        for row in (() if sources is None else PartnerEmailLog.objects.filter(ok=True, organisation__in=sources)
                    .values('kind').annotate(sent_at=Max('sent_at'), orgs=Count('organisation',
                                                                                distinct=True))):
            last[row['kind']] = row
        # ⚠ `?family=reviewer` splits this list in two, and the Sources screen must pass NOTHING
        # (the default) so the five reviewer emails stay OFF it. A reviewer is not a referral
        # partner, and a template about our own volunteers sitting under "Partner emails" would be
        # filed where nobody looking for it would look. One endpoint, two audiences, one filter —
        # a second endpoint would be a second copy of the fence.
        # THREE families now, and the default is "everything that is not one of the others" —
        # so a NEW family cannot leak onto the Sources screen by forgetting to exclude it. That is
        # exactly what happened when the invitation kinds were added: the reviewer filter was a
        # two-way split, and the two new kinds silently landed in the partner list.
        families = {
            'reviewer': PartnerEmailTemplate.REVIEWER_KINDS,
            'invite': PartnerEmailTemplate.INVITE_KINDS,
        }
        named = set().union(*families.values())
        wanted = families.get(family)
        templates = [
            _partner_email_dict(by_kind[k], last.get(k), platform=org_id is None)
            for k in partner_comms.KINDS
            if k in by_kind and (k in wanted if wanted is not None else k not in named)
        ]
        visible = [] if sources is None else list(sources.order_by('name', 'pk'))
        qualifying = {o.id for o in partner_comms.qualifying_partners()} & {o.id for o in visible}
        counts = _source_application_counts()
        # Every source in the fence, each with WHY it does or doesn't qualify (it needs an address).
        # The house org is not a source since Sprint B, so `is_house_org` is false on every row;
        # the key stays for the screen already deployed.
        orgs = [
            {
                'id': o.id, 'code': o.code, 'name': o.name,
                'students': counts.get(o.id, 0),
                'has_email': bool((o.contact_email or '').strip()),
                'is_house_org': o.code == partner_comms.HOUSE_ORG_CODE,
                'qualifies': o.id in qualifying,
            }
            for o in visible
        ]
        return Response({
            'templates': templates,
            'organisations': orgs,
            'qualifying_count': len(qualifying),
            'partner_count': sum(1 for o in orgs if not o['is_house_org']),
            'comms_enabled': bool(getattr(_settings, 'PARTNER_COMMS_ENABLED', False)),
        })


class AdminPartnerEmailDetailView(_SourcesBase):
    """PATCH .../admin/scholarship/partner-emails/<kind>/ {enabled?, subject?, body?} — switch one
    partner email on/off, or edit its wording.

    Two refusals, both deliberate: an unknown `{placeholder}` would render literally into a
    partner's inbox, and the co-owned voice the owner specified (2026-07-26) is enforced rather
    than left to a reviewer's memory — a partner organisation runs this bursary alongside us, so
    conduit phrasing and "your students" are refused.
    """
    def patch(self, request, kind):
        from .. import partner_comms, partner_templates
        from ..models import PartnerEmailTemplate
        admin, err = _wording_admin(self, request, 'invite' if kind in PartnerEmailTemplate.INVITE_KINDS else
                                    'reviewer' if kind in PartnerEmailTemplate.REVIEWER_KINDS else None)
        if err:
            return err
        org_id, err = _wording_org(self, request, admin)
        if err:
            return err
        # TD-966: an organisation's FIRST save makes its own copy (of the text it was reading); it
        # never writes the platform row. Only a super with no organisation named edits the default.
        tpl = partner_templates.row_to_edit(kind, org_id)
        if tpl is None:
            return Response({'error': 'not_found', 'code': 'not_found'},
                            status=status.HTTP_404_NOT_FOUND)
        if request.data.get('reset'):
            if org_id is None:
                return Response({'error': 'nothing_to_reset', 'code': 'nothing_to_reset'},
                                status=status.HTTP_400_BAD_REQUEST)
            partner_templates.reset_to_default(kind, org_id)
            return Response(_partner_email_dict(partner_templates.template_for(kind, org_id)))

        subject = tpl.subject if 'subject' not in request.data else (
            (request.data.get('subject') or '').strip()[:255])
        body = tpl.body if 'body' not in request.data else (request.data.get('body') or '').strip()
        if 'subject' in request.data or 'body' in request.data:
            if not subject or not body:
                return Response({'error': 'subject_and_body_required',
                                 'code': 'subject_and_body_required'},
                                status=status.HTTP_400_BAD_REQUEST)
            unknown = partner_comms.unknown_placeholders(kind, subject, body)
            if unknown:
                return Response({'error': 'unknown_placeholder', 'code': 'unknown_placeholder',
                                 'placeholders': list(unknown)},
                                status=status.HTTP_400_BAD_REQUEST)
            banned = partner_comms.banned_phrases(subject, body)
            if banned:
                return Response({'error': 'conduit_phrasing', 'code': 'conduit_phrasing',
                                 'phrases': list(banned)},
                                status=status.HTTP_400_BAD_REQUEST)
            # ⚠ THE OPPOSITE-DIRECTION CHECK, and nothing did it before. The guard above refuses a
            # token the kind does not SUPPLY; this refuses a body that has dropped one it REQUIRES.
            # Without it a staff invitation could be saved with `{access}` deleted, and everybody
            # invited afterwards would get a warm letter containing no way to sign in — with
            # nothing to report it, because the send succeeds and the account exists.
            missing = partner_comms.missing_required_placeholders(kind, subject, body)
            if missing:
                return Response({'error': 'missing_required_placeholder',
                                 'code': 'missing_required_placeholder',
                                 'placeholders': list(missing)},
                                status=status.HTTP_400_BAD_REQUEST)
            # S7b follow-up review fix 2: a block in an invitation's SUBJECT would be flattened into
            # it — `{access}` there puts the temporary password in the subject line.
            in_subject = partner_comms.structural_in_subject(kind, subject)
            if in_subject:
                return Response({'error': 'structural_in_subject', 'code': 'structural_in_subject',
                                 'placeholders': list(in_subject)},
                                status=status.HTTP_400_BAD_REQUEST)

        # Only what the request SENT is applied; the rest stays whatever the row holds (never a stale
        # unsaved default, which a retried first save would otherwise write over the rival's copy).
        sent = {}
        if 'enabled' in request.data:
            sent['enabled'] = bool(request.data.get('enabled'))
        if 'subject' in request.data:
            sent['subject'] = subject
        if 'body' in request.data:
            sent['body'] = body
        tpl = _save_wording(tpl, kind, org_id, sent, (getattr(admin, 'email', '') or '')[:254])
        return Response(_partner_email_dict(tpl, platform=org_id is None))


def _save_wording(tpl, kind, org_id, sent, editor):
    """Write only the fields the request sent and that differ, and make an organisation's copy only when
    something did (TD-966). Two first saves at the same moment: the second loses the insert race,
    re-reads the copy the first made and applies only ITS fields there, instead of a 500. A save that
    changes nothing replies with the row that governs (the default, when no copy exists)."""
    from django.db import IntegrityError, transaction
    from .. import partner_templates
    changed = [f for f, v in sent.items() if getattr(tpl, f) != v]
    if not changed:
        return tpl if tpl.pk is not None else (partner_templates.template_for(kind, org_id) or tpl)
    for f in changed:
        setattr(tpl, f, sent[f])
    tpl.updated_by_email = editor
    if tpl.pk is not None:
        tpl.save(update_fields=changed + ['updated_by_email', 'updated_at'])
        return tpl
    try:
        with transaction.atomic():
            tpl.save()   # a new copy is inserted whole
        return tpl
    except IntegrityError:
        tpl = partner_templates.row_to_edit(kind, org_id)
        if tpl is None or tpl.pk is None:   # not the race: no copy appeared, so do not loop
            raise
        return _save_wording(tpl, kind, org_id, sent, editor)


def _sponsor_email_dict(tpl, last=None, staff=True):
    """Allowlist view of one sponsor-email template. Explicit fields — never model passthrough. `staff` False
    (S3 / M4b review SF4): a reader without Sponsors: edit never sees the editor's email (no name is stored)."""
    return {
        'kind': tpl.kind,
        'label': tpl.get_kind_display(),
        'enabled': tpl.enabled,
        'subject': tpl.subject,
        'body': tpl.body,
        'placeholders': sorted(sponsor_comms_mod.PLACEHOLDERS.get(tpl.kind, set())),
        'updated_by_email': (tpl.updated_by_email or '') if staff else '',
        'updated_at': tpl.updated_at.isoformat() if tpl.updated_at else None,
        'last_sent_at': last['sent_at'].isoformat() if last and last.get('sent_at') else None,
        'last_sent_count': (last or {}).get('sponsors', 0),
    }


class _SponsorEmailsBase(_AdminBase):
    """Gate for the sponsor-email panel.

    The SAME gate as the Sponsors list it lives on (super / org_admin / admin / finance) would be
    wrong: deciding what every donor hears is an editorial power, not a reading one. So this
    mirrors the Sources gate instead — super, org_admin, admin. Finance reads sponsors because
    money is its business; the wording of a welcome email is not.
    Team tables T5c: the v2 key `sponsors.edit` (finance holds `sponsors.view` / `.check`, never `.edit`).
    """
    @staticmethod
    def may_open(admin):
        return staff_tables.opens_door(admin, 'sponsor_emails')

    def _emails_admin(self, request):
        admin = self.get_admin(request)
        if not admin:
            return None, self._deny()
        if not self.may_open(admin):
            return None, self._deny_role()
        return admin, None


class AdminSponsorEmailsView(_SponsorEmailsBase):
    """GET .../admin/scholarship/sponsor-emails/ — the nine templates + the honest state of play.

    `comms_enabled` is the PLATFORM gate, returned rather than assumed: the panel must be able to
    say "these switches do nothing yet" instead of implying a switched-on template will send.
    That is the lesson from the bursary panel, which rendered for everyone because its gate lived
    only in a comment (L380).

    S3 / M4b (TD-498 remainder, owner Q-D, 23 Nov): this view only READS, so it asks `sponsors.view`;
    changing a template (`AdminSponsorEmailDetailView`) stays on `sponsors.edit`.
    """
    @staticmethod
    def may_open(admin):
        return staff_tables.opens_door(admin, 'sponsor_emails_read')

    def get(self, request):
        admin, err = self._emails_admin(request)
        if err:
            return err
        from ..models import SponsorEmailLog, SponsorEmailTemplate

        by_kind = {t.kind: t for t in SponsorEmailTemplate.objects.all()}
        last = {}
        # org-fence: sponsor comms is platform-level by design — a Sponsor has no organisation
        # (see AdminSponsorListView), and one switch per email serves every sponsor.
        for row in (SponsorEmailLog.objects.filter(ok=True).values('kind')
                    .annotate(sent_at=Max('sent_at'), sponsors=Count('sponsor', distinct=True))):
            last[row['kind']] = row
        staff = staff_tables.opens_door(admin, 'sponsor_emails')   # SF4: only an editor sees who edited
        templates = [
            _sponsor_email_dict(by_kind[k], last.get(k), staff)
            for k in sponsor_comms_mod.KINDS if k in by_kind
        ]
        return Response({
            'templates': templates,
            'comms_enabled': sponsor_comms_mod.comms_enabled(),
            'seeded': len(templates),
            'expected': len(sponsor_comms_mod.KINDS),
            'sponsor_count': Sponsor.objects.count(),
        })


class AdminSponsorEmailDetailView(_SponsorEmailsBase):
    """PATCH .../admin/scholarship/sponsor-emails/<kind>/ {enabled?, subject?, body?}.

    Two refusals, both deliberate. An unknown `{placeholder}` would render literally into a
    donor's inbox — and, more seriously, the allowlist is a privacy control: no token resolves to
    a student's identity, so a template cannot become a new route around the anonymity the pool
    serializers enforce. The voice guard refuses a tax-relief claim (we hold no s44(6) approval),
    student-ownership phrasing, and urgency copy that would turn account mail into marketing.
    """
    def patch(self, request, kind):
        admin, err = self._emails_admin(request)
        if err:
            return err
        from ..models import SponsorEmailTemplate

        tpl = SponsorEmailTemplate.objects.filter(kind=kind).first()
        if tpl is None:
            return Response({'error': 'not_found', 'code': 'not_found'},
                            status=status.HTTP_404_NOT_FOUND)

        subject = tpl.subject if 'subject' not in request.data else (
            (request.data.get('subject') or '').strip()[:255])
        body = tpl.body if 'body' not in request.data else (request.data.get('body') or '').strip()
        if 'subject' in request.data or 'body' in request.data:
            if not subject or not body:
                return Response({'error': 'subject_and_body_required',
                                 'code': 'subject_and_body_required'},
                                status=status.HTTP_400_BAD_REQUEST)
            unknown = sponsor_comms_mod.unknown_placeholders(kind, subject, body)
            if unknown:
                return Response({'error': 'unknown_placeholder', 'code': 'unknown_placeholder',
                                 'placeholders': list(unknown)},
                                status=status.HTTP_400_BAD_REQUEST)
            banned = sponsor_comms_mod.banned_phrases(subject, body)
            if banned:
                return Response({'error': 'banned_phrasing', 'code': 'banned_phrasing',
                                 'phrases': list(banned)},
                                status=status.HTTP_400_BAD_REQUEST)

        fields = []
        if 'enabled' in request.data:
            tpl.enabled = bool(request.data.get('enabled'))
            fields.append('enabled')
        if subject != tpl.subject:
            tpl.subject = subject
            fields.append('subject')
        if body != tpl.body:
            tpl.body = body
            fields.append('body')
        if fields:
            tpl.updated_by_email = (getattr(admin, 'email', '') or '')[:254]
            fields += ['updated_by_email', 'updated_at']
            tpl.save(update_fields=fields)
        return Response(_sponsor_email_dict(tpl))


class AdminTeamAdminEmailsView(_SponsorEmailsBase):
    """GET admin/admin-emails/ — Team -> Emails -> Admin emails: what an organisation's admins are sent today
    (Team tables T4, owner ruling 9). READ-ONLY by construction: no PATCH, no switch, no template row.

    The list is `admin_email_catalogue.CATALOGUE` (keys only; the web words each row). It carries NO
    organisation data and no address — the same rows for every tenant — so there is nothing to fence; it is
    gated to the people who read the partner emails beside it, never wider.

    A1.10a (TD-497): it does NOT take the sponsor-email key above (finance and Admins-by-key hold
    `sponsors.view`). TD-965 A2 follow-up (owner, 12 Dec 2026: a page's reads answer to that page's own
    permission): it asks `team_view` = `team.view`, the Team page's View, as the reviewer kinds beside it on
    Team -> Emails do (`_FAMILY_DOORS`); it asked `sources_read` (`sources.view`) before. Organisation admin
    powers bring `team.view`.
    """
    @staticmethod
    def may_open(admin):
        return staff_tables.opens_door(admin, 'team_view')

    def get(self, request):
        admin, err = self._emails_admin(request)
        if err:
            return err
        from .. import admin_email_catalogue
        return Response({'emails': admin_email_catalogue.rows()})
