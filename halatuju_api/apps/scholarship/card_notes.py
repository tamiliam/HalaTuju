"""Card notes (request #90 P2c): the rows under the Identity, Academic and Pathway cards, key document v1.2
section "The note under the cards" (halatuju_api/docs/card-points-system.html).

- A Certain card has no row. Any other band has one row.
- "Found:" names each chip that cost points, with its points, biggest first (a missing document is one
  item that costs the whole document). Green and grey chips cost nothing and are not listed.
- Then "Needed:" when the card blocks consent, or "To make it Certain:" when it does not (a card that
  is not red, or any card after submit: nothing new blocks after submit).
- Rule not met names the rule that failed (``rule``) and the document that shows it (``needed``).

The API serves CODES only; the screens turn them into words (en first; Sol translates). No "you", no
internal words reach the student: the words are the frontend's (keys ``verdict.notes.*`` and
``scholarship.consent.card.*``, P2d).

The chips come from the ONE adapter (``card_chips``, ruling Q7) and the band from the verdict
(``verdict_ladder._set_card_band``), so a note never disagrees with its card.

Income (P2f2e, key document "Income"): ``income_note``, OFFICER only (the Within limit line is officer only,
owner 9 Dec "2a"), so the student's consent page does not ask for it. It shows once the verdict's Income fact
carries ``points`` (the Income band switch): until then the band is not the points' band and there is no row.
"""
from __future__ import annotations

from . import card_chips, card_chips_income, card_points, card_points_income, income_informal_cap
from .card_blocks import card_block, income_card_block, verdict_card_scores, verdict_of
from .card_points import CARDS
from .card_points_income import income_route
from .document_snapshot import snapshot_unless_open
from .fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET
from .income_paper_words import REFUSED, STATEMENT, amount_read_on, income_paper_words

NEEDED = 'needed'
TO_CERTAIN = 'toCertain'
#: ``held``: a check on this earner's papers was not made yet (a grey chip), so the card stays Probable.
NOT_COMPARED = 'income_not_compared'

#: The document type each chip track reads (the slot the student sends again).
DOC_TYPE_OF_TRACK = {'ic': 'ic', 'spm_slip': 'results_slip', 'stpm': 'higher_results',
                     'higher': 'higher_results', 'offer': 'offer_letter'}
#: Chip status word -> the colour word the note serves.
_STATE = {'partial': 'amber', 'not': 'red'}
#: The chip reasons that mean "we could not read it" (a clearer copy is what is needed).
UNREADABLE_REASONS = frozenset({'not_readable', 'unreadable'})

#: The "what is needed" action of a document.
UPLOAD = 'upload'      # not on file
CLEARER = 'clearer'    # on file, cannot be read: a clearer copy of the same document
CHECK = 'check'        # on file, a chip does not match: the right document, or the entry fixed
SHOW_AMOUNT = 'show_amount'    # on file and read, but no monthly amount on it: a paper that shows the amount
#: The Within limit item's reason when every amount the sum waits for is on a paper that was read without one.
NO_AMOUNT = 'no_amount'
ACADEMIC_RULE = 'academic_rule_not_met'
INCOME_RULE = 'income_over_limit'      # the household sum read is over the B40 line
#: The Date reasons of a paper whose date was read and is old (``doc_chips_income``).
_OLD_DATES = frozenset({'older', 'stale'})


def entry_found(entry, points=card_points) -> list:
    """The items of ONE document entry that cost points, each ``{doc, track, chip, state, reason,
    points}``. A missing document is one item (``chip`` None, state ``missing``); one on file that cannot
    be read at all costs the same but is state ``unreadable`` (a clearer copy, P2c review r1 finding 3); a
    document still being read gives none (it adds no points)."""
    track = entry['track']
    doc = entry.get('doc') or DOC_TYPE_OF_TRACK.get(track, track)
    who = {'member': entry['member']} if entry.get('member') else {}
    if entry.get('missing'):
        unreadable = bool(entry.get('unreadable'))
        return [{'doc': doc, 'track': track, 'chip': None, 'state': 'unreadable' if unreadable else 'missing',
                 'reason': 'unreadable' if unreadable else '', 'points': points.missing_points(track), **who}]
    rows = entry.get('rows') or ()
    weights = points.effective_weights(rows, track)
    out = []
    for r in rows:
        cost = card_points.chip_cost(r[1], weights.get(r[0], 0))
        if cost:
            out.append({'doc': doc, 'track': track, 'chip': r[0], 'state': _STATE.get(r[1], r[1]),
                        'reason': r[2] if len(r) > 2 and isinstance(r[2], str) else '', 'points': cost, **who,
                        **({'year': entry['year']} if track == 'str' and r[0] == 'current' and entry.get('year')
                           else {})})
    return out


