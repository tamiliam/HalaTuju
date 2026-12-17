"""Reviewers: the workload maths, the roster, the pause and programme controls, own profile.

Moved verbatim from the package root at code health H12. Part of the `views_admin`
package: every name below is re-exported from `views_admin/__init__.py`, so `urls.py`
and every importer are unchanged.

⚠ TWO SPANS of the old root (lines 2285-2681 and 3492-3538). They were not adjacent there, but
they are one domain, and each span is byte-identical to the lines it came from.
"""
import logging

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from apps.courses.models import PartnerAdmin
from .. import staff_activity
from ..models import ReviewerProfile, ScholarshipApplication
from ..serializers_admin import ReviewerProfileSerializer
from ..services import PauseError, may_pause, set_paused
from ..staff_lifecycle import has_signed_in

from .base import _AdminBase
from .gift_programmes import AdminProgrammeListView
from ..staff_languages import (
    REVIEW_FLUENCY as _REVIEW_FLUENCY, other_language_of, reviewer_languages as _reviewer_languages,
)
from ..staff_contact import (
    assigner_sees_phone, new_profile_defaults, works_with_students,
)


# ⚠ THE PACKAGE'S name, spelled out — never `__name__`. A submodule logger reads
# `apps.scholarship.views_admin.<module>` and drops every audit line it carries out
# of the Cloud Logging scrape metric. Guarded by `AuditLoggerNameTest` (H11).
logger = logging.getLogger('apps.scholarship.views_admin')


#: An application still waiting for this reviewer's verdict. Narrower than "not decided":
#: `ASSIGNABLE_STATUSES` is where a review is actually outstanding.
_REVIEWER_OPEN_STATUSES = ('profile_complete', 'interviewing')

#: A decided case that went FORWARD. `recommended` is the reviewer's own verdict; the rest are the
#: stages a recommended student passes through afterwards, and a case that reached them was
#: recommended on the way. ⚠ EXCEPT `closed` WITHOUT `recommended_at` (TD-352): an officer may now
#: close a stalled case before QC ever accepted it, so `closed` counts here only with the stamp.
_REVIEWER_PROGRESSED_STATUSES = ('recommended', 'awarded', 'active', 'maintenance', 'closed')


def _median_days(values):
    """Median, not mean — with 13 reviewers and single-digit caseloads one slow case drags a mean
    somewhere no real turnaround sits. Returns None for an empty list rather than 0, because
    "no reviews yet" and "instant" must not render the same."""
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[mid], 1)
    return round((ordered[mid - 1] + ordered[mid]) / 2, 1)


