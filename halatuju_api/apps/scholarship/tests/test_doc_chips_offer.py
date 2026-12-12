"""Chip S7: the offer letter's chips (``doc_chips_offer``), one rule for both audiences.

Synthetic SAMPLE values only. The dry run runs on the TEST database only (``allow_sqlite``), never a live one.
"""
from unittest import mock

from django.test import SimpleTestCase, TestCase

from apps.scholarship import doc_chips as O, doc_chips_offer as F, doc_chips_student as S
from apps.scholarship.eval import chip_dry_run
from apps.scholarship.serializers.documents import ApplicantDocumentSerializer
from apps.scholarship.tests.factories import create_document, make_application

_L = 'scholarship.docs.offerCheck.'


def offer(auth=None, seen='', **c):
    check = {'name': 'match', 'ic': 'match', 'pathway': 'match', 'reporting_date': '1 Jul 2099',
             'reporting_official': True, **c}
    return {'doc_type': 'offer_letter', 'pathway_check': check,
            'authenticity': {'status': auth, 'reason': '', 'doc_seen': seen} if auth else None}


def officer(doc):
    """{key: (state, reason)} of the officer's offer chips (the year chip left out)."""
    return {c['key']: (c['state'], c['reason']) for c in O.chips_for(doc) if c['kind'] != 'year'}


def student(doc):
    """{key: (state, student_action)} of the student's status chips (plain values and notes left out)."""
    return {c['key']: (c['state'], c['student_action']) for c in S.chips_for(doc) if c['kind'] == 'fact'}


def student_chip(doc, key):
    return next(c for c in S.chips_for(doc) if c['key'] == key)


class OfferPerStateTests(SimpleTestCase):
    def test_the_chips_in_order_on_both_screens(self):
        self.assertEqual(list(officer(offer())), ['name', 'ic_no', 'pathway', 'reportingDate'])
        self.assertEqual(list(student(offer())), ['name', 'icNo', 'pathway', 'reportingDate'])
        self.assertEqual(list(officer(offer('suspect'))), ['type', 'name', 'ic_no', 'pathway', 'reportingDate'])
        self.assertEqual(list(student(offer('suspect')))[0], 'type')            # shown first

    def test_name_every_word_both_audiences(self):
        table = {'match': ('green', 'none'), 'partial': ('amber', 'we_check'), 'uncertain': ('amber', 'we_check'),
                 'unreadable': ('amber', 'reupload'), 'mismatch': ('red', 'fix_entry'), 'pending': ('grey', 'none')}
        for word, (state, action) in table.items():
            with self.subTest(word):
                self.assertEqual(officer(offer(name=word))['name'], (state, word))
                self.assertEqual(student(offer(name=word))['name'], (state, action))

    def test_ic_no_every_word_both_audiences(self):
        table = {'match': ('green', 'none'), 'unreadable': ('amber', 'we_check'), 'mismatch': ('red', 'fix_entry'),
                 'pending': ('amber', 'we_check'), 'not_printed': ('grey', 'none')}   # pending: owner s7a
        for word, (state, action) in table.items():
            with self.subTest(word):
                self.assertEqual(officer(offer(ic=word))['ic_no'][0], state)
                self.assertEqual(student(offer(ic=word))['icNo'], (state, action))

    def test_pathway_every_word_both_audiences(self):
        cases = [({'pathway': 'match'}, 'green', 'match', 'none'),
                 ({'pathway': 'unknown', 'pathway_set_by_offer': True}, 'green', 'set_by_offer', 'none'),
                 ({'pathway': 'mismatch'}, 'amber', 'mismatch', 'we_check'),
                 ({'pathway': 'unknown'}, 'grey', 'unknown', 'none'),
                 ({'pathway': ''}, 'grey', 'unknown', 'none'),
                 ({'pathway': 'unknown', 'pathway_set_by_offer': 'true'}, 'grey', 'unknown', 'none')]   # True only
        for over, state, reason, action in cases:
            with self.subTest(over):
                self.assertEqual(officer(offer(**over))['pathway'], (state, reason))
                self.assertEqual(student(offer(**over))['pathway'], (state, action))
        self.assertEqual(student_chip(offer(), 'pathway')['label'], _L + 'course')    # the student reads "Course"

    def test_pathway_mismatch_is_never_red(self):
        for auth in (None, 'genuine', 'suspect', 'likely_genuine'):
            with self.subTest(auth):
                self.assertEqual(officer(offer(auth, pathway='mismatch'))['pathway'][0], 'amber')

    def test_type_chip(self):
        for auth in (None, 'genuine', 'likely_genuine'):
            with self.subTest(auth):
                self.assertNotIn('type', officer(offer(auth)))
                self.assertNotIn('type', student(offer(auth)))
        self.assertEqual(officer(offer('suspect'))['type'], ('amber', 'suspect'))
        self.assertEqual(student(offer('suspect'))['type'], ('amber', 'add_doc'))
        self.assertEqual(officer(offer('not_offer_letter'))['type'], ('red', 'not_offer_letter'))
        self.assertEqual(student(offer('not_offer_letter'))['type'], ('red', 'reupload'))
        self.assertEqual(student_chip(offer('suspect'), 'type')['label'], _L + 'type')

    def test_the_retired_officer_keys_are_gone(self):
        for doc in (offer('suspect', switched_from={'programme': 'SAMPLE'}), offer('genuine')):
            self.assertFalse({'official', 'switched'} & set(officer(doc)))


