"""Data Safety S4 (F17, F12): one `record_written` row per write that changed something, naming
field names and never values; and `align_institution_to_catalogue` previews by default, writes with
`--apply` and leaves decided cases alone. (F13 is in `test_reextract_offers.py`, F11 in
`test_backfill_stpm_cgpa.py`.) Every value below is made up."""
import sys
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import RequestFactory, TestCase

from apps.courses.views import ProfileSyncView, ProfileView
from apps.scholarship.models import StudentActivity
from apps.scholarship.services import save_application_details

from .factories import make_application, make_student

SECRET = 'Zzyzx Marker Value'


def _call(view, method, data, uid):
    request = getattr(RequestFactory(), method)('/api/v1/profile/', data=data, content_type='application/json')
    request.user_id = uid
    request.data = data
    return getattr(view(), method)(request)


def _rows(app):
    return list(StudentActivity.objects.filter(application=app, event='record_written'))


class TestProfileDoors(TestCase):
    def setUp(self):
        self.student = make_student(father_name='Old Father')
        self.app = make_application('shortlisted', student=self.student)

    def test_put_writes_one_row_naming_fields_not_values(self):
        _call(ProfileView, 'put', {'father_name': SECRET, 'gender': 'female'}, self.student.pk)
        (row,) = _rows(self.app)
        self.assertEqual(row.meta['door'], 'profile_put')
        self.assertEqual(row.meta['source'], 'page')
        self.assertIn('profile.father_name', row.meta['fields'])
        self.assertIn('profile.gender', row.meta['fields'])
        self.assertTrue(row.internal)
        self.assertNotIn(SECRET, str(row.meta) + row.body)
        self.assertNotIn('Old Father', str(row.meta) + row.body)

    def test_a_put_that_changes_nothing_writes_no_row(self):
        self.student.gender = 'female'
        self.student.save(update_fields=['gender'])
        _call(ProfileView, 'put', {'gender': 'female'}, self.student.pk)
        self.assertEqual(_rows(self.app), [])

    def test_sync_names_each_source(self):
        for source in ('signin', 'page', 'unmarked'):
            with self.subTest(source=source):
                StudentActivity.objects.all().delete()
                payload = {'gender': 'male' if source != 'page' else 'female', 'school': f'SMK {source}'}
                if source != 'unmarked':
                    payload['sync_source'] = source
                _call(ProfileSyncView, 'post', payload, self.student.pk)
                rows = _rows(self.app)
                self.assertEqual(len(rows), 1)
                self.assertEqual((rows[0].meta['door'], rows[0].meta['source']), ('profile_sync', source))
                self.assertNotIn(f'SMK {source}', str(rows[0].meta) + rows[0].body)

    def test_a_profile_with_no_application_has_no_file_and_no_row(self):
        loose = make_student()
        _call(ProfileView, 'put', {'father_name': SECRET}, loose.pk)
        self.assertFalse(StudentActivity.objects.exists())


class TestDetailsDoor(TestCase):
    def test_details_save_writes_one_row_with_names_only(self):
        app = make_application('shortlisted', student=make_student())
        save_application_details(app, {'aspirations': SECRET, 'plans': SECRET, 'address': '1 Jalan Dummy'})
        (row,) = _rows(app)
        self.assertEqual((row.meta['door'], row.meta['source']), ('details', 'page'))
        self.assertEqual(set(row.meta['fields']), {'aspirations', 'plans', 'profile.address'})
        self.assertNotIn(SECRET, str(row.meta) + row.body)
        self.assertNotIn('Jalan Dummy', str(row.meta) + row.body)

    def test_the_same_save_again_writes_nothing(self):
        app = make_application('shortlisted', student=make_student())
        save_application_details(app, {'aspirations': SECRET})
        StudentActivity.objects.all().delete()
        save_application_details(app, {'aspirations': SECRET})
        self.assertEqual(_rows(app), [])

    def test_a_failed_log_write_never_undoes_the_save(self):
        app = make_application('shortlisted', student=make_student())
        with patch('apps.scholarship.write_trace.activity.log_event', side_effect=RuntimeError('x')):
            save_application_details(app, {'aspirations': SECRET})
        app.refresh_from_db()
        self.assertEqual(app.aspirations, SECRET)