def _reviewer_workloads(admins, *, organisation_id=None, programme=None, cohort=None):
    """`{admin_id: {...figures}}` for every reviewer, in ONE query, grouped in Python.

    ⚠ NOT `annotate()`. Two counts over two multi-valued relations multiply each other, and
    `Sum(distinct=True)` — the reflex cure — is wrong for a sum (see `AdminSponsorListView` and
    `test_sponsor_detail.test_money_and_students_do_not_inflate_each_other`). Grouping a few hundred
    rows in Python cannot fan out at all, so the class of bug is absent rather than guarded against.

    ⚠ **EVERY DECIDED CASE ASSIGNED TO THEM COUNTS — including one somebody else recorded the
    verdict on** (owner, 2026-08-02). The first cut excluded those, reasoning that another person's
    judgement should not land on a volunteer's record. That was wrong, and production said so:
    application #13 was assigned to Balan, HE interviewed the student and submitted his findings,
    and only the final verdict click was the owner's. Excluding it erased a case he genuinely
    reviewed and left a footnote nobody could act on. Who pressed the button is an attribution
    detail for the audit trail; the OUTCOME belongs on the record of whoever did the review — which
    is exactly why `rejected_after_review` is a band of its own and not folded into `declined`.

    ⚠ The four outcome bands **partition** the decided cases, so they always sum to `completed`.
    Before `awaiting_qc` existed the bar quietly fell short of the figure printed above it. If a new
    status ever escapes all four, `test_the_bands_account_for_every_decided_case` fails rather than
    the screen silently under-reporting.

    ⚠ **`programme` NARROWS ALONGSIDE THE ORGANISATION FILTER, NEVER INSTEAD OF IT** (2026-09-15,
    for the Programme Overview's `mine.pace`). The organisation stays the SECURITY fence and the
    gift is a restriction inside it; the Reviewers surface passes no gift and is byte-unchanged.
    The pair below is the Applications list's own (`views_admin.py:380`) so a reviewer's pace on
    a gift counts exactly the cases that gift's list shows — `ScholarshipApplication.programme` is
    set once at first save, so a cohort later moved between gifts would otherwise read as empty.
    """
    ids = [a.id for a in admins]
    if not ids:
        return {}
    rows = ScholarshipApplication.objects.filter(assigned_to_id__in=ids)
    if organisation_id is not None:
        # org-fence: the caller is a non-super, so only their own tenant's applications count.
        rows = rows.filter(owning_organisation_id=organisation_id)
    if programme is not None:
        rows = rows.filter(Q(programme=programme) | Q(cohort__programme=programme))
    if cohort is not None:
        # The intake round inside the gift (Overview phase 2) — narrows, never widens; the
        # Reviewers surface passes none and is byte-unchanged.
        rows = rows.filter(cohort=cohort)
    by_email = {a.id: (a.email or '').strip().lower() for a in admins}
    out = {i: {'open_now': 0, 'awaiting_review': 0, 'interviewing': 0, 'completed': 0,
               'recommended': 0, 'declined': 0, 'rejected_after_review': 0, 'awaiting_qc': 0,
               'unaccounted': 0, '_days': [], '_open_cases': 0}
           for i in ids}
    from ..staff_lifecycle import is_open_case
    for aid, status, assigned_at, decided_at, verdict, recommended_at, reopened in rows.values_list(
            'assigned_to_id', 'status', 'assigned_at', 'verdict_decided_at', 'officer_verdict',
            'recommended_at', 'decision_reopened_at'):
        slot = out[aid]
        # Team tables T2: `staff_lifecycle.open_cases`'s count, read in this same query (Remove from
        # Reviewers is refused while it is above zero). Internal: never serialised by `_reviewer_dict`.
        if is_open_case(status, reopened):
            slot['_open_cases'] += 1
        if decided_at is None:
            if status in _REVIEWER_OPEN_STATUSES:
                slot['open_now'] += 1
                # Request #51: the table shows the two halves, so "nothing awaiting review" is
                # visible while interviews are still running. They always sum to `open_now`.
                slot['awaiting_review' if status == 'profile_complete' else 'interviewing'] += 1
            continue
        slot['completed'] += 1
        if status == 'closed' and recommended_at is None:
            # Closed by an officer before QC accepted it (TD-352): never "recommended". The
            # reviewer's own decline is still a decline; an ACCEPT that QC never ruled on stays in
            # `awaiting_qc` — where it stood — so the four bands still sum to `completed`.
            accepted = (verdict or {}).get('overall') == 'accept'
            slot['awaiting_qc' if accepted else 'declined'] += 1
        elif status in _REVIEWER_PROGRESSED_STATUSES:
            slot['recommended'] += 1
        elif status == 'rejected':
            # ⚠ THE SPLIT READS THE RECORDED VERDICT, NOT `rejected_by`. Keying on who stamped the
            # rejection is WRONG and shipped wrong on 2026-08-02: a reviewer's decline always routes
            # through QC, and QC ACCEPTING that decline stamps `rejected_by` with the QC's name. So
            # "the rejector is not the reviewer" is the ORDINARY path for a decline, not the rare
            # one — it mislabelled 6 of BrightPath's 13 rejections, telling five volunteers they had
            # been overruled when they had simply declined a student and been agreed with.
            #
            # An overturn is the case where the reviewer said ACCEPT and the student was rejected
            # anyway. That claim needs positive evidence, so anything else — a decline, a blank
            # verdict, a draft — counts as their own decline rather than an accusation.
            # (`officerCockpit.rejectionTrail` already read it this way; this now agrees with it.)
            if (verdict or {}).get('overall') == 'accept':
                slot['rejected_after_review'] += 1
            else:
                slot['declined'] += 1
        elif status == 'interviewed':
            slot['awaiting_qc'] += 1
        else:
            # A decided case in none of the bands above. Counted so a test can see it. NOT always
            # 0: a verdict recorded while the case is still `interviewing` (the reviewer has not yet
            # sent it to QC) lands here, so the four bands can fall short of `completed` by those.
            slot['unaccounted'] += 1
        if assigned_at:
            slot['_days'].append((decided_at - assigned_at).total_seconds() / 86400.0)
    for slot in out.values():
        slot['turnaround_days'] = _median_days(slot.pop('_days'))
    return out