class OfferStudentActionTests(SimpleTestCase):
    def test_every_amber_or_red_student_chip_says_what_to_do(self):
        words = {'name': ('match', 'partial', 'uncertain', 'unreadable', 'mismatch', 'pending'),
                 'ic': ('match', 'unreadable', 'mismatch', 'pending', 'not_printed'),
                 'pathway': ('match', 'mismatch', 'unknown')}
        seen = 0
        for auth in (None, 'suspect', 'not_offer_letter', 'likely_genuine'):
            for field, values in words.items():
                for word in values:
                    for extra in ({}, {'reporting_date': ''}, {'switched_from': {'programme': 'SAMPLE'}}):
                        doc = offer(auth, **{field: word, **extra})
                        for chip in S.chips_for(doc):
                            if chip['kind'] == 'fact' and chip['state'] in ('amber', 'red'):
                                seen += 1
                                self.assertNotEqual(chip['student_action'], 'none', (auth, field, word, chip))
                            elif chip['kind'] != 'fact':
                                self.assertEqual(chip['student_action'], 'none')
        self.assertGreater(seen, 100)

    def test_green_grey_and_plain_say_nothing(self):
        for state in ('green', 'grey'):
            for key in F.OFFER_KEYS:
                self.assertEqual(F.offer_student_action(key, state, 'x', False), 'none')

    def test_the_action_table(self):
        table = [(('type', 'red', 'not_offer_letter'), 'reupload'), (('type', 'amber', 'suspect'), 'add_doc'),
                 (('name', 'red', 'mismatch'), 'fix_entry'), (('name', 'amber', 'partial'), 'we_check'),
                 (('name', 'amber', 'uncertain'), 'we_check'), (('name', 'amber', 'unreadable'), 'reupload'),
                 (('ic_no', 'red', 'mismatch'), 'fix_entry'), (('ic_no', 'amber', 'unreadable'), 'we_check'),
                 (('ic_no', 'amber', 'pending'), 'we_check'),
                 (('pathway', 'amber', 'mismatch'), 'we_check'), (('pathway', 'amber', 'switched'), 'we_check'),
                 (('reportingDate', 'amber', 'not_shown'), 'we_check')]
        for args, action in table:
            with self.subTest(args):
                self.assertEqual(F.offer_student_action(*args, False), action)


class OfferIcNotPrintedTests(SimpleTestCase):
    def test_not_printed_is_grey_with_no_reason_on_both_screens(self):
        for auth in (None, 'genuine', 'likely_genuine', 'suspect', 'not_offer_letter'):
            with self.subTest(auth):
                doc = offer(auth, ic='not_printed')
                self.assertEqual(officer(doc)['ic_no'], ('grey', ''))
                chip = student_chip(doc, 'icNo')
                self.assertEqual((chip['state'], chip['reason'], chip['label'], chip['student_action']),
                                 ('grey', '', _L + 'icNo', 'none'))


class OfferNameIcRedTests(SimpleTestCase):
    def test_red_only_on_mismatch(self):
        for word in ('match', 'partial', 'uncertain', 'unreadable', 'pending', 'not_printed', 'mismatch',
                     '', 'odd_word', None):
            with self.subTest(word):
                red = word == 'mismatch'
                for doc in (offer(name=word), offer(ic=word)):
                    states = officer(doc)
                    self.assertEqual(states['name'][0] == 'red' or states['ic_no'][0] == 'red', red)

    def test_the_red_words_are_the_ladders(self):
        from apps.scholarship.verdict_ladder import _OFFER_CHIP_RED   # test-only import; the module never does
        self.assertEqual(set(F.NAME_IC_RED), set(_OFFER_CHIP_RED))


