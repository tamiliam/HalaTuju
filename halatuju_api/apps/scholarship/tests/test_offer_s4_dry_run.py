"""The S4 production dry run (`eval/offer_s4_dry_run.py`): one read-only transaction, always rolled
back, no write ever sent, Storage / Gemini / the meter unreachable, ids and outcomes only in its output.

Synthetic twins only (`test_no_gitignored_corpus.py`): invented people and letters in a temp corpus; the
"database" is the test SQLite (with `--allow-sqlite`) or a fake cursor. Never production."""
import json
import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import vision
from apps.scholarship.eval import offer_s4_dry_run as dr
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application
from apps.scholarship.tests.test_offer_course_match import BPP, UPM, seed_realign_catalogue


class _FakeCursor:
    def __init__(self, read_only='on'):
        self.sql, self.read_only = [], read_only

    def execute(self, sql, params=None):
        self.sql.append(sql)

    def fetchone(self):
        return (self.read_only,)


class GuardTest(SimpleTestCase):
    def _pass(self, sql):
        return dr.refuse_writes(lambda *a: 'ran', sql, (), False, {})

    def test_reads_pass(self):
        for sql in ('SELECT 1', '  select * from x', 'WITH a AS (SELECT 1) SELECT * FROM a', 'SHOW x',
                    'SET TRANSACTION READ ONLY', 'SAVEPOINT s1', 'RELEASE SAVEPOINT s1'):
            self.assertEqual(self._pass(sql), 'ran', sql)

    def test_every_write_and_any_other_set_is_refused_before_the_server(self):
        for sql in ('INSERT INTO x VALUES (1)', 'UPDATE x SET a=1', 'DELETE FROM x', 'TRUNCATE x',
                    'CREATE TABLE y (a int)', 'ALTER TABLE x ADD b int', 'DROP TABLE x', 'GRANT ALL ON x TO y',
                    'SET default_transaction_read_only = on', 'SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY',
                    'WITH d AS (DELETE FROM x RETURNING 1) SELECT * FROM d', 'COPY x TO STDOUT', 'LOCK TABLE x'):
            with self.assertRaises(dr.WriteRefused, msg=sql):
                self._pass(sql)

    def test_the_first_statement_makes_the_transaction_read_only_and_proves_it(self):
        cur = _FakeCursor()
        dr.begin_read_only(cur)
        self.assertEqual(cur.sql, ['SET TRANSACTION READ ONLY', 'SHOW transaction_read_only'])
        with self.assertRaises(dr.WriteRefused):
            dr.begin_read_only(_FakeCursor(read_only='off'))

    def test_no_session_level_setting_is_ever_sent(self):
        src = open(dr.__file__, encoding='utf-8').read()
        self.assertNotIn('default_transaction_read_only', src)
        self.assertNotIn('set_session', src)
        self.assertNotIn('autocommit', src)

    def test_postgres_is_required_without_the_test_flag(self):
        with self.assertRaises(dr.WriteRefused):
            with dr.read_only_rollback():
                pass


class SessionTest(TestCase):
    def test_a_write_inside_the_session_is_refused(self):
        app = make_application('submitted')
        with self.assertRaises(dr.WriteRefused):
            with dr.read_only_rollback(allow_sqlite=True):
                ApplicantDocument.objects.create(application=app, doc_type='offer_letter', storage_path='x')
        self.assertFalse(ApplicantDocument.objects.filter(storage_path='x').exists())

    def test_the_transaction_is_rolled_back_on_success_and_on_error(self):
        with mock.patch('django.db.transaction.set_rollback') as rb:
            with dr.read_only_rollback(allow_sqlite=True):
                pass
            rb.assert_called_once_with(True)
        with mock.patch('django.db.transaction.set_rollback') as rb:
            with self.assertRaises(RuntimeError):
                with dr.read_only_rollback(allow_sqlite=True):
                    raise RuntimeError('boom')
            rb.assert_called_once_with(True)

    def test_storage_gemini_and_the_meter_are_unreachable(self):
        from apps.scholarship import usage
        with dr.read_only_rollback(allow_sqlite=True):
            for call in (lambda: vision._fetch_image_bytes('x'), lambda: vision._call_gemini_json('p', {}),
                         lambda: usage.record_usage('gemini')):
                with self.assertRaises(dr.Unreachable):
                    call()


