"""The document check of a student who has NOT submitted yet: ONE home, read by both steps (request #90 Sprint 3).

The SIGN step (``consent_blockers``) and the SUBMIT step (``application_completeness``, ``documents_done``)
both ask here, so they cannot disagree on a document. Owner, 12 Dec 2026: "The submit button checks the four
cards before it allows a student through. It no longer checks the documents directly." and "Additional
documents should not penalise the student."

What holds her: a red Identity, Academic, Pathway or Income card, an income question left open, our own IC read
service being down, or a fault in this check (fail closed). A document no card reads (a bill, a photo) holds
the submit step only when her programme made it compulsory, and then by its presence alone.

After submit nobody asks this module: the frozen bar in ``completeness.py`` applies, unchanged.
"""
import contextlib
import contextvars
import logging

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError

from .. import requirements
from ..card_blocks import live_card_blocks
from ..document_snapshot import present_doc_types, snapshot_unless_open
from .blockers import ic_identity_blockers

logger = logging.getLogger('apps.scholarship.services')

#: Request #90 P2c: the system block of our own IC read service (a waiting IC card, never a red chip).
IC_SERVICE_DOWN = 'ic_service_down'
#: P2c review r1 finding 4: a system block when OUR card check raised. Consent stays refused (the gate
#: cannot say the cards are clear) but the page and the upload still work, and every slot stays open.
CHECKS_UNAVAILABLE = 'checks_unavailable'

#: The faults of ours the fail-soft paths of #90 P2c catch (a database, missing-row, data-shape, lookup or
#: index, arithmetic, import or I/O fault), instead of a bare ``except Exception``. #90 integration review:
#: the consent page and the upload slot check now build the verdict (``verdict_of``), so the set matches
#: ``_ROW_FAULTS`` (serializers_admin/detail_blocks.py): LookupError (KeyError, IndexError), ArithmeticError
#: (ZeroDivisionError, decimal.InvalidOperation) and ObjectDoesNotExist (Model.DoesNotExist).
FAIL_SOFT_ERRORS = (DatabaseError, ObjectDoesNotExist, ValueError, LookupError, ArithmeticError, AttributeError,
                    TypeError, ImportError, OSError)

#: The catalogue's document types a card reads: the card alone decides on them. The Income card reads
#: ``income_proof``, which is an aggregate and not a document type (``requirements.DOCUMENT_AGGREGATES``).
CARD_DOC_TYPES = frozenset({'ic', 'results_slip', 'higher_results', 'offer_letter'})

#: ``(application, codes)`` while ``holding_document_codes`` is open, else ``None``. Per thread and per task.
_HELD: contextvars.ContextVar = contextvars.ContextVar('document_gate_codes', default=None)


def document_codes(application) -> list:
    """The codes that hold her on her documents, each once; empty means the cards let her through."""
    held = _HELD.get()
    if held is not None and held[0] is application:
        return list(held[1])
    from .income_gate import income_card_blockers
    codes = []
    with snapshot_unless_open(application):
        try:
            # System block: OUR IC read service failed or has not run (TD-080, TD-390). The Identity card
            # waits on it (no colour, no points), so only this code says "try later".
            if 'ic' in present_doc_types(application) and IC_SERVICE_DOWN in ic_identity_blockers(application):
                codes.append(IC_SERVICE_DOWN)
            codes.extend(live_card_blocks(application))  # a red Identity / Academic / Pathway card
        except FAIL_SOFT_ERRORS:  # a fault of ours must not 500 the page; both steps stay refused
            logger.exception('document gate: card check failed for application %s', application.pk)
            codes.append(CHECKS_UNAVAILABLE)
        codes.extend(income_card_blockers(application))  # a red Income card; fail-soft in itself
    # One line per code: the income gate and the identity gate can both say "try later" (TD-390).
    return list(dict.fromkeys(codes))


@contextlib.contextmanager
def holding_document_codes(application):
    """Work the codes out once and give the same answer to every ``document_codes`` call on this very object
    inside the block. Read-only blocks only: the sign step asks ``application_completeness`` for the form steps,
    which asks here again, and without this the verdict would be built twice."""
    codes = document_codes(application)
    token = _HELD.set((application, tuple(codes)))
    try:
        yield codes
    finally:
        _HELD.reset(token)


def documents_ready(application, present) -> bool:
    """``documents_done`` before submit: no card holds her, and each document her programme made compulsory
    that NO card reads is in ``present`` (the live document types)."""
    uncovered = (requirements.required_documents(application) - requirements.DOCUMENT_AGGREGATES
                 - CARD_DOC_TYPES)
    return uncovered.issubset(present) and not document_codes(application)
