"""An awarded application's later life: witness, disbursements, closure, maintenance, scope.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.
"""
from rest_framework import status
from rest_framework.response import Response
from apps.courses.models import PartnerAdmin, PartnerOrganisation
from .. import reopen as reopen_service
from .. import disbursement as disbursement_service
from .. import maintenance as maintenance_service
from .. import closure as closure_service
from .. import surface_gates
from ..models import Disbursement, Programme, ScholarshipApplication

from .applications import _detail_payload
from .base import (_AdminBase, _id_or_no_match, hold_is_money_move, may_act_on_money, may_write_case,
                   tranche_key_held)


def _tranche_refusal(admin, app):
    """POST-AWARD-CUT. The case half has already opened the file (`may_act_on_money`; past the award View
    scholars, owner Q-B, which grants no tranche step). Past an open case a tranche write (schedule, release, withhold,
    return, mark_due) is DECIDED by the payments key, `payments.may_prepare` (owner 18 Nov: "Payments
    is a separate page. So the permissions are separate."), via `base.tranche_key_held`, the same
    predicate the detail serves as `can_tranche`. Not `payments_approve`: that is a payment run's final
    signature. A REOPENED funded case is not open."""
    if tranche_key_held(admin, app):
        return None
    return Response({'error': 'tranche_needs_payments', 'code': 'tranche_needs_payments'},
                    status=status.HTTP_403_FORBIDDEN)

class AdminApplicationWitnessView(_AdminBase):
    """PATCH .../admin/scholarship/applications/<pk>/witness/ {witness_org: <code|id|null>} —
    assign (or clear) the witness-organisation OVERRIDE for a (typically sourceless) application.
    NULL/'' clears the override (bursary witness resolution then falls back to the source THIS
    application named, else straight to the Foundation countersignature — sources Sprint C).
    GET serves the card's choices: `{sources: [{id, code, name}]}`.

    TD-967 (owner, 12 Dec 2026): the Witness card sits on the Applications case page, so both methods
    ask THAT page's own `students.edit` (`surface_gates.may_work_students`), no longer Sources Change.
    The choices come from here, not from the Sources list, so a `students.edit` holder without
    `sources.view` can use the card; nothing about sources is widened (the list is this application's
    own organisation's switched-on sources, the set the card offered, and only id, code and name)."""

    def _witness_case(self, request, pk):
        """`(app, admin, error)`: the Applications page's own case-write gate first, exactly as its
        sibling `students.edit` writes (the guardian card, `_guardian_gate`): `_require_app_write`
        (another organisation's case 404, a same-organisation case outside the caller's write scope 403,
        `may_write_case`), then the page's key (403). P1 fix round 1."""
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return None, None, err
        if not surface_gates.may_work_students(admin):   # students.edit (TD-967)
            return None, None, self._deny_role()
        return app, admin, None

    def get(self, request, pk):
        app, _admin, err = self._witness_case(request, pk)
        if err:
            return err
        from ..models import ReferralSource
        own = (ReferralSource.objects.owned_by(app.owning_organisation_id)
               .filter(is_active=True, show_in_apply=True).order_by('name', 'pk'))
        return Response({'sources': [{'id': s.id, 'code': s.code, 'name': s.name} for s in own]})

    def patch(self, request, pk):
        app, _admin, err = self._witness_case(request, pk)
        if err:
            return err
        if 'witness_org' not in request.data:
            return Response({'error': 'witness_org_required', 'code': 'witness_org_required'},
                            status=status.HTTP_400_BAD_REQUEST)
        previous_org_id = app.witness_org_id
        raw = request.data.get('witness_org')
        if raw in (None, '', 'none'):
            app.witness_org = None
        else:
            # The witness is one of THE APPLICATION'S OWN ORGANISATION'S sources (sources Sprint B,
            # 2026-10-18) — for a super too. A tenant, the house, a platform referral partner or
            # another organisation's source is `unknown_organisation`, as an unknown code is.
            # P1 review: only the sources the card offers (switched on and shown, as the GET serves),
            # or the one already set (re-saving it changes nothing and emails nobody).
            from django.db.models import Q
            from ..models import ReferralSource
            own = ReferralSource.objects.owned_by(app.owning_organisation_id).filter(
                Q(is_active=True, show_in_apply=True) | Q(pk=previous_org_id))
            key = str(raw).strip()
            org = own.filter(code=key).first()
            if org is None and key.isdigit():
                org = own.filter(pk=int(key)).first()
            if org is None:
                return Response({'error': 'unknown_organisation', 'code': 'unknown_organisation'},
                                status=status.HTTP_400_BAD_REQUEST)
            app.witness_org = org
        app.save(update_fields=['witness_org'])
        # Partner comms (2026-07-26): tell the organisation a student has joined its bursary
        # students. Inline — an explicit admin action with nothing to revert — and fully
        # best-effort, so an email problem can never fail the assignment. A CLEARED witness
        # (None) emails nobody; a reassignment emails the NEW organisation only.
        if app.witness_org is not None:
            from .. import partner_notify
            partner_notify.notify_partner_assigned(app, app.witness_org)
        # Request #3 (2026-08-01): tell the STUDENT too. That organisation may witness their
        # bursary contract and can see details of their application in order to do it, and until
        # now only the organisation was told. Requester: "We DO NOT want the student's consent, but
        # a notification is a must." Same best-effort contract as the line above, and the same
        # stored template — the owner switches it and edits its wording on the Sources screen
        # beside the five organisation emails, with its recipient labelled there.
        #
        # Only on a CHANGE of organisation: re-saving the same one is an administrator tidying a
        # form, and the student has already been told that fact. (The organisation's own email
        # deliberately keeps its existing behaviour and fires on every save — narrowing it is a
        # change to partner comms nobody asked for.) A CLEARED assignment emails nobody: "your
        # organisation has been removed" is a different message, and one the requester has not
        # asked for — they do not intend to reassign at all.
        if app.witness_org is not None and app.witness_org_id != previous_org_id:
            from .. import partner_notify
            partner_notify.notify_student_assigned(app, app.witness_org)
        return Response({
            'id': app.id,
            'witness_org': app.witness_org.code if app.witness_org else None,
            'witness_org_name': app.witness_org.name if app.witness_org else None,
        })