class RunTest(TestCase):
    """End to end on invented letters: stored vs S4, ids and outcomes only, the rows untouched."""

    @classmethod
    def setUpTestData(cls):
        seed_realign_catalogue()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self._tmp.name, 'snapshots'))
        self.app = make_application('submitted', chosen_pathway='university', chosen_programme={
            'course_id': 'UP4310001', 'course_name': 'Diploma Pembangunan Manusia'})
        prof = self.app.profile
        self.stored = {'candidate_name': prof.name, 'candidate_nric': prof.nric.replace('-', ''),
                       'programme': 'DIPLOMA PEMBANGUNAN MANUSIA', 'institution': 'KOLEJ SRI RAJANG',
                       'issuer': BPP}
        self.doc = ApplicantDocument.objects.create(
            application=self.app, doc_type='offer_letter', storage_path=f'{self.app.id}/offer/x',
            vision_fields={'fields': dict(self.stored), 'authenticity': {'status': 'genuine'},
                           'student_verdict': 'ok', 'warnings': [], 'error': ''},
            vision_run_at=timezone.now())
        self.key = f'offer_letter__a{self.app.id}__d{self.doc.id}'
        s4 = {**self.stored, 'institution': UPM, 'campus': 'KAMPUS BINTULU',
              'reporting_venue': 'KOLEJ SRI RAJANG'}
        with open(os.path.join(self._tmp.name, 'snapshots', self.key + dr.S4_SUFFIX), 'w', encoding='utf-8') as fh:
            json.dump({'fields': s4}, fh)

    def tearDown(self):
        self._tmp.cleanup()

    def test_stored_and_s4_are_planned_side_by_side_and_nothing_changes(self):
        lines = []
        rc = dr.main(['--eval-dir', self._tmp.name, '--allow-sqlite'], out=lines.append)
        self.assertEqual(rc, 0)
        self.doc.refresh_from_db()
        self.app.refresh_from_db()
        self.assertEqual(self.doc.vision_fields['fields'], self.stored)          # the row is untouched
        self.assertEqual(self.app.chosen_programme['course_id'], 'UP4310001')
        rows, totals = dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                              out=lambda *_: None)
        r = rows[self.key]
        self.assertEqual((r['doc'], r['app'], r['live']), (self.doc.id, self.app.id, True))
        self.assertEqual(r['stored']['ticks']['name'], r['s4']['ticks']['name'])
        self.assertEqual(r['stored']['ticks']['ic'], r['s4']['ticks']['ic'])
        self.assertEqual(totals['letters'], 1)
        self.assertEqual((r['stored']['not_offer_dated'], totals['not_offer_dated:s4']), (False, 0))
        self.assertEqual(dr.S4_SUFFIX, '.fresh_s4d.json')               # the final reader's caches
        text = '\n'.join(lines).upper()
        prof = self.app.profile
        for secret in (prof.name.upper(), prof.nric.replace('-', ''), 'SRI RAJANG', 'BINTULU', 'PEMBANGUNAN'):
            self.assertNotIn(secret, text)
        self.assertIn(f'doc={self.doc.id}', text.lower())
        self.assertTrue(lines[-1].startswith('totals: '))

    def test_the_money_ruling_reach_is_counted(self):
        self.doc.vision_fields = {**self.doc.vision_fields, 'authenticity': {'status': 'not_offer_letter'},
                                  'fields': {**self.stored, 'intake': 'SESI 2025/2026'}}
        self.doc.save(update_fields=['vision_fields'])
        rows, totals = dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                                  out=lambda *_: None)
        self.assertTrue(rows[self.key]['stored']['not_offer_dated'])
        self.assertEqual(totals['not_offer_dated:stored'], 1)

    def _cache(self, **extra):
        path = os.path.join(self._tmp.name, 'snapshots', self.key + dr.S4_SUFFIX)
        data = json.load(open(path, encoding='utf-8'))
        data.update(extra)
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(data, fh)

    def test_the_guard_is_reapplied_with_the_production_profile_ic(self):
        prof_ic = self.app.profile.nric
        self._cache(fields={**self.stored, 'candidate_nric': '', 'candidate_nric_source': 'none'},
                    raw_identity={'candidate_nric': prof_ic, 'candidate_nric_source': 'other'},
                    offer_reader_inputs={'nric_check': 'blanked_uncorroborated', 'text_layer_chars': 0})
        rows, totals = dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                                  out=lambda *_: None)
        r = rows[self.key]
        self.assertEqual(r['ic_guard'], 'reguarded:kept_corroborated')
        self.assertEqual(r['s4']['ticks']['ic'], 'match')                 # what production would record
        self.assertEqual(totals['ic_guard:reguarded'], 1)

    def test_an_older_cache_replays_its_blank_and_says_so(self):
        self._cache(fields={**self.stored, 'candidate_nric': ''},
                    offer_reader_inputs={'nric_check': 'blanked_uncorroborated'})
        self._write_answer(self.app.profile.nric)
        lines = []
        rows, totals = dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                                  out=lines.append)
        r = rows[self.key]
        self.assertEqual((r['ic_guard'], r['s4']['ticks']['ic']), ('no_raw_read', 'unreadable'))
        self.assertEqual(r['eval_blank_printed_is_profile'], 'yes')
        self.assertEqual(totals['eval_blank:blanked_uncorroborated:printed_is_profile=yes'], 1)
        self.assertNotIn(self.app.profile.nric.replace('-', ''), ' '.join(lines))

    def _write_answer(self, nric):
        with open(os.path.join(self._tmp.name, 'snapshots', self.key + '.offer_expect.json'), 'w', encoding='utf-8') as fh:
            json.dump({'candidate_nric': nric}, fh)

    def test_a_key_with_no_document_is_counted_not_guessed(self):
        lines = []
        dr.dry_run(self._tmp.name, ['offer_letter__a1__d999999'],
               session=lambda: dr.read_only_rollback(allow_sqlite=True), out=lines.append)
        self.assertIn('no_document=1', lines[-1])

    def test_the_money_reach_is_counted_changed_or_unchanged_without_a_value(self):
        self._cache(fields={**self.stored, 'reporting_date': '8 Jun 2031', 'intake': 'SESI 2031/2032'})
        lines = []
        rows, totals = dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                                  out=lines.append)
        r = rows[self.key]
        self.assertEqual(r['money'], ['money:reporting_date', 'money:intake_year'])
        self.assertEqual((totals['money:changed'], totals['money:reporting_date']), (1, 1))
        self.assertNotIn('_money', r['stored'])
        self.assertNotIn('2031', ' '.join(lines))                       # the dates themselves never print

    def test_campus_tokens_never_print_a_name(self):
        self.assertEqual(dr.campus_token({'institution_id': 'RA-UPM', 'institution': UPM}), 'RA-UPM')
        tok = dr.campus_token({'institution': UPM})
        self.assertTrue(tok.startswith('h:') and 'PUTRA' not in tok.upper())
        self.assertEqual(dr.campus_token({}), '-')