def _action(items) -> str:
    if any(i['state'] == 'missing' for i in items):
        return UPLOAD
    if items and all(i['reason'] in UNREADABLE_REASONS for i in items):
        return CLEARER
    return CHECK


def _best_route(routes):
    """The route the card scored on (fewer points; the first on a tie, as ``card_score``)."""
    routes = [r for r in (routes or ()) if r]
    return min(routes, key=card_points.route_points) if routes else []


def _rules(card, score, rule_codes) -> list:
    if score.get('band') != RULE_NOT_MET:
        return []
    if card == 'pathway':
        return sorted(set(rule_codes) & card_chips.PATHWAY_RULE_CODES)
    return [ACADEMIC_RULE] if card == 'academic' else []


def card_note(card, score, inp, rule_codes, *, submitted) -> dict | None:
    """ONE card's note row, or None for a Certain card."""
    if not score or score.get('band') == CERTAIN:
        return None
    route = _best_route((inp or {}).get('routes'))
    per_doc = [(e, entry_found(e)) for e in route]
    found = sorted((i for _e, items in per_doc for i in items), key=lambda i: -i['points'])
    code = None if submitted else card_block(card, score)
    rules = _rules(card, score, rule_codes)
    needed = [{'doc': items[0]['doc'], 'action': _action(items)} for _e, items in per_doc if items]
    if rules and not needed:
        # Rule not met on a clean document: the document that shows the rule (the card's first).
        needed = [{'doc': DOC_TYPE_OF_TRACK.get(e['track'], e['track']), 'action': CHECK} for e in route[:1]]
    return {
        'card': card,
        'band': score['band'],
        'points': score.get('points'),
        'waiting': bool(score.get('waiting')),
        'blocks': code is not None,
        'blockCode': code,
        'found': found,
        'rules': rules,
        'kind': NEEDED if code is not None else TO_CERTAIN,
        'needed': needed,
    }


def income_score_of(verdict) -> dict | None:
    """The Income fact's ``{'points', 'band', 'waiting'}`` when the verdict scored it by points, else None."""
    fact = next((f for f in verdict or () if isinstance(f, dict) and f.get('fact') == 'income'), None)
    if fact is None or 'points' not in fact:
        return None
    return {'points': fact['points'], 'band': fact.get('band'), 'waiting': bool(fact.get('waiting'))}


def _unscored_route(answer) -> dict:
    """No paper and no earner to score. ``answer`` = the tapped ``(route, earner)``: an STR household whose
    earner is named owes its STR; anything less is "the income route is not chosen yet" (kind '', no item)."""
    route, earner = answer
    if route != 'str' or not earner:
        return {'kind': '', 'entries': []}
    return {'kind': 'str', 'entries': [{'track': 'str', 'doc': 'str', 'member': earner, 'missing': True}]}


def _sum_unread(entry) -> bool:
    """Is this the Within limit entry, red because an amount the sum needs was not read?"""
    return entry['track'] == 'within_limit' and bool(entry.get('unread')) and any(
        i['reason'] == 'unreadable' for i in entry_found(entry, card_points_income))


def _with_choices(routes, entries) -> list:
    """The scored entries, then every paper the routes could have scored instead (``any_of``)."""
    return [*entries, *(c for r in routes or () if r for e in r.get('entries') or () for c in e.get('any_of') or ())]


def _entry_of(u, entries) -> dict:
    return next((e for e in entries if (e.get('doc'), e.get('member')) == (u['doc'], u['member'])), {})


def _still_read(u, entries) -> bool:
    """Is this paper still being read? The note says so itself (``waiting``): it is not one nobody could read."""
    entry = _entry_of(u, entries)
    return bool(entry) and card_points_income.entry_waiting(entry)