class OfferNoteTests(SimpleTestCase):
    def notes(self, doc):
        return [c['label'] for c in S.chips_for(doc) if c['kind'] == 'note']

    def test_the_offer_notes_give_way_to_a_type_chip(self):
        self.assertEqual(self.notes(offer('suspect')), [])
        self.assertEqual(self.notes(offer('not_offer_letter')), [])

    def test_the_sample_note_stays(self):
        self.assertEqual(len(self.notes(offer('suspect', seen='sample_document'))), 1)

    def test_with_no_type_chip_the_note_stays(self):
        self.assertEqual(len(self.notes(offer('likely_genuine'))), 1)       # likely genuine: Type is hidden
        self.assertEqual(self.notes(offer('genuine')), [])

    def test_copied_values_are_plain_values_with_no_from_your_letter_tag(self):
        doc = offer(programme=' SAMPLE PROGRAMME ', institution='SAMPLE INSTITUTE', issuer='SAMPLE ISSUER',
                    offer_date='', intake='SAMPLE INTAKE', address='SAMPLE ADDRESS', candidate_name='SAMPLE NAME')
        plain = [(c['key'], c['label'], c.get('value'), c['state'], c['student_action'])
                 for c in S.chips_for(doc) if c['kind'] == 'plain']
        self.assertEqual(plain, [
            ('programme', _L + 'programme', 'SAMPLE PROGRAMME', 'grey', 'none'),
            ('institution', _L + 'institution', 'SAMPLE INSTITUTE', 'grey', 'none'),
            ('issuer', _L + 'issuer', 'SAMPLE ISSUER', 'grey', 'none'),
            ('date', _L + 'date', 'SAMPLE INTAKE', 'grey', 'none'),          # no offer date: the intake
            ('address', _L + 'address', 'SAMPLE ADDRESS', 'grey', 'none')])
        self.assertFalse([c for c in S.chips_for(doc) if c['label'].endswith('fromLetter')])
        self.assertFalse({'programme', 'institution'} & set(officer(doc)))      # officer: Checks panel only


class OfferUnreadAndPillTests(SimpleTestCase):
    unread = dict(name='pending', ic='pending', pathway='', reporting_date='', reporting_official=False)

    def test_an_unread_letter_is_grey_and_unread(self):
        doc = offer(**self.unread)
        self.assertEqual(officer(doc), {k: ('grey', 'pending') for k in F.OFFER_KEYS[1:]})
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'unread')
        self.assertEqual(set(student(doc).values()), {('grey', 'none')})
        self.assertEqual(S.pill_for(S.chips_for(doc)), 'unread')

    def test_the_pills(self):
        cases = [(offer(), 'verified'), (offer(pathway='unknown'), 'verified'),
                 (offer(reporting_official=False), 'verified'), (offer(name='partial'), 'check'),
                 (offer('suspect'), 'check'), (offer('not_offer_letter'), 'problem'),
                 (offer(ic='mismatch'), 'problem'), (offer(reporting_date=''), 'check')]
        for doc, pill in cases:
            with self.subTest(pill=pill, doc=doc['pathway_check'], auth=doc['authenticity']):
                self.assertEqual(O.pill_for(O.chips_for(doc)), pill)
                self.assertEqual(S.pill_for(S.chips_for(doc)), pill)

    def test_an_empty_check_is_unread_with_no_chips(self):              # review r1 nit 3
        for c in ({}, {'reporting_date': '1 Jul 2099', 'reporting_official': True}, {'pathway': 'mismatch'}):
            with self.subTest(c):
                doc = {'doc_type': 'offer_letter', 'pathway_check': c, 'authenticity': None}
                self.assertEqual(officer(doc), {})
                self.assertEqual(O.pill_for(O.chips_for(doc)), 'unread')
                self.assertEqual(student(doc), {})
                self.assertEqual(S.pill_for(S.chips_for(doc)), 'unread')
        with self.subTest('a copied value stays a plain value'):         # review r2 nit 3
            doc = {'doc_type': 'offer_letter', 'pathway_check': {'programme': 'SAMPLE'}, 'authenticity': None}
            self.assertEqual(officer(doc), {})
            self.assertEqual(student(doc), {})                           # no status chips
            plain = [(c['key'], c['kind'], c['state'], c.get('value'), c['student_action'])
                     for c in S.chips_for(doc)]
            self.assertEqual(plain, [('programme', 'plain', 'grey', 'SAMPLE', 'none')])
            self.assertEqual(S.pill_for(S.chips_for(doc)), 'unread')

    def test_an_empty_check_keeps_a_type_that_has_spoken(self):
        doc = {'doc_type': 'offer_letter', 'pathway_check': {},
               'authenticity': {'status': 'suspect', 'reason': '', 'doc_seen': ''}}
        self.assertEqual(officer(doc), {'type': ('amber', 'suspect')})
        self.assertEqual(student(doc), {'type': ('amber', 'add_doc')})

    def test_one_of_name_or_ic_present_is_not_empty(self):
        for c in ({'name': 'match'}, {'ic': 'match'}):
            with self.subTest(c):
                doc = {'doc_type': 'offer_letter', 'pathway_check': c}
                self.assertEqual(list(officer(doc)), ['name', 'ic_no', 'pathway', 'reportingDate'])

    def test_not_an_offer_object(self):
        self.assertIsNone(F.rows_for({'doc_type': 'offer_letter', 'pathway_check': None}))
        self.assertIsNone(F.rows_for({'doc_type': 'ic', 'pathway_check': {}}))
        self.assertEqual(officer({'doc_type': 'offer_letter', 'pathway_check': 'x'}), {})