class AdminDisbursementScheduleView(_AdminBase):
    """Post-award S4: POST .../applications/<pk>/disbursements/ {amount, sequence?, label?,
    scheduled_for?} — schedule one tranche against a funded application. The case rule, then
    `_tranche_refusal`. Returns the refreshed application detail (the cockpit re-renders its
    disbursement panel)."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk, judge=may_act_on_money)   # S4 Q-B
        if err:
            return err
        refusal = _tranche_refusal(admin, app)
        if refusal:
            return refusal
        seq = request.data.get('sequence')
        try:
            seq = int(seq) if seq not in (None, '') else None
        except (TypeError, ValueError):
            return Response({'error': 'bad_sequence'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            disbursement_service.schedule_tranche(
                app,
                amount=request.data.get('amount'),
                sequence=seq,
                label=request.data.get('label', ''),
                scheduled_for=request.data.get('scheduled_for') or None,
            )
        except disbursement_service.DisbursementError as e:
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(app, admin))


class AdminDisbursementActionView(_AdminBase):
    """Post-award S4: POST .../disbursements/<pk>/<action>/ where action ∈
    release | withhold | return | mark_due. The organisation check comes first (a caller from
    another organisation gets the same 404 as a missing id), then the case rule on the tranche's
    application, then `_tranche_refusal` (the same key for all four). A 'release' (the first one) flips the app
    active → maintenance. Returns the refreshed application detail."""
    def post(self, request, pk, action):
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        writer = disbursement_service.ACTIONS.get(action)
        if writer is None:
            return Response({'error': 'bad_action'}, status=status.HTTP_400_BAD_REQUEST)
        disb = (Disbursement.objects.select_related('application', 'application__profile',
                                                    'application__cohort')
                .filter(pk=pk).first())
        if disb is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        if not self._org_allows(admin, disb.application):
            # TD-744: another organisation's tranche is 404, exactly as an unknown id, before the
            # money rule (whose 403 would tell a stranger the id exists). A super passes.
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        # The case half of a money act (S4 Q-B: past the award, the read), then the payments key.
        if not may_act_on_money(admin, disb.application):
            return self._deny_role()
        refusal = _tranche_refusal(admin, disb.application)
        if refusal:
            return refusal
        try:
            writer(disb, by_email=admin.email,
                   note=request.data.get('note', ''), actor=admin)
        except disbursement_service.DisbursementError as e:
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(disb.application, admin))


class AdminCloseApplicationView(_AdminBase):
    """Post-award S6, widened by TD-352, narrowed by TD-488: POST .../applications/<pk>/close/
    {closure_reason} — manually close an application, with a reason that fits the stage
    (``closure.close_application`` holds the reasons-by-stage table and the sponsorship refusal).
    Before an award, only at submitted / recommended (owner ruling 2026-11-07); every other
    pre-award stage answers ``stage_not_closeable``. Access-scoped. Terminal. Returns the
    refreshed detail; a refusal answers 400 ``{error: code}`` — not_closeable /
    stage_not_closeable / bad_reason / reason_not_allowed / decline_pending / sponsorship_open.

    WHO (TD-921, owner "921 ok", 6 Dec): AT EVERY STAGE, two walls. First today's write rule, unchanged
    (`_require_app_write`: cross-org 404, else the case write rule, 403). Then "Manage applications"
    (`students.manage`, `surface_gates.may_manage_applications`): a super, or a holder; anyone else is
    403 `_deny_role`, before the service is asked. So a close never widens: a holder closes only where
    they could already write. The service's own pre-award guard (`pre_award_allowed`, judged on the
    LOCKED status) stays as a second wall and is passed True only to a holder."""
    def post(self, request, pk):
        app, admin, err = self._require_app_write(request, pk)
        if err:
            return err
        holds_key = admin.is_super or surface_gates.may_manage_applications(admin)
        if not holds_key:
            return self._deny_role()   # TD-921: close (either side of the award) needs the key
        try:
            # The stage guard is judged by the service on the LOCKED status (review round 2).
            closure_service.close_application(
                app, closure_reason=request.data.get('closure_reason'), by_email=admin.email,
                pre_award_allowed=holds_key, actor=admin)   # TD-921: students.manage
        except closure_service.ClosureError as e:
            if e.code == 'forbidden':
                return self._deny_role()
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(app, admin))   # serves the new `can_write` (POST-AWARD-CUT)


class AdminMaintenanceSubstateView(_AdminBase):
    """Post-award S5: POST .../applications/<pk>/maintenance/ {substate} — set the
    operational maintenance sub-state (on_track | probation | on_hold | ready_to_close).
    Reviewer-gated + access-scoped. `on_hold` stops money (tranches AND payment runs, maintenance
    S1) and records who moved it. Returns the refreshed application detail.

    ⚠ A move TO or FROM `on_hold` is a MONEY act (adversarial review M1): placing a hold takes the
    student out of open payment runs and clears a signed run's signatures. So it needs what
    preparing a run needs — `payments.may_prepare` (super, the organisation admin, or a
    `payments_prepare` holder) — on top of the case half; anyone else is 403 `hold_needs_payments`.
    S4 (owner Q-B, 25 Nov): for placing a hold and lifting it to `on_track` (`hold_is_money_move`) that
    case half is `may_act_on_money` (past the award: View scholars, never "Manage scholar files"); every
    other target, from a hold or not, stays with the app-write gate (Manage; S4a review S1)."""
    def post(self, request, pk):
        def judge(admin, app):
            money = hold_is_money_move(app.maintenance_substate, request.data.get('substate'))
            return (may_act_on_money if money else may_write_case)(admin, app)
        app, admin, err = self._require_app_write(request, pk, judge=judge)
        if err:
            return err
        from .. import payments
        if ('on_hold' in (request.data.get('substate'), app.maintenance_substate)
                and not payments.may_prepare(admin)):
            return Response({'error': 'hold_needs_payments', 'code': 'hold_needs_payments'},
                            status=status.HTTP_403_FORBIDDEN)
        try:
            # The judged value goes with the move: a sub-state changed since is `changed_meanwhile`.
            maintenance_service.set_substate(app, request.data.get('substate'),
                                             by_email=admin.email, expected=app.maintenance_substate)
        except maintenance_service.MaintenanceError as e:
            return Response({'error': e.code}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_detail_payload(app, admin))


class AdminScopeListView(_AdminBase):
    """GET .../scopes/ — the organisations and programmes this admin may LOOK AT (nav/IA N3a).

    Feeds the console's breadcrumb switchers. Until now the breadcrumb was static text and the
    programme crumb was hardcoded `undefined`, so it never rendered at all — the approved design
    had two switchers and the build had neither.

    ⚠ THIS IS NOT THE FENCE, and the switcher built on it must never become one.
    The org fence is `_org_scoped` / `_org_allows`, unchanged. This endpoint answers "what may I
    look at", and its answer is DERIVED from the same `owning_organisation` the fence uses — so it
    cannot widen anything. A client that ignores it entirely reaches exactly the same data.

    Specifically forbidden, and the reason the roadmap called it out: the selected scope must not
    travel as a global header, a cookie, or a middleware rewrite. That would relocate the fence
    into the client, which is the 2026-07-15 surface-partition incident in a new costume. For a
    super it is a DISPLAY preference and nothing more.

    Who sees what:
      super      — every active organisation and programme (they genuinely work across tenants)
      everyone   — exactly their own `owning_organisation`, and that org's active programmes
      partner    — nothing. A referral organisation is an attribution relationship, NEVER an
                   access scope (`PartnerAdmin.org` / `referred_by_org`); handing a school a
                   scope switcher would say otherwise.
      source     — (`source_partner`, source sign-in S1) its source's organisation, and ONLY the
                   gifts `source_access.programmes_for` gives it: those listing the source, or
                   holding one of its students' applications — never every gift of the
                   organisation (roadmap C10). A switched-off source gets empty lists. The one
                   `_AdminBase` view a source user may call (`source_partner_methods`).
      no org     — empty lists, not a 500. A reviewer with `owning_organisation` NULL is a real
                   row in production and must get a usable console.

    Programme codes are `Programme.code`, which is what PF-1 settled a programme is identified by
    (`/scholarship/apply?p=<code>`) — one vocabulary for "which programme", not two.

    Names come from the trilingual `name_*` columns with the en-fallback convention used across
    branding: a blank `ms`/`ta` falls back to `en` rather than rendering empty.
    """
    source_partner_methods = ('get',)

    def get(self, request):
        admin = self.get_admin(request)
        if not admin or not self._member(admin):   # S6b-2c': a never-signed-in invitee is no member
            return self._deny()

        lang = (request.query_params.get('lang') or 'en').lower()
        if lang not in ('en', 'ms', 'ta'):
            lang = 'en'

        # A referral-org rep has no scope to switch between, and saying so with empty lists is
        # the honest answer — not an error, because nothing has gone wrong.
        if admin.role == 'partner':
            return Response({'organisations': [], 'programmes': []})

        # ⚠ TENANTS ONLY — `partner_organisations` also holds REFERRAL organisations
        # (schools, NGOs that send us students) with no flag between them. The rule and the
        # reason it is BOTH conditions live on the manager, so nobody has to know it here.
        orgs = PartnerOrganisation.objects.tenants().filter(is_active=True).order_by('name')
        # ⚠ INACTIVE PROGRAMMES ARE INCLUDED, AND THE PRODUCT RULE IS WHY (2026-09-03).
        # A gift is CREATED INACTIVE by design (Sabah S2: an active second programme changes live
        # behaviour the instant it exists) and must then be configured — its rules, what it asks
        # for, its first intake year — BEFORE it is switched on. So "not switched on yet" is
        # precisely the state an org_admin spends the most time standing inside, and a switcher
        # that could not reach it made the gift they had just created unreachable: the crumb
        # discarded the selection and fell back to the only ACTIVE gift, silently showing them
        # somebody else's settings. Reported by the owner on the first real use.
        # The ORGANISATION list keeps its `is_active` filter — an inactive tenant is a different
        # question, and nobody configures one.
        programmes = (Programme.objects.all()
                      .select_related('organisation').order_by('organisation__name', 'code'))
        if admin.is_source_user:
            # Derived from the SOURCE, never the role's org-wide default (C10). Same payload shape.
            from .. import source_access
            source = source_access.source_of(admin)
            orgs = orgs.filter(id=source.organisation_id) if source else orgs.none()
            programmes = programmes.filter(
                pk__in=source_access.programmes_for(admin).values('pk'))
        elif not self.has_role(admin, 'super'):
            # Derived from the SAME column the fence uses — so this can never widen access.
            # NULL owning_organisation narrows to nothing, which is correct and not an error.
            org_id = admin.owning_organisation_id
            orgs = orgs.filter(id=org_id) if org_id else orgs.none()
            programmes = programmes.filter(organisation_id=org_id) if org_id else programmes.none()

        def _name(p):
            return getattr(p, f'name_{lang}', '') or p.name_en

        return Response({
            'organisations': [
                {'id': o.id, 'code': o.code, 'name': o.name} for o in orgs
            ],
            'programmes': [
                {'id': p.id, 'code': p.code, 'name': _name(p),
                 # So a switcher can SAY a gift is not switched on yet, rather than the reader
                 # discovering it from the screen underneath.
                 'is_active': p.is_active,
                 'organisation_id': p.organisation_id} for p in programmes
            ],
        })


class AdminAssignableAdminsView(_AdminBase):
    """GET .../assignable-admins/ — the active staff who could HOLD a case, for the assignment
    dropdown: supers and organisation admins (kinds of account), and team members holding `review`
    or `see_all` (`qc` brings it) — the keys `services.is_review_target` reads (TD-622, sprint LABELS).
    Who may be PICKED is the served `assignable` flag (`may_assign_to`). A partner, source or mentor
    login holds neither key. (A qc's own reviewed case is QC'd by someone else — the self-QC guard
    in _require_qc.)

    TD-634 (sprint S1): an optional `?application=<pk>` makes `assignable` per case — false for a
    holder of another organisation than the case's, the fence `assign_reviewer` refuses with
    `wrong_organisation`. Every row stays LISTED (bug #66). A case the caller cannot read (the org
    fence) or that does not exist is ignored, so the parameter never says whether a case exists.

    2026-12-01 (owner): the ONE exception to "every row stays listed" is a never-signed-in invitee —
    not listed at all (`staff_permissions.signed_in`); a case they hold is named from `assigned_to_name`.

    Reviewer Fix B (2026-12-02): `?for=filter[&programme=<gift code>]` serves the Applications list's
    "Assigned to" FILTER instead — its own two groups (`assignee_filter`). Same door. It sits behind
    the Applications list's fence (`_case_list_fence`): partner and finance 403, as the list. An unknown
    `for` is 400; an unknown or other-tenant gift 404.

    TD-851 (2026-12-02): the plain reply (no `for`, or an empty one) is the assign picker's list and
    sits behind the assign door (`surface_gates.may_assign`, `students.edit`), checked AFTER the `for`
    dispatch: without the key it is 403, as `AdminAssignReviewerView`. A non-super of no organisation is
    403 too (`surface_gates.org_less_non_super`, the rule `may_hand_to` asks, TD-627): the organisation
    filter below would otherwise read "no organisation" as a tenant. A super of no organisation keeps it."""
    def get(self, request):
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        # ONE `for` only: several values (any order) are an unknown purpose, never "the last one wins";
        # a single empty `for=` is no purpose at all (the plain reply, as before Fix B).
        purposes = request.query_params.getlist('for')
        purpose = None if purposes in ([], ['']) else (purposes[0] if len(purposes) == 1 else 'several')
        if purpose is not None:
            return self._filter_reply(request, admin, purpose)
        if not surface_gates.may_assign(admin):   # TD-851: the plain reply is the assign picker's list
            return self._deny_role()
        if surface_gates.org_less_non_super(admin):   # TD-851 round 1: as `may_hand_to` (TD-627)
            return self._deny_role()
        from django.db.models import Q
        from apps.courses import public as courses_public, staff_permissions
        from ..services import may_assign_to
        # tenancy: list-fenced (2026-07-15). Super sees every assignable staff member; a
        # non-super (org_admin) sees only their OWN org's assignable staff — so a delegated
        # assignment can't reach across tenants. (A PartnerAdmin list, not applicant data.)
        # ⚠ LISTED = whoever could hold a case (TD-622: by keys, no longer the five R1 roles), so
        # a holder never vanishes (bug #66; the web also names a holder the list lacks); WHO MAY BE
        # PICKED is the served `assignable` flag (`may_assign_to`; T1: the Reviewers table only).
        # ⚠ A NEVER-SIGNED-IN INVITEE IS NOT OFFERED (2026-12-01; `staff_permissions.signed_in`): they live
        # on Invitations. A case one already holds keeps its "assigned to" label from the case itself
        # (`assigned_to_name`), so leaving them out of this list never blanks a holder.
        admins = (staff_permissions.signed_in(PartnerAdmin.objects.filter(is_active=True))
                  .filter(Q(role__in=['super', 'org_admin'])
                          | staff_permissions.team_holding(('review', 'see_all')))
                  .select_related('reviewer_profile').annotate(**courses_public.staff_gift.gift_annotation())
                  .order_by('name'))
        if not self.has_role(admin, 'super'):
            admins = admins.filter(
                owning_organisation_id=admin.owning_organisation_id).exclude(role='super')
        # Internal-only "corrections" tally per reviewer (reopened decisions that led
        # to a real change). Never shown to sponsors/students — an internal quality
        # signal for whoever assigns reviewers.
        corrections = reopen_service.reviewer_correction_counts()
        case = None
        if request.query_params.get('application'):
            case = self._get_application(_id_or_no_match(request.query_params.get('application')))
            if case is not None and not self._org_allows(admin, case):
                case = None

        def assignable(a):
            return may_assign_to(admin, a) and (
                case is None or a.owning_organisation_id == case.owning_organisation_id)

        def langs(a):
            # Languages the reviewer can conduct a review in (conversational or better),
            # for matching against the student's preferred call language. Codes: en/ms/ta.
            rp = getattr(a, 'reviewer_profile', None)
            if rp is None:
                return []
            ok = ('conversational', 'fluent')
            return [code for code, lvl in (('en', rp.english_fluency),
                                           ('ms', rp.bm_fluency),
                                           ('ta', rp.tamil_fluency)) if lvl in ok]

        # "Past reviewers" for the list-page assignee FILTER (owner 2026-07-16): anyone still on
        # record as an application's ASSIGNEE (any status incl. closed/rejected) — filtering by
        # them returns their old cases. Deliberately INDEPENDENT of is_active/role, so an inactive
        # or role-changed past reviewer stays filterable; and deliberately NOT AssignmentEvent
        # history (a fully-reassigned person filters to zero rows — a dead option).
        # org-fence: _org_scoped below — a non-super sees only their own org's past assignees.
        assigned_apps = self._org_scoped(
            ScholarshipApplication.objects.filter(assigned_to__isnull=False), admin)
        past = (PartnerAdmin.objects
                .filter(id__in=assigned_apps.values_list('assigned_to_id', flat=True).distinct())
                .order_by('name'))

        # ⚠ A PAUSED reviewer is FLAGGED, never filtered out (request #10, 2026-08-02). The cockpit
        # unions the current assignee in from this very list (and, since TD-613, falls back to the
        # case's own `assigned_to_name` for a holder the list lacks — what keeps a never-signed-in
        # holder named, 2026-12-01), so dropping a working reviewer would hide them from the
        # dropdown for no reason (bug #66 was the case reading "Unassigned"). The dropdown renders
        # them disabled with "Paused" as the reason, which also answers the reader's next question
        # instead of leaving a name mysteriously absent.
        #
        # ⚠ A reviewer's GIFTS travel the same way, and for the same reason (S-ASSIGN 2026-09-04;
        # a list since multi-gift tagging, 2026-11-06). `gifts` [] means EVERY gift — the owner's
        # default. The screen greys the row ("Does not cover <gift>") rather than hiding it. Since
        # 2026-11-06 (owner ruling, TD-501) the SERVER enforces it too: `assign_reviewer` refuses
        # `gift_mismatch` for a reviewer of another gift. It is still not a READ fence — that
        # remains the organisation (`_org_scoped`) plus assignment.
        return Response({'admins': [
            {'id': a.id, 'name': a.name, 'email': a.email,
             'role': 'super' if a.is_super else a.role, 'languages': langs(a),
             # Common profile S2: the optional fourth language by NAME, '' when none.
             'other_language': (a.reviewer_profile.spoken_other_language()
                                if getattr(a, 'reviewer_profile', None) is not None else ''),
             'paused': a.paused_at is not None,
             # M3b E3: False for the caller's own row (nobody gives a case to themselves). The row
             # stays LISTED, so a case the caller already holds still names them (bug #66).
             'assignable': assignable(a),   # TD-634: per case with ?application=
             'gifts': courses_public.staff_gift.gifts_payload(a),
             'corrections': corrections.get(a.id, 0)}
            for a in admins
        ], 'past_assignees': [{'id': p.id, 'name': p.name} for p in past]})

    def _filter_reply(self, request, admin, purpose):
        """`?for=filter`: the list filter's two groups, behind the Applications list's OWN fence
        (`_case_list_fence`), in the list's order: no B40 scope (partner, finance) is the list's 403
        before the gift is read; then the gift is resolved INSIDE the caller's own organisation
        (`_gift_narrowing`: unknown or another tenant's code = 404). "Past reviewers" holds only the
        holders of cases that caller's list holds — a reviewer with the 'assigned' scope gets at most
        themselves. "Reviewers" (the caller's organisation's current reviewers, every organisation's
        for a super) is a staff list, not case data: the 'assigned' reviewer gets it unchanged."""
        from .. import assignee_filter
        if purpose != 'filter':
            return Response({'error': 'unknown_purpose', 'code': 'unknown_purpose'},
                            status=status.HTTP_400_BAD_REQUEST)
        # The Applications list's fence: B40 scope 'none' = 403; _org_scoped; an 'assigned' reviewer narrowed
        # to their own cases — so "Past reviewers" never names a holder this caller's list would not show.
        # org-fence: _case_list_fence (the Applications list's own fence, one home in _AdminBase)
        cases, refusal = self._case_list_fence(admin, ScholarshipApplication.objects.all())
        if refusal is not None:
            return refusal
        programme, refusal = self._gift_narrowing(request, admin)
        if refusal is not None:
            return refusal
        return Response(assignee_filter.filter_payload(admin, programme, cases, every_org=admin.is_super))
