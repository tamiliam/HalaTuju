"""Request #90 P2a: the band-shift report (key document v1.1, request #90). Synthetic data only.

Pure tests feed ``tally`` / ``render_report`` made-up rows; the command tests run it end to end on factory
applications (no stored reads beyond the factories', no AI, no storage) and check the output carries no
name, IC number or email.
"""
import io
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.scholarship.card_blocks import IDENTITY_UNVERIFIABLE, PATHWAY_OFFER_NOT_OFFICIAL_STPM
from apps.scholarship.fact_bands import CERTAIN, PROBABLE, UNVERIFIABLE
from apps.scholarship.management.commands import band_shift_report as R
from apps.scholarship.tests.factories import create_document, make_application

CMD = 'apps.scholarship.management.commands.band_shift_report.compare_case'


def row(i, submitted=False, old=None, new=None, old_codes=(), new_codes=(), unguarded=None):
    old = old or {}
    new = new or {}
    return {'id': i, 'submitted': submitted,
            'old_bands': {c: old.get(c, CERTAIN) for c in ('identity', 'academic', 'pathway')},
            'new_bands': {c: new.get(c, CERTAIN) for c in ('identity', 'academic', 'pathway')},
            'old_codes': list(old_codes), 'new_codes': list(new_codes),
            'unguarded_codes': list(new_codes if unguarded is None else unguarded)}


class TallyTests(SimpleTestCase):
    def test_the_matrix_splits_open_and_submitted(self):
        t = R.tally([row(1, old={'identity': PROBABLE}, new={'identity': UNVERIFIABLE}),
                     row(2, old={'identity': PROBABLE}, new={'identity': UNVERIFIABLE}),
                     row(3, submitted=True, old={'identity': PROBABLE}, new={'identity': CERTAIN})])
        self.assertEqual(t['matrix'][('identity', 'open')][(PROBABLE, UNVERIFIABLE)], 2)
        self.assertEqual(t['matrix'][('identity', 'submitted')][(PROBABLE, CERTAIN)], 1)
        self.assertEqual(t['matrix'][('academic', 'open')][(CERTAIN, CERTAIN)], 2)
        self.assertEqual((t['open'], t['submitted'], t['changed']['identity']), (2, 1, 1))

    def test_gain_and_lose_blocks_by_reason(self):
        t = R.tally([row(1, new_codes=[IDENTITY_UNVERIFIABLE]),
                     row(2, old_codes=['offer_letter_unreadable']),
                     row(3, new_codes=[PATHWAY_OFFER_NOT_OFFICIAL_STPM])])
        self.assertEqual((t['gain']['identity'], t['gain']['pathway'], t['lose']['pathway']), (1, 1, 1))
        self.assertEqual(t['gain_reason'][IDENTITY_UNVERIFIABLE], 1)
        self.assertEqual(t['lose_reason']['offer_letter_unreadable'], 1)
        self.assertEqual(t['contested'][PATHWAY_OFFER_NOT_OFFICIAL_STPM], [3])

    def test_a_block_kept_is_neither_gained_nor_lost(self):
        t = R.tally([row(1, old_codes=['ic_missing'], new_codes=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual((sum(t['gain'].values()), sum(t['lose'].values())), (0, 0))

    def test_submitted_added_blocks(self):
        t = R.tally([row(7, submitted=True, new_codes=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual(t['added_ids'], [7])
        self.assertIn('submitted_added_blocks=1', R.render_report(t))
        t = R.tally([row(8, submitted=True, unguarded=[IDENTITY_UNVERIFIABLE])])
        self.assertEqual((t['added_ids'], t['would_block']), ([], 1))
        self.assertEqual(R.render_report(t)[-1], 'submitted_added_blocks=0')

    def test_the_shown_band(self):
        self.assertIsNone(R._shown_band(None))
        self.assertEqual(R._shown_band({'band': CERTAIN, 'waiting': True}), R.WAITING)
        self.assertEqual(R._shown_band({'band': UNVERIFIABLE, 'waiting': True}), UNVERIFIABLE)


class CommandTests(TestCase):
    def _run(self, *args):
        out = io.StringIO()
        call_command('band_shift_report', '--allow-sqlite', *args, stdout=out)
        return out.getvalue()

    def test_runs_read_only_and_prints_no_personal_data(self):
        open_app = make_application('shortlisted')
        done = make_application('profile_complete')
        create_document(open_app, 'ic', storage_path='test/ic.jpg')
        text = self._run('--ids', f'{open_app.id},{done.id}')
        self.assertIn('submitted_added_blocks=0', text)
        self.assertIn('errors=0', text)
        self.assertIn(f'{open_app.id}\topen\tidentity', text)
        for app in (open_app, done):
            p = app.profile
            for value in (p.name, p.nric, p.nric.replace('-', ''), getattr(p, 'email', '') or 'x@x.invalid'):
                with self.subTest(value=value):
                    self.assertNotIn(value, text)
        self.assertNotIn('ic.jpg', text)

    def test_exit_1_when_a_submitted_case_would_be_blocked_anew(self):
        done = make_application('profile_complete')
        fake = row(done.id, submitted=True, new_codes=[IDENTITY_UNVERIFIABLE])
        with mock.patch(CMD, return_value=fake), self.assertRaises(SystemExit) as caught:
            self._run()
        self.assertEqual(caught.exception.code, 1)

    def test_refuses_sqlite_without_the_test_flag(self):
        from apps.scholarship.eval.offer_s4_dry_run import WriteRefused
        with self.assertRaises(WriteRefused):
            call_command('band_shift_report', stdout=io.StringIO())