class S5Test(TestCase):
    """The S5 caches (`offer_s5_caches.py`) and the dry run on them: the lock re-derived against the LIVE row
    with the PRODUCTION profile IC, a fallback flagged as a guess, a new wrong-person red counted."""

    def setUp(self):
        from apps.scholarship.tests.test_offer_exact import NAME, NRIC, matric
        from apps.scholarship.tests.test_offer_replay import _Corpus
        self._tmp = tempfile.TemporaryDirectory()
        self.c = _Corpus(self._tmp.name)
        self.app = make_application('submitted')
        self.app.profile.name = NAME
        self.app.profile.save(update_fields=['name'])
        self.doc = ApplicantDocument.objects.create(
            application=self.app, doc_type='offer_letter', storage_path=f'{self.app.id}/offer/x',
            vision_fields={'fields': {'campus': 'STALE', 'reporting_date': '1 Jan 2031'}, 'capture': 'ai',
                           'authenticity': {'status': 'genuine', 'doc_seen': 'matriculation'}},
            vision_run_at=timezone.now())
        self.key = f'offer_letter__a{self.app.id}__d{self.doc.id}'
        self.c.letter(self.key, {'campus': 'STALE'}, route='vision', text=matric())
        self.nric = NRIC

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self):
        from apps.scholarship.eval import offer_s5_caches as s5
        s5.build(self._tmp.name, write=True)
        return dr.dry_run(self._tmp.name, [self.key], session=lambda: dr.read_only_rollback(allow_sqlite=True),
                          out=lambda *_: None, suffix='.s5_exact.json')

    def _profile_ic(self, nric):
        self.app.profile.nric = nric
        self.app.profile.save(update_fields=['nric'])

    def test_a_lock_is_rederived_with_the_production_ic_over_the_live_row(self):
        self._profile_ic(self.nric.replace('-', ''))
        rows, totals = self._run()
        r = rows[self.key]
        self.assertEqual(r['ic_guard'], 's5:kept_profile')
        self.assertEqual((r['s4']['ticks']['ic'], r['new_red']), ('match', []))
        self.assertIn('money:reporting_date', r['money'])               # 1 Jan -> the letter's date
        self.assertEqual(dr.s4_keys(self._tmp.name, '.s5_exact.json'), [self.key])
        self.assertEqual(totals['ic_guard:s5'], 1)

    def test_another_persons_labelled_ic_is_counted_as_a_new_red(self):
        self._profile_ic('000101141111')
        rows, totals = self._run()
        self.assertEqual(rows[self.key]['new_red'], ['ic'])
        self.assertEqual(totals['new_red:ic'], 1)

    def test_a_stored_exact_read_that_no_longer_locks_is_a_flagged_guess(self):
        from apps.scholarship.tests.test_offer_replay import UNIVERSITY_TWIN
        self.c.letter(self.key, {'campus': 'STALE'}, route='vision', text=UNIVERSITY_TWIN)
        self.c._json(self.key + '.json', {'vision_fields': {'fields': {'campus': 'STALE'}, 'capture': 'deterministic'}})
        rows, totals = self._run()
        self.assertEqual(rows[self.key]['ic_guard'], 'fallback:stored_unchanged_no_ai_read')
        self.assertEqual(totals['ic_guard:fallback'], 1)

    def test_the_cache_step_prints_counts_and_keys_only_and_writes_only_with_write(self):
        from apps.scholarship.eval import offer_s5_caches as s5
        lines = []
        self.assertEqual(s5.main(['--eval-dir', self._tmp.name], out=lines.append), 0)
        self.assertIn('locked 1', lines[0])
        self.assertFalse(os.path.exists(os.path.join(self.c.snap, self.key + s5.SUFFIX)))
        s5.main(['--eval-dir', self._tmp.name, '--write'], out=lines.append)
        rec = json.load(open(os.path.join(self.c.snap, self.key + s5.SUFFIX), encoding='utf-8'))
        self.assertEqual((rec['s5'], rec['fields']['campus']), ('locked', ''))
        for secret in ('ZORBEX', 'QUENTARO', self.nric[:6]):
            self.assertNotIn(secret, ' '.join(lines).upper())
