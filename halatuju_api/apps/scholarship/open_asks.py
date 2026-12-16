"""The papers WE asked for that a student may still upload after the interview stage lock (TD-650, TD-1075;
owner 2026-12-14): only while QC has not decided, only that document type, only that person.

`open_asks(app)` is the one list. The upload doors (`views/document_lock.py`: sign by type, record by type and
person) and the served `lock.open_asks` read it, so the page and the doors agree. It never opens Remove, and a
staff "Allow more uploads" does not read it. Callers ask it only once `querying_locked` is true; before that
every upload is open anyway.
"""
#: The raw stages where the interview may be over and QC has not decided.
BEFORE_QC_DECIDES = ('interviewing', 'interviewed')
#: The stages a held decline may come from and still keep its asked papers open until the email goes. Adds
#: Awaiting review (a decline before the interview, `services/pre_interview.py`): she is shown that stage, where
#: her ask had a working upload, so the door must not shut that day (TD-1055, case 1047). Not `shortlisted`:
#: no ask is shown before Submit.
HELD_DECLINE_FROM = ('profile_complete',) + BEFORE_QC_DECIDES
#: Papers that belong to one person of the family. An ask for one that names nobody opens nothing: we could
#: not tell whose paper came in.
_ONE_PERSON_TYPES = frozenset({'parent_ic', 'salary_slip', 'epf', 'income_support_doc'})


def _before_qc_decides(app):
    """A decline QC has accepted is hidden from the student until its email goes, so until then the answer is
    the one for the stage she was declined from. A door that shut on that day would tell her. Only the asked
    paper opens (never Remove, never another type), and the case stays rejected."""
    if app.status == 'rejected' and app.pending_rejection_category:
        return (app.pre_decline_status or 'interviewed') in HELD_DECLINE_FROM
    return app.status in BEFORE_QC_DECIDES


def _household_members_named(item):
    """The household members the ask names: the picked or stored member, the stored list
    (`earner_ic_missing` / `earner_ic_unreadable`), else the one its Check 2 code names. `['']` when it names
    nobody and the paper is the student's own, `[]` when it names nobody and we cannot tell whose it is."""
    from .check2_specs import DOC_SPECS
    params = item.params if isinstance(item.params, dict) else {}
    member = str(params.get('household_member') or '').strip()
    if member:
        return [member]
    members = params.get('members')
    if isinstance(members, (list, tuple)):
        named = [m.strip() for m in members if isinstance(m, str) and m.strip()]
        if named:
            return named
    if item.source == 'check2':
        member = (DOC_SPECS.get(item.code) or {}).get('member') or ''
        if member:
            return [member]
    return [] if item.doc_type in _ONE_PERSON_TYPES else ['']


def open_asks(app):
    """[{doc_type, household_member, code}] for each OPEN document ask the student can see, oldest first. A
    closed, waived or declined ask is not open; an ask hidden from her opens nothing. One query, none outside
    the stages above."""
    if not _before_qc_decides(app):
        return []
    from django.conf import settings
    from .models import ResolutionItem
    from .optional_asks import is_declined
    from .resolution import item_student_visible
    queries_live = getattr(settings, 'CHECK2_STUDENT_QUERIES_ENABLED', False)
    items = (ResolutionItem.objects.filter(application_id=app.id, status='open', kind='doc')
             .exclude(doc_type='').order_by('created_at', 'id'))
    return [{'doc_type': item.doc_type, 'household_member': member, 'code': item.code}
            for item in items if item_student_visible(item, queries_live) and not is_declined(item)
            for member in _household_members_named(item)]
