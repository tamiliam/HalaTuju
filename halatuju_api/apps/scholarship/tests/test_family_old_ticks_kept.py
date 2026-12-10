"""Owner ruling "old b" (8 Dec 2026): "A case submitted before go-live keeps its stored ticks for
retired/unable members; the new rule applies to new and draft cases only."

``family_earners.kept_as_live``: on an OLD case (``submitted_before_cut_off``: ``profile_completed_at``
strictly before ``family_asks.FAMILY_TICKS_KEPT_BEFORE``, or a legacy row with no stamp past the
draft statuses) a retired or unable member (``family.BENEFIT_OCC``) is on the earner list only when
live names him (the stored ticks, or live's own fall-back when they are empty). His tagged papers are
not archived and count as on live, before and after the decision. New cases and drafts follow the
current rule (job-list split, owner 9 Dec 2026): a plain retired or unable member ("Retired, no
pension", "Unable to work, no allowance") is never an earner there, ticked or not, and a member on
"Retired, gets a pension" (``retired_pension``) or "Unable to work, gets an allowance"
(``unable_allowance``) is an earner like any worker.

What this file pins (brief items 4a to 4i, and the two additions):

* 4a: an old un-ticked member with no paper reads exactly as ``derivation_off()``;
* 4b: old ticks that name him keep him, and the live case shape holds on an old case;
* 4c: papers as live on an old case (parity per paper type, the empty-ticks fall-back, a stamped
  row) against a new case of the same shape, where a plain retired father is not listed (his paper
  is archived) and a father with a pension is;
* 4d, 4e, 4i: new cases, drafts and the boundary follow the current rule; a pension or allowance
  earner on a new case reads as the ticked live path;
* 4f: the freeze; 4g: a complete case is never sent back, old or new;
* legacy rows (no stamp, status past the drafts) are old; a never-sent draft is new; a sent-back
  case keeps its first submit date (``first_submitted_at``), so an old one stays old.

Every case sets its own ``profile_completed_at`` and the cut-off is patched here (the suite pins it
far in the past, ``conftest._family_live_at_pinned``). Invented names and numbers only.
"""
from datetime import datetime, timedelta, timezone as _tz
from unittest import mock

from django.test import TestCase, override_settings

from apps.scholarship import family_asks, services, verdict_engine
from apps.scholarship.check2_queries import _gap_sets
from apps.scholarship.family_earners import (
    archived_earners, derivation_off, derives, evidence_roles, household_earners, kept_as_live,
    paper_roles, submitted_before_cut_off)
from apps.scholarship.income_engine import income_per_capita, working_members
from apps.scholarship.income_engine.household import household_income_reconciliation
from apps.scholarship.income_engine.relationships import effective_working_members
from apps.scholarship.models import Consent, FundingNeed, ScholarshipApplication
from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES, _ticketable_unresolved
from apps.scholarship.services.offer_sync import revert_if_profile_incomplete
from apps.scholarship.tests.factories import (
    APPROVED_INFORMAL_FIELDS, TEST_JWT_SECRET, authed_client, create_document, make_application,
    make_shortlistable_student, make_student)

CUT = datetime(2026, 12, 8, 4, 0, 0, tzinfo=_tz.utc)
OLD = CUT - timedelta(days=3)
NEW = CUT + timedelta(hours=2)

STUDENT = 'Sample Name A'
NAMES = {'father': 'Sample Name F', 'mother': 'Sample Name M', 'guardian': 'Sample Name G',
         'brother': 'Sample Name B', 'sister': 'Sample Name S'}

_SLIP = {'gross_income': 'RM 1,500.00', 'net_income': 'RM 1,500.00', 'period': '08/2026'}
_EPF = {'employee_contribution_total': 'RM 1,188.00', 'months_counted': '6',
        'statement_date': '07/2026'}
_LETTER = {'student_verdict': 'ok',
           'fields': {'kind': 'community_letter', 'amount': 'RM900', **APPROVED_INFORMAL_FIELDS}}