def _reviewer_dict(admin, work):
    """One row of the reviewers table. Allowlist — an exact-key-set test pins it.

    ⚠ NO corrections figure here, by decision (2026-08-02). See `reopen.reviewer_reopens`.
    """
    from apps.courses import public as courses_public, staff_permissions
    added, removed = staff_permissions.preset_diff(admin)
    return {
        'id': admin.id,
        'name': admin.name,
        'email': admin.email,
        'role': 'super' if admin.is_super else admin.role,
        'languages': _reviewer_languages(admin),
        # Common profile S2: the optional fourth language, by NAME ('' when none or not spoken well
        # enough) — beside the en/ms/ta codes, never inside them.
        'other_language': other_language_of(admin),
        # `open_now` stays: the revoke warning counts both kinds (request #51's analysis).
        'open_now': work['open_now'],
        'awaiting_review': work['awaiting_review'],
        'interviewing': work['interviewing'],
        'completed': work['completed'],
        'turnaround_days': work['turnaround_days'],
        'paused': admin.paused_at is not None,
        'paused_at': admin.paused_at,
        # ⚠ REVOKED IS NOT PAUSED, AND THE TABLE HAS TO SAY WHICH (2026-09-09). Paused means
        # stepped back from NEW work and still able to sign in; revoked means the account is
        # closed. The staff list served `is_active` and this one did not, so the two screens
        # showing the same people could disagree — the same drift that made one say Active while
        # the other said Paused until 2026-08-03.
        'is_active': admin.is_active,
        # ⚠ NULL IS "NOT RECORDED", NEVER "never signed in" — the backfill is best-effort and
        # everybody predating the column is empty. 20 of 21 staff carry a value on production; the
        # screen must say "not recorded" rather than accuse somebody of never turning up.
        'last_seen_at': admin.last_seen_at,
        # Lead ruling B (2026-12-02): False = invited, never signed in: "Not signed in yet", not Active.
        'signed_in': has_signed_in(admin),
        # ⚠ THE GIFTS THIS PERSON COVERS (S-ASSIGN 2026-09-04; a LIST since multi-gift tagging,
        # 2026-11-06). `[]` MEANS EVERY GIFT — the permissive default, never a missing value; the
        # screen shows one "Every gift" chip for it. `ReviewerGift` rows, never the old column.
        'gifts': courses_public.staff_gift.gifts_payload(admin),
        # The pop-over offers only this organisation's gifts (a super sees every organisation's).
        'organisation_id': admin.owning_organisation_id,
        # Request #39 Sprint 4: People's permission chips — the same three fields the staff list
        # serves (`views_staff._permission_chips`), so the two tabs cannot disagree.
        'custom': staff_permissions.is_custom(admin),
        'permissions_added': added,
        'permissions_removed': removed,
    }


def _with_footprint(caller, row, payload, work=None, sole=None, invites=None):
    """Sprint T2: `work` (the footprint counts, `{}` for none), `deletable`, `delete_never` and
    `revocable` — the Admins list's keys, so all three tables offer Revoke and Delete by one rule
    (`staff_delete_rules.delete_fields`). ``work`` is the row's `staff_footprint.footprints` entry
    (a table: ONE query for the page) or `from_row` (one person); left out, it is read (`footprint`). TD-1017:
    ``invites``, the page's `invitee_invitations` (one person: read here), judges a bare invitee as invited."""
    from apps.courses import public as courses_public
    invites = (courses_public.invitee_invitations([row]) if invites is None else invites).get(row.id, [])
    payload.update(courses_public.delete_fields(caller, row, work=work, sole=sole, invitations=invites))
    return payload


