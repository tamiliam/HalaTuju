"""The chip-words catalog: every key / state / reason / student action / pill / student label the server can
emit on a document chip, grouped per family. TEST AND EVAL ONLY: no engine imports this
(``tests/test_doc_chips_import_fence.py``). Display only; it changes no chip.

Why: the web is about to drop its old fallback rules (chip standard Sprint 9), so a NEW server word must
never reach a screen without a translation. ``tests/fixtures/chip_words.json`` is the reviewed list;
``tests/test_chip_words_catalog.py`` fails when the code and the file disagree, and checks that every chip
the parity fixture produces is inside it.

The file is generated, never hand-edited. Regenerate (from ``halatuju_api``):

    python -m apps.scholarship.eval.chip_words_catalog

Where a word is built from a TABLE in the chip modules, the table is imported (so a new row shows up on
its own). Where a word is only a literal inside a function, it is listed here with the module and the rule
it comes from. A literal that is missed is caught by the AST test (every literal the chip modules build
chips from must be listed) and by the parity-fixture membership test; a word BUILT at run time
(``not_<doc type>``, the ``assist.<verdict>`` label tails) is covered only by this generator reading the
real tables (known gaps: ``docs/document-chip-standard.md``).
"""
import json
import pathlib

from .. import doc_chips, doc_chips_academic, doc_chips_identity as ID, doc_chips_offer as O, doc_chips_relationship
from .. import doc_chips_income
from .. import doc_chips_student as student

CATALOG_PATH = pathlib.Path(__file__).resolve().parent.parent / 'tests' / 'fixtures' / 'chip_words.json'
REGENERATE = 'python -m apps.scholarship.eval.chip_words_catalog'   # run from halatuju_api

_D = student._D                                  # 'scholarship.docs.'


def _s(*groups):
    """One sorted, de-duplicated list from words, strings or iterables of words."""
    out = set()
    for g in groups:
        out.update([g] if isinstance(g, str) else g)
    return sorted(out)


# ── reasons shared by many families ─────────────────────────────────────────────────────────

# The engine's check words: the three tone sets of ``doc_chips.fact_status`` plus the grey words the
# engines serve (a word nothing lists reads grey) and the empty reason of a plain tag.
_ENGINE = _s(doc_chips._VERIFIED, doc_chips._PARTIAL, doc_chips._NOT,
             ('unknown', 'none', 'no_ref', 'not_read', 'not_compared', 'not_spm', 'pending', 'not_printed',
              'mismatch', 'partial', 'match', 'unreadable', 'read', ''))


def _genuineness_words():
    """The Type chip's reason / the cap reason: ``authenticity.status`` (``genuineness.bands``): suspect,
    ``not_<doc type>`` (one per document type, plus ``not_document`` when no type is known), ``final_owed``
    (``bands.FINAL_OWED``) and the wrong-type fallback. A GENUINE word never makes a chip."""
    from ..genuineness import bands
    from ..models import ApplicantDocument
    # 'genuine' / 'likely_genuine': the student's amber note still shows for 'likely_genuine'
    # (doc_chips_student._ic_checklist / _genuineness_note), so it can be a reason there.
    return _s('suspect', 'low_confidence', 'not_document', bands.FINAL_OWED, 'genuine', 'likely_genuine',
              (f'not_{t}' for t, _label in ApplicantDocument.DOC_TYPES))


_GEN_KEYS = ('genuine', 'wrongType', 'finalOwed', 'type', 'genuineness')   # doc_chips._genuineness_chip, student note


def _year_family():
    """``doc_chips.year_chip``: the year beside the facts (``_YEAR_STATUS`` words, '' when none is served)."""
    return {'officer_keys': _s(k for _t, _c, _f, k in doc_chips._YEAR_SOURCES),
            'student_keys': [], 'student_labels': [],
            'reasons': _s(doc_chips._YEAR_STATUS, 'current', 'off', '')}