_NOT_NEW = {'earner_ic_missing', 'birth_cert_missing', 'guardianship_letter_missing'}


def _fresh(app):
    return ScholarshipApplication.objects.get(pk=app.pk)


def _case(when, ticks=(), stage='profile_complete', father='retired', mother='homemaker',
          others=(), declared=None, complete_profile=False, **kw):
    """A salary-route case with a roster. ``when`` is its ``profile_completed_at`` (None: no stamp).
    ``others`` is ``[(role, occupation)]``."""
    student = (make_shortlistable_student(name=STUDENT) if complete_profile
               else make_student(name=STUDENT))
    fields = dict(income_route='salary', income_working_members=list(ticks),
                  income_declared=dict(declared or {}),
                  father_name=NAMES['father'], father_occupation=father,
                  mother_name=NAMES['mother'], mother_occupation=mother,
                  other_family_members=[{'role': r, 'occupation': o, 'name': NAMES[r]}
                                        for r, o in others],
                  siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    if stage == 'awaiting_qc':
        fields['outcome'] = 'recommend'
    app = make_application(stage, student=student, **fields)
    ScholarshipApplication.objects.filter(pk=app.pk).update(profile_completed_at=when)
    return _fresh(app)


def _paper(app, doc_type, member):
    """One read paper tagged to ``member``."""
    if doc_type == 'parent_ic':
        return create_document(application=app, doc_type='parent_ic', household_member=member,
                               storage_path=f'fake/ic/{member}/{app.id}', vision_name=NAMES[member],
                               vision_run_at=OLD)
    vision = {'salary_slip': {'fields': dict(_SLIP)}, 'epf': {'fields': dict(_EPF)},
              'income_support_doc': dict(_LETTER)}[doc_type]
    return create_document(application=app, doc_type=doc_type, household_member=member,
                           storage_path=f'fake/{doc_type}/{member}/{app.id}', vision_fields=vision)


def _worker(app, role):
    """A complete worker: his IC and a payslip, both read."""
    _paper(app, 'parent_ic', role)
    _paper(app, 'salary_slip', role)
    return _fresh(app)


def _tickets(app):
    return sorted(c for c in _ticketable_unresolved(app) if c in STUDENT_DOC_REQUEST_CODES)


def _read(app):
    """Every answer the brief names, on a fresh row."""
    app = _fresh(app)
    fact = verdict_engine._verdict_income(app)
    gaps, proof = _gap_sets(app)
    return {
        'members': effective_working_members(app),
        'tickets': _tickets(app),
        'check2': (sorted(gaps), sorted(proof)),
        'verdict': (fact['status'], sorted(i['code'] for i in fact['unresolved'])),
        'household': household_income_reconciliation(app),
        'per_capita': income_per_capita(app, working_members(app)),
        'blockers': services.income_doc_blockers(app),
    }


def _live(app):
    with derivation_off():
        return _read(app)


class _CutOff(TestCase):
    def setUp(self):
        patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assertReadsAsLive(self, app):
        got, want = _read(app), _live(app)
        self.assertEqual(got, want)
        self.assertEqual(evidence_roles(_fresh(app)), want['members'])
        self.assertEqual([p['role'] for p in household_earners(_fresh(app))], want['members'])
        self.assertFalse(set(got['tickets']) & _NOT_NEW)
        return got


# 4a: an old un-ticked retired or unable member with no paper reads as derivation_off().
_UNTICKED = (
    ('retired father', dict(father='retired', mother='homemaker', others=[('brother', 'factory')]),
     'brother', 'father'),
    ('retired mother', dict(father='driver', mother='retired'), 'father', 'mother'),
    ('unable mother', dict(father='driver', mother='unable'), 'father', 'mother'),
    ('retired guardian', dict(father='driver', mother='homemaker', others=[('guardian', 'retired')]),
     'father', 'guardian'),
)


class TestAnOldCaseWithAnUntickedRetiredMember(_CutOff):
    def test_each_reads_exactly_as_live(self):
        for label, roster, worker, kept in _UNTICKED:
            with self.subTest(member=label):
                app = _worker(_case(OLD, ticks=[worker], **roster), worker)
                self.assertTrue(derives(app))
                self.assertEqual(kept_as_live(app), {kept})
                self.assertEqual(self.assertReadsAsLive(app)['members'], [worker])

    def test_a_declared_amount_raises_no_new_ask(self):
        app = _worker(_case(OLD, ticks=['brother'], others=[('brother', 'factory')],
                            declared={'father': 700}), 'brother')
        self.assertReadsAsLive(app)

    def test_an_interviewing_case_reads_as_live(self):
        app = _worker(_case(OLD, ticks=['brother'], stage='interviewing',
                            others=[('brother', 'factory')]), 'brother')
        self.assertReadsAsLive(app)

    def test_a_legacy_row_with_no_stamp_past_the_drafts_is_old(self):
        """Addition 1 (a): status interviewing, no ``profile_completed_at`` (a legacy row,
        ``str_route._PRE_SUBMIT_STATUSES``)."""
        app = _worker(_case(None, ticks=['brother'], stage='interviewing',
                            others=[('brother', 'factory')]), 'brother')
        self.assertIsNone(app.profile_completed_at)
        self.assertTrue(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertReadsAsLive(app)


class TestOldTicksThatNameHimKeepHim(_CutOff):
    """4b."""

    def test_a_ticked_retired_father_stays_on_the_list(self):
        app = _worker(_case(OLD, ticks=['father', 'brother'], others=[('brother', 'factory')]),
                      'brother')
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['father', 'brother'])

    def test_the_live_case_shape_on_an_old_case(self):
        """Father retired, mother keeps house, a cash amount and a read supporting letter for the
        father, who is ticked (as on live). Income is shown the third way, before and after the
        decision stamps the row."""
        from apps.scholarship.income_engine import earner_monthly_income

        def check(row):
            self.assertEqual(working_members(row), ['father'])
            self.assertEqual(earner_monthly_income(row, 'father')[1], 'declared_evidenced')
            self.assertFalse([c for c in services.income_doc_blockers(row)
                              if c.startswith(('income_incomplete', 'income_evidence_missing'))])
        app = _case(OLD, ticks=['father'], stage='awaiting_qc', declared={'father': 900})
        _paper(app, 'income_support_doc', 'father')
        app = _fresh(app)
        self.assertTrue(derives(app))
        check(app)
        app.status = 'recommended'
        app.save(update_fields=['status'])
        row = _fresh(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['father'])
        check(row)


def _papered(when, doc_type, stage='profile_complete', father='retired'):
    """Un-ticked retired father (occupation ``father``) with one paper of ``doc_type`` and no IC;
    the brother works and is ticked."""
    declared = {'father': 900} if doc_type == 'income_support_doc' else None
    app = _worker(_case(when, ticks=['brother'], stage=stage, father=father,
                        others=[('brother', 'factory')], declared=declared), 'brother')
    _paper(app, doc_type, 'father')
    return _fresh(app)


class TestPapersCountAsOnLive(_CutOff):
    """4c."""

    def test_each_paper_type_reads_as_live_and_is_not_archived(self):
        for doc_type in ('salary_slip', 'epf', 'income_support_doc'):
            with self.subTest(paper=doc_type):
                app = _papered(OLD, doc_type)
                self.assertEqual(kept_as_live(app), {'father'})
                self.assertIn('father', paper_roles(app))
                self.assertEqual(archived_earners(app), [])
                self.assertReadsAsLive(app)

    def test_empty_ticks_take_lives_own_fall_back(self):
        app = _case(OLD, ticks=[])
        _paper(app, 'salary_slip', 'father')
        app = _fresh(app)
        self.assertEqual(kept_as_live(app), set())       # live's fall-back names him
        got, want = _read(app), _live(app)
        self.assertEqual(want['members'], ['father'])
        self.assertEqual((got['members'], got['tickets']), (want['members'], want['tickets']))

    def test_a_stamped_old_case_counts_his_payslip_before_and_after_the_decision(self):
        app = _papered(OLD, 'salary_slip', stage='awaiting_qc')
        before = household_income_reconciliation(_fresh(app))
        self.assertEqual(before, _live(app)['household'])
        app.status = 'recommended'
        app.save(update_fields=['status'])
        row = _fresh(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['brother'])      # 4f: he is not stamped in
        self.assertEqual(kept_as_live(row), {'father'})
        self.assertEqual(paper_roles(row), {'brother', 'father'})
        self.assertEqual(household_income_reconciliation(row), before)
        self.assertEqual(effective_working_members(row), ['brother'])

    def test_a_new_case_of_the_same_shape_does_not_list_him(self):
        """Job-list split (owner 9 Dec 2026): on a new case a plain retired father ("Retired, no
        pension") is not an earner, so his payslip is archived and does not count; on the old case
        above the same paper is kept and counts as on live."""
        app = _papered(NEW, 'salary_slip')
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['brother'])
        self.assertNotIn('father', paper_roles(app))
        self.assertNotIn('earner_ic_missing', _tickets(app))
        self.assertEqual([row['role'] for row in archived_earners(app)], ['father'])

    def test_a_new_case_with_a_pension_lists_him(self):
        """The same shape with the father on "Retired, gets a pension": an earner like any other."""
        app = _papered(NEW, 'salary_slip', father='retired_pension')
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['father', 'brother'])
        self.assertIn('earner_ic_missing', _tickets(app))
        self.assertEqual(archived_earners(app), [])


