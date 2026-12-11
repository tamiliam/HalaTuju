"""The re-read job's list-of-ids run (semester-results re-read, Dec 2026): ids, left-out rows (superseded,
in_programme), decided cases, the dry run and the new pass. The per-document read is mocked: no Vision, no
Gemini, no real document. Fake values only."""
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.models import ApplicantDocument, ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application, make_cohort

OLD = 'reextract_2026_06'
NEW = 'reextract_2026_12_semester'
RE = 'apps.scholarship.management.commands.reextract_documents.reextract_document'


def _stamped(doc):
    """A successful read advances the run stamp (the command's signal that the read really ran)."""
    doc.vision_fields_run_at = timezone.now()
    doc.save(update_fields=['vision_fields_run_at'])
    return True


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class ReextractIdsTests(TestCase):
    def setUp(self):
        self.cohort = make_cohort()
        self.app = self._app('s1', '030303-14-1111')
        self.docs = [create_document(application=self.app, doc_type='results_slip', storage_path=f'r{i}')
                     for i in range(3)]

    def _app(self, uid, nric, decided=False):
        return make_application(cohort=self.cohort, ai_verdict_context={'k': 'v'} if decided else {})

    def _run(self, *args):
        out = StringIO()
        call_command('reextract_documents', *args, stdout=out)
        return out.getvalue()

    @staticmethod
    def _ids(*docs):
        return ','.join(str(d.pk) for d in docs)

    @staticmethod
    def _got(mock_re):
        return sorted(c.args[0].pk for c in mock_re.call_args_list)

    @patch(RE, side_effect=_stamped)
    def test_only_listed_rows_are_touched_and_unknown_id_reported(self, mock_re):
        d0, d1, d2 = self.docs
        out = self._run('--ids', f'{d0.pk},{d2.pk},999999')
        self.assertEqual(self._got(mock_re), sorted([d0.pk, d2.pk]))
        self.assertIn('id 999999 left out: not_found_or_out_of_scope', out)
        d1.refresh_from_db()
        self.assertNotIn(NEW, d1.vision_fields or {})

    @patch(RE, side_effect=_stamped)
    def test_empty_list_does_nothing(self, mock_re):
        self._run('--ids', '')
        self.assertEqual(mock_re.call_count, 0)
        self.assertEqual(ApplicantDocument.objects.filter(**{f'vision_fields__{NEW}': True}).count(), 0)

    @patch(RE, side_effect=_stamped)
    def test_a_photo_id_is_out_of_scope(self, mock_re):
        photo = create_document(application=self.app, doc_type='photo', storage_path='p')
        out = self._run('--ids', str(photo.pk))
        self.assertEqual(mock_re.call_count, 0)
        self.assertIn(f'id {photo.pk} left out: not_found_or_out_of_scope', out)

    def test_bad_ids_text_is_refused(self):
        with self.assertRaises(CommandError):
            self._run('--ids', '1,x')

    @patch(RE, side_effect=_stamped)
    def test_decided_case_skipped_by_default_neighbour_still_read(self, mock_re):
        dd = create_document(application=self._app('s2', '030303-14-2222', decided=True),
                             doc_type='results_slip', storage_path='dd')
        out = self._run('--ids', self._ids(dd, self.docs[0]))
        self.assertEqual(self._got(mock_re), [self.docs[0].pk])
        self.assertIn(f'id {dd.pk} left out: decided_record', out)
        dd.refresh_from_db()
        self.assertNotIn(NEW, dd.vision_fields or {})

    @patch(RE, side_effect=_stamped)
    def test_include_decided_reads_the_decided_case(self, mock_re):
        dd = create_document(application=self._app('s2', '030303-14-2222', decided=True),
                             doc_type='results_slip', storage_path='dd')
        self._run('--ids', str(dd.pk), '--include-decided')
        self.assertEqual(self._got(mock_re), [dd.pk])

    @patch(RE, side_effect=_stamped)
    def test_a_final_status_with_no_decision_context_is_decided(self, mock_re):   # review r4, Finding D
        for i, status in enumerate(('awarded', 'rejected', 'withdrawn', 'interviewed')):
            with self.subTest(status):
                mock_re.reset_mock()
                app = make_application(cohort=self.cohort, status=status, ai_verdict_context={})
                dd = create_document(application=app, doc_type='results_slip', storage_path=f'fs{i}')
                neighbour = create_document(application=self.app, doc_type='results_slip', storage_path=f'nb{i}')
                out = self._run('--ids', self._ids(dd, neighbour))
                self.assertEqual(self._got(mock_re), [neighbour.pk])
                self.assertIn(f'id {dd.pk} left out: decided_record', out)
                mock_re.reset_mock()
                self._run('--ids', str(dd.pk), '--include-decided')
                self.assertEqual(self._got(mock_re), [dd.pk])

    @patch(RE, side_effect=_stamped)
    def test_the_default_sweep_leaves_out_a_final_status(self, mock_re):
        app = make_application(cohort=self.cohort, status='awarded', ai_verdict_context={})
        dd = create_document(application=app, doc_type='results_slip', storage_path='fs-sweep')
        self._run('--limit', '9')
        self.assertEqual(self._got(mock_re), sorted(d.pk for d in self.docs))
        self.assertNotIn(dd.pk, self._got(mock_re))

    def test_a_final_status_set_between_pick_and_read_is_still_skipped(self):
        other = make_application(cohort=self.cohort, ai_verdict_context={})
        o = create_document(application=other, doc_type='results_slip', storage_path='fs-late')

        def read_first_then_award_the_other(doc):
            ScholarshipApplication.objects.filter(pk=other.pk).update(status='awarded')
            return _stamped(doc)
        with patch(RE, side_effect=read_first_then_award_the_other) as mock_re:
            out = self._run('--ids', f'{self.docs[0].pk},{o.pk}')
        self.assertEqual(self._got(mock_re), [self.docs[0].pk])
        self.assertIn(f'doc{o.pk} left out: decided_record', out)

    def test_decided_between_pick_and_read_is_still_skipped(self):
        other = self._app('s3', '030303-14-3333')
        o = create_document(application=other, doc_type='results_slip', storage_path='o')

        def read_first_then_decide_the_other(doc):
            ScholarshipApplication.objects.filter(pk=other.pk).update(ai_verdict_context={'k': 'v'})
            return _stamped(doc)
        with patch(RE, side_effect=read_first_then_decide_the_other) as mock_re:
            out = self._run('--ids', f'{self.docs[0].pk},{o.pk}')
        self.assertEqual(self._got(mock_re), [self.docs[0].pk])
        self.assertIn(f'doc{o.pk} left out: decided_record', out)
        o.refresh_from_db()
        self.assertNotIn(NEW, o.vision_fields or {})

    @patch(RE, side_effect=_stamped)
    def test_superseded_and_in_programme_left_out_normal_row_read(self, mock_re):
        old = create_document(application=self.app, doc_type='results_slip', storage_path='old')
        ApplicantDocument.objects.filter(pk=old.pk).update(superseded_at=timezone.now())
        ip = create_document(application=self._app('s4', '030303-14-4444'),
                             doc_type='results_slip', storage_path='ip')
        ApplicantDocument.objects.filter(pk=ip.pk).update(request_code='in_programme')
        out = self._run('--ids', self._ids(old, ip, self.docs[0]))
        self.assertEqual(self._got(mock_re), [self.docs[0].pk])
        self.assertIn(f'id {old.pk} left out: superseded', out)
        self.assertIn(f'id {ip.pk} left out: in_programme', out)
        self.assertIn('in_programme=1', out)
        self.assertIn('superseded=1', out)

    @patch(RE, side_effect=_stamped)
    def test_default_sweep_also_leaves_them_out(self, mock_re):
        old = create_document(application=self.app, doc_type='results_slip', storage_path='old')
        ApplicantDocument.objects.filter(pk=old.pk).update(superseded_at=timezone.now())
        self._run('--limit', '9')
        self.assertEqual(self._got(mock_re), sorted(d.pk for d in self.docs))

    @patch(RE, side_effect=_stamped)
    def test_dry_run_makes_no_call_and_no_write(self, mock_re):
        before = list(ApplicantDocument.objects.order_by('pk').values_list('pk', 'vision_fields'))
        out = self._run('--ids', self._ids(*self.docs), '--dry-run')
        self.assertEqual(mock_re.call_count, 0)
        self.assertEqual(list(ApplicantDocument.objects.order_by('pk').values_list('pk', 'vision_fields')), before)
        self.assertIn('would_read=3', out)
        self.assertIn('fresh=3', out)

    @patch(RE, side_effect=_stamped)
    def test_dry_run_default_sweep_makes_no_call(self, mock_re):
        out = self._run('--dry-run')
        self.assertEqual(mock_re.call_count, 0)
        self.assertIn(f'pass={OLD}', out)

    @patch(RE, side_effect=_stamped)
    def test_new_pass_picks_old_pass_rows_and_not_its_own(self, mock_re):
        d0, d1, d2 = self.docs
        for d, mark in ((d0, OLD), (d1, OLD), (d2, NEW)):
            d.vision_fields = {mark: True}
            d.save(update_fields=['vision_fields'])
        out = self._run('--ids', self._ids(*self.docs))
        self.assertEqual(self._got(mock_re), sorted([d0.pk, d1.pk]))
        self.assertIn(f'id {d2.pk} left out: already_on_this_pass', out)
        d0.refresh_from_db()
        self.assertTrue(d0.vision_fields.get(NEW))
        self.assertTrue(d0.vision_fields.get(OLD))      # the old stamp survives

    @patch(RE, side_effect=_stamped)
    def test_the_environment_door_takes_the_ids(self, mock_re):
        d0, d1, d2 = self.docs
        with patch.dict('os.environ', {'REEXTRACT_IDS': f'{d0.pk},{d2.pk}'}):
            self._run()
        self.assertEqual(self._got(mock_re), sorted([d0.pk, d2.pk]))
        d1.refresh_from_db()
        self.assertNotIn(NEW, d1.vision_fields or {})

    @patch(RE, side_effect=_stamped)
    def test_ids_cut_by_a_smaller_limit_are_counted_loudly(self, mock_re):
        out = self._run('--ids', self._ids(*self.docs), '--limit', '2')
        self.assertEqual(mock_re.call_count, 2)
        self.assertIn('--limit 2 left out 1 of the 3 fresh ids (3 listed; not read this run)', out)
        self.assertIn('1 fresh ids left out by --limit.', out)

    @patch(RE, side_effect=_stamped)
    def test_the_limit_line_counts_the_fresh_ids_not_every_listed_id(self, mock_re):   # review r3
        old = create_document(application=self.app, doc_type='results_slip', storage_path='old')
        ApplicantDocument.objects.filter(pk=old.pk).update(superseded_at=timezone.now())
        out = self._run('--ids', f'{self._ids(old, *self.docs)},999999', '--limit', '2')
        self.assertEqual(mock_re.call_count, 2)
        self.assertIn('fresh=3', out)
        self.assertIn(f'id {old.pk} left out: superseded', out)
        self.assertIn('id 999999 left out: not_found_or_out_of_scope', out)
        line = next(x for x in out.splitlines() if x.startswith('reextract: --limit'))
        self.assertEqual(line, 'reextract: --limit 2 left out 1 of the 3 fresh ids (5 listed; not read this run)')
        self.assertIn('1 fresh ids left out by --limit.', out)
        self.assertNotIn('listed ids left out', out)

    @patch(RE, side_effect=_stamped)
    def test_no_cut_line_when_the_limit_covers_every_id(self, mock_re):
        out = self._run('--ids', self._ids(*self.docs), '--limit', '3')
        self.assertNotIn('left out by --limit', out)
        self.assertNotIn('--limit 3 left out', out)

    @patch(RE, side_effect=_stamped)
    def test_an_errored_id_is_reported_as_errored_not_as_read(self, mock_re):
        d0, d1, _ = self.docs
        for d, mark in ((d0, 'error'), (d1, True)):
            d.vision_fields = {NEW: mark}
            d.save(update_fields=['vision_fields'])
        out = self._run('--ids', self._ids(d0, d1))
        self.assertEqual(mock_re.call_count, 0)
        self.assertIn(f'id {d0.pk} left out: errored_on_this_pass', out)
        self.assertIn(f'id {d1.pk} left out: already_on_this_pass', out)
        self.assertIn('errored_on_this_pass=1', out)
        self.assertIn('already_on_this_pass=1', out)

    @patch(RE, side_effect=_stamped)
    def test_ids_are_not_capped_by_the_default_batch_size(self, mock_re):
        extra = [create_document(application=self.app, doc_type='results_slip', storage_path=f'x{i}')
                 for i in range(22)]
        self._run('--ids', self._ids(*(self.docs + extra)))
        self.assertEqual(mock_re.call_count, 25)