class OfferOwnerS7aPendingTests(SimpleTestCase):
    """OWNER DECISION s7a (review r1 finding 1): owner chose (a), 2 Dec. A READ letter with IC 'pending' (no IC
    on the profile) shows an AMBER IC No chip (student: we_check), so the pill reads Check on both screens.
    Name 'pending' alone keeps its grey; an unread letter (both pending) stays all grey and Unread."""
    read = dict(pathway='unknown', reporting_date='x', reporting_official=False)

    def test_ic_pending_on_a_read_letter_is_amber_and_the_pill_check(self):
        doc = offer('genuine', name='match', ic='pending', **self.read)
        self.assertEqual(officer(doc), {'name': ('green', 'match'), 'ic_no': ('amber', 'pending'),
                                        'pathway': ('grey', 'unknown'), 'reportingDate': ('grey', 'read')})
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'check')
        self.assertEqual(student(doc), {'name': ('green', 'none'), 'icNo': ('amber', 'we_check'),
                                        'pathway': ('grey', 'none')})
        self.assertEqual(S.pill_for(S.chips_for(doc)), 'check')

    def test_ic_pending_keeps_its_amber_under_a_red_type(self):
        doc = offer('not_offer_letter', name='match', ic='pending')
        self.assertEqual(officer(doc)['ic_no'], ('amber', 'pending'))
        self.assertEqual(student(doc)['icNo'], ('amber', 'we_check'))

    def test_the_neighbours_do_not_move(self):
        self.assertEqual(officer(offer(name='pending', ic='pending'))['ic_no'], ('grey', 'pending'))
        self.assertEqual(O.pill_for(O.chips_for(offer(name='pending', ic='pending', **self.read))), 'unread')
        self.assertEqual(officer(offer(ic='not_printed'))['ic_no'], ('grey', ''))
        self.assertEqual(officer(offer(ic='unreadable'))['ic_no'], ('amber', 'unreadable'))

    def test_name_pending_with_ic_match_reads_verified_too(self):
        doc = offer('genuine', name='pending', ic='match', **self.read)
        self.assertEqual(officer(doc)['name'], ('grey', 'pending'))
        self.assertEqual(O.pill_for(O.chips_for(doc)), 'verified')
        self.assertEqual(S.pill_for(S.chips_for(doc)), 'verified')


class OfferOwnerQ1Tests(SimpleTestCase):
    """Q1 (owner answered (a), 1 Dec): under a red Type, Name and IC keep their colours, Pathway and the
    Reporting date status chip grey (review r1 nit 2)."""

    def test_a_name_and_ic_keep_their_colours_pathway_grey(self):
        doc = offer('not_offer_letter', ic='mismatch')
        self.assertEqual(officer(doc), {'type': ('red', 'not_offer_letter'), 'name': ('green', 'match'),
                                        'ic_no': ('red', 'mismatch'), 'pathway': ('grey', 'not_offer_letter'),
                                        'reportingDate': ('grey', 'not_offer_letter')})   # r1 nit 2
        self.assertEqual(student(doc)['name'], ('green', 'none'))
        self.assertEqual(student(doc)['icNo'], ('red', 'fix_entry'))
        self.assertEqual(student(doc)['pathway'], ('grey', 'none'))

    def test_a_blank_reporting_date_greys_beside_the_red_type_on_both_screens(self):
        doc = offer('not_offer_letter', reporting_date='', reporting_official=False)
        self.assertEqual(officer(doc)['reportingDate'], ('grey', 'not_offer_letter'))
        self.assertEqual(student(doc)['reportingDate'], ('grey', 'none'))
        self.assertEqual([c['key'] for c in S.chips_for(doc) if c['student_action'] != 'none'], ['type'])

    def test_a_plain_date_stays_plain_under_a_red_type(self):
        doc = offer('not_offer_letter', reporting_official=False)
        chip = next(c for c in O.chips_for(doc) if c['key'] == 'reportingDate')
        self.assertEqual((chip['kind'], chip['state'], chip['value']), ('plain', 'grey', '1 Jul 2099'))
        self.assertEqual(student_chip(doc, 'reportingDate')['kind'], 'plain')

    def test_a_suspect_type_leaves_the_reporting_date_alone(self):
        self.assertEqual(officer(offer('suspect', reporting_date=''))['reportingDate'], ('amber', 'not_shown'))
        self.assertEqual(officer(offer('suspect'))['reportingDate'], ('green', 'official'))

    def test_the_policy_function(self):
        self.assertEqual(F._q1_type_red_policy('name', 'verified', 'match', None), ('verified', 'match', False))
        self.assertEqual(F._q1_type_red_policy('name', 'verified', 'match', 'not_x'), ('verified', 'match', False))
        self.assertEqual(F._q1_type_red_policy('pathway', 'partial', 'mismatch', 'not_x'),
                         ('unknown', 'not_x', False))
        self.assertEqual(F._q1_type_red_policy('pathway', 'verified', 'match', None), ('verified', 'match', False))

    def test_b_would_cap_all_three(self):
        with (mock.patch.object(F, 'Q1_TYPE_RED_CAPS', frozenset({'name', 'ic_no', 'pathway'})),
              mock.patch.object(F, 'Q1_TYPE_RED_GREYS', frozenset())):
            doc = offer('not_offer_letter')
            for key in ('name', 'ic_no', 'pathway'):
                self.assertEqual(officer(doc)[key], ('red', 'not_offer_letter'))
            self.assertEqual(student(doc)['name'], ('red', 'reupload'))       # a capped chip: upload again