class TestNewCasesAndDraftsKeepTheNewRule(_CutOff):
    """4d, 4e and addition 1 (b), (c). The current rule on a new case or a draft (job-list split,
    owner 9 Dec 2026): a plain retired father (no pension) is not listed, ticked or not; a father
    on ``retired_pension`` is, like any worker. An old case reads him as live does."""

    def _new_rule(self, app):
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['brother'])

    def _listed(self, app):
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['father', 'brother'])

    def test_a_new_case_and_a_draft_follow_the_current_rule(self):
        for label, when, stage in (('new', NEW, 'profile_complete'),
                                   ('new interviewing', NEW, 'interviewing'),
                                   ('draft', None, 'shortlisted'),
                                   ('draft, never released', None, 'submitted')):
            with self.subTest(case=label):
                self._new_rule(_case(when, ticks=['brother'], stage=stage,
                                     others=[('brother', 'factory')]))
                self._listed(_case(when, ticks=['brother'], stage=stage, father='retired_pension',
                                   others=[('brother', 'factory')]))

    def test_the_boundary_is_the_new_rule(self):
        self._new_rule(_case(CUT, ticks=['brother'], others=[('brother', 'factory')]))
        self._new_rule(_case(CUT, ticks=['father', 'brother'],        # a tick does not list him
                             others=[('brother', 'factory')]))
        self._listed(_case(CUT, ticks=['brother'], father='retired_pension',
                           others=[('brother', 'factory')]))
        just_before = _case(CUT - timedelta(microseconds=1), ticks=['brother'],
                            others=[('brother', 'factory')])
        self.assertEqual(kept_as_live(just_before), {'father'})
        ticked_just_before = _case(CUT - timedelta(microseconds=1), ticks=['father', 'brother'],
                                   others=[('brother', 'factory')])
        self.assertTrue(submitted_before_cut_off(ticked_just_before))
        self.assertEqual(evidence_roles(ticked_just_before), ['father', 'brother'])   # as on live

    def test_a_case_sent_back_to_the_wizard_keeps_its_first_submit_date(self):
        """Addition 1 (c), reversed by "first submit date decides old" (9 Dec 2026): an old case
        ``revert_if_profile_incomplete`` sends back (status shortlisted, no ``profile_completed_at``)
        keeps its first submit date in ``first_submitted_at``, so it still reads OLD (as on live)."""
        app = _case(OLD, ticks=['brother'], others=[('brother', 'factory')])
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertTrue(revert_if_profile_incomplete(app))      # the bare fixture is incomplete
        row = _fresh(app)
        self.assertEqual((row.status, row.profile_completed_at), ('shortlisted', None))
        self.assertEqual(row.first_submitted_at, OLD)
        self.assertTrue(submitted_before_cut_off(row))
        self.assertEqual(kept_as_live(row), {'father'})


