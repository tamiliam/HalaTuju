"""WHICH CHECK KEYS MAKE A DOCUMENT RED — the one home (TD-110, 2026-10-04).

One reader asks "is this uploaded document a confirmed person-mismatch?":
`resolution.doc_match_verdict` — the Action Centre: may this upload close the task it answers?

The consent gate was the second reader until request #90 Sprint 3: before submit the four CARDS decide
now (`services.document_gate`), and a red chip alone does not block.

⚠ ONLY THE KEYS LIVE HERE, NOT THE POLICY. The reader still decides WHEN the rule applies: the
Action Centre lets the IC-number chain rescue a parent IC and also refuses a non-official offer.
Each is pinned with its reason in `tests/test_doc_red_keys_drift.py`.

`results_slip` is NOT in the table: the Action Centre also holds its task on a GRADE mismatch, which
is not a person key, so it names its own keys beside its reason. See the drift test.
"""

#: doc_type -> the check keys whose value 'mismatch' makes that document a confirmed person-red.
PERSON_RED_KEYS = {
    'offer_letter': ('name', 'ic'),
    'parent_ic': ('name_status', 'proof_name_status', 'proof_nric_status'),
    'salary_slip': ('name_status', 'nric_status'),
    'epf': ('name_status', 'nric_status'),
    'str': ('name_status', 'nric_status'),
    # The FATHER row is deliberately absent (BrightPath #23, owner 2026-09-08): a father with no
    # Malaysian IC must never be what holds the door. Child and mother still do.
    'birth_certificate': ('child_status', 'mother_status'),
    'guardianship_letter': ('guardian_status', 'ward_status'),
}


#: Request #78 (2026-11-23). On a `parent_ic` check `name_status` is the LINK to the student (the birth
#: certificate, the guardianship letter, or the father's name in the student's own name); the two
#: `proof_*` keys compare the card with the income proof. Both readers still count all three as red;
#: the gate names a card red on the link ALONE in its own words (`services.blockers`).
PARENT_IC_LINK_KEY = 'name_status'


def red_keys(doc_type, check):
    """The person keys for `doc_type` on which `check` (a `student_*_check` dict, or None) reads
    'mismatch', in table order. A type not in the table has none."""
    return tuple(k for k in PERSON_RED_KEYS.get(doc_type, ()) if (check or {}).get(k) == 'mismatch')


def person_red(doc_type, check):
    """True when `check` (a `student_*_check` dict, or None) carries 'mismatch' on any of the
    person keys for `doc_type`. A type not in the table is never red here."""
    return bool(red_keys(doc_type, check))