class _ReviewersBase(_AdminBase):
    """Shared gate + fence for the reviewers surface (Organisation → Reviewers).

    Same role set as the organisation's other staff-facing screens. **List-fenced**: a `PartnerAdmin`
    carries `owning_organisation`, so a non-super sees only their own organisation's people.
    """
    read_gate = 'may_read_team'   # TD-965 review round 1: Team View; the Invitations views name their own

    def _side(self, request):
        admin = self.get_admin(request)
        if not admin:
            return None, None, self._deny()
        from .. import surface_gates     # the activity list asks the same rule (S4 review M3)
        if not getattr(surface_gates, self.read_gate)(admin):
            return None, None, self._deny_role()
        # S6b fix F1: a non-super of NO organisation is 403 here, as TD-851's picker (TD-627): `org_id None`
        # below means "every organisation", so such a caller would otherwise read and act on all of them.
        if surface_gates.org_less_non_super(admin):
            return None, None, self._deny_role()
        org_id = None if self.has_role(admin, 'super') else admin.owning_organisation_id
        return admin, org_id, None

    def _reviewers(self, org_id, include_revoked=False):
        """The organisation's reviewers. ACTIONABLE ones by default; the LIST and the DETAIL page
        pass ``include_revoked`` and get the closed accounts too.

        ⚠ **THE SPLIT IS NEW (2026-09-09) AND REVERSES A NARROWER RULING ON PURPOSE.** Until now a
        revoked reviewer was absent everywhere — *"revoking is an account kill-switch; they cannot
        act, so they are not staff to look at"*. That held while revoking happened on another
        screen. The owner has now asked for Revoke on this table, and a kill-switch you cannot see
        or undo from the only screen that lists people is a trap: revoke somebody and they vanish,
        with no way back. So they stay LISTED, marked revoked, with Restore beside them.
        **What did NOT change is what they may do:** pause and set-gift still take the default and
        404 on a revoked account, and assignment reads its own `is_active=True` queryset
        (`AdminAssignableView`), so a revoked reviewer can still never be handed a case.
        """
        from apps.courses import public as courses_public, staff_permissions
        # org-fence: narrowed by owning_organisation for a non-super (org_id set by `_side`).
        # ⚠ S6b (owner 6 Dec, Q5): the MEMBERS of the Reviewers role — an open `reviewer` membership row
        # (`staff_membership.in_role`), never a switch: a Reviewer with every switch off stays listed until
        # Remove. An organisation admin is here only once Team -> Reviewers -> Add joined them (T2 ruling 5).
        # An INVITEE (never signed in) holds no row, so is on no table (Invite > Sign-in > Membership > Role;
        # reverses lead ruling B, 2 Dec). ⚠ NO SUPERS (owner, 2026-11-07).
        qs = courses_public.staff_membership.annotate(
            PartnerAdmin.objects
            .filter(courses_public.staff_membership.in_role('reviewer'))
            .exclude(role='super').filter(archived_at__isnull=True)   # M1a: an archived row is on no list
            .select_related('reviewer_profile', 'mentor')
            .annotate(**courses_public.staff_gift.gift_annotation()).order_by('name'))
        # The ACTIONABLE read (Pause, gifts) is working staff only, as the page's `pausable` says.
        if not include_revoked:
            qs = staff_permissions.signed_in(qs.filter(is_active=True))
        if org_id is not None:
            qs = qs.filter(owning_organisation_id=org_id)
        return qs

    def _gift_choices(self, admin):
        """The gifts this admin may scope a reviewer to.

        INCLUDES inactive gifts, for the same reason the sponsor accept panel does: a gift is
        created switched off and STAFFED before it opens, so an active-only list would offer
        nothing at exactly the moment somebody needs to put a reviewer on the new gift.
        """
        return [
            {'id': p.id, 'code': p.code, 'name': p.name_en or p.code, 'is_active': p.is_active,
             # multi-gift: a super's pop-over offers only the REVIEWER's organisation's gifts.
             'organisation_id': p.organisation_id}
            for p in AdminProgrammeListView()._programmes_for(admin).order_by('code')
        ]