#: 4d and 4i (S1, S6): a new case with the pension or allowance member un-ticked, against the live
#: case where the student ticked everyone on the list. ``(label, roster, live ticks, papers)``. Since
#: the job-list split (owner 9 Dec 2026) these are ``retired_pension`` and ``unable_allowance``; a
#: plain retired or unable member is not an earner on a new case (TestNewCasesAndDraftsKeepTheNewRule).
_PARITY = (
    ('retired mother', dict(father='driver', mother='retired_pension'), ['father', 'mother'],
     [('parent_ic', 'father'), ('salary_slip', 'father')]),
    ('retired guardian', dict(father='driver', others=[('guardian', 'retired_pension')]),
     ['father', 'guardian'], [('parent_ic', 'father'), ('salary_slip', 'father')]),
    ('unable father with papers', dict(father='unable_allowance'), ['father'],
     [('parent_ic', 'father'), ('salary_slip', 'father'), ('epf', 'father')]),
    ('two retired parents', dict(father='retired_pension', mother='retired_pension'),
     ['father', 'mother'], [('salary_slip', 'father')]),
    ('retired father and a working brother',
     dict(father='retired_pension', others=[('brother', 'factory')]),
     ['father', 'brother'], [('parent_ic', 'brother'), ('salary_slip', 'brother')]),
)


