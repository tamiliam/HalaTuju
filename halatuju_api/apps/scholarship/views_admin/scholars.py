"""The officer's Scholars list, maintenance file and activity log (student maintenance Sprint 2).

Part of the `views_admin` package; every name below is re-exported from `views_admin/__init__.py`.
The reads are shaped in `apps/scholarship/scholars.py`; THIS module is the fence.

⚠ WHO SEES IT — ITS OWN KEY, `scholars` (sprint S1, owner 2026-11-09; `base.scholars_scope`). Until S1
it read by the Applications rule (`_b40_scope`; decisions.md 2026-10-29, superseded):
  * `scholars` (super, org_admin, the admin preset, or a saved set naming it) — every scholar in their
    own organisation (a super: every organisation, narrowed to a gift when they have no organisation
    — TD-334). The Growth, Surveys and Mentoring tabs still ask their own read key too (TD-498);
  * a mentor (a mentor login, or staff mentoring now) — ONLY their current students, read-only (S1b);
  * anyone else — 403: `review`, `qc` and `see_all` (Applications) alone open nothing here.
Across organisations the answer is 404, never 403.
WRITES on a scholar file (accepting or querying a result, letters, activity notes — `_may_write_file`)
are for "Manage scholar files" holders (`scholars.approve`, S4 owner Q3) across their own organisation,
no longer only the assignee, and no longer `qc`; View scholars alone reads; a closed file is read-only
(409 `file_closed`). S5 (owner 3 Dec): the activity note alone also opens to the scholar's mentor NOW, a
plain note only (`base.note_rights`). Placing a hold stays on the cockpit door (`AdminMaintenanceSubstateView`: View
scholars + Payments: Prepare, owner Q-B, `base.may_hold`), as do the sub-state and Close
(`_can_review_app`, shared with Applications — past the award it asks this same write test,
POST-AWARD-CUT 2026-11-17; `_may_write_file` now lives on `_AdminBase`). Nothing here is ever served to a student.
"""
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from apps.courses import public as courses_public

from .. import (activity, activity_people, mentor_desk, mentoring, payments_chain, scholars,
                 scholars_filters, surface_gates)
from ..maintenance_scope import has_file, is_in_maintenance
from ..models import SemesterResult, StudentActivity
from .base import LOOK_UP, _AdminBase, may_hold, note_rights, reads_application, scholars_scope


def _staff_names(emails):
    """``{email (lower): name}`` for the staff who wrote ``emails`` — ONE query (S1 ruling A)."""
    from apps.courses.models import PartnerAdmin
    emails = list({e for e in emails if e})
    if not emails:
        return {}
    return {e.lower(): n or '' for e, n in PartnerAdmin.objects.filter(email__in=emails)
            .values_list('email', 'name')}


def _int(value, default, lo, hi):
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


#: S6e part 1 (owner Q1, 11 Dec 2026): the list keys a MENTOR-ONLY caller is not served — the facts their
#: file does not show them (`scholars.MENTOR_FILE_KEYS`): a hold is a payment fact, the sub-state carries it,
#: the last activity is the Activity tab's. The tiles that count those go too. S6e part 1a-A (owner, 11 Dec
#: 2026, an approved widening; docs/decisions.md): the results-due date (`next_due`) is served again.
MENTOR_ROW_DROP = ('status', 'maintenance_substate', 'is_on_hold', 'pending_review', 'last_activity_at')
MENTOR_SUMMARY_DROP = ('on_hold', 'probation', 'ready_to_close')
#: S6e part 1 review L3: the only `?sort=` keys a MENTOR-ONLY caller may use — the columns they are served
#: (name, CGPA, #id; S6e part 1a-A: results due, year and last met — THEIR OWN meetings, `last_met`). The last
#: activity is not theirs, so neither is its order; anything else falls back to `scholars.DEFAULT_SORT`.
MENTOR_SORTS = ('name', '-name', 'cgpa', '-cgpa', 'id', '-id', 'due', '-due', 'year', '-year', 'met', '-met')
#: The sorts that read the mentoring (`last_met`): only for a role that sees the Mentoring tab.
MENTORING_SORTS = ('met', '-met')
#: The one `?mentoring=` filter a MENTOR-ONLY caller may use (S6e part 1a-A, plan 3a: "a mentor gets Asked
#: for help only"); every other value is ignored for them.
MENTOR_MENTORING = ('asked_for_help',)


