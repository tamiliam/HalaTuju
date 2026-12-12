"""Code health H18 — HOW MANY DATABASE QUERIES IT COSTS TO OPEN ONE APPLICANT.

**Why this file exists.** The owner's ruling that started this arc was *"bugs **or
inefficiencies**"*. Slowness creeps in exactly the way bugs do — one reasonable change at a time,
with nothing counting. Every other standard in this repository counts something about the SOURCE;
this one counts something about a REQUEST, which is the only way to see an N+1 at all.

**THE READING, TAKEN 2026-09-20, AND IT IS NOT A HAPPY ONE.** Opening one applicant on the
officer cockpit costs **315 queries** before the applicant has uploaded a single document, and
**385** with three. Roughly **twenty more queries per document**, so a real case with a dozen is
well past six hundred. The bulk of it is one query — ``SELECT … FROM applicant_documents WHERE
application_id = …`` — issued **265 times in the bare case**, from `_latest_doc` helpers deep
inside `verdict_engine`, `income_engine` and `anomaly_engine`, each of which builds a fresh
queryset every time it is asked a question. The verdict engine itself runs more than once per
request (`get_anomalies`, `get_interview_agenda` and `submission_review` each reach it).

**⚠ THIS FILE DOES NOT FIX THAT, ON PURPOSE.** H18's brief allowed a fix only if it were a
one-line `select_related`/`prefetch_related` that changed no behaviour and no response bytes. It
is not: `prefetch_related('documents')` on the view's queryset would be ignored by every one of
those `.filter(...)` calls, because a filtered queryset does not use a prefetched cache. The real
fix is a per-request document cache threaded through the engines — a behaviour-shaped change with
its own risk, its own sprint and its own tests. See TD-282.

**What a budget buys in the meantime.** It stops the number growing while nobody is looking, and
it makes the eventual fix VISIBLE: when the cache lands, these tests fail with "LOWER it to 41",
which is the ratchet catching up with an improvement rather than a number nobody re-measured.

**WHERE THE NUMBERS LIVE.** `halatuju_api/code-standards.json`, in the `query_budgets` ledger of
both `baseline` (frozen) and `budget` (live, and only ever lower). `test_code_standards.py` owns
the RATCHET ARITHMETIC for that ledger — budget may not exceed baseline, the ledger may not gain
a member, a declared `_moved` may relabel a key and buy nothing. This file owns the READING,
because the reading needs a database and `test_code_standards.py` is a `SimpleTestCase`. Neither
half is enough alone and both run in the deploy gate.

**⚠ THE KEY IS A ROUTE PATTERN, NOT A FILE PATH** — `api/v1/admin/…/<int:pk>/::GET::<fixture>`.
That is TD-272's problem in a new dress: rename the route and the entry orphans. `query_budgets`
is therefore a full member of `_moved` (a rename is DECLARED and relabels the frozen entry), but
it is deliberately NOT in `PATH_KEYED_LEDGERS`, because "is `to` a real file?" is the wrong
question for a URL. The right question — "does this pattern still resolve?" — is asked below,
where Django's resolver is available.

**⚠ WHAT THE NUMBER CANNOT SEE.** It is one fixture, on SQLite, through the test client:
  * **the fixture is the floor, not a typical case.** The factory builds no documents, no
    `FundingNeed` and no quiz signals; a live applicant has all three and costs more. That is why
    a SECOND budget is recorded with three documents — the gap between the two IS the N+1, and a
    change that makes documents cheaper or dearer moves it.
  * **it counts queries, not time.** 315 fast queries on one connection is not 315 round trips to
    Cloud SQL, and the production cost is dominated by latency this test cannot measure.
  * **`_fetch_auth_data` (serializers_admin, the profile's Supabase `auth.users` row) is a
    Postgres-only statement.** It raises on SQLite and is swallowed, so it is counted here but its
    result is not what production gets. One query either way.
"""
import json
import os

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import resolve

from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import (
    TEST_JWT_SECRET, authed_client, make_admin, make_application, make_cohort,
    make_org, make_programme, make_shortlistable_student, make_source, make_working_admin,
)
from apps.scholarship.tests.test_income_whose_str_vouches import WhoseStrBase
from apps.scholarship.tests.test_assign_query_budget import ASSIGN_BUDGETS

#: `…/halatuju_api`. Four levels up from `apps/scholarship/tests/this_file.py`. Derived, never
#: hard-coded — `test_code_standards.py` does the same, for the same reason: a file that changes
#: depth must fail loudly rather than read the wrong JSON.
API_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
BUDGET_PATH = os.path.join(API_ROOT, 'code-standards.json')

#: The Django ROUTE PATTERN, exactly as `resolve()` reports it, and the key stem in the ledger.
APPLICANT_DETAIL_ROUTE = 'api/v1/admin/scholarship/applications/<int:pk>/'
#: One key per (route, method, fixture). The fixture is part of the key because the answer depends
#: on it, and a budget whose fixture is unnamed is a number nobody can reproduce.
BARE = f'{APPLICANT_DETAIL_ROUTE}::GET::no-documents'
WITH_DOCS = f'{APPLICANT_DETAIL_ROUTE}::GET::three-documents'

#: The three documents the second fixture carries — one identity, one academic, one income. Named
#: rather than counted: doc TYPE decides which engine branches run, so "three documents" is only
#: reproducible if it says WHICH three.
THREE_DOCUMENTS = ('ic', 'results_slip', 'str')

#: How far a budget may sit ABOVE the reading before the ratchet demands it be lowered. ZERO, on
#: purpose, and this is stricter than `COUNT_SLACK` in `test_code_standards.py`. A source count
#: drifts with ordinary editing; this number is deterministic — the same fixture through the same
#: endpoint issues the same statements every run — so any slack at all is just room for a
#: regression to hide in after an unrelated improvement.
SHRINK_SLACK = 0


def _budgets():
    with open(BUDGET_PATH, encoding='utf-8') as fh:
        return json.load(fh)['budget']['query_budgets']


def _record():
    """EVERY query budget this file reads — the live `budget.query_budgets` (the two H18 froze)
    plus the post-freeze budgets ADMITTED by a dated record in `_admitted` (TD-286, 2026-10-04).
    This file holds no numbers of its own: each dict below is looked up here by its key."""
    with open(BUDGET_PATH, encoding='utf-8') as fh:
        data = json.load(fh)
    record = dict(data['budget']['query_budgets'])
    record.update({r['key']: r['value'] for r in data.get('_admitted', [])
                   if isinstance(r, dict) and r.get('ledger') == 'query_budgets'})
    return record


RECORD = _record()

#: The message every tightness failure below ends with.
LOWER_IT = ('Lower that budget in halatuju_api/code-standards.json — the value of its "_admitted" '
            'record (TD-286) — exactly as each line says. It may go DOWN, never up.')


