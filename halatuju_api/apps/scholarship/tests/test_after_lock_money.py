"""Scratch: adversarial review round 3, money papers. Never committed. Runs on e395dbd5e too.

``OUT`` lines print the observed result so the two commits can be compared side by side.
"""
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.core.management import call_command
from django.utils import timezone

from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.resolution import doc_match_verdict, sync_resolution_items
from apps.scholarship.tests.factories import create_document
from apps.scholarship.tests.test_ask_open_no_refiling import (
    FATHER, FATHER_NRIC, MOTHER, MOTHER_NRIC, ProofAskBase, _epf, _slip)

STRANGER, STRANGER_NRIC = 'Chong Wei Ming', '000101-08-5333'
OTHER_NRIC = '010101-14-5999'                 # nothing like the father's number
ONE_OFF = '030303-10-5117'
BEFORE, AFTER = 'interviewing', 'awaiting_qc'


def J(vf, status='genuine', **more):
    return {**vf, 'authenticity': {'status': status, **more}}


def _month(vf, back):
    day = timezone.now().replace(day=1)
    for _ in range(back):
        day = (day - timedelta(days=1)).replace(day=1)
    m = day.strftime('%m/%Y')
    vf['fields'].update(month=m, period=m)
    return vf


def slip(name, nric='', back=0, status='genuine'):
    return J(_month(_slip(name, nric), back), status)


def str_(name, nric, status='Lulus', auth='genuine', year=None):
    return J({'fields': {'recipient_name': name, 'recipient_nric': nric, 'status': status,
                         'year': str(year or timezone.now().year)}, 'student_verdict': 'ok', 'error': ''}, auth)


class Base(ProofAskBase):
    def over(self, stage, doc_type, good, new, *, member='father', good_member=None, good_code='officer_9',
             ask_member=None):
        app, client = self._household(stage)
        ask = self._ask(app, doc_type, ask_member if ask_member is not None else member)
        old = self._live(app, doc_type, member if good_member is None else good_member, good, request_code=good_code)
        doc, answer = self._send(app, client, doc_type, member, 'officer_1', new)
        ask.refresh_from_db()
        old.refresh_from_db()
        self.app, self.client2 = app, client
        out = {'old_live': old.superseded_at is None, 'new_live': doc.superseded_at is None, 'ask': ask.status,
               'verdict': answer['match_verdict'], 'attempts': (ask.params or {}).get('attempts', 0)}
        print('OUT', self.id().rsplit('.', 1)[1], stage, doc_type, out)
        return out


