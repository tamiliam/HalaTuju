"""The offers re-read job log carries ids, the error CLASS and scores only: never an exception
message (which can quote document text) nor any value read from a document. Mocks only."""
import re
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.scholarship.tests.factories import create_document, make_application

TARGET = 'apps.scholarship.management.commands.reextract_offers.reextract_document'
FAKE_NAME = 'ZZ TEST PERSON'


def _fake_ic():
    return '9' * 12


@override_settings(DOC_GENUINENESS_CHECK_ENABLED=True)
class TestOffersLogIsSafe(TestCase):
    def _doc(self):
        app = make_application('submitted')
        return create_document(
            application=app, doc_type='offer_letter', storage_path=f'{app.id}/of/x',
            vision_fields={'fields': {'candidate_name': FAKE_NAME, 'candidate_nric': _fake_ic()},
                           'authenticity': {'status': 'suspect', 'probability': 0.3}},
            vision_run_at=timezone.now())

    def _run(self, side_effect):
        out = StringIO()
        with patch(TARGET, side_effect=side_effect):
            call_command('reextract_offers', stdout=out, stderr=StringIO(), limit=20, apply=True)
        return out.getvalue()

    def _assert_clean(self, text):
        self.assertNotIn(FAKE_NAME, text)
        self.assertIsNone(re.search(r'9{4,}', text))

    def test_error_line_has_class_not_message(self):
        doc = self._doc()
        text = self._run(ValueError(f'cannot read {FAKE_NAME} IC {_fake_ic()}'))
        self._assert_clean(text)
        self.assertIn(f'doc{doc.id}', text)
        self.assertIn('ERROR ValueError', text)

    def test_normal_line_has_no_document_values(self):
        doc = self._doc()

        def _touch(d):
            d.vision_run_at = timezone.now()
            d.save(update_fields=['vision_run_at'])

        text = self._run(_touch)
        self._assert_clean(text)
        self.assertIn(f'doc{doc.id}', text)
