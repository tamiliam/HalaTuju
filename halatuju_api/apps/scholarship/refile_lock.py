"""After the interview lock the reader files nothing elsewhere (audit fix 2.1a, TD-1075).

Before the lock a paper sent under the wrong person or type is moved to the right one (``upload_read.judge``,
``views._reslot_income_doc``). After it only a paper we asked for comes in (`open_asks.py`), and a move would
replace a good live paper nobody asked about. So the paper stays as it was sent, with ``MARK`` in its
``read_plan``: ``resolution.doc_match_verdict`` then answers 'mismatch' and ``promotion.should_promote`` never
gives it a slot, so the live paper and the ask both stay.

A paper sent with NO person may still be given one when it is an STR: an STR may be asked for without naming
anybody (`open_asks._ONE_PERSON_TYPES`), so writing the recipient's name on it is not a move.
"""
import logging

logger = logging.getLogger(__name__)

MARK = 'refile_refused'


def is_marked(doc):
    plan = getattr(doc, 'read_plan', None)
    return isinstance(plan, dict) and bool(plan.get(MARK))


def closed(doc):
    """True once the student's documents are locked: `querying_locked`, the upload door's own test. Asked of
    the case as it is NOW, since a read takes up to half a minute and the lock may fall during it."""
    from .models import ScholarshipApplication
    from .services import querying_locked
    app = ScholarshipApplication.objects.filter(pk=doc.application_id).first()
    return app is not None and querying_locked(app)


def may_take_member(doc):
    """May the reader write the person it read on this paper? Asked only when it wants to."""
    return (doc.doc_type == 'str' and not (doc.household_member or '').strip()) or not closed(doc)


def mark(doc):
    """Record that the reader would have moved this paper and did not."""
    doc.read_plan = {**(doc.read_plan or {}), MARK: True}
    doc.save(update_fields=['read_plan'])
    logger.info('AUDIT refile_refused doc=%s app=%s', doc.pk, doc.application_id)
