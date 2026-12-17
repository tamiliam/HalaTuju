"""THE MODEL TABLE (LL3): which source files and pins make up each registered model.

Moved out of `model_registry.py` (moves only, no logic change) so the register's engine stays under the
600-line standard and a new model can be added here. `model_registry` re-exports `MODELS` and
`VERSIONS_DIR`, so every existing import keeps working; the digest of each model reads the files and pins
named below, never this table's own text. Pure standard library, like the register.
"""


_APP = 'apps/scholarship'
_G = f'{_APP}/genuineness'
_AI_REGISTRY = 'halatuju/ai_registry.py'
_FLASH_25 = (f'{_APP}/profile_engine.py', 'FLASH_25_CASCADE')
# OCR-16: the four genuineness AI reads ask through one helper (GENUINENESS_MODEL); it and its pins sit in each.
_GEN_AI = f'{_G}/ai_model.py'
_GEN_AI_PINS = [_FLASH_25, (f'{_APP}/vision/slip_read.py', 'is_slip_model'), (f'{_APP}/read_errors.py', 'DOCUMENT_FAILED')]

#: Folder of the append-only version logs, relative to the API root.
VERSIONS_DIR = f'{_APP}/model_versions'

#: model key -> {constant: (file, name), files: [...], pins: [(file, name), ...]}.
#: Paths are relative to `halatuju_api/`. The key is also the log's file name.
MODELS = {
    'verdict_engine': {
        'constant': (f'{_APP}/verdict_engine.py', 'VERDICT_ENGINE_VERSION'),
        'files': [f'{_APP}/{name}.py' for name in (  # pathway_engine: OCR-13 rev 1; criteria on: criteria S2
            'verdict_engine', 'verdict_identity', 'verdict_academic', 'verdict_income_salary', 'verdict_context',
            'verdict_income_str', 'verdict_pathway', 'verdict_ladder', 'pathway_engine',
            'start_year', 'higher_results', 'requirements', 'document_snapshot', 'offer_private', 'criteria',
            'criteria_read', 'shortlisting', 'birth_state', 'results_route', 'family_earners', 'family_old_words',
            # Request #90 P2b2: the card points set the I/A/P bands, from the v1.1 chips of the ONE adapter
            'card_chips', 'card_points', 'academic_document_rule', 'doc_chips_academic', 'doc_chips_identity',
            'doc_chips_offer', 'cgpa_labels',
            # Request #90 P2f2c: the Income band's points and the chip rules they read
            'card_points_income', 'card_chips_income', 'income_informal_cap', 'income_open_reason', 'doc_chips_income',
            'doc_chips_relationship',
            'slip_ic_match',
            'income_shown',     # TD-1174 (b): the per-earner answer reads pension_epf_skipped
            )] + [f'{_G}/bands.py', f'{_G}/offer_wing.py',   # TD-1044 B: a results page's IC
                  f'{_APP}/income_engine/*.py'],
        'pins': [(f'{_G}/{mod}.py', n) for mod, names in (  # read by offer_private (IPTS) and pathway_engine
            ('offer_reading', ('_PRIVATE_BODIES', '_PRIVATE_SIGNS', '_TAG', '_TIE_UP', '_public_names')),
            ('offer_signatures', ('_IIUM_EN', '_UA_NAMES')), ('offer_confirmations', ('_NO_PRIVATE_WING',
             '_POLY_DEPARTMENTS', 'CONFIRMATION_SEEN')), ('results_doc', ('_PRIVATE_ARM_PHRASES',
             '_norm_fold_upper_alnum', '_private_arm_offer'))) for n in names]
        # Request #90 P2b2: what the card files import from elsewhere (pins follow their imports) - the
        # shared chip helpers and the five band names (the serializer glue: a known gap in test_model_versions)
        + [(f'{_APP}/doc_chips.py', n) for n in ('_check_obj', '_chip', '_coalesce', '_genuineness_chip', '_get',
                                                 '_trim', '_truthy', '_word', 'fact_status',
                                                 'SLIP_FUTURE_MONTHS', '_income_point', '_slip_today', '_upload_month')]
        # Request #90 Sprint 3: the earner's IC against the income paper (its display words, its name cleaning),
        # and the father on the birth certificate against his IC
        + [(f'{_APP}/link_display.py', n) for n in ('income_ic_display', 'bc_parent_word')] + [(f'{_APP}/name_guard.py', 'clean_person_name')]
        + [(f'{_APP}/fact_bands.py', n) for n in ('CERTAIN', 'PROBABLE', 'UNSURE', 'UNVERIFIABLE', 'RULE_NOT_MET')]
        # TD-1044 part B: what slip_ic_match reads (the stamp's keys, the digit compare)
        + [(f'{_APP}/slip_ic.py', n) for n in ('STAMP_KEY', 'SOURCE_KEY')]
        + [(f'{_APP}/vision/names.py', n) for n in ('_canonical_nric', 'nric_close', 'nric_match')]
        + [(f'{_APP}/fact_bands.py', 'HIGHER_RESULTS_UNREADABLE'), (f'{_APP}/offer_exact.py', 'ISSUER_PRINTS_NO_IC')] + [(f'{_APP}/vision/warning_topics.py', n) for n in ('KEY', 'PAYSLIP_ONLY_TOPICS', 'valid_topics')] + [(f'{_APP}/doc_parse_epf.py', n) for n in ('epf_shown_date', 'epf_shown_balance')]  # case 1048 topic codes; EPF old-value display
        # TD-1457 (review r3): income_engine/advice names a held nameless self-declaration
        + [(f'{_APP}/resolution_doc_match.py', 'declaration_signer_missing')]
        + [(f'{_APP}/doc_red_keys.py', n) for n in ('person_red', 'red_keys', 'PERSON_RED_KEYS')],  # what it reads
    },
    'results_doc': {
        'constant': (f'{_G}/results_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/{name}.py' for name in (
            'results_doc', 'stpm_doc', 'matric_poly_doc', 'bands', 'epf_app_doc',
            'offer_signatures', 'offer_rulings', 'offer_issuers', 'offer_reading', 'offer_text',
            'offer_confirmations', 'offer_confirm_checks', 'offer_agency', 'offer_wing', 'ai_model')] + [_AI_REGISTRY]
        + [f'{_APP}/slip_ic.py']   # TD-1044 (1.42.0): the IC a results slip / higher result prints, and its stamp
        # TD-1044 review 1.9 round 2: the slip page cut reads the PDF's text layer again (pdf_text_layer,
        # pdf_page_texts and the PDF worker they ask), so every PDF reader file is listed, as offer_parse does
        + [f'{_APP}/pdf*.py'],
        'pins': _GEN_AI_PINS + [(f'{_APP}/results_kind.py', n) for n in ('detect', 'prints_polytechnic', '_NOT_ISSUERS')]
        + [(f'{_APP}/{f}.py', n) for f, n in (('vision/judge', '_any_field_filled'), ('read_errors', 'EMPTY_ANSWER'),
           ('vision/field_extraction', '_read_higher_results'), ('income_declaration', 'read_approval'),
           ('offer_exact', 'pdf_layers'))],   # TD-1044: the slip page only (slip_ic.slip_page_text)
    },
    'salary_doc': {
        'constant': (f'{_G}/salary_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/salary_doc.py', f'{_G}/salary_voucher.py', f'{_G}/salary_voucher_after.py',
                  f'{_G}/salary_voucher_dates.py', f'{_G}/declaration_doc.py'],
        'pins': [(f'{_G}/results_doc.py', '_any_token'),
                 (f'{_G}/results_doc.py', '_norm_fold_upper_alnum'),
                 (f'{_APP}/income_engine/utilities.py', '_RANGE_MAX_SPAN'),   # #88 v3a: a wage-line range (TD-807)
                 (f'{_APP}/income_engine/utilities.py', '_RANGE_JOIN_RE'),    # #88 v4a: its range words
                 # TD-1457 (1.7.0): the salary-slot read itself (the signer on a declaration, the signing date)
                 (f'{_APP}/vision/schemas.py', 'SALARY_SLIP_SCHEMA'),
                 (f'{_APP}/vision/schemas.py', 'SALARY_SLIP_HINT')]
        + [(f'{_APP}/vision/warning_topics.py', n) for n in ('KEY', 'TOPICS', 'PROMPT_LINE', 'keep_aligned')]
        # TD-1457 review r1 (1.8.0): what else builds the salary prompt or cleans its answer, as the
        # semester and offer readers pin them (the prompt template, its warning voice, the clean-up)
        + [(f'{_APP}/vision/gemini_read.py', n) for n in ('_WARNING_VOICE', 'field_read_prompt')]
        + [(f'{_APP}/vision/sanitize.py', n) for n in (
            '_sanitize_extracted_fields', '_drop_expected_warnings', 'drop_expected_warnings_aligned')]
        # what the clean-up reaches in other files (pins follow their imports), as the offer reader pins them
        + [(f'{_APP}/vision/judge.py', '_strip_name_label'), (f'{_APP}/name_order.py', 'patronymic_reversed')]
        + [(f'{_APP}/vision/names.py', n) for n in (
            'name_match', 'nric_close', 'nric_dob_agrees', 'nric_match', '_split_glued_markers',
            'canonical_name_tokens')],
    },
    'electricity_doc': {
        'constant': (f'{_G}/electricity_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/electricity_doc.py'],
        'pins': [(f'{_G}/results_doc.py', '_any_token'),
                 (f'{_G}/results_doc.py', '_norm_fold_upper_alnum')],
    },
    'water_doc': {
        'constant': (f'{_G}/water_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/water_doc.py'],
        'pins': [(f'{_G}/results_doc.py', '_any_token'),
                 (f'{_G}/results_doc.py', '_norm_fold_upper_alnum')],
    },
    'school_leaving_doc': {
        'constant': (f'{_G}/school_leaving_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/school_leaving_doc.py'],
        'pins': [(f'{_G}/results_doc.py', '_any_token'),
                 (f'{_G}/results_doc.py', '_norm_fold_upper_alnum'),
                 (f'{_G}/results_doc.py', 'misfiled_as'),
                 # what misfiled_as reaches in other files (LL3 review: pins follow their imports)
                 (f'{_G}/bands.py', 'GENUINE_MIN'),
                 (f'{_G}/stpm_doc.py', 'STPM_LISTS'), (f'{_G}/offer_issuers.py', 'PRIVATE_ARM_OPENING')],
    },
    # LL3 phase 2: the two AI genuineness reads that had no version; like sample_stamp (OCR-16: via ai_model).
    'ic': {
        'constant': (f'{_G}/ic.py', 'MODEL_VERSION'),
        'files': [f'{_G}/ic.py', _GEN_AI, _AI_REGISTRY], 'pins': list(_GEN_AI_PINS),
    },
    'supporting_doc': {
        'constant': (f'{_G}/supporting_doc.py', 'MODEL_VERSION'),
        'files': [f'{_G}/supporting_doc.py', _GEN_AI, _AI_REGISTRY], 'pins': list(_GEN_AI_PINS),
    },
    'sample_stamp': {
        'constant': (f'{_G}/sample_stamp.py', 'SAMPLE_CHECK_VERSION'),
        'files': [f'{_G}/sample_stamp.py', _GEN_AI, _AI_REGISTRY],
        'pins': _GEN_AI_PINS + [(f'{_G}/bands.py', 'stored_authenticity')],
    },
    'offer_reader': {
        'constant': (f'{_APP}/offer_reader.py', 'OFFER_READER_VERSION'),
        'files': [f'{_APP}/offer_reader.py', _AI_REGISTRY],
        'pins': [(f'{_APP}/profile_engine.py', 'MODEL_CASCADE'),
                 (f'{_APP}/vision/gemini_read.py', '_WARNING_VOICE'),
                 (f'{_APP}/vision/sanitize.py', '_sanitize_extracted_fields'),
                 (f'{_APP}/vision/sanitize.py', '_drop_expected_warnings'),
                 (f'{_APP}/offer_course_match.py', 'COURSE_CODE_RE'),
                 (f'{_APP}/offer_course_match.py', '_LOCAL_CODE_RE'),
                 (f'{_APP}/offer_ic.py', 'guard_nric'),
                 (f'{_APP}/read_errors.py', 'EMPTY_ANSWER'),     # OCR-11: the error an empty answer stores
                 # what the pins above reach in other files (LL3 review: pins follow their imports)
                 (f'{_APP}/vision/judge.py', '_strip_name_label'),
                 (f'{_APP}/name_order.py', 'patronymic_reversed')]
        + [(f'{_APP}/vision/names.py', name) for name in (
            'name_match', 'nric_close', 'nric_dob_agrees', 'nric_match', '_split_glued_markers',
            'canonical_name_tokens')],
    },
    # Semester method Phase 1: the semester result read (page 1 at high detail; pages 2 to 4 only to fill blanks).
    'semester_reader': {
        'constant': (f'{_APP}/vision/semester_read.py', 'SEMESTER_READER_VERSION'),
        'files': [f'{_APP}/vision/semester_read.py'],
        'pins': [(f'{_APP}/profile_engine.py', 'MODEL_CASCADE'),
                 (f'{_APP}/vision/gemini_read.py', 'semester_ask'),
                 (f'{_APP}/vision/gemini_read.py', '_WARNING_VOICE'),
                 (f'{_APP}/vision/sanitize.py', '_drop_expected_warnings'),
                 # review round 1: every piece outside semester_read.py that changes its answer
                 (f'{_APP}/vision/gemini_read.py', 'semester_hand_off'),         # which uploads it reads
                 (f'{_APP}/vision/field_extraction.py', '_semester_file_read'),   # kept or emptied
                 (f'{_APP}/vision/field_extraction.py', '_read_semester_result'),  # file or text (review r4)
                 (f'{_APP}/read_errors.py', 'EMPTY_ANSWER'),                      # the error an empty read stores
                 (f'{_APP}/vision/judge.py', 'doc_student_verdict'),              # the stored verdict
                 (f'{_APP}/semester_status.py', 'stored_verdict'),  # TD-NEW-SEM320 r2: the verdict as served and asked
                 (f'{_APP}/vision/judge.py', '_any_field_filled'),                # what counts as filled
                 (f'{_APP}/vision/schemas.py', '_NAME_FIELD'),
                 (f'{_APP}/name_order.py', 'patronymic_reversed'),
                 (f'{_APP}/pdf_pages.py', 'usable_text_layer')]                   # the text in the prompt
        # TD-NEW-SEM320 (1.2.0): the exam-body final rule reads the kind markers (pins follow their imports)
        + [(f'{_APP}/results_kind.py', name) for name in ('_CGPA', '_MARKERS', '_MPM', '_MUET')]
        + [(f'{_APP}/vision/names.py', name) for name in (   # what the verdict's name check reaches
            'name_match', '_split_glued_markers', 'canonical_name_tokens')]
        + [(f'{_APP}/vision/schemas.py', name) for name in (
            'SEMESTER_SCHEMA', 'SEMESTER_LATER_SCHEMA', 'SEMESTER_HINT', 'SEMESTER_LATER_HINT', 'SEMESTER_TEXT_HINT',
            'SEMESTER_STATES',
            'SEMESTER_INSTITUTION_STATES', 'SEMESTER_RIGHT_KINDS', 'SEMESTER_WRONG_KINDS', 'SEMESTER_CAPTURES',
            'SEMESTER_CUT_OFF', 'SEMESTER_STATE_OF')],
    },
    'higher_pages': {   # the later pages of a higher-results PDF: the latest cumulative CGPA
        'constant': (f'{_APP}/vision/higher_pages.py', 'HIGHER_PAGES_VERSION'),
        'files': [f'{_APP}/vision/higher_pages.py', f'{_APP}/vision/higher_page_order.py', f'{_APP}/results_kind.py',
                  f'{_APP}/cgpa_labels.py'],
        'pins': [(f'{_APP}/profile_engine.py', 'MODEL_CASCADE'), (f'{_APP}/name_order.py', 'patronymic_reversed'),
                 (f'{_APP}/read_errors.py', 'EMPTY_ANSWER'), (f'{_APP}/read_errors.py', 'is_ai_service_error')]
        + [(f'{_APP}/vision/{f}.py', n) for f, n in (
            ('gemini_read', '_WARNING_VOICE'), ('judge', '_any_field_filled'),
            ('names', 'name_match'), ('names', '_split_glued_markers'), ('names', 'canonical_name_tokens'),
            ('schemas', '_STR'), ('schemas', '_enum'), ('semester_read', 'MAX_PAGES'),
            ('semester_read', 'MEDIA_RESOLUTION'), ('semester_read', 'cgpa_text'),
            ('field_extraction', '_read_higher_results'))],
    },
    'offer_parse': {
        'constant': (f'{_APP}/offer_parse.py', 'PARSER_VERSION'),
        'files': [f'{_APP}/{m}.py' for m in 'offer_parse* offer_ums_refusal offer_owner_words offer_exact pdf*'.split()],
        'pins': [(f'{_APP}/{f}.py', n) for f, n in (row.split(':') for row in (
            'vision/sanitize:_normalise_reporting_date card_display:looks_like_date card_display:looks_like_clause_number '
            'pathway_engine:parse_reporting_date offer_ic:guard_nric vision/names:nric_close vision/names:nric_match '
            'offer_course_match:letter_institution offer_course_match:programme_line pathway_match:distinctive_tokens '
            'pathway_engine:_name_status vision/names:name_match vision/names:relationship_name_match vision/names:_tokens_close '  # C2
            'name_order:patronymic_reversed vision/names:_split_glued_markers vision/names:canonical_name_tokens').split())],
    },
    'stpm_parse': {
        'constant': (f'{_APP}/stpm_parse.py', 'PARSER_VERSION'),
        'files': [f'{_APP}/stpm_parse.py', f'{_APP}/stpm_columns.py'],
        'pins': [(f'{_APP}/academic_engine.py', '_group_rows')],
    },
    'matric_parse': {
        'constant': (f'{_APP}/matric_parse.py', 'PARSER_VERSION'),
        'files': [f'{_APP}/matric_parse.py'],
        'pins': [(f'{_APP}/poly_diploma_parse.py', 'CONNECTORS'),
                 (f'{_APP}/academic_engine.py', '_group_rows')]     # stpm_parse._rows_of's lazy import
        + [(f'{_APP}/stpm_parse.py', name) for name in (
            'GRADE_POINTS', '_NRIC_RE', '_after', '_clean_name', '_letters', '_rows_of')],
    },
    'poly_diploma_parse': {
        'constant': (f'{_APP}/poly_diploma_parse.py', 'PARSER_VERSION'),
        'files': [f'{_APP}/poly_diploma_parse.py'],
        'pins': [],
    },
}