def _fam(officer_keys, student_keys, reasons, labels=()):
    return {'officer_keys': _s(officer_keys), 'student_keys': _s(student_keys), 'reasons': _s(reasons),
            'student_labels': _s(labels)}


_INCOME_POINTS = ('amount', 'period', 'avgContribution', 'monthsAveraged', 'totalAccumulated', 'statementDate',
                  'address')   # identity_checks.income_proof_check ``raw_points`` (the student plain chips)


def _families():
    gen = _genuineness_words()
    I, U, S = student._I, student._U, student._S
    rel_keys = _s(doc_chips_relationship.BC_KEYS, doc_chips_relationship.GUARDIAN_KEYS, 'type')
    academic_reasons = _s(
        _ENGINE, gen,
        doc_chips_academic._SLIP, doc_chips_academic._KIND, doc_chips_academic._CGPA, doc_chips_academic._GRADES,
        doc_chips_academic._ID, doc_chips_academic._BEHAVIOUR,
        # literals in doc_chips_academic: higher_kind (slip_rows), unknown_label (_cgpa_row), kind_unknown
        # (_kind_row), unreadable (_grades_row, _id_row), unclassified (_behaviour_row), final_owed
        # (_genuineness), different / spm (_KIND), good / concern / bad (_BEHAVIOUR), unknown (_behaviour_row)
        ('higher_kind', 'unknown_label', 'kind_unknown', 'kind_undeclared', 'unreadable', 'unclassified', 'final_owed', 'unknown'),
        # semester method (doc_chips_academic): not_on_page (_ID_WHY: a name / IC not on this page), check_latest
        # (_semester_detail_rows: a CGPA that may not be the latest semester's), and the Institution row's
        # run-time words not_shown / untied (``semester_check.institution_status``)
        ('not_on_page', 'check_latest', 'not_shown', 'untied'))
    labels = doc_chips_academic._LABELS
    # the separate Switched row exists only when a course switch does NOT fold into Pathway (owner Q2), but
    # the key is a literal in ``doc_chips_offer``, so it stays listed as an officer key
    _offer_row_keys = tuple(O.OFFER_KEYS) + (() if O.Q2_SWITCHED_AS_PATHWAY else ('switched',))
    return {
        'genuineness': _fam(_GEN_KEYS, ('genuineness',), gen,
                            (_D + 'genuineness.sampleDoc', _D + 'genuineness.offerNotOffer',
                             _D + 'genuineness.offerSuspect', _D + 'genuineness.askFinal',
                             _D + 'genuineness.notResults', _D + 'genuineness.note')),
        # chip Doc 7 (doc_chips_identity): Type, Name, IC No (the field names only), the address read as a
        # plain value; the own IC keeps its sample-copy note where no Type chip says it
        'identity_card': _fam(
            ('name', 'ic_no') + _GEN_KEYS, ('type', 'icNo', 'name', 'address', 'genuineness'),
            _s(_ENGINE, gen),
            [_D + 'icCheck.' + k for k in ('type', 'icNo', 'name', 'address')]
            + [_D + 'genuineness.sampleDoc']),
        'parent_ic': _fam(
            ('name', 'ic_no', 'relationship') + _GEN_KEYS, ('type', 'icNo', 'name', 'address'),
            # doc_chips_identity: not_readable / wrong_card (owner D: the wrong-card chip is retired, Name and
            # IC No go amber with this reason), the proof words match / mismatch / no_ref
            _s(_ENGINE, gen, (ID.NOT_READABLE_REASON, ID.WRONG_CARD_REASON)),
            [_D + 'icCheck.' + k for k in ('type', 'icNo', 'name', 'address')]),
        'offer_letter': _fam(
            tuple(O.OFFER_KEYS) + ('switched',) + _GEN_KEYS + tuple(
                k for _t, c, _f, k in doc_chips._YEAR_SOURCES if c == 'pathway_check'),
            # the student keys are the officer keys through ``_OFFER_STUDENT``, then the plain values
            _s((student._OFFER_STUDENT[k][0] for k in _offer_row_keys),
               (skey for skey, _fields in O.STUDENT_VALUES), 'genuineness'),
            # doc_chips_offer literals: read / not_shown (reportingDate), official, switched (a course switch
            # folds into Pathway), set_by_offer / match / mismatch (_pathway), the ``_NAME`` / ``_IC`` table
            # words, NAME_IC_RED; doc_chips._offer_letter: the authenticity word.
            # 'differs': a pathway word the parity fixture feeds
            _s(_ENGINE, gen, O.NAME_IC_RED, O._NAME, O._IC,
               ('read', 'not_printed', 'not_shown', 'official', 'switched', 'set_by_offer',
                'differs')),
            # the student serves only the offerCheck labels (the officer screen draws its own labels)
            [student._O + student._OFFER_STUDENT[k][1] for k in _offer_row_keys]
            + [student._O + skey for skey, _fields in O.STUDENT_VALUES]),
        'str': _fam(
            ('type', 'recipient', 'ic_no', 'status', 'current') + _GEN_KEYS,
            ('type', 'recipient', 'icNo', 'status', 'year'),
            _s(_ENGINE, gen, doc_chips._STR_STATUS, doc_chips._STR_YEAR,
               ('current', 'unconfirmed', 'stale', 'future', 'wrong_type', 'not_approved', 'rejected')),
            [S + k for k in ('type', 'recipient', 'icNo', 'status', 'year')]),
        'income_proof': _fam(
            # withinLimit: the household Within-limit row (doc_chips_income.v11_within_limit; shadow, request #90 P2f1)
            ('type', 'name', 'ic_no', 'date', 'amount', 'contribution', 'statementDate', 'withinLimit') + _GEN_KEYS,
            ('type', 'name', 'icNo', 'date') + _INCOME_POINTS,
            # doc_chips._slip_date_status: current / older / future / unknown; figure_refused (officer amount chip)
            # shadow, request #90 P2f1 (v1.2 income chips): stale (an old Date), the Within-limit words
            # (doc_chips_income.V11_WITHIN_LIMIT_REASONS: ok / uncertain / unreadable / over_limit / not_compared)
            _s(_ENGINE, gen, ('current', 'older', 'future', 'unknown', 'figure_refused', 'wrong_doc'),
               ('stale',), doc_chips_income.V11_WITHIN_LIMIT_REASONS),
            [I + k for k in ('type', 'name', 'icNo', 'date') + _INCOME_POINTS] + [_D + 'incomeProofCheck.fromDoc']),
        # doc_chips_student._supporting_checklist: the soft chip of EVERY other listed document. assist =
        # vision_fields.student_verdict (vision/judge.py: ok / name_mismatch / address_mismatch /
        # incomplete / wrong_doc; unreadable / review_manually / read from the readers); match = the
        # vision_name_match word (found / not_found / unreadable) with a label variant.
        'support_doc': _fam(
            ('evidence', 'amount'), ('assist', 'match'),
            _s(_ENGINE, ('read', 'unread', 'ok', 'review_manually', 'unreadable', 'wrong_doc', 'not_found', 'found',
                         'name_mismatch', 'address_mismatch', 'incomplete'),
               # shadow, request #90 P2f1 review r1 S1 (doc_chips_income.v11_support_doc_rows): 'unapproved' = a red
               # Type on a letter with no stamp or signature (key document line 460); its pending / unreadable /
               # not_compared / not_printed / match / mismatch words are already in _ENGINE
               (doc_chips_income._V12_UNAPPROVED,)),
            [_D + 'assist.' + w for w in ('ok', 'name_mismatch', 'address_mismatch', 'incomplete', 'wrong_doc',
                                          'unreadable', 'review_manually', 'read')]
            + [_D + 'match.' + v for v in ('good', 'unreadable', 'name-missing', 'address-missing')]),
        'utility_bill': _fam(
            ('type', 'name', 'address', 'date', 'amount') + _GEN_KEYS,
            ('type', 'name', 'address', 'date', 'monthlyBill'),
            # doc_chips._bill_name_status: unrelated / family / no_name; _bill_date_status words
            _s(_ENGINE, gen, doc_chips._BILL_DATE, ('unrelated', 'family', 'no_name', 'unknown', 'found',
                                                    'mismatch', 'unconfirmed', 'unreadable', 'not_found')),
            [U + k for k in ('type', 'name', 'address', 'date')] + [_D + 'incomeProofCheck.fromDoc']),
        'relationship': _fam(
            tuple(rel_keys) + _GEN_KEYS, rel_keys,
            # doc_chips_relationship: NO_FATHER_REASON, unreadable (nothing read), the match words
            _s(_ENGINE, gen, (doc_chips_relationship.NO_FATHER_REASON, 'unreadable', 'check_near',
                              'check_name', 'check_one', 'check_both', 'no_ref', 'not_read'),
               # shadow, request #90 P2f1 (v1.2 relationship bands): doc_chips_relationship.V11_REL_RANK
               # (match / close / uncertain / cannot_verify / not_found ...)
               doc_chips_relationship.V11_REL_RANK),
            [_D + 'relCheck.' + k for k in rel_keys]),
        'academic': _fam(
            # institution: the semester method's Institution row (doc_chips_academic._semester_detail_rows)
            ('type', 'name', 'subjects', 'results', 'kind', 'cgpa', 'school', 'ic_no', 'behaviour',
             'examYear', 'stpmExamYear', 'institution') + _GEN_KEYS,
            # 'ic': the IC No row's field word, a literal in doc_chips_academic (``_v11_ic_row``, request #90 v1.1
            # rows, and the semester / leaving rows); served as icNo / ic_no through _STUDENT_KEY / _OFFICER_KEY.
            # Listed with the student keys, not the officer keys, so the web's officer-label check asks no
            # drawer label for a key the officer screen is never sent.
            ('type', 'name', 'subjects', 'results', 'kind', 'cgpa', 'school', 'icNo', 'ic', 'behaviour', 'exam'),
            academic_reasons,
            [lab + k for lab in set(labels.values()) for k in
             ('type', 'name', 'subjects', 'results', 'kind', 'cgpa', 'school', 'icNo', 'behaviour')]
            + [doc_chips_academic._L + 'fromSlip']),
        'year': _year_family(),
    }