def _from_record(stem, names):
    """`{name: budget}` for the keys `<stem>::<name>`. A key the record lacks reads None, and
    `TestEveryBudgetThisFileReadsIsInTheRecord` names it — rather than a bare KeyError at import."""
    return {name: RECORD.get(f'{stem}::{name}') for name in names}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheOfficerApplicantViewQueryBudget(TestCase):
    """One officer, one applicant, one GET — counted."""

    @classmethod
    def setUpTestData(cls):
        cls.budgets = _budgets()

    def _case(self, documents=(), with_source=False, as_reviewer=False):
        """An applicant an officer would actually be reading: an org, its gift, a cohort under it,
        a student the real engine shortlists, and the case at `interviewing` — the stage the
        cockpit is open on. The officer is an `org_admin` fenced to that organisation.
        `with_source`: her application named one of the organisation's sources (sources Sprint C).
        `as_reviewer`: the officer is instead the case's ASSIGNED reviewer (TD-NEW-grant-button-closed-case,
        review round 1: `may_reopen` short-circuits `may_call_grant_uploads` for an org_admin, so only the
        assignee walks the reviewer arm of the served `can_grant_uploads`)."""
        org = make_org()
        cohort = make_cohort(programme=make_programme(organisation=org), owning_organisation=org)
        if with_source:
            make_source(org, 'qb-src')
        reviewer = make_admin('reviewer', owning_org=org) if as_reviewer else None
        app = make_application('interviewing', cohort=cohort, reviewer=reviewer,
                               student=make_shortlistable_student(
                                   referral_source='qb-src' if with_source else None))
        assert (app.source_id is not None) == with_source
        for i, doc_type in enumerate(documents):
            ApplicantDocument.objects.create(
                application=app, doc_type=doc_type,
                storage_path=f'test/{app.id}/{doc_type}-{i}.pdf',
                original_filename=f'test-{doc_type}.pdf')
        client = authed_client(reviewer or make_admin('org_admin', owning_org=org))
        return client, f'/api/v1/admin/scholarship/applications/{app.id}/'

    def _queries_to_open(self, documents=(), with_source=False, as_reviewer=False):
        client, url = self._case(documents, with_source, as_reviewer)
        # One warm-up request first. Django's test client and the auth layer each read a row the
        # FIRST time they are used in a test, and counting those would make the budget depend on
        # what ran before it rather than on what this endpoint does.
        self.assertEqual(client.get(url).status_code, 200)
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        return len(captured.captured_queries)

    # ── the reading ────────────────────────────────────────────────────────────────────────
    def test_opening_a_bare_applicant_stays_inside_its_budget(self):
        now, limit = self._queries_to_open(), self.budgets[BARE]
        self.assertLessEqual(
            now, limit,
            f'Opening one applicant now costs {now} database queries; the budget is {limit}. '
            f'Something you changed asks the database more often than it used to. ⚠ DO NOT RAISE '
            f'THE BUDGET — it may only go down (and `test_code_standards.py` refuses to let it go '
            f'up). Find the extra read: the usual cause is a helper that builds a fresh queryset '
            f'inside a loop or inside a function the serializer calls once per field.')

    def test_the_assigned_reviewer_opens_a_bare_applicant_inside_the_same_budget(self):
        """TD-NEW-grant-button-closed-case, review round 1: the reviewer arm of `can_grant_uploads` (assignee,
        `review`, own organisation, case stage) is held to the BARE budget; never a new or higher one."""
        now, limit = self._queries_to_open(as_reviewer=True), self.budgets[BARE]
        self.assertLessEqual(now, limit, f'The assigned reviewer opening one applicant costs {now} queries; the '
                                         f'budget is {limit}. ⚠ DO NOT RAISE IT: find the extra read.')

    def test_an_applicant_with_a_source_costs_what_a_bare_one_does(self):
        """Sources Sprint C: the cockpit serves the application's `source` (and the old
        `referred_by_org` key) — a join in `_get_application`, never a query of its own. Held to
        the BARE budget, not a new one."""
        self.assertEqual(self._queries_to_open(with_source=True), self._queries_to_open())

    def test_three_documents_stay_inside_their_budget(self):
        now, limit = self._queries_to_open(THREE_DOCUMENTS), self.budgets[WITH_DOCS]
        self.assertLessEqual(
            now, limit,
            f'Opening one applicant WITH {len(THREE_DOCUMENTS)} documents now costs {now} '
            f'queries; the budget is {limit}. This pair of budgets exists to separate a fixed '
            f'cost from a PER-DOCUMENT one: if this fails while the bare reading holds, the new '
            f'work is inside the per-document N+1 and every real applicant pays for it several '
            f'times over.')

    # ── the ratchet, in the direction people forget ────────────────────────────────────────
    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        """TIGHTNESS. When the N+1 is fixed these fail, saying by how much — which is the whole
        point. A budget left loose above reality silently re-permits what was just removed."""
        loose = []
        for key, measured in ((BARE, self._queries_to_open()),
                              (WITH_DOCS, self._queries_to_open(THREE_DOCUMENTS))):
            limit = self.budgets[key]
            if limit > measured + SHRINK_SLACK:
                loose.append(f'query_budgets["{key}"]: budget {limit}, code {measured} — '
                             f'LOWER it to {measured}')
        self.assertEqual(
            loose, [],
            'A query budget sits above what the endpoint now costs. Edit "budget" in '
            'halatuju_api/code-standards.json exactly as each line says — this is the ratchet '
            'catching up with your improvement, and leaving it loose gives the next change room '
            'to put the queries back.\n' + '\n'.join(loose))

    # ── the floor ──────────────────────────────────────────────────────────────────────────
    def test_the_budgeted_keys_name_a_route_that_still_resolves(self):
        """The analogue of "a declared move must land on a file that EXISTS" (TD-272). A ledger
        keyed on a route pattern describes nothing the day the route is renamed, and would then
        pass for ever while watching a URL that no longer exists."""
        for key in (BARE, WITH_DOCS):
            route = key.split('::')[0]
            with self.subTest(key=key):
                self.assertEqual(
                    resolve('/' + route.replace('<int:pk>', '1')).route, route,
                    f'"{key}" names the route "{route}", which no longer resolves to itself. '
                    f'Either the route was renamed — DECLARE THE MOVE in the "_moved" array of '
                    f'code-standards.json, which relabels the frozen entry and grants exactly the '
                    f'room it had — or the endpoint is gone and the entry must be removed.')

    def test_the_ledger_holds_the_keys_this_file_measures(self):
        """Without this, deleting a key from `budget` would delete the standard, not the debt:
        `self.budgets[BARE]` would raise a bare KeyError that reads like a broken test."""
        missing = [k for k in (BARE, WITH_DOCS) if k not in self.budgets]
        self.assertEqual(
            missing, [],
            'halatuju_api/code-standards.json has lost a "query_budgets" entry this test '
            'measures. The ledger may only SHRINK when the endpoint it names is gone — removing a '
            'line to silence a failure removes the only thing counting these queries.\n'
            + '\n'.join(missing))


