"""TD-815: the higher-results Kind chip on an unreadable upload reads amber 'unreadable', never grey.

DISPLAY ONLY: `doc_chips_academic._kind_row` changes; the engine (`higher_results.student_higher_check`)
still serves kind_status '' and readable False, so no verdict moves. With a kind held and nothing read,
the Kind chip matches the other chips on that upload (amber, reason 'unreadable'); the student is asked
for a clearer copy. With no kind held it stays grey (nothing to compare). All values are invented.
"""
from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O, doc_chips_student as S

AUTH = {'status': 'genuine', 'reason': '', 'doc_seen': ''}


def _doc(**over):
    chk = {'readable': False, 'name': 'unreadable', 'kind_held': 'stpm', 'kind_detected': '', 'kind_status': '',
           'cgpa_slip': None, 'cgpa_entered': 3.5, 'cgpa_status': 'unreadable', 'grades_status': '',
           'unrecognised': [], 'uncertain': [], 'unchecked': []}
    chk.update(over)
    return {'id': 1, 'doc_type': 'higher_results', 'higher_check': chk, 'authenticity': AUTH}


def _kind(module, **over):
    return next(c for c in module.chips_for(_doc(**over)) if c['key'] == 'kind')


class KindOnAnUnreadableUploadTests(SimpleTestCase):
    def test_officer_kind_is_amber_unreadable(self):
        chip = _kind(O)
        self.assertEqual((chip['status'], chip['state'], chip['reason']), ('partial', 'amber', 'unreadable'))

    def test_student_kind_is_amber_and_reupload(self):
        chip = _kind(S)
        self.assertEqual((chip['state'], chip['student_action']), ('amber', 'reupload'))

    def test_kind_now_matches_the_other_chips_on_the_upload(self):
        chips = {c['key']: c for c in O.chips_for(_doc())}
        self.assertEqual({chips[k]['state'] for k in ('name', 'kind', 'cgpa')}, {'amber'})
        self.assertEqual(O.pill_for(list(chips.values())), 'check')

    def test_no_kind_held_stays_grey(self):
        for held in ('', None):
            with self.subTest(held=held):
                self.assertEqual(_kind(O, kind_held=held)['state'], 'grey')
                self.assertEqual(_kind(S, kind_held=held)['student_action'], 'none')

    def test_not_read_yet_stays_grey(self):
        # readable None (not read yet) and a missing key are unchanged: only False is "read, nothing usable".
        self.assertEqual(_kind(O, readable=None)['state'], 'grey')
        doc = _doc()
        del doc['higher_check']['readable']
        self.assertEqual(next(c for c in O.chips_for(doc) if c['key'] == 'kind')['state'], 'grey')

    def test_readable_true_keeps_kind_unknown(self):
        chip = _kind(S, readable=True)
        self.assertEqual((chip['state'], chip['reason'], chip['student_action']), ('amber', 'kind_unknown', 'we_check'))

    def test_a_served_kind_word_still_wins(self):
        self.assertEqual(_kind(O, kind_status='match')['state'], 'green')
        self.assertEqual(_kind(O, kind_status='spm')['state'], 'red')
        self.assertEqual(_kind(O, kind_status='different')['state'], 'red')

    def test_a_wrong_document_still_caps_kind_red(self):
        doc = _doc()
        doc['authenticity'] = {'status': 'not_higher_results', 'reason': '', 'doc_seen': ''}
        chip = next(c for c in O.chips_for(doc) if c['key'] == 'kind')
        self.assertEqual(chip['state'], 'red')