class AdminReviewerListView(_ReviewersBase):
    """GET admin/reviewers/ — the people who review this organisation's applications.

    Request #10. Staff (`/admin/organisation/staff`) invites and revokes; this is where you look at
    somebody: what they carry, how long cases sit with them, and how their cases ended.
    """

    def get(self, request):
        admin, org_id, err = self._side(request)
        if err:
            return err
        from apps.courses import public as courses_public
        from .. import staff_footprint, staff_photo, staff_tables_admin
        # ⚠ T2 review S1: the footprint rides on THIS query (`annotations`), not on a batched
        # `footprints` like the Admins and Mentors lists. That would be one more query, and this list's
        # budget (`api/v1/admin/reviewers/::GET::*`, 5) is frozen and may not be raised (open question).
        rows = list(self._reviewers(org_id, include_revoked=True)
                    .annotate(**staff_footprint.annotations()))
        work = _reviewer_workloads(rows, organisation_id=org_id)
        # No query unless a super lists an active org admin (sole), or a never-signed-in row is listed (TD-1017).
        sole, invites = courses_public.sole_org_admin_ids(admin, rows), courses_public.invitee_invitations(rows)
        # Common profile S2: the photo — one query and one batch signing call for the page
        # (`staff_photo.team_cards`). M1a (O16, owner): never the phone; the person page has it.
        cards = staff_photo.team_cards(rows)
        # Team tables T2: each row's tables, each table's own keys, and where Remove is accepted.
        seats = staff_tables_admin.row_fields(
            admin, rows, open_counts={i: w['_open_cases'] for i, w in work.items()})
        return Response({
            'reviewers': [_with_footprint(admin, r, {**_reviewer_dict(r, work[r.id]), **seats[r.id],
                                                     'photo_url': cards[r.id]['photo_url']},
                                          work=staff_footprint.from_row(r), sole=sole, invites=invites) for r in rows],
            # The gift choices behind the per-reviewer picker. Sent with the LIST so the screen
            # can offer the change wherever a reviewer is shown, without a second round trip.
            'programmes': self._gift_choices(admin),
        })


class AdminReviewerDetailView(_ReviewersBase):
    """GET admin/reviewers/<pk>/ — one reviewer, whole.

    ⚠ The contact block is a deliberate PII WIDENING and is deliberately PARTIAL. `ReviewerProfile`
    also holds a home address; an org_admin assigning work has no reason to read it, so it is not
    serialised here. Recorded in `docs/scholarship/role-matrix.md`.
    """

    def get(self, request, pk):
        admin, org_id, err = self._side(request)
        if err:
            return err
        # org-fence: `_reviewers` is already narrowed, so a cross-org id 404s rather than resolving.
        # ⚠ 404, never 403 — a 403 would confirm that another tenant's staff member exists.
        # ⚠ `include_revoked`: a closed account's record must still OPEN, or Restore on the list
        # would send somebody to a 404 (2026-09-09).
        from .. import staff_footprint   # one person: the footprint rides on this query (no extra one)
        target = (self._reviewers(org_id, include_revoked=True)
                  .annotate(**staff_footprint.annotations()).filter(pk=pk).first())
        if target is None:
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        work = _reviewer_workloads([target], organisation_id=org_id)[target.id]
        rp = getattr(target, 'reviewer_profile', None)
        from .. import reopen as reopen_service
        from .. import staff_person
        payload = _with_footprint(admin, target, _reviewer_dict(target, work),
                                  work=staff_footprint.from_row(target))
        payload.update({
            # The four outcome bands. They partition the decided cases, so they sum to `completed`
            # — the bar and the figure above it can never disagree.
            'recommended': work['recommended'],
            'declined': work['declined'],
            'rejected_after_review': work['rejected_after_review'],
            'awaiting_qc': work['awaiting_qc'],
            'created_at': target.created_at,
            'qualification': getattr(rp, 'highest_qualification', '') or '',
            'university': getattr(rp, 'university', '') or '',
            'graduation_year': getattr(rp, 'graduation_year', None),
            'field_of_study': getattr(rp, 'field_of_study', '') or '',
            # Review fix M1 (common profile S2): the phone only for someone who can be ASSIGNED cases
            # (the person handing out work must reach them, 2026-08-02) or who shows it to the team.
            'phone': (getattr(rp, 'phone', '') or '') if assigner_sees_phone(target, rp) else '',
            'share_phone_with_students': bool(getattr(rp, 'share_phone_with_students', False)),
            'reopens': [
                {'id': r.id,
                 'application_id': r.application_id,
                 'reason': r.reason,
                 'reopened_by': r.reopened_by,
                 'at': r.closed_at or r.created_at}
                for r in reopen_service.reviewer_reopens(target, organisation_id=org_id)
            ],
            'programmes': self._gift_choices(admin),
            # #39 Sprint 4 (S3 review fix 4): whether `AdminReviewerPauseView` would ACCEPT this
            # person — `set_paused`'s own target rule (`may_pause`: could be handed a case, so in
            # Reviewers and a review target; sprint LABELS review round), so the page offers Pause
            # exactly where the endpoint takes it (a Finance + Review person is pausable; Finance +
            # `see_all` outside Reviewers is not). The CALLER side (super / org_admin) stays the page's.
            'pausable': may_pause(target) and has_signed_in(target),
            # Sprint T3: the ONE person page's header and Profile tab (`staff_person`, all three details).
            'person': staff_person.person(target, rp),
        })
        return Response(payload)