class OfferOwnerQ2Tests(SimpleTestCase):
    """Q2 (owner answered (a), 1 Dec): a course switch folds into an amber Pathway chip, reason 'switched'."""
    sw = {'switched_from': {'programme': 'SAMPLE A', 'institution': 'SAMPLE B'}}

    def test_a_folds_into_pathway(self):
        doc = offer(**self.sw)
        self.assertEqual(officer(doc)['pathway'], ('amber', 'switched'))
        self.assertNotIn('switched', officer(doc))
        self.assertEqual(student(doc)['pathway'], ('amber', 'we_check'))
        self.assertNotIn('switched', student(doc))

    def test_a_a_mismatch_keeps_its_reason(self):
        self.assertEqual(officer(offer(pathway='mismatch', **self.sw))['pathway'], ('amber', 'mismatch'))

    def test_no_switch_no_change(self):
        self.assertEqual(F._q2_switched_as_pathway('verified', 'match', False), (('verified', 'match'), None))
        self.assertEqual(officer(offer(switched_from=None))['pathway'], ('green', 'match'))

    def test_b_would_add_a_separate_chip(self):
        with mock.patch.object(F, 'Q2_SWITCHED_AS_PATHWAY', False):
            doc = offer(**self.sw)
            self.assertEqual(list(officer(doc)), ['name', 'ic_no', 'pathway', 'switched', 'reportingDate'])
            self.assertEqual(officer(doc)['pathway'], ('green', 'match'))
            self.assertEqual(officer(doc)['switched'], ('amber', 'switched'))
            self.assertEqual(student(doc)['switched'], ('amber', 'we_check'))
            self.assertEqual(student_chip(doc, 'switched')['label'], _L + 'switched')


class OfferOwnerQ3Tests(SimpleTestCase):
    """Q3 (owner answered (a), 1 Dec): Reporting date green only when official, else the plain date."""

    def test_a_official_is_green(self):
        self.assertEqual(officer(offer())['reportingDate'], ('green', 'official'))
        self.assertEqual(student(offer())['reportingDate'], ('green', 'none'))

    def test_a_official_carries_the_date_as_the_student_chip_value(self):     # review r1 nit 4
        doc = offer(reporting_date=' 1 Jul 2099 ')
        s = student_chip(doc, 'reportingDate')
        self.assertEqual((s['kind'], s['state'], s['value'], s['student_action']),
                         ('fact', 'green', '1 Jul 2099', 'none'))
        self.assertEqual(F.offer_rows(doc, doc['pathway_check'])[-1][-1], '1 Jul 2099')   # one rule: on the row
        o = next(c for c in O.chips_for(doc) if c['key'] == 'reportingDate')
        self.assertNotIn('value', o)                       # the officer's fact chip keeps the standard shape
        self.assertNotIn('value', student_chip(offer(reporting_date=''), 'reportingDate'))   # blank: no value

    def test_a_not_official_is_a_plain_value(self):
        for flag in (False, None, 'true', 1):                                  # exactly True only
            with self.subTest(flag):
                doc = offer(reporting_official=flag, reporting_date=' 1 Jul 2099 ')
                chip = next(c for c in O.chips_for(doc) if c['key'] == 'reportingDate')
                self.assertEqual((chip['kind'], chip['state'], chip['value']), ('plain', 'grey', '1 Jul 2099'))
                s = student_chip(doc, 'reportingDate')
                self.assertEqual((s['kind'], s['value'], s['student_action']), ('plain', '1 Jul 2099', 'none'))

    def test_a_blank_date_is_amber_not_shown(self):
        for flag in (True, False):
            with self.subTest(flag):
                doc = offer(reporting_date='  ', reporting_official=flag)
                self.assertEqual(officer(doc)['reportingDate'], ('amber', 'not_shown'))
                self.assertEqual(student(doc)['reportingDate'], ('amber', 'we_check'))

    def test_never_not_printed(self):
        for over in ({}, {'reporting_date': ''}, {'reporting_official': False}):
            self.assertNotEqual(officer(offer(**over))['reportingDate'][1], 'not_printed')

    def test_b_would_always_be_plain(self):
        with mock.patch.object(F, 'Q3_GREEN_WHEN_OFFICIAL', False):
            self.assertEqual(F._q3_reporting_date_state({'reporting_date': 'D', 'reporting_official': True}),
                             ('unknown', 'read', 'plain', 'D'))
            self.assertEqual(F._q3_reporting_date_state({'reporting_date': ''}),
                             ('partial', 'not_shown', 'fact', None))