class TestNewCaseParityWithTheTickedLivePath(_CutOff):
    def _pair(self, roster, ticks, papers):
        worked = _case(NEW, ticks=[], **roster)
        live = _case(NEW, ticks=ticks, **roster)
        for doc_type, member in papers:
            _paper(worked, doc_type, member)
            _paper(live, doc_type, member)
        return _fresh(worked), _fresh(live)

    def test_every_answer_matches(self):
        for label, roster, ticks, papers in _PARITY:
            with self.subTest(case=label):
                worked, live = self._pair(roster, ticks, papers)
                self.assertEqual(evidence_roles(worked), ticks)
                got = _read(worked)
                self.assertEqual(got, _live(live))

    def test_a_retired_mother_asks_for_the_birth_certificate(self):
        worked, live = self._pair(*_PARITY[0][1:])
        self.assertIn('birth_cert_missing', _tickets(worked))
        self.assertEqual(_tickets(worked), _live(live)['tickets'])

    def test_a_retired_guardian_asks_for_the_guardianship_letter(self):
        worked, live = self._pair(*_PARITY[1][1:])
        self.assertIn('guardianship_letter_missing', _tickets(worked))
        self.assertEqual(_tickets(worked), _live(live)['tickets'])


class TestTheFreezeOnAnOldCase(_CutOff):
    """4f: the decision stamps the list without the kept-off member and with a ticked one."""

    def _decide(self, ticks):
        app = _worker(_case(OLD, ticks=ticks, stage='awaiting_qc', others=[('brother', 'factory')]),
                      'brother')
        app.status = 'recommended'
        app.save(update_fields=['status'])
        return _fresh(app)

    def test_without_the_kept_off_member(self):
        row = self._decide(['brother'])
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['brother'])

    def test_with_a_ticked_one(self):
        row = self._decide(['father', 'brother'])
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(set(row.income_working_members), {'father', 'brother'})


