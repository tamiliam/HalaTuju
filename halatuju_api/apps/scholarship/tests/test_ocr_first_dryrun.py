"""The OCR-first dry-run harness (`eval/ocr_first_dryrun.py`) on three INVENTED letters in a temp folder
(S0, 2026-11-18). No real person, no corpus (`test_no_gitignored_corpus.py`), no database: the course
matcher is a fake."""
import contextlib
import io
import json
import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import offer_exact
from apps.scholarship.eval import ocr_first_dryrun as dr
from apps.scholarship.eval import offer_replay as rp
from apps.scholarship.tests.test_offer_exact import COLLEGE, NAME, NRIC, matric
from apps.scholarship.tests.test_offer_replay import IPG_NAMES, PISMP_TWIN, UNIVERSITY_TWIN, _answer, _Corpus

K1, K2, K3 = 'offer_letter__a1__d1', 'offer_letter__a2__d2', 'offer_letter__a3__d3'


def _stored():
    return {'candidate_name': NAME, 'candidate_nric': NRIC, 'institution_as_printed': COLLEGE}


class DryRunHarnessTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        c = _Corpus(tmp.name)
        c.letter(K1, _stored(), route='vision', text=matric(), answer=_answer(institution_as_printed=COLLEGE))
        c.letter(K2, _stored(), route='vision', text=matric(),
                 answer=_answer(institution_as_printed='KOLEJ MATRIKULASI LAIN'))      # rules read it wrong
        c.letter(K3, _stored(), seen='ua_offer', route='vision', text=UNIVERSITY_TWIN,
                 answer=_answer(institution_as_printed='Universiti Qorvane', programme='Ijazah'))
        self.c = c
        self.split = os.path.join(tmp.name, 'split.json')
        with open(self.split, 'w', encoding='utf-8') as f:
            json.dump({'heldout': [K1, K2, K3]}, f)

    def summary(self, split='heldout'):
        return dr.dryrun_summary(self.c.dir, self.c.snap, split, self.split, matcher=lambda *a, **k: None,
                                 campuses=IPG_NAMES)          # TD-841: the list main would read, given

    def test_lane_table_counts_and_buckets(self):
        lanes = {row['lane']: row for row in self.summary()['offers']}
        matric_lane = lanes['matriculation']
        self.assertEqual((matric_lane['docs'], matric_lane['locked']), (2, 2))
        self.assertEqual(matric_lane['status'], 'fail')                      # 2 documents: far below 20
        self.assertIn("only 2 held-out documents locked", matric_lane["why"])
        self.assertEqual(matric_lane['fields']['institution']['exact'], 1)
        self.assertEqual(matric_lane['fields']['institution']['wrong'], 1)
        self.assertEqual(matric_lane['wrong'], {'institution': 1})
        self.assertIn('1 wrong institution', matric_lane['why'])

    def test_issuer_without_parser_is_no_rules_yet(self):
        lane = next(r for r in self.summary()['offers'] if r['lane'] != 'matriculation')
        self.assertEqual(lane['status'], 'no rules yet')
        self.assertEqual(lane['locked'], 0)

    def test_dev_only_lane_is_informational_never_pass(self):
        with open(self.split, 'w', encoding='utf-8') as f:
            json.dump({'heldout': []}, f)
        lane = next(r for r in self.summary('dev')['offers'] if r['lane'] == 'matriculation')
        self.assertEqual(lane['status'], 'informational (not held-out)')

    def test_dev_split_is_empty_when_all_are_heldout(self):
        self.assertEqual(self.summary('dev')['offers'], [])

    def test_report_prints_counts_only(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            dr.print_report(self.summary())
        text = out.getvalue()
        self.assertIn('LANE TABLE', text)
        self.assertIn('no rules yet', text)
        for secret in (NAME, NRIC, COLLEGE):
            self.assertNotIn(secret, text)


class IpgCampusListTests(SimpleTestCase):
    """TD-841 review r2: the dry run reads the IPG campus list ONCE and only from ``--catalogue-db``; an empty list
    makes the pismp lane "not measured", never a Gate 1 count of the empty:campus refusals it caused."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c = _Corpus(tmp.name)
        for key in (K1, K2):            # two PISMP text-layer letters: the old code read the list per letter
            self.c.letter(key, _stored(), ext='pdf', route='text_layer', text=PISMP_TWIN,
                          answer=_answer(family='pismp', institution_as_printed='Institut Pendidikan Guru',
                                         institution_campus='Kampus Zorbex', stream=None,
                                         programme='Ijazah Sarjana Muda Perguruan'))
        self.split = os.path.join(tmp.name, 'split.json')
        with open(self.split, 'w', encoding='utf-8') as f:
            json.dump({'heldout': [K1, K2]}, f)
        self.no_snap = os.path.join(tmp.name, 'no_snapshots_here')
        self.per_letter = mock.MagicMock(side_effect=AssertionError('a letter read the IPG list itself'))

    def pismp(self, summary):
        return next(r for r in summary['offers'] if r['lane'] == 'pismp')

    def test_an_empty_list_makes_the_pismp_lane_not_measured(self):
        with mock.patch.object(offer_exact, 'ipg_campus_names', self.per_letter):
            lane = self.pismp(dr.dryrun_summary(self.c.dir, '', 'heldout', self.split, None, campuses=()))
            judged = self.pismp(dr.dryrun_summary(self.c.dir, '', 'heldout', self.split, None, campuses=IPG_NAMES))
        self.assertEqual((lane['status'], lane['why']), (rp.NOT_MEASURED, rp.CAMPUS_NOT_MEASURED))
        self.assertEqual(lane['docs'], 2)
        self.assertNotEqual(judged['status'], rp.NOT_MEASURED)          # a list given: Gate 1 judges the lane
        self.per_letter.assert_not_called()

    def run_main(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = dr.main(['--eval-dir', self.c.dir, '--split-file', self.split, '--snap-dir', self.no_snap,
                          '--json', *extra])
        self.assertEqual(rc, 0)
        return json.loads(out.getvalue())

    def test_without_catalogue_db_nothing_reads_the_database(self):
        # SimpleTestCase already makes any query raise; the mocks prove no code path even ASKS for the list.
        with mock.patch.object(dr, 'setup_django', return_value=None) as setup, \
                mock.patch.object(dr, 'ipg_campus_names', self.per_letter), \
                mock.patch.object(offer_exact, 'ipg_campus_names', self.per_letter), \
                mock.patch.object(rp, 'ipg_campus_names', self.per_letter):
            s = self.run_main()
        setup.assert_called_once_with(None)
        self.per_letter.assert_not_called()
        self.assertEqual((s['ipg_campus_list']['count'], s['ipg_campus_list']['pismp_campus']), (0, rp.NOT_MEASURED))
        self.assertEqual(self.pismp(s)['status'], rp.NOT_MEASURED)

    def test_with_catalogue_db_the_list_is_read_once(self):
        db = os.path.join(self.c.dir, 'catalogue.sqlite3')
        with mock.patch.object(dr, 'setup_django', return_value=None) as setup, \
                mock.patch.object(dr, 'ipg_campus_names', return_value=IPG_NAMES) as once, \
                mock.patch.object(offer_exact, 'ipg_campus_names', self.per_letter):
            s = self.run_main('--catalogue-db', db)
        setup.assert_called_once_with(db)
        once.assert_called_once_with()
        self.per_letter.assert_not_called()
        self.assertEqual(s['ipg_campus_list']['count'], 2)
        self.assertNotEqual(self.pismp(s)['status'], rp.NOT_MEASURED)


class SetupDjangoDatabaseTests(SimpleTestCase):
    """Review r3 (owner-approved round 4): ``setup_django`` replaces the default database entry BEFORE
    ``django.setup()`` (whose ``ready()`` reads the courses tables). Without ``--catalogue-db`` it is an in-memory
    sqlite database, so a DATABASE_URL in the shell can never point the dry run at a server database."""
    SERVER = {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'postgres', 'HOST': 'db.invalid.example'}

    def _setup(self, catalogue_db):
        from django.conf import settings
        seen = {}

        def fake_setup():               # what ready() would connect to, captured at setup time
            seen.update(settings.DATABASES['default'])
        # a copy of the settings: the test runner's own database entry is never touched
        with mock.patch.object(settings, 'DATABASES', {'default': dict(self.SERVER)}), \
                mock.patch.dict(os.environ, {'DATABASE_URL': 'postgresql://u:p@db.invalid.example:5432/postgres'}), \
                mock.patch('django.setup', side_effect=fake_setup) as setup:
            got = dr.setup_django(catalogue_db)
        setup.assert_called_once_with()
        return got, seen

    def test_no_catalogue_db_runs_on_an_in_memory_database_whatever_the_database_url(self):
        got, seen = self._setup(None)
        self.assertIsNone(got)
        self.assertEqual(seen, {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'})

    def test_a_catalogue_db_is_that_sqlite_file_whatever_the_database_url(self):
        db = os.path.join(tempfile.gettempdir(), 'catalogue_never_opened.sqlite3')
        with mock.patch('apps.scholarship.offer_course_match.match_offer_course') as matcher:
            got, seen = self._setup(db)
        self.assertIs(got, matcher)
        self.assertEqual(seen, {'ENGINE': 'django.db.backends.sqlite3', 'NAME': os.path.abspath(db)})


class GateLaneTests(SimpleTestCase):
    """`gate_lane` on hand-made lane totals: course not measured, and the split."""

    def lane(self, **over):
        lane = dr._new_lane('universiti qorvane', True)
        lane.update({'docs': 30, 'locked': 30, 'core_right': 180, 'core_total': 180})
        lane['course']['unique'] = 30
        lane.update(over)
        return lane

    def test_clean_lane_passes_on_heldout(self):
        self.assertEqual(dr.gate_lane(self.lane())[0], 'pass')

    def test_course_not_run_fails_a_university_lane(self):
        lane = self.lane()
        lane['course']['unique'], lane['course']['not_run'] = 0, 30
        status, why = dr.gate_lane(lane)
        self.assertEqual(status, 'fail')
        self.assertIn('course match not run', why)

    def test_not_heldout_never_passes(self):
        status, why = dr.gate_lane(self.lane(), heldout=False)
        self.assertEqual(status, 'informational (not held-out)')
        self.assertEqual(why, 'would pass Gate 1')

    def test_coverage_floor_counts_locked_not_docs(self):
        status, why = dr.gate_lane(self.lane(docs=40, locked=19))
        self.assertEqual(status, 'fail')
        self.assertIn('only 19', why)
