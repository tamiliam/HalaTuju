"""Truth-file reader of the OCR-first dry run (`eval/ocr_first_dryrun.py`): electricity bill, birth
certificate and STR scored against a hand-checked truth file. Invented keys, text and values in a tmp
folder; the parser is faked (its own tests live elsewhere). No corpus, no database."""
import contextlib
import io
import json
import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship.eval import ocr_first_dryrun as dr

SECRET_NAME = 'ZZQX FAKENAME BIN TESTER'
SECRET_NRIC = '030303-04-0506'
SECRET_AMT = 'RM 1,234.50'

FAKE_READ = {'name': SECRET_NAME, 'amount': '1234.5', 'bill_date': '03/02/2025', 'address': 'Jalan Palsu 1'}
# TD-841: every dry-run summary carries the IPG campus list it read; these reports read none.
NO_CAMPUS_LIST = dr.rp.campus_list_summary(())


def _doc(split='heldout', readable=True, complete=True, fields=None, not_checked=()):
    return {'split': split, 'format': 'x', 'parser_lane': 'x', 'is_readable': readable, 'complete': complete,
            'fields': fields if fields is not None else {}, 'not_checked': list(not_checked), 'note': ''}


class TruthReaderTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.snap = tmp.name
        os.makedirs(os.path.join(self.snap, '_answer_keys'))

    def text(self, key):
        with open(os.path.join(self.snap, key + '.ocr.txt'), 'w', encoding='utf-8') as f:
            f.write('fake text')

    def truth(self, name, container, docs, heldout=None):
        body = {'page': 'x', 'doc_type': 'x', 'saved_at': 'now', 'about': 'x',
                'heldout': heldout if heldout is not None else [k for k, d in docs.items()
                                                                if d['split'] == 'heldout'],
                container: docs}
        path = os.path.join(self.snap, '_answer_keys', f'{name}_truth.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(body, f)
        return path

    def counts(self, doc_type='electricity_bill', read=FAKE_READ, path=None):
        path = path or dr.truth_path(self.snap, doc_type)
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=read):
            return dr.truth_counts(self.snap, doc_type, path)

    def test_bills_and_docs_containers_both_read(self):
        for name, container in (('tnb', 'bills'), ('bc', 'docs')):
            self.truth(name, container, {'k__a1__d1': _doc(fields={'name': SECRET_NAME})})
            self.text('k__a1__d1')
            c = self.counts('electricity_bill' if name == 'tnb' else 'birth_certificate')
            self.assertEqual((c['heldout']['docs'], c['heldout']['locked'], c['heldout']['core_right']),
                             (1, 1, 1), container)

    def test_missing_file_is_none(self):
        self.assertIsNone(dr.truth_counts(self.snap, 'str', dr.truth_path(self.snap, 'str')))

    def test_null_is_blank_correct_and_extra_when_rules_print_it(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(fields={'address': None, 'unpaid_balance': None,
                                                               'name': SECRET_NAME})})
        self.text('k__a1__d1')
        f = self.counts()['heldout']['fields']
        self.assertEqual(f['unpaid_balance']['blank_correct'], 1)     # rules print nothing, truth: absent
        self.assertEqual(f['address']['extra'], 1)                    # rules print an address the bill lacks
        self.assertEqual(f['name']['exact'], 1)

    def test_not_checked_skipped_not_counted(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(complete=False, fields={'name': SECRET_NAME},
                                                       not_checked=['amount', 'address'])})
        self.text('k__a1__d1')
        h = self.counts()['heldout']
        self.assertEqual(h['core_total'], 1)
        self.assertEqual(h['incomplete'], 1)
        self.assertNotIn('amount', h['fields'])

    def test_unreadable_skipped_and_counted(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(readable=False, complete=True, fields={})})
        self.text('k__a1__d1')
        h = self.counts()['heldout']
        self.assertEqual((h['docs'], h['unreadable'], h['locked'], h['core_total']), (1, 1, 0, 0))

    def test_heldout_and_dev_counted_apart(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc('heldout', fields={'name': SECRET_NAME}),
                                     'k__a2__d2': _doc('dev', fields={'name': 'OTHER PERSON'})})
        self.text('k__a1__d1')
        self.text('k__a2__d2')
        c = self.counts()
        self.assertEqual((c['heldout']['docs'], c['heldout']['core_right']), (1, 1))
        self.assertEqual((c['dev']['docs'], c['dev']['core_right']), (1, 0))
        self.assertEqual(c['dev']['wrong']['name'], 1)

    def test_heldout_list_wins_over_missing_split_flag(self):
        d = _doc('dev', fields={'name': SECRET_NAME})
        self.truth('tnb', 'bills', {'k__a1__d1': d}, heldout=['k__a1__d1'])
        self.text('k__a1__d1')
        self.assertEqual(self.counts()['heldout']['docs'], 1)

    def test_no_text_and_rules_unanswered_counted(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(fields={'name': 'A'}), 'k__a2__d2': _doc(fields={'name': 'A'})})
        self.text('k__a2__d2')
        h = self.counts(read=None)['heldout']
        self.assertEqual((h['no_text'], h['rules_unanswered'], h['locked']), (1, 1, 0))

    def test_normalisers(self):
        self.assertEqual(dr._tidy_amount(SECRET_AMT), dr._tidy_amount('1234.5'))
        self.assertNotEqual(dr._tidy_amount('12.00'), dr._tidy_amount('12.01'))
        self.assertEqual(dr._tidier('recipient_nric')('030303-04-0506'), '030303040506')
        self.assertEqual(dr._tidier('year')('Tahun 2025'), '2025')
        self.assertEqual(dr._tidier('bc_child_dob')('3 Feb 2025'), dr._tidier('bc_child_dob')('03/02/2025'))
        self.assertEqual(dr._guard_key('bc_father_nric'), 'nric')
        self.assertEqual(dr._guard_key('recipient_name'), 'name')
        self.assertIsNone(dr._guard_key('address'))

    def test_summary_sets_truth_status_and_gate(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(fields={'name': 'NOT THE SAME'})})
        self.text('k__a1__d1')
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=FAKE_READ):
            self.text('electricity_bill__a9__d9')
            rows = {r['doc_type']: r for r in dr.other_summary(self.snap)}
        r = rows['electricity_bill']
        self.assertEqual(r['status'], 'truth set')
        self.assertEqual(r['gate'], 'fail')                          # 1 held-out doc, a wrong name
        self.assertIn('wrong name', r['why'])
        self.assertEqual(rows['birth_certificate']['status'], 'no cached text')

    def test_no_truth_file_keeps_no_truth_set(self):
        self.text('electricity_bill__a9__d9')
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=FAKE_READ):
            r = {r['doc_type']: r for r in dr.other_summary(self.snap)}['electricity_bill']
        self.assertEqual(r['status'], 'no truth set')
        self.assertNotIn('truth', r)
        self.assertNotIn('gate', r)

    def test_cli_truth_file_override(self):
        other = self.truth('elsewhere', 'bills', {'k__a1__d1': _doc(fields={'name': SECRET_NAME})})
        self.text('k__a1__d1')
        self.text('electricity_bill__a9__d9')
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=FAKE_READ):
            r = {r['doc_type']: r for r in dr.other_summary(self.snap, {'electricity_bill': other})}
        self.assertEqual(r['electricity_bill']['status'], 'truth set')

    def test_wrong_ic_lands_in_nric_bucket_and_fails_gate(self):
        read = {'recipient_nric': '000101-01-0001', 'recipient_name': 'FAKE ONE'}
        self.truth('str', 'docs', {'k__a1__d1': _doc(fields={'recipient_nric': '030303-02-0002',
                                                              'recipient_name': 'FAKE ONE'})})
        self.text('k__a1__d1')
        h = self.counts('str', read=read)['heldout']
        self.assertEqual(h['wrong']['nric'], 1)
        verdict, why = dr.truth_gate(h)
        self.assertEqual(verdict, 'fail')
        self.assertIn('wrong nric', why)

    def test_empty_or_missing_container_fails_gate_counts_only(self):
        for body in ({'heldout': ['k__a1__d1'], 'docs': {}}, {'heldout': ['k__a1__d1']}, {'bills': 'junk'}):
            path = os.path.join(self.snap, '_answer_keys', 'str_truth.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(body, f)
            self.text('str__a9__d9')
            with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=FAKE_READ):
                row = {r['doc_type']: r for r in dr.other_summary(self.snap)}['str']
            self.assertEqual(row['status'], 'truth set')
            self.assertEqual(row['gate'], 'fail')
            self.assertEqual(row['truth']['heldout']['docs'], 0)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                dr.print_report({'split': 'heldout', 'ipg_campus_list': NO_CAMPUS_LIST, 'offers': [], 'other': [row]})
            self.assertNotIn('k__a1__d1', buf.getvalue())

    def test_pass_case_twenty_heldout_clean(self):
        docs = {f'k__a{i}__d{i}': _doc(fields={'recipient_name': 'FAKE ONE', 'recipient_nric': '000101-01-0001',
                                                'amount': '100'}) for i in range(21)}
        self.truth('str', 'docs', docs)
        for k in docs:
            self.text(k)
        read = {'recipient_name': 'FAKE ONE', 'recipient_nric': '000101010001', 'amount': 'RM 100.00'}
        h = self.counts('str', read=read)['heldout']
        self.assertEqual((h['locked'], h['core_total'], h['core_right']), (21, 63, 63))
        self.assertEqual(dr.truth_gate(h), ('pass', ''))

    def test_unanswered_share_printed_next_to_agreement(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(fields={'name': 'A'}), 'k__a2__d2': _doc(fields={'name': 'A'})})
        self.text('k__a1__d1')
        self.text('k__a2__d2')
        self.text('electricity_bill__a9__d9')
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=None):
            row = {r['doc_type']: r for r in dr.other_summary(self.snap)}['electricity_bill']
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            dr.print_report({'split': 'heldout', 'ipg_campus_list': NO_CAMPUS_LIST, 'offers': [], 'other': [row]})
        self.assertIn('rules unanswered 2 (100.0%', buf.getvalue())

    def test_printed_report_has_counts_only(self):
        self.truth('tnb', 'bills', {'k__a1__d1': _doc(fields={'name': SECRET_NAME, 'amount': SECRET_AMT,
                                                               'address': 'Rumah Rahsia 9'})})
        self.text('k__a1__d1')
        self.text('electricity_bill__a9__d9')
        with mock.patch.object(dr.doc_parse, 'parse_by_labels', return_value=FAKE_READ):
            s = {'split': 'heldout', 'ipg_campus_list': NO_CAMPUS_LIST, 'offers': [],
                 'other': dr.other_summary(self.snap)}
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            dr.print_report(s)
        out = buf.getvalue() + json.dumps(s)
        self.assertIn('TRUTH heldout', out)
        for secret in (SECRET_NAME, SECRET_NRIC, SECRET_AMT, 'Rumah Rahsia', 'Jalan Palsu', 'k__a1__d1', 'a1__d1'):
            self.assertNotIn(secret, out)
