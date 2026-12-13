"""
The one blocker that reads BOTH completeness and the other blockers.

It has a module of its own for exactly that reason: it is the single edge that
would otherwise make `completeness` and `blockers` import each other.

Moved here VERBATIM from `apps/scholarship/services.py` at code health H15 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
import logging

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError

from .. import requirements
from ..card_blocks import live_card_blocks
from .blockers import (
    document_red_blockers, document_unreadable_blockers, ic_identity_blockers, income_doc_blockers,
)
from ..document_snapshot import present_doc_types, snapshot_unless_open
from .completeness import application_completeness

logger = logging.getLogger('apps.scholarship.services')

#: Request #90 P2c: the system block of our own IC read service (a waiting IC card, never a red chip).
IC_SERVICE_DOWN = 'ic_service_down'
#: P2c review r1 finding 4: a system block when OUR card check raised. Consent stays refused (the gate
#: cannot say the cards are clear) but the page and the upload still work, and every slot stays open.
CHECKS_UNAVAILABLE = 'checks_unavailable'


def consent_blockers(application):
    """Every gate that must pass BEFORE consent can be given, as a list of blocker
    codes (empty list = ready). Consent is the final step. Each code has a matching i18n label on the
    frontend, so the student sees ALL outstanding items at once and can fix them in one pass. The
    ConsentView POST enforces this list; the minor guardian-field checks (typed name/NRIC vs the
    parent's IC) are separate and run on the submitted consent data.

    Request #90 P2c (key document "What blocks consent", halatuju_api/docs/card-points-system.html):
    the Identity, Academic and Pathway cards block through their BAND, not through per-document codes.
    A red card (Can't verify or Rule not met) blocks with one code per card (``card_blocks``); a red chip
    alone does not; a document still being read never does; nothing new blocks after submit. The old
    per-document codes of those three cards are gone (``ic_missing``, ``ic_unreadable``,
    ``ic_nric_mismatch``, ``ic_name_mismatch``, ``results_slip_missing``, ``higher_results_missing``,
    ``results_slip_name_mismatch``, ``higher_results_name_mismatch``, ``results_slip_unreadable``,
    ``higher_results_unreadable``, ``offer_letter_missing``, ``offer_not_official``,
    ``offer_letter_mismatch``, ``offer_letter_unreadable``). System blocks stay: the form steps and our
    own IC read service (``ic_service_down``), and ``checks_unavailable`` when the card check itself
    raised (review r1 finding 4). Income keeps its document codes until P2f2.
    """
    with snapshot_unless_open(application):
        c = application_completeness(application)
        blockers = []
        if not c['quiz_done']:
            blockers.append('quiz_incomplete')
        if not c['details_done']:
            blockers.append('story_incomplete')
        if not c['family_done']:                          # structured family roster (Your Story)
            blockers.append('family_incomplete')
        if not c['address_done']:
            blockers.append('address_incomplete')
        if not c['funding_done']:
            blockers.append('funding_incomplete')
        # System block: OUR IC read service failed or has not run (TD-080, TD-390). The Identity card
        # waits on it (no colour, no points), so only this code says "try later".
        if 'ic' in present_doc_types(application) and IC_SERVICE_DOWN in ic_identity_blockers(application):
            blockers.append(IC_SERVICE_DOWN)
        try:
            blockers.extend(live_card_blocks(application))  # a red Identity / Academic / Pathway card
        except FAIL_SOFT_ERRORS:  # a fault of ours must not 500 the page; consent stays refused
            logger.exception('consent gate: card check failed for application %s', application.pk)
            blockers.append(CHECKS_UNAVAILABLE)
        blockers.extend(income_doc_blockers(application))  # route-aware (replaces parent_ic + income_proof)
        # POLICY (owner): no red income-document check may stand at consent; since P2c these two read
        # the income documents only (the three cards cover the student's own documents).
        blockers.extend(document_red_blockers(application))
        # …and a COMPULSORY income doc that's present but UNREADABLE must be re-uploaded too — but never
        # block on OUR OCR-service outages.
        blockers.extend(document_unreadable_blockers(application))
    # One line per code: the income gate and the identity gate can both say "try later" (TD-390).
    return list(dict.fromkeys(blockers))


#: Request #90 P2c: the document types each card block holds open. A red card is cleared by sending its
#: document again (or the one that is missing), so its slots stay open; a slot with no live copy counts as
#: missing. (The old per-document codes, ``_OWN_IC_REDO`` and ``offer_not_official``, are gone.)
_CARD_BLOCK_DOC_TYPES = {
    'identity_unverifiable': ('ic',),
    'academic_unverifiable': ('results_slip', 'higher_results'),
    'academic_rule_not_met': ('results_slip', 'higher_results'),
    'pathway_unverifiable': ('offer_letter',),
    'pathway_rule_not_met': ('offer_letter',),
    'pathway_offer_not_official_stpm': ('offer_letter',),
}
#: The Academic codes read the results documents the card reads (``card_chips.results_documents_read``):
#: the higher results too on a post-SPM-only gift, even when only the SPM slip is asked for.
_ACADEMIC_CODES = ('academic_unverifiable', 'academic_rule_not_met')

#: H6 fix round 4: the consent-gate codes that NO document upload clears, so they never open a slot. The
#: profile steps (she fills a form, not a slot) and our own "still checking / try later" (a read of ours
#: finishes it; `STR_PENDING_OUR_READ` is this same code). EVERY other code the gate can give is a document
#: code: it is mapped to its slots below, or, unmapped, it opens every slot (`EVERY_SLOT`). A new gate code
#: therefore opens slots by default; `test_document_replace_blocker` walks the gate's source to prove it.
NOT_DOCUMENT_CODES = ('quiz_incomplete', 'story_incomplete', 'family_incomplete', 'address_incomplete',
                      'funding_incomplete', 'income_incomplete')
OUR_WAIT_CODES = ('ic_service_down',)

#: The safety net, in `missing`: a document code the map below could not tie to a slot holds the gate,
#: so every document slot of the case counts as blocking (still at most `HARD_LIMIT` uploads each).
EVERY_SLOT = ('*', None)

#: The faults of ours the fail-soft paths of #90 P2c catch (a database, missing-row, data-shape, lookup or
#: index, arithmetic, import or I/O fault), instead of a bare ``except Exception``. #90 integration review:
#: the consent page and the upload slot check now build the verdict (``verdict_of``), so the set matches
#: ``_ROW_FAULTS`` (serializers_admin/detail_blocks.py): LookupError (KeyError, IndexError), ArithmeticError
#: (ZeroDivisionError, decimal.InvalidOperation) and ObjectDoesNotExist (Model.DoesNotExist).
FAIL_SOFT_ERRORS = (DatabaseError, ObjectDoesNotExist, ValueError, LookupError, ArithmeticError, AttributeError,
                    TypeError, ImportError, OSError)

#: `income_evidence_missing:<member>`: any one way of showing that member's income would do.
_INCOME_EVIDENCE_TYPES = ('salary_slip', 'epf', 'income_support_doc')


def card_block_doc_types(application, code, required):
    """The document types a red card's block ``code`` holds (review r1 finding 2: the Academic card's own
    list, so a post-SPM-only gift holds the higher results). One home: ``_blocking_slots`` and the officer
    Documents panel (#90 P2e, ``required_doc_rows``) both read it, so the panel names every held slot."""
    if code in _ACADEMIC_CODES:
        # Lazy (#90 integration): card_chips loads the doc_chips modules, and every engine imports
        # services (tests/test_doc_chips_import_fence.py).
        from .. import card_chips
        types = sorted(card_chips.results_documents_read(application, required))
    else:
        types = [t for t in _CARD_BLOCK_DOC_TYPES[code] if t in required]
    return types or list(_CARD_BLOCK_DOC_TYPES[code])


def consent_blocking_slots(application):
    """The slots the gate holds (``_blocking_slots``). A fault of ours never shuts a slot or 500s an upload
    (P2c review r1 finding 4): it is logged and every slot stays open (``EVERY_SLOT``)."""
    try:
        return _blocking_slots(application)
    except FAIL_SOFT_ERRORS:
        logger.exception('consent blocking slots failed for application %s', application.pk)
        return set(), {EVERY_SLOT}


def _blocking_slots(application):
    """H6 fix rounds 3 and 4 (owner 2026-11-17): the document slots the consent gate is holding this
    student on, as (slots, missing). `slots` is {(doc_type, household_member, request_code)}: each LIVE copy
    whose own check puts a code into `consent_blockers` right now (a red or unreadable income copy, the
    documents of a red Identity / Academic / Pathway card (#90 P2c), a stranger's STR, an STR that needs its
    recipient's IC number, an unsigned income letter, an STR no card could be matched to), plus the slot
    keys those codes name even when empty. `missing` is {(doc_type, member or None)} for each `<type>_missing`
    code (`parent_ic_missing:<member>` names its member), so a slot emptied by Remove counts too.

    BY CONSTRUCTION, not by list: any code that is not in `NOT_DOCUMENT_CODES` / `OUR_WAIT_CODES` and that
    this map did not tie to at least one slot adds `EVERY_SLOT` to `missing`, so no document code can leave
    a pre-consent student with a shut slot and nobody able to ask. Read only before consent; empty sets
    when nothing blocks. The documents' reads are shared through one snapshot."""
    from ..document_replace import slot_members
    from ..document_snapshot import latest_doc, live_docs, snapshot_unless_open
    from ..income_declaration import UNAPPROVED
    from ..income_str_ownership import STR_NEEDS_RECIPIENT_IC, STR_NOT_HOUSEHOLD
    from ..models import ApplicantDocument
    types = {t for t, _label in ApplicantDocument.DOC_TYPES}
    slots, missing, tied = set(), set(), set()
    str_slot = slot_members(application, 'str', '', '')

    def tie(code, docs=(), keys=(), absent=()):
        """Record what `code` holds; it counts as mapped only when it names at least one slot."""
        found = {(d.doc_type, d.household_member or '', d.request_code or '') for d in docs if d is not None}
        found |= set(keys)
        if any(t == 'str' and not rc for t, _m, rc in found):
            # The STR that holds the gate may carry an earlier earner's tag; her next STR goes into the
            # CURRENT earner's slot (`slot_members`), so that slot is the one that must stay open.
            found |= {('str', m, '') for m in str_slot}
        slots.update(found)
        missing.update(absent)
        if found or absent:
            tied.add(code)

    with snapshot_unless_open(application):
        codes = set(consent_blockers(application))
        if not codes:
            return set(), set()
        for d, c in document_red_blockers(application, per_doc=True):
            if c in codes:
                tie(c, [d])
        for d, c in document_unreadable_blockers(application, per_doc=True):
            if c in codes:
                tie(c, [d])
        for c in codes.intersection(('parent_link_mismatch', 'parent_name_link_mismatch')):
            # Request #78: a broken link may be the certificate's or the letter's fault, not the card's.
            tie(c, live_docs(application, doc_types=('birth_certificate', 'guardianship_letter')))
        required = requirements.required_documents(application)
        for c in codes.intersection(_CARD_BLOCK_DOC_TYPES):
            # A red card: the latest copy of each document the card reads, or its empty slot.
            card_types = card_block_doc_types(application, c, required)
            docs = [latest_doc(application, t) for t in card_types]
            tie(c, docs, keys=[(t, '', '') for t in card_types],
                absent=[(t, None) for t, d in zip(card_types, docs) if d is None])
        if CHECKS_UNAVAILABLE in codes:
            # Our card check raised: we cannot tell which card is red, so no slot is shut.
            tie(CHECKS_UNAVAILABLE, absent=[EVERY_SLOT])
        if STR_NOT_HOUSEHOLD in codes:
            tie(STR_NOT_HOUSEHOLD, live_docs(application, 'str'))
        if 'income_document_unreadable' in codes:
            # `_unmatched_str_asks`: every card is on file and none matched the STR's recipient: a clearer
            # STR or a clearer card. (`document_unreadable_blockers` ties its own copies above.)
            tie('income_document_unreadable', live_docs(application, doc_types=('str', 'parent_ic')))
        for code in codes:
            head, _sep, member = code.partition(':')
            if head == STR_NEEDS_RECIPIENT_IC and member:
                # The STR read fine but shows no IC number: the STR page that carries it, or the card.
                tie(code, live_docs(application, 'str'), keys=[('parent_ic', member, '')])
            elif head == UNAPPROVED and member:
                # An informal income letter (or a salary-route slip) with no issuer / approver: send it signed.
                tie(code, live_docs(application, doc_types=('income_support_doc', 'salary_slip'),
                                    members=[member, '']),
                    keys=[('income_support_doc', member, ''), ('salary_slip', member, '')])
            elif head == 'income_evidence_missing' and member:
                tie(code, absent=[(t, member) for t in _INCOME_EVIDENCE_TYPES])
            elif head.endswith('_missing') and head[:-len('_missing')] in types:
                tie(code, absent=[(head[:-len('_missing')], member or None)])
    exempt = NOT_DOCUMENT_CODES + OUR_WAIT_CODES
    if any(c.partition(':')[0] not in exempt for c in codes - tied):
        missing.add(EVERY_SLOT)
    return slots, missing
