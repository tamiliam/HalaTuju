"""Chip Doc 7: the own IC and the earner's IC chips to the standard, both audiences (``doc_chips_identity``).

SYNTHETIC values only (TEST STUDENT ONE, 030303-14-0NNN). No DB: the rules read the serializer output.
"""
import json

from django.test import SimpleTestCase

from apps.scholarship import doc_chips, doc_chips_identity as I, doc_chips_student as S

NAME = 'TEST STUDENT ONE'
NRIC = '030303-14-0201'
RUN = '2026-11-01T09:00:00+08:00'


def _auth(status):
    return {'status': status, 'reason': '', 'doc_seen': ''}


def own(name='match', nric='match', auth='genuine', **kw):
    return {'doc_type': 'ic', 'vision_run_at': RUN, 'vision_name': NAME, 'vision_nric': NRIC,
            'vision_address': '', 'vision_name_verdict': name, 'vision_nric_verdict': nric,
            'authenticity': _auth(auth), **kw}


def parent(auth='genuine', member='mother', **check):
    c = {'name': NAME, 'nric': NRIC, 'address': '', 'member': member, 'name_status': 'match', 'readable': True,
         'proof_kind': 'str', 'proof_name_status': 'match', 'proof_nric_status': 'match',
         'display_proof_name_status': 'match', 'display_proof_nric_status': 'match', 'display_wrong_card': False}
    c.update(check)
    return {'doc_type': 'parent_ic', 'vision_run_at': RUN, 'authenticity': _auth(auth), 'income_ic_check': c}


def officer(doc):
    return [(c['key'], c['state'], c['reason']) for c in doc_chips.chips_for(doc)]