#: The STUDENT's own application read, `GET /api/v1/scholarship/applications/`.
#:
#: Dated: until TD-286 (2026-10-04) this budget and the five below were CONSTANTS in this file,
#: because `query_budgets` is a frozen H4-era ledger and a new key would have meant re-pinning
#: `BASELINE_SHA256`. They are now dated `_admitted` records in `code-standards.json`, read through
#: `RECORD`; the frozen `baseline` was not touched.
STUDENT_READ_ROUTE = 'api/v1/scholarship/applications/'
#: Measured 2026-09-21, after the audit narrowed `income_shown` to the members the web asks about.
#: Before that it was 22 / 25 / 29 — all five of `_MEMBER_ORDER` on every read, at three queries
#: each, on the very call that feeds the student's Documents tab.
STUDENT_READ_BUDGETS = _from_record(f'{STUDENT_READ_ROUTE}::GET', (
    'str-route-no-working-members', 'salary-route-one-member', 'salary-route-two-members'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheStudentApplicationReadQueryBudget(TestCase):
    """One student, her own application, one GET — counted at three household shapes.

    **Why three shapes and not one.** The cost of this endpoint is dominated by work done PER
    DECLARED EARNER, so a single fixture would pin a number without pinning the slope. The three
    below are the shapes production actually holds: an STR-route family who ticked no working
    member, a salary-route family with one, and one with two. A change that re-broadens the
    per-earner work fails the second and third while the first holds — which is the reading that
    says WHERE it went.

    ⚠ THE LIST ENDPOINT, DELIBERATELY. `ApplicationReadSerializer` runs `many=True` here, and
    this is the call the student's own Documents tab is built from
    (`getMyScholarshipApplications` → `ScholarshipNextSteps` → `ScholarshipDocuments`). A budget
    on a detail route would have missed the multiplier entirely.
    """

    def _read(self, **overrides):
        student = make_shortlistable_student()
        make_application('profile_complete', cohort=make_cohort(), student=student, **overrides)
        client = authed_client(student)
        url = f'/{STUDENT_READ_ROUTE}'
        # One warm-up, for the reason given on the officer budget above.
        self.assertEqual(client.get(url).status_code, 200)
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        return len(captured.captured_queries), response.json()

    #: `shape -> the application fields that make it`.
    SHAPES = {
        'str-route-no-working-members': {'income_route': 'str', 'income_earner': 'father',
                                         'income_working_members': []},
        'salary-route-one-member': {'income_route': 'salary',
                                    'income_working_members': ['father']},
        'salary-route-two-members': {'income_route': 'salary',
                                     'income_working_members': ['father', 'mother']},
    }

    def test_each_shape_stays_inside_its_budget(self):
        for shape, overrides in self.SHAPES.items():
            with self.subTest(shape=shape):
                now, limit = self._read(**overrides)[0], STUDENT_READ_BUDGETS[shape]
                self.assertLessEqual(
                    now, limit,
                    f'The student reading her own application ({shape}) now costs {now} database '
                    f'queries; the budget is {limit}. ⚠ DO NOT RAISE IT. The usual cause is a '
                    f'serializer field that derives something per household member — this '
                    f'endpoint serves a LIST, so every such read is paid once per application.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        """TIGHTNESS, the direction people forget. A budget left loose above reality silently
        re-permits what was just removed."""
        loose = []
        for shape, overrides in self.SHAPES.items():
            measured, limit = self._read(**overrides)[0], STUDENT_READ_BUDGETS[shape]
            if limit > measured:
                loose.append(f'STUDENT_READ_BUDGETS["{shape}"]: budget {limit}, '
                             f'code {measured} — LOWER it to {measured}')
        self.assertEqual(
            loose, [],
            'A student-read budget sits above what the endpoint now costs — the ratchet '
            'catching up with your improvement. ' + LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_narrowed_field_still_answers_the_members_the_web_asks_about(self):
        """⚠ THE HALF A QUERY COUNT CANNOT SEE. Serving NOTHING would pass every assertion above
        and break the student's income wizard, which reads `income_shown[member]` for each block
        of `salaryMemberBlocks(income_working_members)`. So: the keys are exactly those members,
        and each answer still carries the full documented shape."""
        _n, body = self._read(income_route='salary',
                              income_working_members=['father', 'mother'])
        served = body['applications'][0]['income_shown']
        self.assertEqual(sorted(served), ['father', 'mother'])
        for member, answer in served.items():
            with self.subTest(member=member):
                self.assertEqual(sorted(answer), ['documents', 'shown', 'unusable', 'way'])

    def test_the_budgeted_route_still_resolves(self):
        """The same floor the officer budget carries: a key naming a route that no longer exists
        describes nothing and would pass for ever."""
        self.assertEqual(resolve('/' + STUDENT_READ_ROUTE).route, STUDENT_READ_ROUTE)


#: `verdict_engine._verdict_income` on an STR-route household whose STR did not settle it.
#: Measured 2026-09-21, on the fixture built below.
#:   `discarded` — nothing in the household shows an income, so the fall-through's gate refuses
#:                 and the salary reading is never taken. It used to be COMPUTED first and thrown
#:                 away: 42 queries. Asking the cheap half of the gate first makes it 27.
#:   `taken`     — a readable payslip, so the reading IS the answer. 39 either way: the reorder
#:                 buys nothing here, and that is the proof it is a reorder and not a shortcut.
#:   2026-10-03 (TD-287): `taken` 39 -> 35. The salary reading reused `_verdict_income`'s own
#:                 `_utility_context` instead of reading the bills a second time — exactly its four
#:                 reads. `discarded` never takes the reading, so it does not move.
FALL_THROUGH_TARGET = 'apps.scholarship.verdict_engine._verdict_income'
FALL_THROUGH_BUDGETS = {case: RECORD.get(f'{FALL_THROUGH_TARGET}::str-fall-through-{case}')
                        for case in ('discarded', 'taken')}


class TestTheStrFallThroughDoesNotPayForAReadingItDiscards(TestCase):
    """How much the "stronger proof is preferred" fall-through costs when it cannot help.

    **The shape of the waste.** `_stronger_income_fact` used to build the ENTIRE salary reading —
    every member's IC, relationship, documents and headroom — and then, most of the time, throw
    it away because the gate refused it. The gate is a conjunction of two pure predicates, so
    asking the cheap one first is a reorder, not a behaviour change; `test_income_evidence_homes`
    §8/§9/§11 are the proof that no answer moved, and this is the proof that the cost did.

    ⚠ A PERFORMANCE FIX IS NOT DONE UNTIL THE MEASUREMENT MOVED (the arc's rule 7). Hence a pair
    of readings rather than one: if a future change makes `discarded` cheap by making `taken`
    wrong, the second number says so.

    ⚠ WHAT THIS DOES NOT FIX. Both numbers are still dominated by `_latest_doc`-shaped helpers
    rebuilding a queryset per member per document type — the same N+1 the officer budget above
    records. That is TD-282 and it needs the per-request document cache, not another reorder.
    """

    def _household(self, payslip=False):
        """An STR-route family whose STR is last year's: the father's IC reads and links him, and
        `income_headroom` can compute because the household has a size. With no payslip nothing
        shows an income, so the fall-through's gate refuses — the discarded case."""
        from apps.scholarship.tests.test_income_evidence_homes import (
            FATHER_NAME, FATHER_NRIC, STUDENT_NAME, _doc, _str_doc)
        from apps.scholarship.tests.factories import make_student
        app = make_application(
            'submitted', cohort=make_cohort(year=2026),
            student=make_student(name=STUDENT_NAME),
            income_route='str', income_earner='father', income_working_members=[],
            father_name=FATHER_NAME, father_occupation='private',
            mother_name='Kamala A/P Suppiah', mother_occupation='homemaker',
            siblings_in_school=0, siblings_in_tertiary=0)
        app.profile.household_size = 5
        app.profile.save(update_fields=['household_size'])
        _doc(app, 'parent_ic', 'father', name=FATHER_NAME, nric=FATHER_NRIC)
        _str_doc(app, status='Lulus', year='2024',
                 recipient_name=FATHER_NAME, recipient_nric=FATHER_NRIC)
        if payslip:
            _doc(app, 'salary_slip', 'father',
                 fields={'gross_income': 'RM 1,800.00', 'net_income': 'RM 1,800.00',
                         'period': '08/2026'})
        return app

    def _cost(self, payslip):
        from apps.scholarship import verdict_engine
        app = self._household(payslip=payslip)
        verdict_engine._verdict_income(app)          # warm the lazy imports
        with CaptureQueriesContext(connection) as captured:
            fact = verdict_engine._verdict_income(app)
        return len(captured.captured_queries), fact['status']

    def test_each_case_stays_inside_its_budget(self):
        for case, payslip in (('discarded', False), ('taken', True)):
            with self.subTest(case=case):
                now, status = self._cost(payslip)
                self.assertEqual(status, 'recommend' if case == 'discarded' else 'verified',
                                 'the fixture stopped exercising the case it is named for')
                self.assertLessEqual(
                    now, FALL_THROUGH_BUDGETS[case],
                    f'The STR fall-through ({case}) now costs {now} queries; the budget is '
                    f'{FALL_THROUGH_BUDGETS[case]}. ⚠ DO NOT RAISE IT. The likely cause is work '
                    f'moved back AHEAD of the gate in `_stronger_income_fact`, so a reading that '
                    f'will be discarded is computed anyway.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = []
        for case, payslip in (('discarded', False), ('taken', True)):
            measured = self._cost(payslip)[0]
            if FALL_THROUGH_BUDGETS[case] > measured:
                loose.append(f'FALL_THROUGH_BUDGETS["{case}"]: budget '
                             f'{FALL_THROUGH_BUDGETS[case]}, code {measured} — '
                             f'LOWER it to {measured}')
        self.assertEqual(
            loose, [],
            'A fall-through budget sits above what the engine now costs — the ratchet catching '
            'up with an improvement. ' + LOWER_IT + '\n' + '\n'.join(loose))


#: `income_engine.has_valid_str` on one household, by the STR it holds. Measured 2026-09-29 (TD-285)
#: on the fixture of `test_income_whose_str_vouches.py` — IDENTICAL before and after the ownership
#: test was added, because that test reads the `student_str_check` the predicate already took.
#:
#: ⚠ WHY THIS EXISTS: TD-285's bite (d) put one extra query inside `has_valid_str` and EVERY budget
#: above stayed green — none of their fixtures reaches the predicate with an approved STR on file
#: (the officer and student fixtures hold no STR that reads; both fall-through fixtures answer
#: before the declared arm). A predicate read on the officer view, the student read and the
#: verdict, measured by nothing, is where the next per-request read would have hidden.
HAS_VALID_STR_BUDGETS = _from_record('apps.scholarship.income_engine.has_valid_str',
                                     ('own_both', 'stranger', 'own_unread', 'none'))


class TestHasValidStrQueryBudget(WhoseStrBase):
    """The predicate's own cost, per STR shape — a ceiling and a tightness check, as above."""

    def _cost(self, state):
        from apps.scholarship import income_engine
        app = self.build('salary', state, True, 'none')
        income_engine.has_valid_str(app)             # warm the lazy imports
        with CaptureQueriesContext(connection) as captured:
            income_engine.has_valid_str(app)
        return len(captured.captured_queries)

    def test_each_shape_stays_inside_its_budget(self):
        for state, limit in HAS_VALID_STR_BUDGETS.items():
            with self.subTest(state=state):
                now = self._cost(state)
                self.assertLessEqual(
                    now, limit,
                    f'`has_valid_str` ({state}) now costs {now} queries; the budget is {limit}. '
                    f'⚠ DO NOT RAISE IT. It is read on the officer view, the student read and the '
                    f'verdict; the ownership test (TD-285) must reuse the `student_str_check` '
                    f'reading already taken, never read the household ICs a second time.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'HAS_VALID_STR_BUDGETS["{s}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for s, limit in HAS_VALID_STR_BUDGETS.items()
                 for m in (self._cost(s),) if limit > m]
        self.assertEqual(loose, [], 'A has_valid_str budget sits above what it now costs. '
                         + LOWER_IT + '\n' + '\n'.join(loose))



#: TD-162 + TD-231 (2026-10-03): the officer's two LIST endpoints, each read at two page sizes so
#: the pair separates the fixed cost from the per-row one — a constant gap between the readings is
#: work every row pays. Admitted records since TD-286 (see STUDENT_READ_BUDGETS).
#:   applicant list — 2 vs 5 rows, each row submitted and owing the student an open officer task.
#:                    MEASURED 6 / 9 before TD-162 (one open-tasks EXISTS per row); 4 / 4 after —
#:                    the two readings EQUAL is the point: a row now costs nothing extra.
#:   gift list      — 1 vs 4 gifts, each held by an applicant. MEASURED 9 / 27 before TD-231 (one
#:                    delete-blocker count per gift — up to five on an empty gift); 9 / 24 after.
#:                    ⚠ The remaining 5 per gift are the card's OWN counts in `_programme_row`
#:                    (open year, has-students, years, applications, awarded) — not TD-231's, and
#:                    left as they are: an org runs three gifts. This budget is what notices growth.
LIST_ROUTE_APPLICANTS = 'api/v1/admin/scholarship/applications/'
LIST_ROUTE_GIFTS = 'api/v1/admin/scholarship/programmes/'
LIST_BUDGETS = {key: RECORD.get(key) for key in (
    f'{LIST_ROUTE_APPLICANTS}::GET::2-rows', f'{LIST_ROUTE_APPLICANTS}::GET::5-rows',
    f'{LIST_ROUTE_GIFTS}::GET::1-gift', f'{LIST_ROUTE_GIFTS}::GET::4-gifts')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheOfficerListsQueryBudget(TestCase):
    """The two lists an officer opens most, counted. A per-row read that comes back fails the
    LARGER reading while the smaller holds — the shape that says it is an N+1."""

    def _applicants(self, rows):
        from apps.scholarship.models import ResolutionItem
        org = make_org()
        cohort = make_cohort(programme=make_programme(organisation=org), owning_organisation=org)
        for _ in range(rows):
            app = make_application('profile_complete', cohort=cohort)
            ResolutionItem.objects.create(application=app, code='officer_query', source='officer',
                                          status='open', kind='question')
        return authed_client(make_admin('org_admin', owning_org=org)), f'/{LIST_ROUTE_APPLICANTS}'

    def _gifts(self, gifts):
        org = make_org()
        for _ in range(gifts):
            make_application('submitted', cohort=make_cohort(
                programme=make_programme(organisation=org), owning_organisation=org))
        return authed_client(make_admin('org_admin', owning_org=org)), f'/{LIST_ROUTE_GIFTS}'

    def _reading(self, key):
        route, _get, size = key.split('::')
        n = int(size.split('-')[0])
        client, url = (self._applicants(n) if route == LIST_ROUTE_APPLICANTS else self._gifts(n))
        self.assertEqual(client.get(url).status_code, 200)            # warm-up, as above
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        body = response.json()
        listed = body.get('applications', body.get('programmes'))
        self.assertEqual(len(listed), n, 'the fixture stopped listing what it is named for')
        return len(captured.captured_queries)

    def test_each_list_stays_inside_its_budget(self):
        for key, limit in LIST_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(
                    now, limit,
                    f'{key} now costs {now} queries; the budget is {limit}. ⚠ DO NOT RAISE IT. '
                    f'If the larger reading moved and the smaller did not, a per-row read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'LIST_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in LIST_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], 'A list budget sits above what the endpoint now costs. '
                         + LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_budgeted_routes_still_resolve(self):
        for route in (LIST_ROUTE_APPLICANTS, LIST_ROUTE_GIFTS):
            self.assertEqual(resolve('/' + route).route, route)


#: TD-308 (2026-10-04): `check2_queries.sync_check2_queries` — the Check-2 reconcile that runs on
#: the student's Action Centre read, at `confirm_profile` and in the hourly query-email sweep — on
#: one SUBMITTED STR-route household, by the STR it holds (the TD-285 fixture). Admitted records
#: since TD-286 (see STUDENT_READ_BUDGETS).
#:   MEASURED before TD-308: own_both 72 · stranger 83 · own_unread 79 · none 60 — the gap pass took
#:   `student_str_check` of the same STR two or three times (`str_owner_ic_asks`, and `has_valid_str`
#:   behind the declared-wage ask and the high-utility wording), about seven queries each.
#:   After `str_check_memo.one_str_reading`: one reading per pass. `none` holds no STR, so it does
#:   not move — that is the control.
SYNC_CHECK2_BUDGETS = _from_record('apps.scholarship.check2_queries.sync_check2_queries',
                                   ('own_both', 'stranger', 'own_unread', 'none'))


class TestCheck2SyncQueryBudget(WhoseStrBase):
    """The Check-2 sync's own cost, per STR shape — a ceiling, a tightness check, and the proof
    that reading the STR once changed no answer."""

    def _app(self, state):
        return self.build('str', state, True, 'none', submitted=True)

    def _cost(self, state):
        from apps.scholarship import check2_queries
        app = self._app(state)
        check2_queries.sync_check2_queries(app)       # warm the lazy imports; raise the items
        with CaptureQueriesContext(connection) as captured:
            check2_queries.sync_check2_queries(app)
        return len(captured.captured_queries)

    def test_each_shape_stays_inside_its_budget(self):
        for state, limit in SYNC_CHECK2_BUDGETS.items():
            with self.subTest(state=state):
                now = self._cost(state)
                self.assertLessEqual(
                    now, limit,
                    f'`sync_check2_queries` ({state}) now costs {now} queries; the budget is '
                    f'{limit}. ⚠ DO NOT RAISE IT. The likely cause is a gap helper that reads the '
                    f'STR (or another document) outside `_gap_sets`, where `one_str_reading` '
                    f'cannot share it — or a new per-member read inside the pass.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'SYNC_CHECK2_BUDGETS["{s}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for s, limit in SYNC_CHECK2_BUDGETS.items()
                 for m in (self._cost(s),) if limit > m]
        self.assertEqual(loose, [], 'A Check-2 sync budget sits above what it now costs. '
                         + LOWER_IT + '\n' + '\n'.join(loose))

    def test_one_reading_gives_the_same_gaps_as_many(self):
        """The memo is a cost change only: the gap pass answers exactly as it does unwrapped."""
        from apps.scholarship import check2_queries
        for state in SYNC_CHECK2_BUDGETS:
            with self.subTest(state=state):
                app = self._app(state)
                self.assertEqual(check2_queries._gap_sets(app),
                                 check2_queries._gap_sets.__wrapped__(app))


#: TD-291 (2026-10-04): the Requests list (`GET /admin/scholarship/requests/`), 2 vs 6 requests,
#: each carrying a shared and an internal comment, one screenshot and one approved analysis — the
#: four per-row reads the audit found (`comments_for`, the attachments, `approved_analysis` and
#: `get_analyses`). Admitted records since TD-286 (see STUDENT_READ_BUDGETS).
#:   MEASURED before TD-291: org_admin 2-rows 7 · 6-rows 15 (2 a row); super 2-rows 11 · 6-rows
#:   27 (4 a row) — the audit's shape (27 / 51 at twelve rows). After the prefetch: 5 / 5 and
#:   6 / 6 — the two readings of each role EQUAL, so a row costs nothing extra, which is the point.
#: TD-228 (2026-10-05): `super-narrowed` is the super's list named to ONE organisation by the crumb
#: (`?org=<code>`), with a second organisation's request on the table that must not be listed — the
#: super reading plus the one lookup that resolves the code, and still flat across rows.
#: Requests list R1 (2026-11-03): the list is PAGED and a row is LIGHT (no thread, screenshots or
#: analyses; tags as `Exists` columns). A reading is now auth + the tab-count aggregate + the
#: paginator's count + the page. MEASURED: org_admin 5 / 5 (flat — two counts arrived as two
#: prefetches left), super 5 / 5 and narrowed 6 / 6 (each fell by one); budgets lowered to match.
REQUESTS_ROUTE = 'api/v1/admin/scholarship/requests/'
REQUESTS_BUDGETS = {key: RECORD.get(key) for key in (
    f'{REQUESTS_ROUTE}::GET::org_admin-2-rows', f'{REQUESTS_ROUTE}::GET::org_admin-6-rows',
    f'{REQUESTS_ROUTE}::GET::super-2-rows', f'{REQUESTS_ROUTE}::GET::super-6-rows',
    f'{REQUESTS_ROUTE}::GET::super-narrowed-2-rows', f'{REQUESTS_ROUTE}::GET::super-narrowed-6-rows')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   REQUESTS_ENABLED=True)
class TestTheRequestsListQueryBudget(TestCase):
    """A per-row read that comes back fails the LARGER reading while the smaller holds."""

    def _reading(self, key):
        from django.utils import timezone

        from apps.scholarship.models import (
            OrgRequest, OrgRequestAnalysis, OrgRequestAttachment, OrgRequestComment)
        role, n = key.split('::')[2].rsplit('-', 2)[0], int(key.split('::')[2].rsplit('-', 2)[1])
        OrgRequest.objects.all().delete()       # the super's list is global; start each reading clean
        org = make_org()
        oa = make_admin('org_admin', owning_org=org)
        sup = make_admin('super', super_admin=True)
        for i in range(n):
            req = OrgRequest.objects.create(organisation=org, submitted_by=oa, kind='feature',
                                            title=f'Request {i}', description='a page')
            # R1: the shared comment is a QUESTION to the organisation, so the org's row carries
            # its "Answer needed" tag and the tag's `Exists` column is in the reading.
            OrgRequestComment.objects.create(org_request=req, author_kind='owner', author_admin=sup,
                                             body='shared', visibility='shared',
                                             awaiting_reply=True)
            OrgRequestComment.objects.create(org_request=req, author_kind='owner', author_admin=sup,
                                             body='internal', visibility='internal')
            OrgRequestAttachment.objects.create(
                org_request=req, storage_path=f'requests/{org.id}/{req.id}/shot.png',
                original_filename='shot.png', content_type='image/png', size=10, uploaded_by=oa)
            OrgRequestAnalysis.objects.create(org_request=req, body='read', cited_files=['a.py'],
                                              approved_at=timezone.now(), approved_by=sup)
        client = authed_client(oa if role == 'org_admin' else sup)
        url = f'/{REQUESTS_ROUTE}'
        if role == 'super-narrowed':                 # TD-228: another organisation, not listed
            other = make_org()
            OrgRequest.objects.create(organisation=other, kind='feature', title='Elsewhere',
                                      description='not this organisation',
                                      submitted_by=make_admin('org_admin', owning_org=other))
            url += f'?org={org.code}'
        self.assertEqual(client.get(url).status_code, 200)            # warm-up, as above
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        listed = response.json()['requests']
        self.assertEqual(len(listed), n, 'the fixture stopped listing what it is named for')
        # Requests list R1 (2026-11-03): a row is LIGHT — no thread, no screenshots, no analyses
        # (the detail page reads those) — and its tags are served from `Exists` columns on the
        # page query: the org's open question, the owner's approved analysis.
        for heavy in ('comments', 'attachments', 'analyses', 'description'):
            self.assertNotIn(heavy, listed[0], heavy)
        self.assertEqual(listed[0]['tags'],
                         ['answer_needed'] if role == 'org_admin' else ['analysed'])
        return len(captured.captured_queries)

    def test_each_reading_stays_inside_its_budget(self):
        for key, limit in REQUESTS_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(
                    now, limit,
                    f'{key} now costs {now} queries; the budget is {limit}. ⚠ DO NOT RAISE IT. '
                    f'If the 6-row reading moved and the 2-row did not, a per-row read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'REQUESTS_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in REQUESTS_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], 'A Requests-list budget sits above what it now costs. '
                         + LOWER_IT + '\n' + '\n'.join(loose))

    def test_a_row_costs_nothing_extra(self):
        for role in ('org_admin', 'super', 'super-narrowed'):
            self.assertEqual(REQUESTS_BUDGETS[f'{REQUESTS_ROUTE}::GET::{role}-2-rows'],
                             REQUESTS_BUDGETS[f'{REQUESTS_ROUTE}::GET::{role}-6-rows'], role)

    def test_the_budgeted_route_still_resolves(self):
        self.assertEqual(resolve('/' + REQUESTS_ROUTE).route, REQUESTS_ROUTE)


#: Request #39 Sprint 3 (review nit 5, 2026-10-19): the two STAFF lists whose membership now reads
#: permissions — the assignable list (`AdminAssignableAdminsView`, the old five roles plus any
#: `review` holder, with the served `assignable` flag) and the Reviewers tab (`_reviewers`, team
#: members holding `review` or `qc`). Read as an org_admin at 2 vs 5 staff, HALF of them on a saved
#: custom set, because `staff_permissions.team_holding` reads the custom rows in Python — one query,
#: whatever their number. Admitted records since TD-286 (see STUDENT_READ_BUDGETS).
STAFF_ROUTE_ASSIGNABLE = 'api/v1/admin/scholarship/assignable-admins/'
STAFF_ROUTE_REVIEWERS = 'api/v1/admin/reviewers/'
STAFF_LIST_BUDGETS = {key: RECORD.get(key) for key in (
    f'{STAFF_ROUTE_ASSIGNABLE}::GET::2-staff', f'{STAFF_ROUTE_ASSIGNABLE}::GET::5-staff',
    f'{STAFF_ROUTE_REVIEWERS}::GET::2-staff', f'{STAFF_ROUTE_REVIEWERS}::GET::5-staff')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheStaffListsQueryBudget(TestCase):
    """A per-person permission read that comes back fails the LARGER reading while the smaller holds."""

    def _reading(self, key):
        from apps.courses.models import PartnerAdmin
        route, _get, size = key.split('::')
        n = int(size.split('-')[0])
        org = make_org()
        for i in range(n):
            # Working staff (signed in), as on 2026-12-01: the lists' size is the working staff's.
            staff = make_working_admin('reviewer' if i % 2 else 'finance', owning_org=org)
            if not i % 2:                    # a finance person GIVEN review: a custom set
                PartnerAdmin.objects.filter(pk=staff.pk).update(
                    permissions=['payments_approve', 'review'])
                from apps.courses import staff_membership   # S6b: a key seats no one; they are ADDED
                staff_membership.join(staff, 'reviewer')
        client = authed_client(make_working_admin('org_admin', owning_org=org))   # listed too: signed in
        url = f'/{route}'
        self.assertEqual(client.get(url).status_code, 200)            # warm-up, as above
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        body = response.json()
        listed = body.get('admins', body.get('reviewers'))
        # The assignable list also names the org_admin reading it (an R1 target, never assignable).
        expected = n + (1 if route == STAFF_ROUTE_ASSIGNABLE else 0)
        self.assertEqual(len(listed), expected, 'the fixture stopped listing what it is named for')
        return len(captured.captured_queries)

    def test_each_list_stays_inside_its_budget(self):
        for key, limit in STAFF_LIST_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(
                    now, limit,
                    f'{key} now costs {now} queries; the budget is {limit}. ⚠ DO NOT RAISE IT. '
                    f'If the 5-staff reading moved and the 2-staff did not, a per-row read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'STAFF_LIST_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in STAFF_LIST_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], 'A staff-list budget sits above what it now costs. '
                         + LOWER_IT + '\n' + '\n'.join(loose))

    def test_a_person_costs_nothing_extra(self):
        for route in (STAFF_ROUTE_ASSIGNABLE, STAFF_ROUTE_REVIEWERS):
            self.assertEqual(STAFF_LIST_BUDGETS[f'{route}::GET::2-staff'],
                             STAFF_LIST_BUDGETS[f'{route}::GET::5-staff'], route)

    def test_the_budgeted_routes_still_resolve(self):
        for route in (STAFF_ROUTE_ASSIGNABLE, STAFF_ROUTE_REVIEWERS):
            self.assertEqual(resolve('/' + route).route, route)


#: Student maintenance S2 (2026-10-29): the officer's Scholars list, read at two page sizes so the
#: pair separates the fixed cost from the per-row one. Each row is a funded student with a course
#: id, a semester result and an activity row — everything a row reads. The course names come from
#: `card_display.catalogue_course_names` (two queries for the page), and the latest result and last
#: activity are subqueries on the list query, so the two readings must be EQUAL: a row costs nothing.
SCHOLARS_ROUTE = 'api/v1/admin/scholarship/scholars/'
SCHOLARS_BUDGETS = {key: RECORD.get(key) for key in (
    f'{SCHOLARS_ROUTE}::GET::2-rows', f'{SCHOLARS_ROUTE}::GET::5-rows')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheScholarsListQueryBudget(TestCase):
    """The Scholars list, counted — a per-row read fails the larger reading."""

    def _reading(self, key):
        from django.utils import timezone
        from apps.scholarship import activity
        from apps.scholarship.models import SemesterResult
        n = int(key.split('::')[2].split('-')[0])
        org = make_org()
        cohort = make_cohort(programme=make_programme(organisation=org), owning_organisation=org)
        for i in range(n):
            app = make_application('awarded', cohort=cohort, vircle_activated_at=timezone.now(),
                                   chosen_programme={'course_id': f'QB-{i}', 'course_name': 'X',
                                                     'institution': 'Y'})
            SemesterResult.objects.create(application=app, semester='Sem 1', cgpa='3.10',
                                          review_status='accepted')
            activity.add_entry(app, 'note', 'x', actor_email='a@example.test')
        client = authed_client(make_admin('org_admin', owning_org=org))
        url = f'/{SCHOLARS_ROUTE}'
        self.assertEqual(client.get(url).status_code, 200)               # warm-up
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(len(response.json()['results']), n)
        return len(captured.captured_queries)

    def test_each_list_stays_inside_its_budget(self):
        for key, limit in SCHOLARS_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(now, limit, f'{key} now costs {now} queries; budget {limit}. '
                                     '⚠ DO NOT RAISE IT — a per-row read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'SCHOLARS_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in SCHOLARS_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_budgeted_route_still_resolves(self):
        self.assertEqual(resolve('/' + SCHOLARS_ROUTE).route, SCHOLARS_ROUTE)


#: Team tables T5c P5 S1b (2026-11-04): the Programmes LANDING (`views_admin/my_programmes.py`). An
#: org admin's card counts are grouped queries, so its two readings are EQUAL: a gift costs nothing extra.
#: A mentor's gifts ride on the assignments' query; the mentor pair is EQUAL too (A2.4 / TD-500:
#: the self-mentoring guard's alias read is one query for the whole list).
LANDING_ROUTE = 'api/v1/admin/scholarship/my-programmes/'
LANDING_BUDGETS = {key: RECORD.get(key) for key in (
    f'{LANDING_ROUTE}::GET::1-gift', f'{LANDING_ROUTE}::GET::4-gifts',
    f'{LANDING_ROUTE}::GET::mentor-2-students', f'{LANDING_ROUTE}::GET::mentor-5-students')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheProgrammesLandingQueryBudget(TestCase):
    """The landing, counted — a per-gift or per-mentee read fails the larger reading."""

    def _reading(self, key):
        import datetime
        from django.utils import timezone
        from apps.scholarship.models import MentorAssignment
        fixture = key.split('::')[2]
        n = int(fixture.split('-')[-2])
        org = make_org()
        gifts = [make_programme(organisation=org) for _ in range(1 if 'mentor' in fixture else n)]
        mentor = make_admin('mentor', owning_org=org, first_seen_at=timezone.now())   # S6b: a member
        for i in range(n if 'mentor' in fixture else len(gifts)):
            cohort = make_cohort(programme=gifts[i % len(gifts)])
            make_application('submitted', cohort=cohort)
            app = make_application('maintenance', cohort=cohort,
                                   active_at=timezone.now() - datetime.timedelta(days=60))
            MentorAssignment.objects.create(application=app, mentor=mentor.mentor)
        who = mentor if 'mentor' in fixture else make_admin('org_admin', owning_org=org)
        client, url = authed_client(who), f'/{LANDING_ROUTE}'
        self.assertEqual(client.get(url).status_code, 200)               # warm-up
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(len(response.json()['programmes']), len(gifts))
        return len(captured.captured_queries)

    def test_each_reading_stays_inside_its_budget(self):
        for key, limit in LANDING_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(now, limit, f'{key} now costs {now} queries; budget {limit}. '
                                     '⚠ DO NOT RAISE IT — a per-gift or per-mentee read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'LANDING_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in LANDING_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_budgeted_route_still_resolves(self):
        self.assertEqual(resolve('/' + LANDING_ROUTE).route, LANDING_ROUTE)


#: Team tables T5c P5b S1 (2026-11-05): the Overview's pending cards (`my_pending.pending_for`). Every
#: count is a grouped or bulk read (the QC separation through `qc_separation.barred_ids`, the payment
#: chain's holders once per organisation), so each pair's two readings are EQUAL.
PENDING_ROUTE = 'api/v1/admin/scholarship/my-pending/'
PENDING_BUDGETS = {key: RECORD.get(key) for key in (
    f'{PENDING_ROUTE}::GET::org-admin-1-case', f'{PENDING_ROUTE}::GET::org-admin-4-cases',
    f'{PENDING_ROUTE}::GET::finance-1-run', f'{PENDING_ROUTE}::GET::finance-4-runs',
    f'{PENDING_ROUTE}::GET::qc-1-case', f'{PENDING_ROUTE}::GET::qc-4-cases')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheOverviewPendingCardsQueryBudget(TestCase):
    """The pending cards, counted — a per-case, per-run or per-credit read fails the larger reading."""

    def _reading(self, key):
        from datetime import date
        from decimal import Decimal
        from django.utils import timezone
        from apps.scholarship.models import AssignmentEvent, Donation, PaymentRun, Sponsor
        fixture = key.split('::')[2]
        n = int(fixture.split('-')[-2])
        org = make_org()
        gift = make_programme(organisation=org)
        cohort = make_cohort(programme=gift)
        colleague = make_admin('reviewer', owning_org=org)
        qc = make_admin('qc', owning_org=org)
        finance = make_admin('finance', owning_org=org, first_seen_at=timezone.now())
        sponsor = Sponsor.objects.create(supabase_user_id=f'qb-{fixture}', name='S', email=f'{fixture}@example.test',
                                         phone='0123456789', source='friend', consent_at=timezone.now(),
                                         status='approved')
        for i in range(n):
            make_application('submitted', cohort=cohort)
            app = make_application('awaiting_qc', outcome='recommend', cohort=cohort, reviewer=colleague)
            if i % 2:
                AssignmentEvent.objects.create(application=app, to_admin=qc)        # one barred in two
            PaymentRun.objects.create(organisation=org, programme=gift, payment_date=date(2026, 7, 1),
                                      period_month=date(2026, 7, 1), status='admin_signed', reference=f'qb-{fixture}-{i}',
                                      admin_signed_email='maker@example.test')
            Donation.objects.create(sponsor=sponsor, amount=Decimal('10'), programme=gift,
                                    status=Donation.STATUS_ADMIN_SIGNED, recorded_by_email='maker@example.test')
        who = {'org': make_admin('org_admin', owning_org=org), 'finance': finance, 'qc': qc}[fixture.split('-')[0]]
        client, url = authed_client(who), f'/{PENDING_ROUTE}'
        self.assertEqual(client.get(url).status_code, 200)               # warm-up
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertTrue(response.json()['cards'])
        return len(captured.captured_queries)

    def test_each_reading_stays_inside_its_budget(self):
        for key, limit in PENDING_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(now, limit, f'{key} now costs {now} queries; budget {limit}. '
                                     '⚠ DO NOT RAISE IT — a per-case, per-run or per-credit read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'PENDING_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in PENDING_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_budgeted_route_still_resolves(self):
        self.assertEqual(resolve('/' + PENDING_ROUTE).route, PENDING_ROUTE)


#: Sprint THANKS-SCHOLARS (2026-11-16): the scholar file's thank-you read (`views_admin/scholar_thanks.py`,
#: `AdminScholarThanksView`; it replaced the case page's `applications/<pk>/graduation-messages/`). The file
#: fence, then ONE list query: a message costs nothing extra, so the readings are EQUAL. A mentor's reading
#: adds the ONE staff-name query (S1 ruling A: a name, never an email), however many messages there are.
THANKS_ROUTE = 'api/v1/admin/scholarship/scholars/<int:pk>/graduation-messages/'
THANKS_BUDGETS = {key: RECORD.get(key) for key in (
    f'{THANKS_ROUTE}::GET::1-message', f'{THANKS_ROUTE}::GET::3-messages',
    f'{THANKS_ROUTE}::GET::3-messages-mentor')}


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET,
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class TestTheScholarThanksReadQueryBudget(TestCase):
    """A scholar's thank-yous, counted, read by an organisation admin (a `scholars` holder) or the
    student's mentor."""

    def _reading(self, key):
        import datetime
        from django.utils import timezone
        from apps.scholarship import mentoring
        from apps.scholarship.models import GraduationMessage
        from apps.scholarship.tests.test_mentoring import make_mentor
        n = int(key.split('::')[2].split('-')[0])
        org = make_org()
        lead = make_admin('org_admin', owning_org=org)
        app = make_application('maintenance', cohort=make_cohort(owning_organisation=org),
                               active_at=timezone.now() - datetime.timedelta(days=60))
        for i in range(n):
            GraduationMessage.objects.create(application=app, raw_text=f'Thank you {i}.', status='rejected',
                                             approved_by=lead.email)
        reader = lead
        if key.endswith('-mentor'):
            mentor = make_mentor(org)
            mentoring.assign(lead, app, mentor, email_student=False)
            reader = mentoring._login(mentor)
        client, url = authed_client(reader), f'/{THANKS_ROUTE}'.replace('<int:pk>', str(app.pk))
        self.assertEqual(client.get(url).status_code, 200)               # warm-up
        with CaptureQueriesContext(connection) as captured:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(len(response.json()['messages']), n)
        return len(captured.captured_queries)

    def test_each_reading_stays_inside_its_budget(self):
        for key, limit in THANKS_BUDGETS.items():
            with self.subTest(key=key):
                now = self._reading(key)
                self.assertLessEqual(now, limit, f'{key} now costs {now} queries; budget {limit}. '
                                     '⚠ DO NOT RAISE IT — a per-message read is back.')

    def test_a_budget_that_now_sits_above_the_code_is_lowered(self):
        loose = [f'THANKS_BUDGETS["{k}"]: budget {limit}, code {m} — LOWER it to {m}'
                 for k, limit in THANKS_BUDGETS.items() for m in (self._reading(k),)
                 if limit - SHRINK_SLACK > m]
        self.assertEqual(loose, [], LOWER_IT + '\n' + '\n'.join(loose))

    def test_the_budgeted_route_still_resolves(self):
        self.assertEqual(resolve('/api/v1/admin/scholarship/scholars/1/graduation-messages/').route,
                         THANKS_ROUTE)


class TestEveryBudgetThisFileReadsIsInTheRecord(TestCase):
    """TD-286 (2026-10-04): the numbers live in `code-standards.json` and nowhere here. A key this
    file measures that the record lacks reads None above; this names it. And the reverse: an
    `_admitted` record nothing here measures is a ceiling on nothing."""

    MEASURED = {
        **{f'{STUDENT_READ_ROUTE}::GET::{k}': v for k, v in STUDENT_READ_BUDGETS.items()},
        **{f'{FALL_THROUGH_TARGET}::str-fall-through-{k}': v
           for k, v in FALL_THROUGH_BUDGETS.items()},
        **{f'apps.scholarship.income_engine.has_valid_str::{k}': v
           for k, v in HAS_VALID_STR_BUDGETS.items()},
        **LIST_BUDGETS,
        **{f'apps.scholarship.check2_queries.sync_check2_queries::{k}': v
           for k, v in SYNC_CHECK2_BUDGETS.items()},
        **REQUESTS_BUDGETS,
        **STAFF_LIST_BUDGETS,
        **SCHOLARS_BUDGETS,
        **LANDING_BUDGETS,
        **PENDING_BUDGETS,
        **THANKS_BUDGETS,
        **ASSIGN_BUDGETS,      # A2.3: measured in test_assign_query_budget.py
    }

    def test_every_measured_key_has_a_budget(self):
        missing = sorted(k for k, v in self.MEASURED.items() if v is None)
        self.assertEqual(missing, [], 'code-standards.json has no budget for: ' + ', '.join(missing))

    def test_every_admitted_budget_is_measured_here(self):
        with open(BUDGET_PATH, encoding='utf-8') as fh:
            admitted = [r['key'] for r in json.load(fh).get('_admitted', [])
                        if isinstance(r, dict) and r.get('ledger') == 'query_budgets']
        self.assertEqual(sorted(set(admitted) - set(self.MEASURED)), [],
                         'an "_admitted" query budget that no reading here measures')
        self.assertGreaterEqual(len(self.MEASURED), 21)