class AdminReviewerPauseView(_ReviewersBase):
    """POST admin/reviewers/<pk>/pause/ {paused: bool} — step somebody back, or bring them back.

    The complement of the reviewer's own switch on their profile. It exists because a volunteer who
    has gone quiet cannot always press it themselves, and because a control with no way back is a
    one-way conversation — un-pause is the same endpoint with `false`.

    ⚠ **NARROWER than reading this surface.** `admin` and `finance` may look at the reviewers list;
    changing who gets work is staff management, which the role matrix gives to super + org_admin
    only. The list gate would have admitted all four, so this re-gates rather than inheriting.
    """

    def post(self, request, pk):
        from apps.courses import public as courses_public
        admin, org_id, err = self._side(request)
        if err:
            return err
        if not courses_public.staff_tables.may_manage_team(admin):   # M3b G1 + TD-965 A2 (who gets work, D4)
            return self._deny_role()
        # org-fence: `_reviewers` is already narrowed, so a cross-org id 404s rather than resolving.
        # ⚠ NO `include_revoked` HERE, deliberately: pausing a closed account is meaningless, so a
        # revoked target 404s exactly as it did before.
        target = self._reviewers(org_id).filter(pk=pk).first()
        if target is None or not courses_public.team_change_reaches(admin, target):   # TD-965 R3: never an org admin / self
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        try:
            set_paused(target, request.data.get('paused'))
        except PauseError as e:
            return Response({'error': e.code, 'code': e.code},
                            status=status.HTTP_400_BAD_REQUEST)
        return Response({'id': target.id,
                         'paused': target.paused_at is not None,
                         'paused_at': target.paused_at})


