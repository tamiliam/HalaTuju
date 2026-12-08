"""Owner ruling "old b" (8 Dec 2026): "A case submitted before go-live keeps its stored ticks for
retired/unable members; the new rule applies to new and draft cases only."

``family_earners.kept_as_live``: on an OLD case (``submitted_before_cut_off``: ``profile_completed_at``
strictly before ``family_asks.FAMILY_TICKS_KEPT_BEFORE``, or a legacy row with no stamp past the
draft statuses) a retired or unable member (``family.BENEFIT_OCC``) is on the earner list only when
live names him (the stored ticks, or live's own fall-back when they are empty). His tagged papers are
not archived and count as on live, before and after the decision. New cases and drafts keep the
37a8ee990 rule: every retired or unable member is an earner.

What this file pins (brief items 4a to 4i, and the two additions):

* 4a: an old un-ticked member with no paper reads exactly as ``derivation_off()``;
* 4b: old ticks that name him keep him, and the live case shape holds on an old case;
* 4c: papers as live on an old case (parity per paper type, the empty-ticks fall-back, a stamped
  row) against a new case of the same shape, where he is listed;
* 4d, 4e, 4i: new cases, drafts and the boundary keep the new rule, in parity with the ticked
  live path;
* 4f: the freeze; 4g: a complete case is never sent back, old or new;
* legacy rows (no stamp, status past the drafts) are old; a draft or a sent-back case is new.

Every case sets its own ``profile_completed_at`` and the cut-off is patched here (the suite pins it
far in the past, ``conftest._family_live_at_pinned``). Invented names and numbers only.
"""
from datetime import datetime, timedelta, timezone as _tz
from unittest import mock

from django.test import TestCase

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
    APPROVED_INFORMAL_FIELDS, create_document, make_application, make_shortlistable_student,
    make_student)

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


def _papered(when, doc_type, stage='profile_complete'):
    """Un-ticked retired father with one paper of ``doc_type`` and no IC; the brother works and is
    ticked."""
    declared = {'father': 900} if doc_type == 'income_support_doc' else None
    app = _worker(_case(when, ticks=['brother'], stage=stage, others=[('brother', 'factory')],
                        declared=declared), 'brother')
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

    def test_a_new_case_of_the_same_shape_lists_him(self):
        app = _papered(NEW, 'salary_slip')
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['father', 'brother'])
        self.assertIn('earner_ic_missing', _tickets(app))
        self.assertEqual(archived_earners(app), [])


class TestNewCasesAndDraftsKeepTheNewRule(_CutOff):
    """4d, 4e and addition 1 (b), (c)."""

    def _listed(self, app):
        self.assertFalse(submitted_before_cut_off(app))
        self.assertEqual(kept_as_live(app), set())
        self.assertEqual(evidence_roles(app), ['father', 'brother'])

    def test_a_new_case_and_a_draft_list_him(self):
        for label, when, stage in (('new', NEW, 'profile_complete'),
                                   ('new interviewing', NEW, 'interviewing'),
                                   ('draft', None, 'shortlisted'),
                                   ('draft, never released', None, 'submitted')):
            with self.subTest(case=label):
                self._listed(_case(when, ticks=['brother'], stage=stage,
                                   others=[('brother', 'factory')]))

    def test_the_boundary_is_the_new_rule(self):
        self._listed(_case(CUT, ticks=['brother'], others=[('brother', 'factory')]))
        just_before = _case(CUT - timedelta(microseconds=1), ticks=['brother'],
                            others=[('brother', 'factory')])
        self.assertEqual(kept_as_live(just_before), {'father'})

    def test_a_case_sent_back_to_the_wizard_is_a_draft(self):
        """Addition 1 (c): an old case ``revert_if_profile_incomplete`` sends back (status
        shortlisted, no stamp) takes the new rule."""
        app = _case(OLD, ticks=['brother'], others=[('brother', 'factory')])
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertTrue(revert_if_profile_incomplete(app))      # the bare fixture is incomplete
        row = _fresh(app)
        self.assertEqual((row.status, row.profile_completed_at), ('shortlisted', None))
        self._listed(row)


#: 4d and 4i (S1, S6): a new case with the retired or unable member un-ticked, against the live case
#: where the student ticked everyone on the list. ``(label, roster, live ticks, papers)``.
_PARITY = (
    ('retired mother', dict(father='driver', mother='retired'), ['father', 'mother'],
     [('parent_ic', 'father'), ('salary_slip', 'father')]),
    ('retired guardian', dict(father='driver', others=[('guardian', 'retired')]),
     ['father', 'guardian'], [('parent_ic', 'father'), ('salary_slip', 'father')]),
    ('unable father with papers', dict(father='unable'), ['father'],
     [('parent_ic', 'father'), ('salary_slip', 'father'), ('epf', 'father')]),
    ('two retired parents', dict(father='retired', mother='retired'), ['father', 'mother'],
     [('salary_slip', 'father')]),
    ('retired father and a working brother', dict(others=[('brother', 'factory')]),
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


def complete_salary_case(when, stage='profile_complete'):
    """A complete case (every part of ``services.application_completeness``): the brother works and
    is ticked with his IC and payslip, the retired father is not ticked and has no paper."""
    app = _worker(_case(when, ticks=['brother'], stage=stage, others=[('brother', 'factory')],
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