def complete_salary_case(when, stage='profile_complete', father='retired'):
    """A complete case (every part of ``services.application_completeness``): the brother works and
    is ticked with his IC and payslip, the retired father (occupation ``father``: plain 'retired',
    or 'retired_pension' for an earner on a new case) is not ticked and has no paper."""
    app = _worker(_case(when, ticks=['brother'], stage=stage, father=father,
                        others=[('brother', 'factory')],
                        complete_profile=True, aspirations='Sample answer', plans='Sample answer',
                        daily_life='Sample answer', fears='Sample answer'), 'brother')
    FundingNeed.objects.create(application=app, categories=['living'], programme_months=36)
    for doc_type in ('ic', 'results_slip', 'offer_letter'):
        create_document(application=app, doc_type=doc_type, storage_path=f'fake/{doc_type}/{app.id}')
    Consent.objects.create(application=app, version='t', is_active=True)
    return _fresh(app)


class TestACompleteCaseIsNotSentBack(_CutOff):
    """4g (S4), on the old path and the new."""

    def test_old_and_new(self):
        for label, when, kept in (('old', OLD, {'father'}), ('new', NEW, set())):
            with self.subTest(path=label):
                app = complete_salary_case(when)
                self.assertEqual(kept_as_live(app), kept)
                completeness = services.application_completeness(app)
                self.assertTrue(completeness['complete'], completeness)
                with derivation_off():
                    self.assertEqual(services.application_completeness(_fresh(app)), completeness)
                self.assertFalse(revert_if_profile_incomplete(app))
                row = _fresh(app)
                self.assertEqual(row.status, 'profile_complete')
                self.assertEqual(row.profile_completed_at, when)


# --- Review round 2 of "old b" -----------------------------------------------------------------

def _readers(app):
    """Every reader of ``working_members`` the review names, on a fresh row: the submit blockers
    (blockers.py, both places), the income shown, the STR roster and the per-capita figure."""
    from apps.scholarship.income_shown import student_income_members
    from apps.scholarship.income_str_ownership import str_roster
    from apps.scholarship.services.blockers import (
        document_red_blockers, document_unreadable_blockers, income_doc_blockers)
    row = _fresh(app)
    return {
        'working_members': working_members(row),
        'income_doc_blockers': income_doc_blockers(row),
        'document_red_blockers': document_red_blockers(row),
        'document_unreadable_blockers': document_unreadable_blockers(row),
        'student_income_members': student_income_members(row),
        'str_roster': str_roster(row),
        'per_capita': income_per_capita(row, working_members(row)),
    }


def _live_readers(app):
    with derivation_off():
        return _readers(app)