def _sum_items(entry, entries, mute, amounts) -> list:
    """The "cannot be added up" item, written from what is true of each paper: one ``no_amount`` item per person
    whose paper was read without an amount, and one 'unreadable' item when some paper cannot be read. A missing
    paper has its own item already, and an amount that was read but is not counted (``amounts``) is not unreadable;
    when nothing else is wrong the reason is ''. The first item carries the points, the others cost 0."""
    item = entry_found(entry, card_points_income)[0]
    out, unreadable = [], False
    for u in entry['unread']:
        paper = _entry_of(u, entries)
        if (u['doc'], u['member']) in mute:
            out.append(dict(item, reason=NO_AMOUNT, member=u['member']))
        elif not amounts.get((u['doc'], u['member'])) and not _still_read(u, entries) and (
                not paper.get('missing') or paper.get('unreadable')):
            unreadable = True
    if unreadable:
        out.append(item)
    return [dict(i, points=0 if n else item['points']) for n, i in enumerate(out or [dict(item, reason='')])]


def _letter_items(items, *, said) -> list:
    """The items of a letter in the payslip slot, read without an amount: never called a payslip, and no Date (it
    has no pay month). When the sum's item does not say "no monthly amount" (``said``), the Date item says it."""
    out = []
    for i in items:
        if i['chip'] != 'date':
            out.append(dict(i, doc='income_support_doc'))
        elif not said:
            out.append(dict(i, doc='within_limit', track='within_limit', chip='withinLimit', state='red',
                            reason=NO_AMOUNT))
    return out


def _unapproved(entry) -> bool:
    return any(r[0] == 'type' and len(r) > 2 and r[2] == 'unapproved' for r in entry.get('rows') or ())


def _pay_paper(member, entries) -> dict:
    """The income paper this earner is scored on ({} when none is on file)."""
    return next((e for e in entries if e['track'] in card_points_income.INCOME_PAPERS and e.get('member') == member
                 and not e.get('missing')), {})


def _blame_pay_paper(items, paper, doc) -> list:
    """The parent IC's items with the income paper named where the fault is the paper's: the tie is scored on the IC,
    but 'unreadable' there means the Name or IC No was not read off the PAPER (``doc_chips_identity``; the IC's own
    is 'not_readable')."""
    return [dict(i, doc=doc) if paper and i['track'] == 'parent_ic' and i['chip'] in ('name', 'ic_no')
            and i['reason'] == 'unreadable' else i for i in items]


def _clearer_cures(paper) -> bool:
    """Is a clearer copy of this payslip or EPF statement enough? Not when its date was read and is old (lead
    ruling, 2026-12-14), nor when its Type is red: the recent, or the right, paper cures every fault at once."""
    rows = {r[0]: r for r in paper.get('rows') or ()}
    return (paper.get('track') == 'income_proof' and rows.get('type', ('', ''))[1] != 'not'
            and not (len(rows.get('date', ())) > 2 and rows['date'][2] in _OLD_DATES))


def _second_papers(routes, scored, mute) -> list:
    """The other income paper of a person whose paper shows no amount, when nobody could read it: the card is
    scored on the better one, so this item costs 0."""
    people = {e.get('member') for e in scored if (e.get('doc'), e.get('member')) in mute}
    on_card = {(e.get('doc'), e.get('member')) for e in scored}
    out = {}
    for choice in (c for r in routes or () if r for e in r.get('entries') or () for c in e.get('any_of') or ()):
        paper = (choice.get('doc'), choice.get('member'))
        items = entry_found(choice, card_points_income) if paper[1] in people and paper not in on_card else ()
        if items and _action(items) == CLEARER:
            out[paper] = {'doc': paper[0], 'track': choice['track'], 'chip': None, 'state': 'unreadable',
                          'reason': 'unreadable', 'points': 0, 'member': paper[1]}
    return list(out.values())