class T1SameNameOtherNumber(Base):
    """Attack 1: another man with the father's name."""

    def test_a_payslip_other_number_over_his_good_one(self):
        for dt, mk in (('salary_slip', slip), ('epf', lambda n, i, b=0: J(_epf(n, i)))):
            with self.subTest(dt):
                o = self.over(AFTER, dt, mk(FATHER, FATHER_NRIC, 1), mk(FATHER, OTHER_NRIC))
                self.assertTrue(o['old_live'])
                self.assertEqual(o['ask'], 'open')

    def test_b_payslip_other_number_over_his_suspect_one(self):
        o = self.over(AFTER, 'salary_slip', slip(FATHER, FATHER_NRIC, 1, 'suspect'), slip(FATHER, OTHER_NRIC))
        self.assertTrue(o['old_live'])

    def _epf_ask(self, vf, live=None, stage=AFTER):
        app, client = self._household(stage)
        ask = self._proof_ask(app)
        old = self._live(app, 'epf', 'father', live) if live else None
        doc, answer = self._send_epf(app, client, 'father', vf)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        sync_resolution_items(app)
        sync_check2_queries(app)
        ask.refresh_from_db()
        if old:
            old.refresh_from_db()
        out = {'type': doc.doc_type, 'live': doc.superseded_at is None, 'verdict': answer['match_verdict'],
               'ask': ask.status, 'params': ask.params, 'old': old and old.superseded_at is None}
        print('OUT', self.id().rsplit('.', 1)[1], stage, out)
        return out

    def test_c_epf_other_number_does_not_close_the_proof_ask(self):
        self.assertEqual(self._epf_ask(_epf(FATHER, OTHER_NRIC))['ask'], 'open')

    def test_d_epf_other_number_does_not_push_out_his_unread_figure_epf(self):
        self.assertTrue(self._epf_ask(_epf(FATHER, OTHER_NRIC), _epf(FATHER, FATHER_NRIC, share=''))['old'])

    def test_d2_epf_other_number_over_his_suspect_epf(self):
        self.assertTrue(self._epf_ask(J(_epf(FATHER, OTHER_NRIC)), J(_epf(FATHER, FATHER_NRIC), 'suspect'))['old'])

    def test_e_misread_epf_that_settles_nothing_still_counts_a_try(self):
        for label, vf in (('no figure', _epf(FATHER, ONE_OFF, share='')),
                          ('unreadable', _epf(FATHER, ONE_OFF, share='', verdict='unreadable')),
                          ('suspect', J(_epf(FATHER, ONE_OFF), 'suspect'))):
            with self.subTest(label):
                o = self._epf_ask(vf)
                if o['ask'] == 'open':
                    self.assertEqual((o['params'] or {}).get('attempts'), 1)

    def test_e2_clean_epf_that_settles_nothing_counts_a_try(self):
        o = self._epf_ask(_epf(FATHER, FATHER_NRIC, share=''))
        if o['ask'] == 'open':
            self.assertEqual((o['params'] or {}).get('attempts'), 1)

    def test_f_payslip_other_number_empty_slot(self):
        app, client = self._household()
        ask = self._proof_ask(app)
        res = {}
        for label, vf in (('same name other number', slip(FATHER, OTHER_NRIC)), ('stranger', slip(STRANGER, STRANGER_NRIC))):
            app, client = self._household()
            ask = self._proof_ask(app)
            doc, answer = self._send(app, client, 'salary_slip', 'father', '', vf)
            app = ScholarshipApplication.objects.get(pk=app.pk)
            sync_check2_queries(app)
            ask.refresh_from_db()
            res[label] = (doc.superseded_at is None, answer['match_verdict'], ask.status)
        print('OUT empty slot payslip', res)
        self.assertEqual({v[2] for v in res.values()}, {'open'})


class T2T3Names(Base):
    def test_matrix(self):
        """New paper (genuine, newer) against his older genuine and his older suspect copy."""
        news = {'name clash no number': (STRANGER, ''), 'his number mangled name': ('RVNDRN K4NN4P', FATHER_NRIC),
                'nothing read': ('', ''), 'one word': ('Ravindran', FATHER_NRIC), 'one word no number': ('Ravindran', ''),
                'initials': ('K. Ravindran', FATHER_NRIC), 'initials no number': ('K. Ravindran', ''),
                'R Kannappan': ('R. Kannappan', FATHER_NRIC), 'one digit off': (FATHER, ONE_OFF),
                'one word, digit off': ('Ravindran', ONE_OFF), 'clean': (FATHER, FATHER_NRIC),
                'stranger his number': (STRANGER, FATHER_NRIC)}
        for stage in (BEFORE, AFTER):
            for label, who in news.items():
                for old in ('genuine', 'suspect'):
                    print('CASE', label, '| old copy', old)
                    self.over(stage, 'salary_slip', slip(FATHER, FATHER_NRIC, 2, old), slip(*who))

    def test_his_own_number_with_a_mangled_name_beats_a_suspect_copy(self):
        o = self.over(AFTER, 'salary_slip', slip(FATHER, FATHER_NRIC, 2, 'suspect'), slip('RVNDRN K4NN4P', FATHER_NRIC))
        self.assertTrue(o['new_live'])

    def test_misread_digit_newer_payslip_still_takes_over_after_the_lock(self):
        for dt, old, new in (('salary_slip', slip(FATHER, FATHER_NRIC, 8), slip(FATHER, ONE_OFF)),
                             ('epf', J(_epf(FATHER, FATHER_NRIC)), J(_epf(FATHER, ONE_OFF)))):
            with self.subTest(dt):
                self.assertTrue(self.over(AFTER, dt, old, new)['new_live'])

    def test_before_the_lock_misread_digit_newer_payslip_as_on_the_old_commit(self):
        for dt, old, new in (('salary_slip', slip(FATHER, FATHER_NRIC, 8), slip(FATHER, ONE_OFF)),
                             ('epf', J(_epf(FATHER, FATHER_NRIC)), J(_epf(FATHER, ONE_OFF)))):
            with self.subTest(dt):
                self.assertTrue(self.over(BEFORE, dt, old, new)['new_live'])

    def test_before_the_lock_a_strangers_newer_payslip_as_on_the_old_commit(self):
        self.assertTrue(self.over(BEFORE, 'salary_slip', slip(FATHER, FATHER_NRIC, 1), slip(STRANGER, STRANGER_NRIC))['new_live'])