def build_chip_catalog():
    """The whole catalog as a plain dict (sorted lists, so the JSON is stable)."""
    fams = _families()
    return {
        '_about': 'GENERATED by apps/scholarship/eval/chip_words_catalog.py; never hand-edit. Regenerate: '
                  + REGENERATE,
        'states': _s(doc_chips.STATES.values()),
        'statuses': _s(doc_chips.STATES),
        'kinds': _s('fact', 'year', 'plain', 'note'),
        'student_actions': _s(doc_chips.STUDENT_ACTIONS),
        'pills': _s(doc_chips.PILLS),
        'families': {name: fams[name] for name in sorted(fams)},
    }


def render_catalog():
    return json.dumps(build_chip_catalog(), indent=2, ensure_ascii=False, sort_keys=True) + '\n'


def main():
    import os
    import django
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'halatuju.settings.development')
    django.setup()
    CATALOG_PATH.write_text(render_catalog(), encoding='utf-8', newline='\n')
    fams = build_chip_catalog()['families']
    print(f'wrote {CATALOG_PATH}')
    for name, f in fams.items():
        print(f"  {name}: {len(f['officer_keys'])} officer keys, {len(f['student_keys'])} student keys, "
              f"{len(f['reasons'])} reasons, {len(f['student_labels'])} labels")


if __name__ == '__main__':
    main()