def _digits(value):
    """A `?mentor=` / `?intake=` value as an int, or None (anything else is ignored, never an error)."""
    text = (value or '').strip()
    return int(text) if text.isdigit() and len(text) < 10 else None


def _s6e_narrowed(qs, q, *, staff, sees_mentors, lines, overdue):
    """S6e part 1a-A: the Intake, Results (a standing word), Mentor and rhythm filters.
    ⚠ `?mentor=` is for an ADMIN who sees the Mentoring tab only: a mentor-only caller's is IGNORED (their list
    is their own scholars, `_fenced`; it never names another mentor's). The rhythm reads `last_met`, which for a
    mentor-only caller is their OWN meetings (`scholars.annotate`), so it cannot reveal anyone else's dates.
    S6e part 1c: an admin WITHOUT the Mentoring read who mentors may name THEMSELVES (`_own_mentees`): the
    view then passes `sees_mentors` for that narrowed list only (their own current scholars)."""
    intake = _digits(q.get('intake'))
    if intake is not None:
        qs = qs.filter(intake_year=intake)
    word = q.get('standing', '')
    if word in scholars_filters.STANDING_FILTERS:
        qs = scholars_filters.standing_q(qs, word, lines, overdue)
    mentor_id = _digits(q.get('mentor')) if staff and sees_mentors else None
    if mentor_id is not None:
        qs = qs.filter(scholars_filters.mentor_q(mentor_id))
    rhythm = q.get('rhythm', '')
    if sees_mentors and rhythm in scholars_filters.RHYTHM_FILTERS:
        qs = scholars_filters.rhythm_filter(qs, rhythm)
    return qs


class _ScholarsBase(_AdminBase):
    """The fence for every Scholars endpoint. ⚠ A MENTOR LOGIN reaches a view only on the methods it
    lists in `mentor_methods` (`get_admin`): the READ views list `('get',)` (S1-h), the writes nothing."""

    def _scholars_admin(self, request):
        """`(admin, scope, error)` — scope 'all' or 'mentor' (never 'none': 403)."""
        admin = self.get_admin(request)
        if not admin:
            return None, None, self._deny()
        scope = scholars_scope(admin)
        if scope == 'none':
            return None, None, self._deny_role()
        return admin, scope, None

    def _fenced(self, qs, admin, scope):
        qs = self._org_scoped(qs, admin)
        if scope == 'mentor':     # S1-h: ONLY their current students (`mentor_desk.current_assignments`)
            qs = qs.filter(pk__in=list(self._mentees(admin)))
        return qs

    def _mentees(self, admin):
        """``{application id: assignment}`` — the caller's CURRENT scholars (`mentor_desk.current_assignments`,
        the `mentor_of` gate), read ONCE per request (a view instance serves one request); empty, and no read,
        for someone who does not mentor now."""
        if getattr(self, '_mentee_rows', None) is None:
            self._mentee_rows = {a.application_id: a for a in mentor_desk.current_assignments(admin)}
        return self._mentee_rows

    def _mentor_path(self, admin, app_id):
        """S6e part 1c (owner, 12 Dec 2026): the caller's CURRENT assignment on ``app_id`` — IN EITHER SCOPE —
        or None. A `scholars` holder who mentors this scholar now gets, for THIS scholar only, what a mentor-
        scope seat gets (the Mentoring tab's read, the Growth tab and its review, logging a meeting) where their
        keys give less; it never narrows a key's answer and never reaches another scholar or an ended mentee."""
        return self._mentees(admin).get(app_id)

    @staticmethod
    def _as_mentor(admin):
        """True when this viewer reads the file AS A MENTOR (S1-h): no `scholars` key, mentoring now.
        Read-only, and the tabs' own read keys (TD-498) are not asked of them: the owner gave a mentor
        every tab of their own current student's file."""
        return scholars_scope(admin) == 'mentor'

    def _file_for(self, request, pk, *, mentor_may_write=False, mentor_hidden=False):
        """`(app, admin, error)`: the application IFF it has a file AND this admin may read it.
        Cross-org, unknown and no-file are all 404 — the same answer, so none confirms a record.
        ``mentor_may_write`` (S5): ONLY the activity POST passes it — a caller in the mentor scope then
        passes on to `note_rights` instead of the 403; the 404 for a non-student is untouched. The
        assignment found is kept for `_note_rights`, so the file asks the mentoring once.
        ``mentor_hidden`` (S6e part 1, owner Q1 11 Dec): a door a mentor never reaches (Money, Contract,
        Letters, Activity; the owner kept Results open, 11 Dec) — the mentor scope gets the SAME 404 as a scholar
        who is not theirs, before any lookup. Admins (the `scholars` key, mentoring or not) are unchanged."""
        self._mentor_assignment = LOOK_UP
        admin, scope, err = self._scholars_admin(request)
        if err:
            return None, None, err
        if scope == 'mentor' and mentor_hidden:
            return None, None, Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        if scope == 'mentor':
            # S1-h: another mentor's student, an ended assignment, another organisation's file, their
            # own application and an unknown id are ONE 404; then every write on their student is 403
            # (S5: but the activity note, which `note_rights` judges).
            self._mentor_assignment = self._mentor_path(admin, pk)
            if self._mentor_assignment is None:
                return None, None, Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
            if request.method not in SAFE_METHODS and not mentor_may_write:
                return None, None, self._deny_role()
        app = self._get_application(pk)
        if app is None or not has_file(app) or not self._org_allows(admin, app):
            return None, None, Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        return app, admin, None

    def _note_rights(self, admin, app):
        """`base.note_rights` for this request, reusing the assignment `_file_for` found (a mentor)."""
        return note_rights(admin, app, assignment=getattr(self, '_mentor_assignment', LOOK_UP))