def income_note(score, routes, *, submitted, answer=('', ''), papers=None, amounts=None) -> dict | None:
    """The Income card's note row (officer only), or None for a Certain card. Same shape as ``card_note``;
    an item and a needed line also name the earner (``member``). ``route`` '' = the income question is not
    answered yet (mock v2, Case 1). ``papers`` = ``{(doc, member): (read_without_amount, is_declaration)}``
    (``income_paper_words``); ``amounts`` = ``{(doc, member): amount_read_on}``: words only, the score is already
    made."""
    if not score or score.get('band') == CERTAIN:
        return None
    route = income_route(routes) or _unscored_route(answer)
    ruled = score.get('band') == RULE_NOT_MET
    papers, amounts = papers or {}, amounts or {}
    on_file = _with_choices(routes, route['entries'])
    mute = {paper for paper, (no_amount, _letter) in papers.items() if no_amount}   # read, no monthly amount
    letters = {paper for paper in mute if paper[0] == 'salary_slip' and papers[paper][1]}
    # A letter in the payslip slot that shows an amount nobody signed for: no payslip either, also when the card
    # scores another paper of this person. Its refused figure is no fault of the photo: the approval is missing.
    unsigned = {(e.get('doc'), e.get('member')) for e in on_file if e.get('doc') == 'salary_slip'
                and _unapproved(e) and papers.get((e['doc'], e.get('member')), (False, False))[1]} - letters
    amounts = {paper: read for paper, read in amounts.items() if read != REFUSED or paper in unsigned}
    found, needed = [], []

    def name_of(doc, member):
        return 'income_support_doc' if (doc, member) in letters | unsigned else doc

    def need(doc, action, member) -> dict:
        """The needed line of this paper, added when it is new. A paper with no earner named (``member`` '' or
        None: an untagged STR) has no 'member' key, so the look-up goes by the line, not by ``member``."""
        line = dict({'doc': doc, 'action': action}, **({'member': member} if member else {}))
        named = next((n for n in needed if n['doc'] == doc and n.get('member') == line.get('member')), None)
        if named is None or (action == SHOW_AMOUNT and doc == 'income_support_doc' and named != line):
            needed.append(line)             # a letter keeps both lines: get it approved, and show the amount
            return line
        if action == SHOW_AMOUNT:           # says more than "check this paper": it takes that line's place
            named['action'] = action
        return named

    summed = {(u['doc'], u['member']) for e in route['entries'] if _sum_unread(e) for u in e.get('unread') or ()}
    for entry in route['entries']:
        member, paper = entry.get('member'), (entry.get('doc'), entry.get('member'))
        items = _sum_items(entry, on_file, mute, amounts) if _sum_unread(entry) else (
            entry_found(entry, card_points_income))
        if paper in letters:
            items = _letter_items(items, said=paper in summed)
        elif paper in unsigned:
            items = _letter_items(items, said=True)
        pay = _pay_paper(member, route['entries']) if entry['track'] == 'parent_ic' else {}
        items = _blame_pay_paper(items, pay, name_of(pay.get('doc'), member))
        found += items
        own = [i for i in items if i['chip'] != 'withinLimit']
        for doc in dict.fromkeys(i['doc'] for i in own):
            named = need(doc, _action([i for i in own if i['doc'] == doc]), member)
            if doc == pay.get('doc') and named['action'] == CHECK and _clearer_cures(pay):
                named['action'] = CLEARER
        if paper in letters and paper not in summed and not ruled and len(own) < len(items):
            need('salary_slip', SHOW_AMOUNT, member)
        if entry['track'] == 'within_limit' and items and not ruled:
            for u in entry.get('unread') or ():
                paper = (u['doc'], u['member'])
                if _still_read(u, on_file):
                    continue
                if paper in mute:
                    need(u['doc'], SHOW_AMOUNT, u['member'])
                elif paper in unsigned:     # its own line, also beside "a clearer copy" of this person's other letter
                    line = {'doc': name_of(*paper), 'action': CHECK, 'member': u['member']}
                    needed += [line] if line not in needed else []
                elif amounts.get(paper):
                    need(name_of(*paper), SHOW_AMOUNT if amounts[paper] == STATEMENT else CHECK, u['member'])
                else:
                    need(name_of(*paper), CLEARER, u['member'])
    found += _second_papers(routes, route['entries'], mute)
    if ruled:       # the documents that show the sum over the line
        for entry in route['entries']:
            if entry['track'] in ('income_proof', 'support_doc') and not entry.get('missing'):
                need(name_of(entry['doc'], entry.get('member')), CHECK, entry.get('member'))
    code = income_card_block(score, submitted=submitted)
    return {
        'card': 'income', 'band': score['band'], 'points': score.get('points'),
        'waiting': bool(score.get('waiting')), 'blocks': code is not None, 'blockCode': code,
        'found': sorted(found, key=lambda i: -i['points']), 'rules': [INCOME_RULE] if ruled else [],
        'kind': NEEDED if code is not None else TO_CERTAIN, 'needed': needed, 'route': route['kind'],
        'held': _held(score, route, found),
    }