# ── the dry run (TEST database only) ───────────────────────────────────────────────────────────

def _before_officer(payload):
    """The officer offer chips BEFORE chip S7 (identity via fact_status, unreadable amber; Pathway amber
    unless match / set by offer; an 'official' chip; Reporting date green when printed; a separate
    Switched chip), frozen for the dry run."""
    c = payload.get('pathway_check')
    if payload.get('doc_type') != 'offer_letter' or not isinstance(c, dict):
        return O.chips_for(payload)
    st = {'verified': 'green', 'partial': 'amber', 'not': 'red', 'unknown': 'grey'}
    auth = (payload.get('authenticity') or {}).get('status')
    fake = isinstance(auth, str) and auth.startswith('not_')

    def chip(key, status):
        return {'key': key, 'state': st[status], 'kind': 'fact'}

    def ident(s):
        return 'partial' if s == 'unreadable' else O.fact_status(s)
    name, ic = c.get('name'), c.get('ic')
    chips = [chip('name', ident(name)), chip('ic_no', ident(ic))]
    if c.get('pathway'):
        green = not fake and (c['pathway'] == 'match' or bool(c.get('pathway_set_by_offer')))
        chips.append(chip('pathway', 'verified' if green else 'partial'))
    if auth:
        chips.append(chip('official', 'verified' if auth == 'genuine' else ('not' if fake else 'partial')))
    if not (name == 'pending' and ic == 'pending'):
        chips.append(chip('reportingDate', 'verified' if (c.get('reporting_date') or '').strip() else 'partial'))
    if c.get('switched_from'):
        chips.append(chip('switched', 'partial'))
    return chips + [x for x in O.chips_for(payload) if x['kind'] == 'year']


def _before_student(payload):
    """The student offer badges BEFORE chip S7 (Name / IC only; no Type, Course or Reporting date chip;
    the genuineness note always), frozen for the dry run."""
    c = payload.get('pathway_check')
    if payload.get('doc_type') != 'offer_letter' or not isinstance(c, dict):
        return S.chips_for(payload)
    tone = {'match': 'green', 'partial': 'amber', 'uncertain': 'amber', 'mismatch': 'red'}
    chips = [{'key': k, 'state': tone.get(c.get(f), 'grey'), 'kind': 'fact'} for k, f in (('name', 'name'), ('ic', 'ic'))]
    if c.get('pathway') == 'mismatch':
        chips += [{'key': k, 'state': 'amber', 'kind': 'fact'} for k in ('programme', 'institution') if c.get(k)]
    return chips + [x for x in S.chips_for(payload) if x['kind'] == 'note']


class OfferDryRunTests(TestCase):
    def test_serializing_moves_no_band_and_the_offer_pills_that_move_are_counted(self):
        """Lead ruling 10 (#90 P2b2): since P2b2 the verdict's bands are card points, read through the card
        adapter (``card_chips``), so bands MAY move against the pre-P2b2 engine by design. What is still
        true, and pinned: serializing the documents moves no band (before and after, same engine), the
        verdict reaches the chip rows only through the adapter (no fallback, nothing refused), and the
        pill counts below."""
        full = {'name': 'match', 'ic': 'match', 'pathway': 'match', 'reporting_date': '1 Jul 2099',
                'reporting_official': True}
        specs = [  # (pathway_check, authenticity)
            (full, 'genuine'),
            (dict(full, ic='not_printed'), 'genuine'),
            (dict(full, pathway='unknown', reporting_date=''), 'genuine'),
            (full, 'not_offer_letter'),
            (full, 'suspect'),
            (full, 'likely_genuine'),
            (dict(full, name='pending', ic='pending', pathway='', reporting_date=''), None),
            (dict(full, name='partial'), 'genuine'),
            (dict(full, reporting_official=False), 'genuine'),
            (dict(full, switched_from={'programme': 'SAMPLE'}), 'genuine'),
        ]
        app = make_application()
        cases = {create_document(app, 'offer_letter', storage_path='s').pk: spec for spec in specs}

        def pathway_check(_self, obj):
            return dict(cases[obj.pk][0]) if obj.pk in cases else None

        def authenticity(_self, obj):
            auth = cases.get(obj.pk, (None, None))[1]
            return {'status': auth, 'reason': '', 'doc_seen': ''} if auth else None

        with (mock.patch.object(ApplicantDocumentSerializer, 'get_pathway_check', pathway_check),
              mock.patch.object(ApplicantDocumentSerializer, 'get_authenticity', authenticity)):
            result = chip_dry_run.run_dry(old=_before_officer, student_old=_before_student, allow_sqlite=True)
        self.assertTrue(result['bands_identical'])
        self.assertEqual(result['chip_fallbacks'], 0)
        row = result['per_type']['offer_letter']
        self.assertEqual(row['docs'], len(specs))
        # Officer pills that move (both the plan's): likely genuine (its amber 'official' chip is gone:
        # check -> verified) and the unread letter (Name / IC 'pending' were amber: check -> unread).
        self.assertEqual(row['pill_changed'], 2)
        # The one Problem pill is the private letter (red Type); against the frozen pre-Problem rule it was
        # Check (its red 'official' chip), so it is also the one Check -> Problem.
        self.assertEqual(row['problem_pills'], 1)
        self.assertEqual(row['check_to_problem'], 1)
        # Student pills: course unknown + no date (verified -> check), private letter (verified -> problem),
        # suspect (verified -> check, the Type chip), switched (verified -> check, Course amber).
        self.assertEqual(row['student_pill_changed'], 4)