class AdminReviewerProgrammeView(_ReviewersBase):
    """POST admin/reviewers/<pk>/programme/ {programme_ids: [..]} — which gifts this person covers.

    Multi-gift tagging (owner design, 2026-11-06): ``programme_ids`` is the whole list, and ``[]``
    means EVERY gift (the default: no `ReviewerGift` rows). The one-gift body of before,
    ``{programme_id}`` (absent / NULL = every gift), is still read for a page loaded pre-deploy.

    ⚠ **NOT A READ FENCE; SINCE 2026-11-06 IT BLOCKS ASSIGNMENT** (owner ruling, TD-501):
    `assign_reviewer` refuses `gift_mismatch` for a NEW case outside these gifts. A case the person
    ALREADY holds is not taken away here — that would strand an in-flight review.

    ⚠ **NARROWER THAN READING THIS SURFACE**, like `AdminReviewerPauseView`: super + org_admin only.

    ⚠ **EVERY GIFT IS THE REVIEWER'S OWN ORGANISATION'S** (`staff_gift.resolve_gifts` against the
    TARGET's organisation — so a super, who reads every organisation, cannot tag another one's
    gift either). Any other gift is **404, never 403** — a 403 would confirm it exists.
    """

    def post(self, request, pk):
        from apps.courses import public as courses_public
        admin, org_id, err = self._side(request)
        if err:
            return err
        if not courses_public.staff_tables.may_manage_team(admin):   # M3b G1 + TD-965 A2 (who gets work, D4)
            logger.info('AUDIT reviewer_programme_refused admin=%s by_id=%s code=role_not_allowed', pk, admin.id)
            return self._deny_role()
        # org-fence: `_reviewers` is already narrowed, so a cross-org id 404s rather than resolving. A non-super
        # with NO organisation never gets here: `_side` refuses them (TD-541, closed in S6b).
        target = self._reviewers(org_id).filter(pk=pk).first()
        if target is None or not courses_public.team_change_reaches(admin, target):   # TD-965 R3: never an org admin / self
            return Response({'error': 'not_found'}, status=status.HTTP_404_NOT_FOUND)
        if 'programme_ids' in request.data:
            raw = request.data.get('programme_ids')
        else:
            asked = request.data.get('programme_id')
            raw = [] if asked in (None, '') else [asked]
        gifts, refusal = courses_public.staff_gift.resolve_gifts(raw, target.owning_organisation_id)
        if refusal is not None:
            # TD-543: a refused set-gifts request leaves a line: ids and the refusal code only.
            logger.info('AUDIT reviewer_programme_refused admin=%s by_id=%s code=%s',
                        target.id, admin.id, (getattr(refusal, 'data', None) or {}).get('code', ''))
            return refusal
        old = ','.join(g['code'] for g in courses_public.staff_gift.gifts_payload(target))
        courses_public.staff_gift.set_gifts(target, gifts)
        logger.info('AUDIT reviewer_programme_set admin=%s old=%s new=%s by=%s',
                    target.id, old or '(every gift)',
                    ','.join(g.code for g in gifts) or '(every gift)', admin.email or '')
        return Response({'id': target.id, 'gifts': courses_public.staff_gift.gifts_payload(target)})


class AdminReviewerSystemEmailsView(_ReviewersBase):
    """GET admin/reviewers/system-emails/ — the reviewer emails nobody can edit, rendered in full.

    Owner ruling, 2026-08-02: *"their existence and content are known to the org_admin. If not
    specified, they'll exist in the background without anyone paying attention to them until
    something breaks."* So the Emails tab shows the editable five AND these seven, and the
    difference between the two lists is stated rather than left to be discovered.

    ⚠ **THE BODIES COME FROM THE SENDERS' OWN BUILDERS**, not from a copy of the prose kept here or
    on the front end — see `reviewer_system_emails`. Read-only by construction: there is no PATCH,
    no switch and no template row behind any of it.

    Carries NO organisation data — the same seven strings for every tenant — so the fence has
    nothing to narrow. It is gated to the reviewers-surface audience anyway, because a screen about
    our own volunteers belongs to the people who run them.
    """

    def get(self, request):
        # TD-965 A2: Team -> Emails reads on Team View (`team.view`; was the reviewers side, which also asks
        # `invitations.view`). No organisation data, so no fence to narrow.
        from apps.courses import public as courses_public
        admin = self.get_admin(request)
        if not admin:
            return self._deny()
        if not courses_public.staff_tables.opens_door(admin, 'team_view'):
            return self._deny_role()
        from .. import reviewer_system_emails
        return Response({'emails': reviewer_system_emails.rendered()})