class TestEmptyTicksOnAnOldCaseReadAsLiveEverywhere(_CutOff):
    """SHOULD-FIX 1: an old case with a retired member and NO stored ticks. Live reads it through its
    own empty-ticks path (``working_members`` gives ``[]``); every reader must too
    (``family_earners.reads_as_live``)."""

    def _empty(self, when, stage='profile_complete', father='retired'):
        app = _case(when, ticks=[], stage=stage, father=father, others=[('brother', 'factory')])
        return _worker(app, 'brother')

    def assertEveryReaderAsLive(self, app):
        from apps.scholarship.family_earners import reads_as_live
        row = _fresh(app)
        self.assertTrue(reads_as_live(row))
        self.assertFalse(derives(row))
        self.assertIsNone(household_earners(row))
        self.assertEqual(archived_earners(row), [])
        self.assertEqual(_readers(row), _live_readers(row))
        self.assertEqual(_read(row), _live(row))
        self.assertEqual(working_members(row), [])

    def test_an_old_submitted_case(self):
        self.assertEveryReaderAsLive(self._empty(OLD))

    def test_an_old_interviewing_case_and_a_legacy_row(self):
        for label, when in (('stamped before the cut-off', OLD), ('legacy, no stamp', None)):
            with self.subTest(case=label):
                self.assertEveryReaderAsLive(self._empty(when, stage='interviewing'))

    def test_the_decision_does_not_stamp_it(self):
        app = self._empty(OLD, stage='awaiting_qc')
        self.assertEveryReaderAsLive(app)
        before = _live_readers(app)
        app.status = 'recommended'
        app.save(update_fields=['status'])
        row = _fresh(app)
        self.assertIsNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, [])
        self.assertEqual(_readers(row), _live_readers(row))
        self.assertEqual(_readers(row)['working_members'], before['working_members'])

    def test_the_unstamped_shortlisted_case_is_a_draft_so_the_new_rule_applies(self):
        from apps.scholarship.family_earners import reads_as_live
        app = self._empty(None, stage='shortlisted')
        self.assertEqual(app.status, 'shortlisted')
        self.assertFalse(submitted_before_cut_off(app))
        self.assertFalse(reads_as_live(app))
        self.assertTrue(derives(app))
        self.assertEqual(evidence_roles(app), ['brother'])         # job-list split: no pension, no card
        self.assertEqual(working_members(app), ['brother'])
        pension = self._empty(None, stage='shortlisted', father='retired_pension')
        self.assertTrue(derives(pension))
        self.assertEqual(evidence_roles(pension), ['father', 'brother'])
        self.assertEqual(working_members(pension), ['father', 'brother'])

    def test_a_new_case_with_empty_ticks_keeps_the_new_rule(self):
        from apps.scholarship.family_earners import reads_as_live
        app = self._empty(NEW)
        self.assertFalse(reads_as_live(app))
        self.assertTrue(derives(app))
        self.assertEqual(working_members(app), ['brother'])        # job-list split: no pension, no card
        pension = self._empty(NEW, father='retired_pension')
        self.assertFalse(reads_as_live(pension))
        self.assertTrue(derives(pension))
        self.assertEqual(working_members(pension), ['father', 'brother'])

    def test_an_old_case_without_a_retired_member_keeps_the_new_rule(self):
        from apps.scholarship.family_earners import reads_as_live
        app = _worker(_case(OLD, ticks=[], father='driver'), 'father')
        self.assertFalse(reads_as_live(app))
        self.assertTrue(derives(app))
        self.assertEqual(evidence_roles(app), ['father'])