class V11OfferRowsTests(SimpleTestCase):
    """Request #90 P2a: key document v1.1 (request #90). Name unreadable red, Course red when the course
    breaks a rule, a blank Reporting date grey. ``offer_rows`` is unchanged."""

    @staticmethod
    def _st(rows):
        return {r[0]: (r[1], r[2]) for r in rows}

    def test_name_unreadable_is_red(self):
        d = offer(name='unreadable')
        self.assertEqual(self._st(F.v11_offer_rows(d, d['pathway_check']))['name'], ('not', 'unreadable'))
        self.assertEqual(self._st(F.offer_rows(d, d['pathway_check']))['name'][0], 'partial')
        self.assertEqual(F.v11_offer_student_action('name', 'red', 'unreadable', False), 'reupload')

    def test_course_red_only_when_the_course_breaks_a_rule(self):
        d = offer(pathway='mismatch')
        c = d['pathway_check']
        self.assertEqual(self._st(F.v11_offer_rows(d, c))['pathway'], ('partial', 'mismatch'))
        self.assertEqual(self._st(F.v11_offer_rows(d, c, course_breaks_rule=True))['pathway'],
                         ('not', 'rule_not_met'))
        self.assertEqual(F.v11_offer_student_action('pathway', 'red', 'rule_not_met', False), 'we_check')

    def test_under_a_red_type_course_stays_grey(self):
        d = offer(auth='not_offer_letter')
        rows = self._st(F.v11_offer_rows(d, d['pathway_check'], course_breaks_rule=True))
        self.assertEqual(rows['type'][0], 'not')
        self.assertEqual(rows['pathway'][0], 'unknown')

    def test_blank_reporting_date_is_grey_not_shown(self):
        d = offer(reporting_date='')
        self.assertEqual(self._st(F.v11_offer_rows(d, d['pathway_check']))['reportingDate'],
                         ('unknown', 'not_shown'))
        self.assertEqual(self._st(F.offer_rows(d, d['pathway_check']))['reportingDate'][0], 'partial')

    def test_everything_else_is_unchanged(self):
        for kw in ({}, {'ic': 'not_printed'}, {'name': 'mismatch'}, {'name': 'pending', 'ic': 'pending'}):
            with self.subTest(**kw):
                d = offer(**kw)
                self.assertEqual(F.v11_offer_rows(d, d['pathway_check']), F.offer_rows(d, d['pathway_check']))