class T4Ranking(Base):
    def test_stranger_never_wins(self):
        for dt in ('salary_slip', 'epf'):
            for old in ('genuine', 'suspect', 'not_salary'):
                for back in (0, 14):
                    with self.subTest((dt, old, back)):
                        good = slip(FATHER, FATHER_NRIC, back, old) if dt == 'salary_slip' else J(_epf(FATHER, FATHER_NRIC), old)
                        bad = slip(STRANGER, STRANGER_NRIC) if dt == 'salary_slip' else J(_epf(STRANGER, STRANGER_NRIC))
                        for code in ('', 'officer_1', 'officer_9'):
                            o = self.over(AFTER, dt, good, bad, good_code=code)
                            self.assertTrue(o['old_live'])
                            self.assertFalse(o['new_live'])
                            self.assertEqual(o['ask'], 'open')

    def test_two_family_copies(self):
        for stage in (BEFORE, AFTER):
            for code in ('', 'officer_1', 'officer_9'):
                o = self.over(stage, 'salary_slip', slip(FATHER, FATHER_NRIC, 2), slip(FATHER, FATHER_NRIC), good_code=code)
                self.assertEqual((o['old_live'], o['new_live'], o['ask']), (False, True, 'resolved'))
                self.over(stage, 'salary_slip', slip(FATHER, FATHER_NRIC), slip(FATHER, FATHER_NRIC, 2), good_code=code)

    def test_right_paper_after_a_stranger_took_an_empty_slot(self):
        for code in ('', 'officer_1', 'officer_9'):
            with self.subTest(code):
                o = self.over(AFTER, 'salary_slip', slip(STRANGER, STRANGER_NRIC), slip(FATHER, FATHER_NRIC, 2), good_code=code)
                self.assertEqual((o['new_live'], o['old_live'], o['ask']), (True, False, 'resolved'))


class T0Str(Base):
    """A stranger's STR after the lock against every shape of family STR on file."""

    def _run(self, stage, old, new, **kw):
        return self.over(stage, 'str', old, new, **kw)

    def test_held_whatever_the_old_one_is(self):
        y = timezone.now().year
        olds = {'clean': str_(FATHER, FATHER_NRIC), 'no ids read': str_('', ''),
                'number misread, name mangled': str_('RVNDRN', ONE_OFF), 'suspect': str_(FATHER, FATHER_NRIC, auth='suspect'),
                'rejected': str_(FATHER, FATHER_NRIC, 'Ditolak'), 'last year': str_(FATHER, FATHER_NRIC, year=y - 1)}
        for label, old in olds.items():
            for new_status in ('Lulus', 'Ditolak', 'Permohonan Diterima'):
                for gm in ('father', 'mother', ''):
                    for code in ('', 'officer_1', 'officer_9'):
                        with self.subTest(f'{label}/{new_status}/{gm}/{code}'):
                            print('CASE', label, new_status, repr(gm), repr(code))
                            o = self._run(AFTER, old, str_(STRANGER, STRANGER_NRIC, new_status), good_member=gm, good_code=code)
                            self.assertEqual((o['old_live'], o['new_live'], o['ask']), (True, False, 'open'))

    def test_ask_without_a_person(self):
        for code in ('', 'officer_1', 'officer_9'):
            for gm in ('father', 'mother', ''):
                with self.subTest((code, gm)):
                    o = self._run(AFTER, str_(FATHER, FATHER_NRIC), str_(STRANGER, STRANGER_NRIC), member='',
                                  good_member=gm, good_code=code, ask_member='')
                    self.assertEqual((o['old_live'], o['ask']), (True, 'open'))