class AdminScholarListView(_ScholarsBase):
    """GET admin/scholarship/scholars/ — `?programme=` `?closed=1` `?substate=` `?on_hold=1`
    `?search=` `?sort=` `?page=` `?page_size=` `?mentoring=no_mentor|asked_for_help` (S7b)
    `|mentor_concerned` (S7c). S6e part 1a-A: `?intake=<year>`, `?standing=<standing word>` (besides
    `below_minimum` / `results_overdue`), `?mentor=<mentor id>` (admins only), `?rhythm=meeting_due|first_meeting
    |not_met`; sorts `year`, `met` (and `due` for a mentor too).
    Returns `{summary, count, page, page_size, results}`.
    `summary` counts the scoped in-maintenance population (closed or not, it is what the tiles say).
    A mentor (S1-h) lists only their current students."""
    mentor_methods = ('get',)

    def get(self, request):
        admin, scope, err = self._scholars_admin(request)
        if err:
            return err
        programme, err = self._gift_narrowing(request, admin)
        err = err or self._gift_required_for_orgless_super(admin, programme)
        if err:
            return err
        q = request.query_params

        def scoped(closed):
            qs = self._fenced(scholars.base_queryset(closed=closed), admin, scope)
            if programme is None:
                return qs
            # ⚠ THE APPLICATIONS GIFT RULE (views_admin/applications.py): reach through the cohort
            # too. `programme` is denormalised at first save and SET ONCE, so a round moved to
            # another gift leaves its scholars on the OLD one; the column alone would hide them.
            return qs.filter(Q(programme=programme) | Q(cohort__programme=programme))

        closed = q.get('closed') == '1'
        lines = scholars.custom_lines()             # ONE read: every organisation's minimum + grace
        below, overdue = scholars.below_minimum_q(lines), scholars.overdue_q(lines)
        wanted = q.get('standing')
        # S7b: the mentor column, the two Mentoring pills and their counts are for the roles that
        # see the Mentoring tab (`mentoring.may_read_mentoring`, TD-498: a read); for the rest the keys are absent.
        reads_tab = scope == 'mentor' or mentoring.may_read_mentoring(admin)
        # S6e part 1c: the mentor path in the `scholars` scope — an admin without the tab's read who names
        # THEMSELVES (`?mentor=`, My pending's card) gets a mentor's list of their own current scholars.
        own = not reads_tab and self._own_mentees(admin, q)
        sees_mentors = reads_tab or own
        staff = scope != 'mentor'                   # a mentor's "last activity" skips Staff-only rows
        # S6e part 1 review L2: a mentor's "Mentor concerned" (row, tile, filter) counts only the concerns
        # THEY logged — the Mentoring tab's own rule — never a previous mentor's.
        concern_of = admin.mentor_id if (own or not staff) else None
        # S6e part 1a-A: a mentor's Mentoring filter is "Asked for help" only (plan 3a).
        wanted_mentoring = q.get('mentoring', '')
        if (own or not staff) and wanted_mentoring not in MENTOR_MENTORING:
            wanted_mentoring = ''
        qs = scholars.filter_rows(scholars.annotate(scoped(closed), with_internal=staff,
                                                    concern_mentor_id=concern_of),
                                  # S6e part 1: a mentor is never served the sub-state or a hold, so
                                  # they cannot filter by them either (`MENTOR_ROW_DROP`).
                                  substate=q.get('substate', '') if staff else '',
                                  on_hold=staff and q.get('on_hold') == '1',
                                  search=courses_public.people_search_term(request, 'search'),  # TD-421
                                  below=below if wanted == 'below_minimum' else None,
                                  overdue=overdue if wanted == 'results_overdue' else None,
                                  mentoring=wanted_mentoring if sees_mentors else '',
                                  with_ic=staff)    # review M2: a mentor's search never reads the IC
        qs = _s6e_narrowed(qs, q, staff=staff, sees_mentors=sees_mentors, lines=lines, overdue=overdue)
        if own:                 # exactly their CURRENT scholars, as a mentor-scope list (`_fenced`)
            qs = qs.filter(pk__in=list(self._mentees(admin)))
        sort = q.get('sort') or scholars.DEFAULT_SORT
        if (not staff and sort not in MENTOR_SORTS) or (not sees_mentors and sort in MENTORING_SORTS):
            sort = scholars.DEFAULT_SORT            # review L3; the last met is the Mentoring tab's
        qs = qs.order_by(*scholars.SORTS.get(sort, scholars.SORTS['name']))
        count = qs.count()
        size = _int(q.get('page_size'), 25, 1, scholars.MAX_PAGE_SIZE)
        page = _int(q.get('page'), 1, 1, max(1, -(-count // size)))
        page_rows = list(qs[(page - 1) * size:page * size])
        # S6e part 1c: `intakes`, the years this caller may filter by, ride on the tiles' one query.
        summary, intakes = scholars.summary_with_intakes(scholars.annotate(
            scoped(None), with_internal=staff, concern_mentor_id=concern_of), below, overdue)
        results = scholars.rows(page_rows)
        if not reads_tab:       # the tiles count the whole list: never for the mentor path (`own`)
            summary = {k: v for k, v in summary.items() if k not in scholars.MENTORING_KEYS}
        if not sees_mentors:
            results = [{k: v for k, v in r.items() if k not in scholars.MENTORING_ROW_KEYS} for r in results]
        if not staff:
            # S6e part 1 (owner Q1): the mentor's rows lose what their file does not show (hold, sub-state,
            # status, a result awaiting review, the last activity; S6e 1a-A serves the due date again) and gain
            # the scholar's phone for the row's Call button, exactly as My students serves it (`mentor_desk.contact_of`).
            # Every row here is their current scholar (`_fenced`), so the row's Log a meeting needs no flag.
            phones = {a.pk: mentor_desk.contact_of(a)['phone'] for a in page_rows}
            summary = {k: v for k, v in summary.items() if k not in MENTOR_SUMMARY_DROP}
            results = [{**{k: v for k, v in r.items() if k not in MENTOR_ROW_DROP}, 'phone': phones[r['id']]}
                       for r in results]
        # S6e part 1c (d): the scope the list was served in, the rows this caller mentors NOW among the page, and
        # whether the SEAT mentors anyone now (review: not just on this page or filter; the one cached read).
        mine = [a.pk for a in page_rows if not staff or a.pk in self._mentees(admin)]
        return Response({'summary': summary, 'count': count, 'page': page, 'page_size': size,
                         'results': results, 'scope': scope, 'intakes': intakes,
                         'acts_as_mentor': bool(self._mentees(admin)), 'mentee_ids': mine})

    def _own_mentees(self, admin, q):
        """True when `?mentor=` names the caller's OWN mentor record and they mentor now (`mentor_of`)."""
        wanted = _digits(q.get('mentor'))
        return wanted is not None and wanted == admin.mentor_id and mentor_desk.mentor_of(admin) is not None


class AdminScholarFileView(_ScholarsBase):
    """GET admin/scholarship/scholars/<pk>/ — the file header + Overview cards. A mentor (S1-h) reads it
    with every control off: the file is read-only to them, and `mentor_view` says so (the screen draws
    every tab and no write from it, rather than working the scope out for itself)."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._file_for(request, pk)
        if err:
            return err
        as_mentor = self._as_mentor(admin)
        # S6e part 1c: this scholar's CURRENT mentor, in either scope (never an ended one, never another's).
        mentors = as_mentor or self._mentor_path(admin, app.pk) is not None
        reads_tab = not as_mentor and mentoring.may_read_mentoring(admin)
        if as_mentor:
            # S6e part 1 (owner Q1): an allowlist — Overview's contact, latest result and help asked, the
            # mentor card; never money, contract, letters or the activity (`scholars.MENTOR_FILE_KEYS`).
            body = {**scholars.mentor_file_payload(app, admin.mentor_id), **mentor_desk.contact_of(app)}
        else:
            body = scholars.file_payload(app)
            # S6e part 1c (g): the phone and email ONLY to whoever reads them today — the scholar's current
            # mentor (My students, `contact_of`) or the Applications read of this case (the case detail's
            # contact, `reads_application`). The `scholars` key alone does not add them.
            if mentors or reads_application(admin, app):
                body.update(mentor_desk.contact_of(app))
        if not (mentors or reads_tab):      # S7b: the Mentoring tab's readers' only (S6e 1c: and the mentor's)
            body = {k: v for k, v in body.items() if k not in ('mentor', 'asked_for_help')}
        # S6e part 1c (g): the intake for all; the next meeting due and the concern chip for the tab's readers
        # (the list's admin rule) or the mentor (their own meetings and concerns only, the mentor list's rule).
        body.update(scholars_filters.file_rhythm(app, mentor_id=None if reads_tab else admin.mentor_id,
                                                 mentoring=mentors or reads_tab))
        notes = self._note_rights(admin, app)       # S5: the activity POST's own rule, a mentor's too
        # S6e 1c round 2 (M1): the ONE answer to "is this seat the scholar's CURRENT mentor?" (the list's
        # `mentee_ids` meaning), so the web draws the mentor's controls from it and never guesses.
        body['is_your_mentee'] = mentors
        if as_mentor:
            # S6e part 1 review L1: every offer off, no close refusal, and no money read to work one out;
            # only the activity note, which a mentor still adds (S5), is served as its door.
            return Response({**body, 'mentor_view': True,
                             'controls': scholars.mentor_controls(app, can_write_activity=bool(notes.kinds))})
        can_write = self._can_review_app(admin, app)
        return Response({**body, 'mentor_view': False, 'controls': scholars.controls(
            app, can_write=can_write,
            can_close=can_write and surface_gates.may_manage_applications(admin),   # TD-921: the close door
            can_hold=may_hold(admin, app),                       # S4: the offer equals the door
            can_review_results=self._may_write_file(admin, app),
            can_write_activity=bool(notes.kinds), can_mark_staff_only=notes.may_mark_staff_only)})


class AdminScholarResultsView(_ScholarsBase):
    """GET admin/scholarship/scholars/<pk>/results/ — every result, newest first, each with its
    review and its slip (signed URL). S4a."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._file_for(request, pk)
        if err:
            return err
        from .. import results_review
        rows = list(results_review.results_for_file(app))
        # S1 ruling A: a mentor sees the reviewer's NAME, never the address (one query).
        names = _staff_names([r.reviewed_by for r in rows]) if self._as_mentor(admin) else None
        return Response({'results': [scholars.result_dict(r, names=names) for r in rows]})


class AdminScholarMoneyView(_ScholarsBase):
    """GET admin/scholarship/scholars/<pk>/money/ — the file's Money tab (S5a): award, paid,
    remaining and her last releases by the Payments rules (`scholar_money`), all as strings, plus
    her spending this term by category ONLY for a viewer holding the `spending` permission (the
    key is absent otherwise). Read-only, so a closed file reads the same. S6e part 1a-E (owner ruling 1,
    12 Dec 2026): every tranche for a View-scholars reader; its payment run and reference only with
    the payment runs read (`payments_chain.may_read`)."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        from .. import scholar_money
        return Response(scholar_money.money_payload(app, may_see_spending=surface_gates.may_read_spending(admin),
                                                    may_see_runs=payments_chain.may_read(admin)))


class AdminScholarContractView(_ScholarsBase):
    """GET admin/scholarship/scholars/<pk>/contract/ — the file's Contract tab (S5a): the platform-
    signed (countersigned) agreement — dates, parties without IC numbers — or `{exists: false}`.
    `?link=1` also mints a 300-second signed PDF link; the tab asks only when someone opens the PDF.
    Not gated on the signing feature flag. Read-only."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, _admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        from .. import scholar_money
        return Response(scholar_money.contract_payload(
            app, with_link=request.query_params.get('link') == '1'))


class AdminScholarResultReviewView(_ScholarsBase):
    """POST admin/scholarship/scholars/<pk>/results/<result_id>/review/ {decision: accepted|queried,
    note} — accept or query a result (a query needs a note the student sees). S4a.

    ⚠ WHO: reviewing a result decides what counts for standing and for every sponsor reader, so it
    is a WRITE on the file — `_may_write_file` (S1-d: a `scholars` holder of the file's organisation;
    until S1 `_can_review_app`: super, qc holders or the assignee). 409 `file_closed` on a closed file."""

    def post(self, request, pk, result_id):
        app, admin, err = self._file_for(request, pk)
        if err:
            return err
        if not self._may_write_file(admin, app):
            return self._deny_role()
        if not is_in_maintenance(app):
            return Response({'error': 'file_closed', 'code': 'file_closed'},
                            status=status.HTTP_409_CONFLICT)
        result = SemesterResult.objects.filter(pk=result_id, application=app).first()
        if result is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        from .. import results_review
        data = request.data if isinstance(request.data, dict) else {}
        note = data.get('note')
        try:
            results_review.review(result, decision=data.get('decision'),
                                  note=note if isinstance(note, str) else '',
                                  by_email=admin.email or '')
        except results_review.ResultsError as e:
            # `slip_required` is a state of the RESULT (no slip yet), not a bad request — 409.
            code = status.HTTP_409_CONFLICT if e.code == 'slip_required' else status.HTTP_400_BAD_REQUEST
            return Response({'error': e.code, 'code': e.code}, status=code)
        result.refresh_from_db()
        return Response(scholars.result_dict(result))


class AdminScholarActivityView(_ScholarsBase):
    """GET/POST admin/scholarship/scholars/<pk>/activity/.

    GET — the timeline, newest first, `?page=` `?page_size=` (≤ 100) `?show=all|notes|system`
    (sprint P1: filtered ON THE SERVER, so "Show older" pages the filter): `{count, page, page_size,
    counts: {all, notes, system}, results}`; `?counts=0` leaves `counts` out (the side panel). Each
    row carries `actor` (`activity_people`); `actor_email` only for an unknown writer.
    POST `{kind: note|call|meeting|email, body, internal}` — a manual entry by this caller, as
    `base.note_rights` allows (S5, owner 3 Dec). 403 when it allows nothing; 409 `file_closed` on a
    closed file — closed is READ-ONLY (owner ruling 2026-10-29), for staff as for the student; 400
    `{code}` on bad_kind (a kind outside the caller's) / staff_only_not_allowed (a literal
    `internal: true` without the "Staff only" right is refused; any other value is not treated as Staff only) / empty_body / too_long.

    A mentor-scope seat does not read the log (S6e part 1, owner Q1: `mentor_hidden`, the one 404).
    S5: the mentor of this scholar NOW (a mentor login, or staff mentoring them — a View scholars holder
    too, Q5) adds a plain note, never "Staff only" (`mentor_desk.add_own_note`, re-checked under the
    lock: an End that commits first refuses it with 404). The ONLY scholar view with a mentor write."""
    mentor_methods = ('get', 'post')

    def get(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        # S6e part 1c: a mentor-scope seat never gets here (`mentor_hidden`), so no mentor reading of the log.
        qs = StudentActivity.objects.filter(application=app).order_by('-created_at', '-id')
        may_mentoring = mentoring.may_read_mentoring(admin)     # TD-498 (A1.10a): a read
        if not may_mentoring:
            # S7b review fix 2: the mentoring lines name the mentor; a role outside the Mentoring
            # tab (a reviewer, QC) never receives them — under EVERY filter, the counts included.
            qs = qs.exclude(event__in=mentoring.EVENTS)
        show = request.query_params.get('show') or activity_people.SHOW_ALL
        if show not in (activity_people.SHOW_NOTES, activity_people.SHOW_SYSTEM):
            show = activity_people.SHOW_ALL
        # `?counts=0` (the side panel, which has no filter): the plain count of the rows shown instead
        # of the grouped per-filter count, and no `counts` in the reply.
        want_counts = request.query_params.get('counts') != '0'
        counts = activity_people.counts(qs) if want_counts else None
        qs = activity_people.filtered(qs, show)
        count = counts[show] if want_counts else qs.count()
        size = _int(request.query_params.get('page_size'), 50, 1, scholars.MAX_PAGE_SIZE)
        page = _int(request.query_params.get('page'), 1, 1, max(1, -(-count // size)))
        rows = list(qs[(page - 1) * size:page * size])
        actors = activity_people.Actors(rows, app, may_see_mentors=may_mentoring)
        runs = payments_chain.may_read(admin)       # S6e owner ruling 1: the run's name, as the Money door
        body = {'count': count, 'page': page, 'page_size': size,
                'results': [scholars.activity_dict(r, actors, may_see_runs=runs)
                            for r in rows]}
        if want_counts:
            body['counts'] = counts
        return Response(body)

    def post(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_may_write=True)
        if err:
            return err
        rights = self._note_rights(admin, app)        # S5: THE ONE RULE (S1-d / S4: Manage scholar files)
        if not rights.kinds:
            return self._deny_role()
        if not is_in_maintenance(app):
            return Response({'error': 'file_closed', 'code': 'file_closed'},
                            status=status.HTTP_409_CONFLICT)
        data = request.data if isinstance(request.data, dict) else {}
        kind, body, internal = data.get('kind'), data.get('body'), data.get('internal') is True
        body = body if isinstance(body, str) else ''
        if kind not in rights.kinds:        # Manage: every manual kind, as `add_entry` asks; a mentor: `note`
            return Response({'error': 'bad_kind', 'code': 'bad_kind'}, status=status.HTTP_400_BAD_REQUEST)
        if internal and not rights.may_mark_staff_only:
            return Response({'error': 'staff_only_not_allowed', 'code': 'staff_only_not_allowed'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            if rights.assignment is not None:     # the mentor path: re-checked under the lock (S5)
                row = mentor_desk.add_own_note(admin, app, rights.assignment, body)
            else:
                row = activity.add_entry(app, kind, body, actor_email=admin.email or '', internal=internal)
        except mentoring.MentoringError:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        except activity.ActivityError as e:
            return Response({'error': e.code, 'code': e.code}, status=status.HTTP_400_BAD_REQUEST)
        # S5 reply fix: the GET's own two answers, so a mentor's note comes back with their name.
        as_mentor = self._as_mentor(admin)
        actors = activity_people.Actors([row], app,
                                        may_see_mentors=as_mentor or mentoring.may_read_mentoring(admin))
        return Response(scholars.activity_dict(row, actors, names_only=as_mentor,
                                               may_see_runs=payments_chain.may_read(admin)),
                        status=status.HTTP_201_CREATED)