class TestSetupFailureNeverFailsTheSave(TestCase):
    """Review r1: a failing trace SETUP (lookup query, snapshot) must not 500 or half-save a write."""

    def test_put_survives_a_failing_lookup(self):
        student = make_student()
        make_application('shortlisted', student=student)
        with patch('apps.scholarship.write_trace.latest_application', side_effect=RuntimeError('q')):
            response = _call(ProfileView, 'put', {'father_name': SECRET}, student.pk)
        self.assertEqual(response.status_code, 200)
        student.refresh_from_db()
        self.assertEqual(student.father_name, SECRET)

    def test_sync_survives_a_failing_snapshot(self):
        student = make_student()
        app = make_application('shortlisted', student=student)
        with patch('apps.scholarship.write_trace.deepcopy', side_effect=RuntimeError('d')):
            response = _call(ProfileSyncView, 'post', {'gender': 'female', 'sync_source': 'page'}, student.pk)
        self.assertEqual(response.status_code, 200)
        student.refresh_from_db()
        self.assertEqual(student.gender, 'female')
        self.assertEqual(_rows(app), [])

    def test_details_survives_a_failing_funding_need_query(self):
        from apps.scholarship.models import FundingNeed
        app = make_application('shortlisted', student=make_student())
        real_filter = FundingNeed.objects.filter

        def fail_for_the_trace_only(*args, **kwargs):
            if any(sys._getframe(i).f_code.co_name == '_start_trace' for i in range(1, 6)):
                raise RuntimeError('q')
            return real_filter(*args, **kwargs)

        with patch.object(FundingNeed.objects, 'filter', side_effect=fail_for_the_trace_only):
            save_application_details(app, {'aspirations': SECRET, 'funding_need': {'programme_months': 12}})
        app.refresh_from_db()
        self.assertEqual(app.aspirations, SECRET)
        self.assertEqual(FundingNeed.objects.get(application=app).programme_months, 12)
        self.assertEqual(_rows(app), [])


class TestFirstSaveNamesOnlyRealValues(TestCase):
    def test_no_funding_need_row_yet_names_only_the_keys_that_got_a_value(self):
        from apps.scholarship.models import FundingNeed
        app = make_application('shortlisted', student=make_student())
        FundingNeed.objects.filter(application=app).delete()
        save_application_details(app, {'funding_need': {'programme_months': 12, 'categories': [],
                                                        'funding_note': ''}})
        (row,) = _rows(app)
        self.assertEqual(row.meta['fields'], ['funding_need.programme_months'])


class TestAlignInstitution(TestCase):
    def _run(self, **kw):
        out = StringIO()
        call_command('align_institution_to_catalogue', stdout=out, **kw)
        return out.getvalue()

    def _app(self, status):
        app = make_application('shortlisted', student=make_student())
        app.status = status
        app.chosen_pathway = 'matric'
        app.chosen_programme = {'institution': 'OLD NAME'}
        app.save(update_fields=['status', 'chosen_pathway', 'chosen_programme'])
        return app

    def _patched(self):
        return patch.multiple('apps.scholarship.offer_pathway',
                              preu_course_id=lambda pw, track: 'C1',
                              catalogue_institution=lambda cid, hint: 'New Name')

    def test_preview_by_default_apply_writes_and_decided_is_skipped(self):
        open_app, decided = self._app('shortlisted'), self._app('rejected')
        with self._patched():
            out = self._run()
            open_app.refresh_from_db()
            self.assertEqual(open_app.chosen_programme['institution'], 'OLD NAME')
            self.assertIn('use --apply', out)
            self.assertIn('1 to update', out)
            self.assertIn('1 decided', out)
            self._run(dry_run=True, apply=True)                      # the old flag still previews
            open_app.refresh_from_db()
            self.assertEqual(open_app.chosen_programme['institution'], 'OLD NAME')
            self._run(apply=True)
        open_app.refresh_from_db(); decided.refresh_from_db()
        self.assertEqual(open_app.chosen_programme['institution'], 'New Name')
        self.assertEqual(decided.chosen_programme['institution'], 'OLD NAME')