class T5DecidedCases(Base):
    def _state(self, app):
        from apps.scholarship.verdict_engine import build_verdict
        app = ScholarshipApplication.objects.get(pk=app.pk)
        return (sorted(ApplicantDocument.objects.filter(application=app, superseded_at__isnull=True)
                       .values_list('id', 'household_member')), repr(build_verdict(app)))

    def _pair(self, stage, member='father', first=None, second=None, **kw):
        app, client = self._household(stage, **kw)
        a = self._live(app, 'salary_slip', 'father', first or slip(FATHER, FATHER_NRIC, 2, 'suspect'), request_code='officer_9')
        b = self._live(app, 'salary_slip', member, second or slip(STRANGER, STRANGER_NRIC), request_code='officer_1')
        return app, client, a, b

    def test_reads_move_nothing(self):
        for stage in ('awaiting_qc', 'recommended', 'awarded'):
            with self.subTest(stage):
                app, client, a, b = self._pair(stage)
                before = self._state(app)
                for _ in range(2):
                    fresh = ScholarshipApplication.objects.get(pk=app.pk)
                    sync_resolution_items(fresh)
                    sync_check2_queries(fresh)
                    client.get('/api/v1/scholarship/documents/')
                    client.get(f'/api/v1/scholarship/applications/{app.id}/')
                    from apps.scholarship.upload_read import run_pending
                    run_pending()
                self.assertEqual(before, self._state(app))

    @unittest.skip('step 3')    # rerun_rejudge after the lock
    def test_rerun_on_a_decided_case_moves_nothing(self):
        from apps.scholarship.rerun_rejudge import rejudge_after_rerun
        for stage in ('recommended', 'awarded'):
            app, client, a, b = self._pair(stage)
            kept = create_document(app, 'epf', household_member='father', storage_path='test/k', content_type='image/jpeg',
                                   vision_fields=_epf(FATHER, ONE_OFF), superseded_at=timezone.now())
            before = self._state(app)
            for d in (a, b, kept):
                rejudge_after_rerun(d)
            self.assertEqual(before, self._state(app))

    def test_backfill_command_on_a_decided_case(self):
        for stage in ('recommended', 'awarded'):
            with self.subTest(stage):
                app, client, a, b = self._pair(stage, member='', first=slip(FATHER, FATHER_NRIC, 2),
                                               second=slip('', FATHER_NRIC))
                before = self._state(app)
                call_command('backfill_untagged_income_docs', apply=True)
                print('OUT backfill', stage, 'moved', before[0] != self._state(app)[0], a.id, b.id, self._state(app)[0])

    def test_backfill_winner_differs(self):
        """A blank-tagged copy with the father's name and a misread digit, newer than his clean one."""
        app, client, a, b = self._pair('awarded', member='', first=slip(FATHER, FATHER_NRIC, 2), second=slip(FATHER, ONE_OFF))
        call_command('backfill_untagged_income_docs', apply=True)
        live = list(ApplicantDocument.objects.filter(application=app, doc_type='salary_slip', superseded_at__isnull=True)
                    .values_list('id', flat=True))
        print('OUT backfill misread', 'clean wins' if live == [a.id] else 'newer misread wins' if live == [b.id] else live)

    def test_unrelated_upload_moves_the_other_persons_papers(self):
        """After the lock a paper for the mother never touches the father's stored pair."""
        app, client, a, b = self._pair(AFTER)
        self._ask(app, 'salary_slip', 'mother')
        self._send(app, client, 'salary_slip', 'mother', 'officer_1', slip(MOTHER, MOTHER_NRIC))
        self.assertLive(a)
        self.assertLive(b)

    def test_a_held_wrong_paper_reshuffles_the_stored_pair(self):
        """A third, useless upload for the father collapses the stored pair: who stays?"""
        app, client, a, b = self._pair(AFTER)
        self._ask(app, 'salary_slip', 'father', code='officer_3')
        self._send(app, client, 'salary_slip', 'father', 'officer_3', slip('', '', 0, 'suspect'))
        print('OUT reshuffle', list(ApplicantDocument.objects.filter(
            application=app, doc_type='salary_slip', superseded_at__isnull=True).values_list('id', flat=True)), a.id, b.id)