class ReviewerProfileView(_AdminBase):
    """GET/PATCH /api/v1/admin/reviewer-profile/ — a reviewer's OWN credentials +
    contact details (F6). Self-scoped: it only ever reads/writes the calling admin's
    own row (resolved from the JWT via get_admin), so one admin can never see or edit
    another's. The sensitive PII (phone/address) lives in its own table and is exposed by
    no other serializer.

    ⚠ GATED ON THE `review` PERMISSION, NOT THE REVIEWER ROLE (common profile S1, owner
    2026-10-31). An admin given `review` gets the reviewer cards and may save them; a reviewer
    whose `review` was taken away gets 403 here (the row is kept, never deleted). A super holds
    every key, so a super still passes, as it did under the role check. A source user is refused
    by `get_admin` (deny by default).

    ⚠ AND A MENTOR (student maintenance S7a, 2026-10-31): a mentor fills in the same qualification,
    language and address cards, so the role is opted in here (`mentor_methods`) and passes the gate
    (`staff_contact.works_with_students`). A mentor holds no `review`, so `paused` is refused for them
    by `set_paused` (pausing is about NEW cases, which a mentor is never handed)."""
    mentor_methods = ('get', 'patch')

    def _require_review_holder(self, request):
        admin = self.get_admin(request)
        if not admin:
            return None, self._deny()
        # S7d: `works_with_students` also admits a staff member who mentors now (an admin with no
        # `review` fills in the same qualification, language and address cards).
        if not (admin.has_perm('review') or works_with_students(admin)):
            return None, self._deny_role()
        return admin, None

    def _payload(self, profile, admin):
        """The profile, plus the pause state — which lives on `PartnerAdmin`, not here.

        ⚠ `paused` is deliberately NOT a `ReviewerProfile` column. Pause governs assignment, and
        assignment reads `PartnerAdmin`; a second copy on the profile row would be a second truth
        to drift. It rides along on this payload because ONE screen owns "how I take part", and
        splitting it across two calls would be an implementation detail leaking into the UI.
        """
        data = dict(ReviewerProfileSerializer(profile).data)
        data['paused'] = admin.paused_at is not None
        data['paused_at'] = admin.paused_at
        return data

    def get(self, request):
        admin, err = self._require_review_holder(request)
        if err:
            return err
        profile, _ = ReviewerProfile.objects.get_or_create(partner_admin=admin,
                                                           defaults=new_profile_defaults(admin))
        return Response(self._payload(profile, admin))

    def patch(self, request):
        admin, err = self._require_review_holder(request)
        if err:
            return err
        # TD-439 (owner 2026-10-31): the phone and "share with students" are read-only here (the
        # serializer drops them), so no blank-phone refusal: `admin/me/` is their one writer.
        if not admin.has_perm('review') and 'paused' in request.data:
            # S7a: refused BEFORE anything is written — a mentor is never handed cases to pause (S7d:
            # nor a staff mentor without `review`).
            return Response({'error': 'not_reviewable', 'code': 'not_reviewable'},
                            status=status.HTTP_400_BAD_REQUEST)
        profile, _ = ReviewerProfile.objects.get_or_create(partner_admin=admin,
                                                           defaults=new_profile_defaults(admin))
        # Split off `paused` before the serializer sees it — it belongs to a different model, and
        # an unknown key would otherwise be silently ignored, leaving the reviewer pressing a
        # switch that does nothing.
        body = {k: v for k, v in request.data.items() if k not in ('paused', 'paused_at')}
        serializer = ReviewerProfileSerializer(profile, data=body, partial=True)
        serializer.is_valid(raise_exception=True)
        # Common profile S3 / S4 review L4: the names of the fields whose value CHANGED, only.
        fields = sorted(k for k, v in serializer.validated_data.items() if getattr(profile, k) != v)
        serializer.save()
        refusal = None
        if 'paused' in request.data:
            was = PartnerAdmin.objects.filter(pk=admin.pk).values_list('paused_at', flat=True).first()
            try:
                set_paused(admin, request.data.get('paused'))
                now = PartnerAdmin.objects.filter(pk=admin.pk).values_list(
                    'paused_at', flat=True).first()
                fields += ['paused'] if (was is None) != (now is None) else []
            except PauseError as e:
                refusal = Response({'error': e.code, 'code': e.code},
                                   status=status.HTTP_400_BAD_REQUEST)
        if fields:      # what WAS saved, even when the pause was then refused
            staff_activity.record(admin, staff_activity.PROFILE_UPDATED, meta={'fields': fields})
        if refusal is not None:
            return refusal
        return Response(self._payload(profile, admin))