class V11P2b2RulingsTests(SimpleTestCase):
    """Lead rulings 2-4 (#90 P2b2, 10 Dec). Course AMBER while she must still confirm the course; Type
    AMBER when the issuer could not be checked (stored genuineness status 'unchecked')."""

    @staticmethod
    def _st(rows):
        return {r[0]: (r[1], r[2]) for r in rows}

    def test_a_grey_course_turns_amber_when_she_must_confirm_it(self):
        d = offer(auth='genuine', pathway='unknown')
        c = d['pathway_check']
        self.assertEqual(self._st(F.v11_offer_rows(d, c))['pathway'][0], 'unknown')
        self.assertEqual(self._st(F.v11_offer_rows(d, c, course_to_confirm=True))['pathway'],
                         ('partial', 'to_confirm'))
        self.assertEqual(F.v11_offer_student_action('pathway', 'amber', 'to_confirm', False), 'fix_entry')

    def test_a_green_course_turns_amber_when_she_must_confirm_it(self):
        # Key document v1.2 line 370: Course is green only when it matches what she DECLARED. A read
        # that matched while the verdict still asks her to confirm the course is amber, 'to_confirm'.
        for kw in ({}, {'pathway': 'unknown', 'pathway_set_by_offer': True}):
            with self.subTest(**kw):
                d = offer(auth='genuine', **kw)
                c = d['pathway_check']
                self.assertEqual(self._st(F.v11_offer_rows(d, c))['pathway'][0], 'verified')
                self.assertEqual(self._st(F.v11_offer_rows(d, c, course_to_confirm=True))['pathway'],
                                 ('partial', 'to_confirm'))

    def test_an_amber_or_red_course_keeps_its_own_reason(self):
        d = offer(auth='genuine', pathway='mismatch')
        c = d['pathway_check']
        self.assertEqual(self._st(F.v11_offer_rows(d, c, course_to_confirm=True))['pathway'],
                         self._st(F.v11_offer_rows(d, c))['pathway'])
        d = offer(auth='genuine')
        rows = self._st(F.v11_offer_rows(d, d['pathway_check'], course_breaks_rule=True, course_to_confirm=True))
        self.assertEqual(rows['pathway'], ('not', 'rule_not_met'))

    def test_never_under_a_red_type(self):
        d = offer(auth='not_offer_letter', pathway='unknown')
        rows = self._st(F.v11_offer_rows(d, d['pathway_check'], course_to_confirm=True))
        self.assertEqual(rows['type'][0], 'not')
        self.assertNotEqual(rows['pathway'][0], 'partial')

    def test_an_issuer_not_checked_is_an_amber_type(self):
        d = dict(offer(), vision_fields={'authenticity': {'status': 'unchecked'}})
        rows = F.v11_offer_rows(d, d['pathway_check'])
        self.assertEqual(rows[0][:3], ('type', 'partial', 'issuer_not_checked'))
        self.assertEqual(F.v11_offer_student_action('type', 'amber', 'issuer_not_checked', False), 'we_check')
        self.assertNotIn('type', self._st(F.offer_rows(d, d['pathway_check'])))     # offer_rows unchanged
        plain = dict(offer(), vision_fields={'authenticity': {'status': 'genuine'}})
        self.assertNotIn('type', self._st(F.v11_offer_rows(plain, plain['pathway_check'])))


class V11WhollyUnreadableTests(SimpleTestCase):
    """Review r1 finding 2 (key document line 90): a letter that cannot be read AT ALL counts as missing."""

    def test_the_stored_read_says_unreadable(self):
        d = {'doc_type': 'offer_letter', 'vision_fields': {'student_verdict': 'unreadable', 'fields': {}},
             'pathway_check': {'name': 'unreadable', 'ic': 'unreadable'}}
        self.assertTrue(F.v11_wholly_unreadable(d, d['pathway_check']))
        self.assertTrue(F.v11_wholly_unreadable(d, {}))           # the stored verdict alone is enough

    def test_name_and_ic_unreadable_with_nothing_else_read(self):
        d = offer(name='unreadable', ic='unreadable', reporting_date='', reporting_official=False,
                  pathway='unknown', programme='', institution='', switched_from=None)
        self.assertTrue(F.v11_wholly_unreadable(d, d['pathway_check']))

    def test_anything_else_read_is_not_wholly_unreadable(self):
        for key in ('candidate_name', 'candidate_nric', 'programme', 'institution', 'issuer', 'offer_date',
                    'intake', 'reporting_date', 'address', 'stream', 'bidang'):
            with self.subTest(key=key):
                d = offer(name='unreadable', ic='unreadable', **{'reporting_date': '', key: 'SAMPLE'})
                self.assertFalse(F.v11_wholly_unreadable(d, d['pathway_check']))

    def test_only_the_name_unreadable_keeps_ruling_q2(self):
        for ic in ('match', 'pending', 'not_printed', 'mismatch'):
            with self.subTest(ic=ic):
                d = offer(name='unreadable', ic=ic, reporting_date='')
                self.assertFalse(F.v11_wholly_unreadable(d, d['pathway_check']))
        d = offer(ic='unreadable', reporting_date='')                   # Name read, IC not: not wholly
        self.assertFalse(F.v11_wholly_unreadable(d, d['pathway_check']))

    def test_unread_or_a_non_dict_check_is_not_wholly_unreadable(self):
        d = offer(name='pending', ic='pending', reporting_date='')
        self.assertFalse(F.v11_wholly_unreadable(d, d['pathway_check']))
        self.assertFalse(F.v11_wholly_unreadable({'doc_type': 'offer_letter'}, None))
        d = {'doc_type': 'offer_letter', 'vision_fields': {'student_verdict': 'review_manually'}}
        self.assertFalse(F.v11_wholly_unreadable(d, {}))
