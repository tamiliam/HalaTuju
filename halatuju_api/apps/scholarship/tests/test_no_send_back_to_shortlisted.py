"""A submitted student is never moved back to ``shortlisted``.

Owner, 13 Dec 2026: "Students moving back to shortlisted? There is no such thing. A student who clears Check 1
with four green cards reaches Awaiting Review, and now the cards may change colour based on Check 2 matrix.
Student remains in the same Awaiting Review stage and is guided by Guna to settle the issues and improve the
card colours."

Until then a student's own edit that left her form incomplete cleared her submission. That code is gone. Here:
the source holds no such move, and the three doors a student can save through keep her status, her submit date
and the requirements she submitted under. Synthetic data only.
"""
import pathlib
import re
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.scholarship import services
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import TEST_JWT_SECRET, authed_client
from apps.scholarship.tests.test_layer0_snapshot import _SnapshotCase

APPS = pathlib.Path(__file__).resolve().parents[2]
#: The removed functions. ``completeness.py`` is digest-locked and still names one in old comments, so the
#: scan looks for a definition, an import or a call, never for a word in a comment.
REMOVED = r'(?:revert_if_profile_incomplete|is_complete_submission)'
USES_REMOVED = re.compile(rf'(?:def\s+|\.){REMOVED}\b|\b{REMOVED}\s*\(|^\s*{REMOVED}\s*,|import\b[^#\n]*\b{REMOVED}\b'
                          r'|def\s+thaw\b|\brequirements\.thaw\b')
#: A write of the status: an attribute set, a queryset update's keyword, or a setattr.
WRITES_SHORTLISTED = re.compile(r'''\.status\s*=\s*['"]shortlisted|\bstatus\s*=\s*['"]shortlisted'''
                                r'''|['"]status['"]\s*[,:]\s*['"]shortlisted''')
CLEARS_THE_SUBMISSION = re.compile(r'\b(?:profile_completed_at|requirements_snapshot)\s*=\s*None\b')


def _code(path):
    """``(line number, text)`` of each line, the comment after a ``#`` cut off."""
    return [(n, line.split('#')[0]) for n, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1)]


def _hits(paths, *patterns):
    return [f'{p.relative_to(APPS).as_posix()}:{n}' for p in paths for n, line in _code(p)
            if any(rx.search(line) for rx in patterns)]


class TheSourceHoldsNoSuchMove(SimpleTestCase):
    def test_the_removed_functions_are_gone(self):
        paths = [p for p in APPS.rglob('*.py') if not {'tests', 'migrations'} & set(p.parts)]
        self.assertGreater(len(paths), 300)                      # the scan sees the code
        self.assertEqual(_hits(paths, USES_REMOVED), [])

    def test_no_student_door_writes_shortlisted_or_clears_the_submission(self):
        doors = [*sorted((APPS / 'scholarship' / 'views').glob('*.py')), APPS / 'courses' / 'views' / 'profile.py',
                 *(APPS / 'scholarship' / 'services' / f for f in ('details.py', 'offer_sync.py', 'profile_sync.py'))]
        self.assertGreater(len(doors), 10)
        self.assertEqual(_hits(doors, WRITES_SHORTLISTED, CLEARS_THE_SUBMISSION), [])

    def test_the_patterns_catch_the_old_code(self):
        for line in ("application.status = 'shortlisted'", "qs.update(status='shortlisted')",
                     "{'status': 'shortlisted'}", "setattr(app, 'status', 'shortlisted')"):
            self.assertTrue(WRITES_SHORTLISTED.search(line), line)
        for line in ('    revert_if_profile_incomplete,', 'from ..services import revert_if_profile_incomplete',
                     'def is_complete_submission(app):', 'requirements.thaw(application)'):
            self.assertTrue(USES_REMOVED.search(line), line)
        self.assertTrue(CLEARS_THE_SUBMISSION.search('application.profile_completed_at = None'))


@override_settings(ROOT_URLCONF='halatuju.urls', SUPABASE_JWT_SECRET=TEST_JWT_SECRET)
class TheThreeStudentDoorsKeepHerSubmitted(_SnapshotCase):
    def setUp(self):
        super().setUp()
        self._set('justification', 'required')
        self.app.justification = 'Because'
        self.app.save(update_fields=['justification'])
        self._submit()
        self.assertTrue(services.application_completeness(self.app)['complete'])
        self.client_ = authed_client(self.profile)
        self.url = f'/api/v1/scholarship/applications/{self.app.pk}/'

    def assertStillSubmitted(self, response, code=200):
        """Her form is incomplete now, and she has not moved."""
        self.assertEqual(response.status_code, code, response.content[:200])
        row = ScholarshipApplication.objects.get(pk=self.app.pk)
        self.assertFalse(services.application_completeness(row)['complete'])
        self.assertIsNotNone(row.profile_completed_at)
        self.assertTrue(row.requirements_snapshot)
        self.assertEqual((row.status, row.profile_completed_at, row.requirements_snapshot),
                         ('profile_complete', self.app.profile_completed_at, self.app.requirements_snapshot))

    def _clear_a_needed_answer(self):
        self.app.documents.filter(doc_type='str').delete()     # the gap: no clearable answer alone makes one
        return self.client_.patch(self.url, {'justification': '', 'clear_fields': ['justification']}, format='json')

    def _remove(self, doc_type):
        doc = self.app.documents.get(doc_type=doc_type)
        with patch('apps.scholarship.storage.delete_objects', return_value=True):
            return self.client_.delete(f'/api/v1/scholarship/documents/{doc.pk}/')

    def test_the_details_save_that_clears_a_needed_answer(self):
        self.assertStillSubmitted(self._clear_a_needed_answer())

    def test_the_remove_of_the_only_income_document(self):
        self.assertStillSubmitted(self._remove('str'))

    def test_the_remove_of_the_offer_letter(self):
        self._clear_a_needed_answer()
        self.assertStillSubmitted(self._remove('offer_letter'))
        self.assertFalse(self.app.documents.filter(doc_type='offer_letter').exists())

    def test_the_profile_save_that_clears_an_answer(self):
        self._clear_a_needed_answer()
        r = self.client_.put('/api/v1/profile/', {'uncertainty_note': 'A note'}, format='json')
        self.assertStillSubmitted(r)
        r = self.client_.put('/api/v1/profile/', {'uncertainty_note': '', 'clear_fields': ['uncertainty_note']},
                             format='json')
        self.assertStillSubmitted(r)
        self.app.refresh_from_db()
        self.assertEqual(self.app.uncertainty_note, '')          # the copy to the application ran
