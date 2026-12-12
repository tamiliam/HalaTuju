"""REPORT ONLY: the Income band as it was LIVE before the Income switch (request #90 Sprint 3, live at
3b4ea3d6a), for ``band_shift_report --income-switch``. Nothing else may import this file (guarded by
``tests/test_req90_p2f2c_income_report.py``). DELETE it, with the flag, when the sprint is live.

The live band = the route builders' status (``verdict_engine._verdict_income``, whose branches the switch
did not touch) + the flat genuineness cap of the deleted ``verdict_caps.py`` (copied below, Income only) +
``fact_bands.fact_band`` on a fact that carries no ``band``. The caveat line the old cap also added is an
officer line and no disqualifier, so it moved no band; only its code is kept.
"""
from __future__ import annotations

import copy


def _income_genuineness_docs(application) -> list:
    if (getattr(application, 'income_route', '') or '').lower() != 'str':
        return []
    mother = (getattr(application, 'income_earner', '') or '').lower() == 'mother'
    return ['str', 'birth_certificate'] if mother else ['str']


def _str_wrong_type(application) -> bool:
    from apps.scholarship.income_engine import student_str_check
    from apps.scholarship.verdict_engine import _latest_doc
    doc = _latest_doc(application, 'str')
    return doc is not None and (student_str_check(doc) or {}).get('current_status') == 'wrong_type'


def old_income_fact(application, raw):
    """A copy of the raw Income fact ``raw`` with the old flat cap on it: a suspect required paper takes a
    'verified' fact to 'review'. ``raw`` is not changed."""
    from apps.scholarship import verdict_engine
    fact = copy.deepcopy(raw)
    docs = _income_genuineness_docs(application)
    if 'str' in docs and _str_wrong_type(application):
        docs.remove('str')
    codes = {i['code'] for i in fact['unresolved']}
    if codes & {'birth_cert_not_genuine', 'birth_cert_unreadable'}:
        docs = [d for d in docs if d != 'birth_certificate']
    if not docs or codes & {'document_not_genuine', 'higher_results_not_results'}:
        return fact
    if verdict_engine._suspect_genuineness(application, docs):
        if fact['status'] == 'verified':
            fact['status'] = 'review'
        fact['unresolved'].append({'code': 'document_not_genuine', 'params': {}})
    return fact


def income_switch_case(application) -> dict:
    """``{'id', 'submitted', 'old', 'new', 'waiting', 'codes'}`` of ONE case: the live band, this branch's
    band (None both when the programme does not ask for income proof, as ``build_verdict`` omits the fact),
    and the codes of the new card's open items. Builds the Income fact only, on one read of the documents."""
    from apps.scholarship import requirements
    from apps.scholarship.document_snapshot import snapshot_unless_open
    from apps.scholarship.fact_bands import fact_band
    from apps.scholarship.verdict_engine import _verdict_income
    from apps.scholarship.verdict_income_salary import place_income_card
    row = {'id': application.id, 'submitted': application.profile_completed_at is not None,
           'old': None, 'new': None, 'waiting': False, 'codes': []}
    if not requirements.asks_for(application, 'document', 'income_proof'):
        return row
    with snapshot_unless_open(application):
        raw = _verdict_income(application)
        old = old_income_fact(application, raw)
        new = place_income_card(application, [raw])[0]
    return dict(row, old=fact_band(old), new=fact_band(new), waiting=bool(new.get('waiting')),
                codes=list(dict.fromkeys(i['code'] for i in new['unresolved'])))


def render_income_switch(cases) -> list:
    """The lines of the section. Pure: ids, bands, codes and counts only."""
    from apps.scholarship.fact_bands import BANDS, CERTAIN, RULE_NOT_MET, UNVERIFIABLE
    red = (UNVERIFIABLE, RULE_NOT_MET)

    def ids(rows):
        return ','.join(str(r['id']) for r in rows) or '-'

    lines = ['income_switch request #90 Sprint 3: Income band, live rule (3b4ea3d6a) -> card points']
    for part in ('open', 'submitted'):
        rows = [r for r in cases if r['submitted'] == (part == 'submitted')]
        pairs = {}
        for r in rows:
            if r['old'] != r['new']:
                pairs.setdefault((r['old'] or '-', r['new'] or '-'), []).append(r)
        lines += [f"[income] {part} {old} -> {new}: {len(rs)} ids={ids(rs)}"
                  for (old, new), rs in sorted(pairs.items())]
        for side in ('old', 'new'):
            totals = ' '.join(f"{b}={sum(r[side] == b for r in rows)}" for b in (*BANDS, None))
            lines.append(f"[income] {part} {side} totals: " + totals.replace('None=', 'not_asked='))
    for part in ('open', 'submitted'):
        rows = [r for r in cases if r['submitted'] == (part == 'submitted')]
        up = [r for r in rows if r['new'] == CERTAIN and r['old'] != CERTAIN]
        lines.append(f"[income] becomes_certain {part}: {len(up)} ids={ids(up)}")
        down = [r for r in rows if r['new'] in red and r['old'] not in red]
        lines.append(f"[income] becomes_red {part}: {len(down)} ids={ids(down)}")
        lines += [f"[income] becomes_red {part} id={r['id']} {r['old'] or '-'} -> {r['new']} "
                  f"codes={','.join(r['codes']) or '-'}" for r in down]
        wait = [r for r in rows if r['waiting']]
        lines.append(f"[income] waiting {part}: {len(wait)} ids={ids(wait)}")
    changed = sum(r['old'] != r['new'] for r in cases)
    return lines + [f"income_switch_cases={len(cases)} changed={changed}"]