def student(doc):
    return [(c['key'], c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact']


class OwnIcTests(SimpleTestCase):
    def test_name_states(self):
        for word, state, action in (('match', 'green', 'none'), ('partial', 'amber', 'we_check'),
                                    ('mismatch', 'red', 'fix_entry'), ('unreadable', 'amber', 'reupload'),
                                    ('', 'grey', 'none'), (None, 'grey', 'none')):
            with self.subTest(word):
                self.assertEqual(officer(own(name=word))[0], ('name', state, word or ''))
                self.assertIn(('name', state, action), student(own(name=word)))

    def test_ic_no_states(self):
        for word, state, action in (('match', 'green', 'none'), ('mismatch', 'red', 'fix_entry'),
                                    ('unreadable', 'amber', 'reupload'), ('', 'grey', 'none')):
            with self.subTest(word):
                self.assertEqual(officer(own(nric=word))[1], ('ic_no', state, word))
                self.assertIn(('icNo', state, action), student(own(nric=word)))

    def test_type_hidden_when_genuine_or_likely_genuine(self):
        for status in ('genuine', 'likely_genuine'):
            with self.subTest(status):
                self.assertEqual([k for k, *_ in officer(own(auth=status))], ['name', 'ic_no'])
                self.assertEqual([k for k, *_ in student(own(auth=status))], ['icNo', 'name'])

    def test_suspect_type_is_first_and_amber_we_check(self):
        self.assertEqual(officer(own(auth='suspect'))[0], ('type', 'amber', 'suspect'))
        self.assertEqual(student(own(auth='suspect'))[0], ('type', 'amber', 'we_check'))
        self.assertEqual(officer(own(auth='suspect'))[1:], [('name', 'green', 'match'), ('ic_no', 'green', 'match')])

    def test_not_an_ic_caps_the_rest_red(self):
        self.assertEqual(officer(own(auth='not_ic')),
                         [('type', 'red', 'not_ic'), ('name', 'red', 'not_ic'), ('ic_no', 'red', 'not_ic')])
        self.assertEqual(student(own(auth='not_ic')),
                         [('type', 'red', 'reupload'), ('icNo', 'red', 'reupload'), ('name', 'red', 'reupload')])

    def test_student_note_only_for_a_sample_copy(self):
        notes = lambda d: [c['label'] for c in S.chips_for(d) if c['kind'] == 'note']   # noqa: E731
        self.assertEqual(notes(own(auth='suspect')), [])
        self.assertEqual(notes(own(auth='likely_genuine')), [])     # review r1 choice 2: no note, no Type chip
        sample = own(authenticity={'status': 'suspect', 'reason': '', 'doc_seen': 'sample_document'})
        self.assertEqual(notes(sample), ['scholarship.docs.genuineness.sampleDoc'])

    def test_address_is_plain_and_student_only(self):
        d = own(vision_address='1 TEST ROAD')
        chips = S.chips_for(d)
        self.assertEqual([(c['key'], c['kind'], c['state'], c['student_action']) for c in chips][-1],
                         ('address', 'plain', 'grey', 'none'))
        self.assertNotIn('address', [c['key'] for c in doc_chips.chips_for(d)])

    def test_student_labels_are_the_field_names(self):
        labels = [c['label'] for c in S.chips_for(own(auth='suspect'))]
        self.assertEqual(labels, ['scholarship.docs.icCheck.' + k for k in ('type', 'icNo', 'name')])

    def test_unread_card(self):
        d = {'doc_type': 'ic'}
        self.assertEqual(officer(d), [('name', 'grey', ''), ('ic_no', 'grey', '')])
        self.assertEqual(S.chips_for(d), [])


class ParentIcTests(SimpleTestCase):
    def test_against_the_proof(self):
        for word, state, action in (('match', 'green', 'none'), ('mismatch', 'red', 'fix_entry'),
                                    ('no_ref', 'grey', 'none')):
            with self.subTest(word):
                d = parent(display_proof_name_status=word, display_proof_nric_status=word)
                self.assertEqual(officer(d)[:2], [('name', state, word), ('ic_no', state, word)])
                self.assertEqual(student(d), [('icNo', state, action), ('name', state, action)])

    def test_display_word_wins_over_the_raw_word(self):
        d = parent(proof_name_status='mismatch', display_proof_name_status='match')
        self.assertEqual(officer(d)[0], ('name', 'green', 'match'))
        raw = parent(proof_name_status='mismatch')
        del raw['income_ic_check']['display_proof_name_status']
        self.assertEqual(officer(raw)[0], ('name', 'red', 'mismatch'))

    def test_not_readable_is_amber_reupload(self):
        d = parent(readable=False)
        self.assertEqual(officer(d)[:2], [('name', 'amber', 'not_readable'), ('ic_no', 'amber', 'not_readable')])
        self.assertEqual(student(d), [('icNo', 'amber', 'reupload'), ('name', 'amber', 'reupload')])

    def test_no_number_read_is_amber_on_ic_no_only(self):
        d = parent(nric='', display_proof_nric_status='no_ref')
        self.assertEqual(officer(d)[:2], [('name', 'green', 'match'), ('ic_no', 'amber', 'not_readable')])

    def test_wrong_card_is_both_amber_we_check_and_the_old_chip_is_gone(self):
        for flags in ({'display_wrong_card': True}, {'display_wrong_card': None, 'wrong_card': True}):
            with self.subTest(flags):
                d = parent(display_proof_nric_status='mismatch', **flags)
                self.assertEqual(officer(d), [('name', 'amber', 'wrong_card'), ('ic_no', 'amber', 'wrong_card')])
                self.assertEqual(student(d), [('icNo', 'amber', 'we_check'), ('name', 'amber', 'we_check')])
        self.assertEqual(officer(parent(display_wrong_card=False, wrong_card=True))[0], ('name', 'green', 'match'))

    def test_type_first_and_the_cap(self):
        self.assertEqual(officer(parent(auth='suspect'))[0], ('type', 'amber', 'suspect'))
        self.assertEqual(student(parent(auth='suspect'))[0], ('type', 'amber', 'we_check'))
        self.assertEqual(student(parent(auth='not_ic')),
                         [('type', 'red', 'reupload'), ('icNo', 'red', 'reupload'), ('name', 'red', 'reupload')])
        notes = [c for c in S.chips_for(parent(auth='suspect')) if c['kind'] == 'note']
        self.assertEqual(notes, [])                          # the Type chip replaces the plain note

    def test_read_card_notes_sample_only(self):
        notes = lambda d: [c['label'] for c in S.chips_for(d) if c['kind'] == 'note']   # noqa: E731
        self.assertEqual(notes(parent(auth='likely_genuine')), [])   # review r1 choice 2
        sample = parent()
        sample['authenticity'] = {'status': 'suspect', 'reason': '', 'doc_seen': 'sample_document'}
        self.assertEqual(notes(sample), ['scholarship.docs.genuineness.sampleDoc'])
        unread = parent(auth='likely_genuine')
        unread['vision_run_at'] = None                       # a card not read yet keeps today's note
        self.assertEqual(notes(unread), ['scholarship.docs.genuineness.note'])

    def test_relationship_chip_officer_only_unchanged(self):
        d = parent(member='father', name_status='check_both')
        self.assertEqual(officer(d)[-1], ('relationship', 'amber', 'check_both'))
        self.assertNotIn('relationship', [k for k, *_ in student(d)])
        self.assertNotIn('relationship', [k for k, *_ in officer(parent(member='mother'))])
        self.assertNotIn('relationship', [k for k, *_ in officer(parent(member='father', auth='suspect'))])
        self.assertNotIn('relationship', [k for k, *_ in officer(parent(member='father', display_wrong_card=True))])

    def test_no_check_and_not_read_yet(self):
        self.assertEqual(doc_chips.chips_for({'doc_type': 'parent_ic'}), [])
        d = parent()
        d['vision_run_at'] = None
        self.assertEqual(student(d), [])

    def test_the_guardian_ic_name_match_is_never_read(self):
        d = parent(guardian_ic_name_match='mismatch')
        d['guardian_ic_name_match'] = 'mismatch'
        self.assertEqual(officer(d), officer(parent()))


class StandardTests(SimpleTestCase):
    def test_actions_only_on_amber_and_red(self):
        for d in (own(), own(name='partial'), own(auth='not_ic'), parent(), parent(readable=False),
                  parent(display_wrong_card=True), parent(auth='suspect')):
            for c in S.chips_for(d):
                with self.subTest(c['key']):
                    self.assertIn(c['student_action'], doc_chips.STUDENT_ACTIONS)
                    if c['state'] in ('green', 'grey') or c['kind'] != 'fact':
                        self.assertEqual(c['student_action'], 'none')
                    else:
                        self.assertNotEqual(c['student_action'], 'none')
        self.assertEqual(I.ic_student_action('name', 'amber', 'wrong_card', False), 'we_check')

    def test_no_name_or_ic_value_in_any_chip(self):
        docs = (own(vision_address='1 TEST ROAD'), own(auth='not_ic'), parent(), parent(display_wrong_card=True),
                parent(readable=False, address='1 TEST ROAD'))
        for d in docs:
            payload = json.dumps(doc_chips.chips_for(d) + S.chips_for(d))
            for value in (NAME, NRIC, '1 TEST ROAD', '030303'):
                with self.subTest(value=value):
                    self.assertNotIn(value, payload)


class V11IcRowsTests(SimpleTestCase):
    """Request #90 P2a: key document v1.1 (request #90). An unreadable must-have value is red; the live
    ``ic_rows`` keeps owner A's amber until P2b."""

    def test_unreadable_name_and_ic_no_are_red(self):
        rows = I.v11_ic_rows(own(name='unreadable', nric='unreadable'))
        self.assertEqual([(k, s) for k, s, _r, _c in rows], [('name', 'not'), ('ic_no', 'not')])
        self.assertEqual([(k, s) for k, s, _r, _c in I.ic_rows(own(name='unreadable', nric='unreadable'))],
                         [('name', 'partial'), ('ic_no', 'partial')])

    def test_every_other_word_is_unchanged(self):
        for name, nric in (('match', 'match'), ('partial', 'match'), ('mismatch', 'match'), ('', '')):
            with self.subTest(name=name, nric=nric):
                d = own(name=name, nric=nric)
                self.assertEqual(I.v11_ic_rows(d), I.ic_rows(d))

    def test_a_red_type_still_caps_with_its_own_reason(self):
        rows = I.v11_ic_rows(own(name='unreadable', auth='not_ic'))
        self.assertEqual(rows[0][:2], ('type', 'not'))
        self.assertTrue(all(r[1] == 'not' and r[3] for r in rows[1:]))
        self.assertEqual(I.ic_student_action('name', 'red', 'unreadable', False), 'reupload')