def _paper_words(application, routes, read) -> dict:
    """``income_note``'s ``papers`` and ``amounts``: what ``read`` says, for every earner the routes name."""
    members = {e['member'] for r in routes for e in card_points_income.scored_entries(r) if e.get('member')}
    return {(doc, m): read(application, m, doc)
            for m in members for doc in ('salary_slip', 'income_support_doc', 'epf')}


def _held(score, route, found) -> list:
    """Why a card with nothing left to fix is still not Certain: the informal amount it rests on, as the
    verdict's own item (``income_informal_cap``), or else a check that was not made yet. No upload changes
    either, so it is never a ``needed`` line."""
    if score.get('band') != PROBABLE:
        return []
    members = income_informal_cap.informal_members(route['entries'])
    if members:
        return [{'code': income_informal_cap.REASON, 'params': {'members': members}}]
    unchecked = list(dict.fromkeys(e['member'] for e in route['entries']
                                   if e.get('member') and card_points_income.entry_not_compared(e)))
    return [{'code': NOT_COMPARED, 'params': {'members': unchecked}}] if unchecked and not found else []


def without_points(value):
    """A copy of ``value`` (notes, rows, any depth) with every ``points`` key removed. The point system is
    internal (owner ruling, request #90): the two serving doors (the officer detail ``ai_card_notes`` and the
    consent page ``card_notes``) call this; the functions above keep the points for sorting and the rules."""
    if isinstance(value, dict):
        return {k: without_points(v) for k, v in value.items() if k != 'points'}
    if isinstance(value, (list, tuple)):
        return [without_points(v) for v in value]
    return value


def student_notes(notes) -> list:
    """The notes as the student's consent page gets them: what was found and what to send, never the officers'
    points or band."""
    def without(row, *keys):
        return {k: v for k, v in row.items() if k not in keys}
    return without_points([without(n, 'band') for n in notes])


def card_notes(application, verdict=None, *, with_income=False) -> list:
    """The note rows of the application's Identity, Academic and Pathway cards, in card order (Certain
    cards have none). ``verdict``: the built verdict when the caller has it (the officer detail
    serializer's ``_cached_verdict``), else ``card_blocks.verdict_of``. Reads only: no storage, no
    network (the chips come from the stored reads). ``with_income`` adds the Income row (officers only)."""
    with snapshot_unless_open(application):
        verdict = verdict if verdict is not None else verdict_of(application)
        scores = {c: s for c, s in verdict_card_scores(verdict).items() if s.get('band') != CERTAIN}
        income = income_score_of(verdict) if with_income else None
        income_routes = (card_chips_income.income_card_input(application)
                         if income and income['band'] != CERTAIN else None)
        papers = _paper_words(application, income_routes or (), income_paper_words)
        amounts = _paper_words(application, income_routes or (), amount_read_on)
        if not scores and income_routes is None:
            return []
        rule_codes = card_chips.verdict_rule_codes(verdict)
        inputs = card_chips.card_inputs(application, rule_codes)
    submitted = getattr(application, 'profile_completed_at', None) is not None
    out = []
    for card in CARDS:
        row = card_note(card, scores.get(card), inputs.get(card), rule_codes, submitted=submitted)
        if row is not None:
            out.append(row)
    if income_routes is not None:
        answer = tuple((getattr(application, f, '') or '').strip() for f in ('income_route', 'income_earner'))
        out.append(income_note(income, income_routes, submitted=submitted, answer=answer,
                               papers=papers, amounts=amounts))
    return out