class TestMoreOldCaseShapesReadAsLive(_CutOff):
    """SHOULD-FIX 3 and the mixed case (item 7)."""

    def test_two_retired_members_one_ticked(self):
        app = _worker(_case(OLD, ticks=['father'], father='retired', mother='retired'), 'father')
        self.assertTrue(derives(app))
        self.assertEqual(kept_as_live(app), {'mother'})
        self.assertEqual(self.assertReadsAsLive(app)['members'], ['father'])

    def test_an_unable_member_with_papers_tagged_to_him(self):
        app = _worker(_case(OLD, ticks=['brother'], father='unable', others=[('brother', 'factory')]),
                      'brother')
        _paper(app, 'parent_ic', 'father')
        _paper(app, 'salary_slip', 'father')
        app = _fresh(app)
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(archived_earners(app), [])
        self.assertIn('father', paper_roles(app))
        self.assertEqual(self.assertReadsAsLive(app)['members'], ['brother'])

    def test_one_role_both_retired_and_at_work(self):
        app = _worker(_case(OLD, ticks=['father', 'brother'], father='driver',
                            others=[('brother', 'factory'), ('brother', 'retired')]), 'brother')
        app = _worker(app, 'father')
        self.assertEqual(kept_as_live(app), set())
        got, want = _read(app), _live(app)
        self.assertEqual(got, want)
        self.assertEqual(evidence_roles(app), ['father', 'brother'])
        self.assertEqual([p['role'] for p in household_earners(app)], ['father', 'brother', 'brother'])

    def test_the_mixed_case_a_ticked_homemaker_and_an_unticked_retired_father(self):
        app = _worker(_case(OLD, ticks=['mother'], father='retired', mother='homemaker'), 'mother')
        self.assertTrue(derives(app))
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertEqual(evidence_roles(app), ['mother'])
        got, want = _read(app), _live(app)
        self.assertEqual(got, want)            # her own asks (a birth certificate) are live's too
        self.assertEqual(want['members'], ['mother'])
        self.assertEqual([p['role'] for p in household_earners(app)], ['mother'])

    def test_the_mixed_shape_on_a_new_case_keeps_the_new_rule(self):
        # Job-list split (owner 9 Dec 2026): on a new case neither a plain retired father (no
        # pension) nor a homemaker earns, ticked or not; a father with a pension does.
        app = _worker(_case(NEW, ticks=['mother'], father='retired', mother='homemaker'), 'mother')
        self.assertEqual(evidence_roles(app), [])
        pension = _worker(_case(NEW, ticks=['mother'], father='retired_pension',
                                mother='homemaker'), 'mother')
        self.assertEqual(evidence_roles(pension), ['father'])


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TestTheRouteSwitchOnAnOldCase(_CutOff):
    """MUST-FIX (Fix A): an old case on the STR route with no stored ticks, the father retired or
    unable and the mother keeping house, switches to salary and ticks the father. The switch is
    checked against the family details' workers plus the ticks for retired or unable roles, and
    those ticks are stored."""

    def _str_case(self, when, father='retired', others=()):
        return _case(when, ticks=[], stage='interviewing', father=father, others=others,
                     income_route='str', income_earner='father')

    def _post(self, app, ticks):
        return authed_client(app.profile).post(
            f'/api/v1/scholarship/applications/{app.id}/income-route/',
            {'income_route': 'salary', 'income_working_members': ticks}, format='json')

    def test_the_ticked_father_is_stored_and_reads_as_live(self):
        for father in ('retired', 'unable'):
            with self.subTest(father=father):
                app = self._str_case(OLD, father=father)
                r = self._post(app, ['father'])
                self.assertEqual(r.status_code, 200, r.content[:300])
                row = _fresh(app)
                self.assertEqual(row.income_route, 'salary')
                self.assertEqual(row.income_working_members, ['father'])
                self.assertTrue(derives(row))
                self.assertEqual(evidence_roles(row), ['father'])
                self.assertEqual(_read(row), _live(row))

    def test_workers_join_and_only_retired_or_unable_ticks_count(self):
        app = self._str_case(OLD, others=[('brother', 'factory')])
        r = self._post(app, ['father', 'mother'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        self.assertEqual(_fresh(app).income_working_members, ['father', 'brother'])

    def test_an_unticked_retired_father_stays_off(self):
        app = self._str_case(OLD, others=[('brother', 'factory')])
        r = self._post(app, ['brother'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = _fresh(app)
        self.assertEqual(row.income_working_members, ['brother'])
        self.assertEqual(kept_as_live(row), {'father'})

    def test_a_tick_for_a_role_with_no_evidence_is_refused(self):
        app = self._str_case(OLD)
        r = self._post(app, ['mother'])
        self.assertEqual(r.status_code, 400)
        self.assertIn('Your family details list no one who works', r.content.decode())
        row = _fresh(app)
        self.assertEqual(row.income_route, 'str')
        self.assertEqual(row.income_working_members, [])

    def test_a_new_case_is_unchanged(self):
        """A new case is judged on its worked-out list and the browser's ticks are not read. Job-list
        split (owner 9 Dec 2026): a father with a pension is on that list; a plain retired father
        (no pension) is not, so with the mother at home the switch is refused, even with him ticked."""
        app = self._str_case(NEW, father='retired_pension')
        r = self._post(app, ['mother'])
        self.assertEqual(r.status_code, 200, r.content[:300])
        row = _fresh(app)
        self.assertEqual(row.income_working_members, [])       # the stored value is kept
        self.assertEqual(evidence_roles(row), ['father'])
        plain = self._str_case(NEW)
        r = self._post(plain, ['father'])
        self.assertEqual(r.status_code, 400)
        self.assertIn('Your family details list no one who works', r.content.decode())
        row = _fresh(plain)
        self.assertEqual(row.income_route, 'str')
        self.assertEqual(row.income_working_members, [])