class T6Pension(Base):
    def _pension(self, member='father'):
        p = patch('apps.scholarship.family_earners.reads_before_job_split', return_value=True)
        p.start()
        self.addCleanup(p.stop)
        app, client = self._household()
        ScholarshipApplication.objects.filter(pk=app.pk).update(**{f'{member}_occupation': 'retired'})
        app.resolution_items.create(source='check2', code='pension_amount_unknown', kind='clarify',
                                    status='resolved', params={'pension_claim': 'yes'})
        ask = self._ask(app, 'salary_slip', member, source='check2', code=f'{member}_pension_proof_missing')
        return app, client, ask

    def _end(self, app, ask):
        sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
        ask.refresh_from_db()
        return ask.status

    def test_statement_like_a_payslip(self):
        for who, want in (((FATHER, FATHER_NRIC), 'resolved'), ((MOTHER, MOTHER_NRIC), 'open'),
                          ((STRANGER, STRANGER_NRIC), 'open')):
            with self.subTest(who[0]):
                app, client, ask = self._pension()
                doc, ans = self._send(app, client, 'salary_slip', 'father', '', slip(*who))
                end = self._end(app, ask)
                print('OUT pension slip', who[0], doc.superseded_at is None, ans['match_verdict'], end)
                self.assertEqual(end, want)

    def test_kwsp(self):
        for who, want in (((FATHER, FATHER_NRIC), 'resolved'), ((FATHER, ONE_OFF), 'resolved'),
                          ((FATHER, OTHER_NRIC), 'open'), ((MOTHER, MOTHER_NRIC), 'open'), ((MOTHER, ''), 'open'),
                          (('', MOTHER_NRIC), 'open'), ((STRANGER, STRANGER_NRIC), 'open')):
            with self.subTest(who):
                app, client, ask = self._pension()
                doc, ans = self._send_epf(app, client, 'father', _epf(*who))
                end = self._end(app, ask)
                print('OUT pension kwsp', who, doc.doc_type, doc.superseded_at is None, ans['match_verdict'], end)
                self.assertEqual(end, want)

    def test_the_mothers_papers_stay(self):
        app, client, ask = self._pension()
        hers = self._live(app, 'epf', 'mother', _epf(MOTHER, MOTHER_NRIC))
        self._send_epf(app, client, 'father', _epf(MOTHER, MOTHER_NRIC))
        self.assertLive(hers)


@unittest.skip('step 3')        # tries on the moved EPF and stamped-pending tries (document_attempts.py)
class T7Tries(Base):
    def _t(self, ask):
        ask.refresh_from_db()
        return (ask.params or {}).get('attempts', 0), bool((ask.params or {}).get('needs_officer_eye'))

    def test_three_wrong_by_the_father(self):
        for with_old in (False, True):
            app, client = self._household()
            his, hers = self._proof_ask(app), self._proof_ask(app, 'mother')
            both = self._ask(app, 'salary_slip', source='system', code='income_doc_stale',
                             params={'members': ['father', 'mother']})
            if with_old:
                self._live(app, 'salary_slip', 'father', slip(FATHER, FATHER_NRIC, 12, 'suspect'))
            for n in range(3):
                self._send(app, client, 'salary_slip', 'father', '', slip(STRANGER, STRANGER_NRIC), name=f'q{n}')
            print('OUT tries', with_old, self._t(his), self._t(hers), self._t(both))
            self.assertEqual(self._t(hers), (0, False))
            self.assertTrue(self._t(his)[0])

    def test_three_wrong_strs_on_an_ask_with_no_person(self):
        app, client = self._household()
        ask = self._ask(app, 'str', source='check2', code='str_not_current')
        self._live(app, 'str', 'father', str_(FATHER, FATHER_NRIC, 'Permohonan Diterima'))
        for n in range(3):
            self._send(app, client, 'str', '', '', str_(STRANGER, STRANGER_NRIC), name=f'q{n}')
        print('OUT str tries', self._t(ask))

    def test_three_misread_epfs_flag_the_officer(self):
        """Every try is the father's own EPF whose figure does not read: the third must reach an officer."""
        app, client = self._household()
        his = self._proof_ask(app)
        for n in range(3):
            self._send_epf(app, client, 'father', _epf(FATHER, ONE_OFF, share=''), name=f'q{n}')
        sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
        his.refresh_from_db()
        print('OUT misread epfs', his.status, self._t(his))
        self.assertTrue(his.status != 'open' or self._t(his)[1])

    def test_three_clean_epfs_without_a_figure_flag_the_officer(self):
        app, client = self._household()
        his = self._proof_ask(app)
        for n in range(3):
            self._send_epf(app, client, 'father', _epf(FATHER, FATHER_NRIC, share=''), name=f'q{n}')
        sync_check2_queries(ScholarshipApplication.objects.get(pk=app.pk))
        his.refresh_from_db()
        print('OUT clean epfs', his.status, self._t(his))
        self.assertTrue(his.status != 'open' or self._t(his)[1])
