"""What the officer sees, and the one thing they can change.

The sorter (`spend_category.py`) decides; this module only READS what it decided and offers the
single write that outranks it. **No rule, threshold or category logic lives here** — if a question
is "how is this decided?", the answer is in `spend_category.py`.

Requirements: `docs/plans/2026-09-10-sponsor-spending-roadmap.md` S4 and
`docs/plans/2026-09-09-sponsor-spending-reports-brief.md` §4d (the assumptions note).

────────────────────────────────────────────────────────────────────────────────────────────────
⚠⚠ **THIS IS A ROW QUESTION, NOT A FIELD QUESTION, SO THE FENCE IS ON THE QUERY.** An allowlist
serializer protects a COLUMN; it does nothing about a row. Every function here takes a SCOPE and
filters `application__owning_organisation`, once, at the query — and the view
re-asserts it. Bypassing the fence has to fail twice (TD-201, 2026-07-31).

⚠ **THERE ARE EXACTLY TWO SCOPES: AN ORGANISATION, AND `ALL_ORGS`.** The second is the platform
view a super gets, added 2026-09-11 because a super was refused by their own console. It is a
sentinel object rather than `None` on purpose — see the note on `ALL_ORGS` — so no accident that
loses an organisation can widen a tenant's page into a platform-wide one.

⚠ **THE OFFICER MAY SEE MERCHANTS AND STUDENT NAMES; A SPONSOR MAY SEE NEITHER.** This is the
internal surface — oversight is the officer's job and a shop name is exactly what makes a wrong
category correctable. Nothing here is reachable from a sponsor or student endpoint, and no
serializer in this file is reused by one.

⚠ **NO TIME OF DAY EXISTS TO LEAK.** `txn_date` is a `DateField`; the hour was discarded at
import, deliberately and for ever. "Last seen" is a date because it cannot be anything else.

────────────────────────────────────────────────────────────────────────────────────────────────
⚠ **A MERCHANT VERDICT IS GLOBAL, AND THAT IS DELIBERATE.** `MerchantCategory` is unique on the
merchant name with no organisation column: "99 SPEEDMART sells groceries" is a fact about a shop,
not about a tenant, and duplicating it per tenant would ask every organisation to re-answer the
same question and pay the model again for it. **What is fenced is the LIST** — an officer only ever
sees shops their own students actually used. See `docs/decisions.md`.

⚠ **WHAT THIS SCREEN CANNOT SHOW, AND WHY.** A wallet that matches NO student is reported at
import and never stored (the row is skipped — money filed against nobody is worse than money we
have flagged). Showing those here would need a table, which would need a migration, which S4 does
not have. What IS derivable is the opposite gap and the ambiguous one — a funded student with no
wallet recorded, and a wallet claimed by two students — so those are what `wallet_gaps` returns.
The unknown wallet still reaches a human, by email, from the ingest job.
"""
from __future__ import annotations

import logging
from decimal import Decimal

from django.utils import timezone

from .spending_import import TX_SPEND, norm_text
from .spending_types import PERSON_DUITNOW_TYPES, TX_RECEIVED

logger = logging.getLogger(__name__)

_ZERO = Decimal('0.00')

#: A category the sorter actually placed. `''` (never sorted) and `'unsorted'` (sorted, unplaceable)
#: are both "not placed" for the purpose of the headline percentage — they are different states but
#: neither is an answer a sponsor could read.
UNPLACED = ('', 'unsorted')


class _AllOrganisations:
    """The platform-wide scope. See `ALL_ORGS`."""

    __slots__ = ()

    def __repr__(self):  # pragma: no cover - debugging affordance only
        return 'ALL_ORGS'


#: **Every organisation's spending, pooled.** Only `_SpendingBase` may hand this out, and only to a
#: super with no organisation of their own.
#:
#: ⚠⚠ **IT IS A SENTINEL OBJECT AND MUST NEVER BECOME `None`.** The whole point is that the two
#: cannot be confused. `None` reaching `_txns` filters `application__owning_organisation=None`,
#: which matches applications belonging to NO organisation — an empty result on production, and a
#: safe one. If the platform scope were spelled `None`, then every bug that loses an organisation
#: (an unset attribute, a missed keyword, a `.get()` on a dict) would silently widen a tenant's
#: page into a platform-wide one. An `is ALL_ORGS` identity check cannot be arrived at by accident.
#:
#: ⚠ This REVERSES the S4a ruling that a super must pick an organisation first (`docs/decisions.md`,
#: 2026-09-10). That decision named its own trigger — *"a genuine platform-wide spending view is
#: ever wanted"* — and the owner asked for one on 2026-09-11 after being refused by their own
#: console. The reversal is recorded there; this is not a loosened fence, it is a second scope with
#: exactly one door into it.
ALL_ORGS = _AllOrganisations()


def _txns(org, programme=None):
    """Every spend transaction this scope may see. **The fence, in one place.**

    ⚠⚠ **`programme` NARROWS ALONGSIDE THE ORGANISATION FILTER, NEVER INSTEAD OF IT.** This is
    the same wording `payments.eligible_rows` carries, and it is load-bearing: the organisation
    is the SECURITY fence and the gift is a restriction inside it. Read the code below in that
    order — if a future edit ever makes the two an either/or, a caller naming a gift would escape
    the tenant wall. TD-241 (2026-09-11), when Spending moved to the Programme section.

    The gift itself is resolved by `_AdminBase._gift_narrowing`, which only ever finds one inside
    the caller's own organisation — so this filter cannot reach rows the fence had excluded.
    """
    from .models import BursarySpendTxn

    if org is ALL_ORGS:
        # ⚠ THE PRAGMA SITS DIRECTLY ABOVE THE QUERY BECAUSE THE GUARD LOOKS 200 CHARACTERS.
        # org-fence: DELIBERATELY UNFENCED — the platform scope, reachable only via `ALL_ORGS`,
        # which only `_SpendingBase` hands out and only to a super. See the note on the sentinel.
        qs = BursarySpendTxn.objects.all()
    else:
        # org-fence: application__owning_organisation, the same fence the Payments funding summary
        # uses. A caller with no organisation is refused by the view before reaching here.
        qs = BursarySpendTxn.objects.filter(application__owning_organisation=org)
    if programme is not None:
        # `application.programme` is a set-once denormalised copy of `cohort.programme`, so this
        # is one filter rather than a join — and it cannot drift when a cohort is later moved.
        qs = qs.filter(application__programme=programme)
    return qs


def totals(org, programme=None) -> dict:
    """The four figures above the table. Every one of them COMPUTED, never estimated."""
    rows = _txns(org, programme).filter(tx_type=TX_SPEND).values_list('category', 'amount')
    spent = _ZERO
    unplaced = _ZERO
    for category, amount in rows:
        amount = amount or _ZERO
        spent += amount
        if category in UNPLACED:
            unplaced += amount
    placed = spent - unplaced
    return {
        'spent': spent,
        'placed': placed,
        'unplaced': unplaced,
        # ⚠ Guarded: an organisation with no spending at all must read 0%, not crash and not 100%.
        'placed_pct': int((placed / spent * 100).to_integral_value()) if spent else 0,
        'merchants_to_check': len(merchants_to_check(org, programme)),
    }


def merchants_to_check(org, programme=None) -> list:
    """Merchants whose category no human has confirmed and no rule produced — the work queue.

    A `rule` verdict is code and needs no review. `inferred` and `ai` are estimates, and
    `unsorted` is an admission. Those three are what an officer is being asked to look at.
    """
    return sorted({
        merchant for merchant, decided_by in
        _txns(org, programme).exclude(decided_by='owner')
        .values_list('merchant', 'decided_by')
        if decided_by != 'rule' and merchant
    })


def merchant_rows(org, programme=None) -> list:
    """One row per shop: what it was counted as, how that was decided, and the money.

    ⚠ `held_back` is the count of this shop's payments that the RM20 per-row ceiling kept out of
    `food` — the six real payments worth RM424 that a merchant-level verdict would have swept in.
    Surfacing it is the point: those rows are honestly `unsorted` and an officer is the only one
    who can place them.
    """
    from .models import MerchantCategory

    # ⚠ `decided_at` RIDES ALONG HERE SINCE S7 (2026-09-11), and it replaced a whole section.
    # There used to be a separate "what the model decided recently" list beside this table. The
    # owner asked what action it expected and the honest answer was NONE: it was this same data,
    # filtered to `ai` and 14 days, with no way to correct anything from it — so a reader found a
    # wrong guess there and had to scroll back up to fix it. The only fact it held that the table
    # did not was WHEN, which is a column. One list you can act on beats two you cannot.
    verdicts = {
        m: (c, d, when) for m, c, d, when in
        MerchantCategory.objects.values_list('merchant', 'category', 'decided_by', 'decided_at')
    }
    agg: dict[str, dict] = {}
    for merchant, category, decided_by, amount, when in _txns(org, programme).filter(
            tx_type=TX_SPEND).values_list(
            'merchant', 'category', 'decided_by', 'amount', 'txn_date'):
        row = agg.setdefault(merchant, {
            'merchant': merchant, 'visits': 0, 'total': _ZERO, 'last_seen': None,
            'held_back': 0, 'row_categories': {},
        })
        row['visits'] += 1
        row['total'] += amount or _ZERO
        if row['last_seen'] is None or (when and when > row['last_seen']):
            row['last_seen'] = when
        if category in UNPLACED:
            row['held_back'] += 1
        row['row_categories'][category] = row['row_categories'].get(category, 0) + 1

    out = []
    for merchant, row in agg.items():
        stored = verdicts.get(merchant)
        decided_at = None
        if stored:
            category, decided_by, decided_at = stored
        else:
            # No merchant verdict (a person-transfer shop, or nothing has run). Report what the
            # ROWS say rather than inventing a verdict: the commonest, ties broken by name so the
            # answer is stable between runs.
            ranked = sorted(row['row_categories'].items(), key=lambda kv: (-kv[1], kv[0]))
            category, decided_by = (ranked[0][0] if ranked else 'unsorted'), ''
        # `held_back` only means the ceiling when the shop IS a food-pattern shop; elsewhere the
        # unplaced rows simply are the shop's whole story, and repeating the count would mislead.
        held_back = row['held_back'] if decided_by == 'inferred' else 0
        out.append({
            'merchant': merchant,
            'category': category,
            'decided_by': decided_by,
            'visits': row['visits'],
            'total': row['total'],
            'last_seen': row['last_seen'],
            'held_back': held_back,
            # When the stored verdict was reached — `None` for a shop with no verdict at all.
            # ⚠ NOT the same question as `last_seen`, which is when a student last bought here.
            'decided_at': decided_at,
        })
    out.sort(key=lambda r: (-r['total'], r['merchant']))
    return out


def _application_scope(org, programme=None):
    """The applications this scope may see. **The same wall as `_txns`, one level up.**

    Extracted when `student_rows` needed it too: two copies of a fence is two places to forget
    one, and this one had already been written twice (`wallet_gaps` held its own).
    """
    from .models import ScholarshipApplication

    if org is ALL_ORGS:
        # org-fence: DELIBERATELY UNFENCED — the platform scope. Same door as `_txns`.
        qs = ScholarshipApplication.objects.all()
    else:
        # org-fence: owning_organisation, the same fence _txns uses.
        qs = ScholarshipApplication.objects.filter(owning_organisation=org)
    if programme is not None:
        qs = qs.filter(programme=programme)
    return qs


def _released_by_application(scope):
    """`{application_id: (total_released, last_released_date)}` for `scope`.

    ⚠⚠ **RELEASED DISBURSEMENTS ARE THE ONE TRUTH FOR "PAID", AND THIS IS THE SECOND TIME
    THAT MATTERED.** `payments.py` says so in its own docstring — completing a run WRITES the
    disbursements, so the run items and the disbursements are two views of one fact. The first
    draft of `wallet_gaps` counted completed PaymentRunItems instead; it gave the same answer
    today and would have drifted the first time a disbursement was released by any other route
    (`disbursement.release_tranche` exists and is not a payment run). **One source, read once,
    aggregated — not `paid_to_date` per student, which is a query each and 47 of them.**
    """
    from django.db.models import Max, Sum

    from .models import Disbursement

    rows = (Disbursement.objects
            # org-fence: application_id restricted to `scope`, already fenced by the caller.
            .filter(status='released', application_id__in=scope.values_list('id', flat=True))
            .values('application_id')
            .annotate(total=Sum('amount'), last=Max('released_at')))
    return {r['application_id']: (r['total'] or _ZERO, r['last']) for r in rows}


def _duitnow_received_by_application(org, programme, app_ids):
    """`{application_id: total}` — money this scope's students RECEIVED FROM PEOPLE by DuitNow.

    ⚠⚠ **A BURSARY TOP-UP IS NEVER COUNTED, AND THAT IS TWO WALLS, NOT ONE.** Our own top-ups are
    `Disbursement` rows (`_released_by_application`), a different table this query never reads.
    And the filter below is an ALLOWLIST of the person DuitNow types: a row is counted only when it
    is both `RECEIVED` and one of `PERSON_DUITNOW_TYPES`, so a top-up that ever reached the spending
    table under any other type (or none) still adds nothing. One aggregate query for the page.
    """
    from django.db.models import Sum

    rows = (_txns(org, programme)
            .filter(tx_type=TX_RECEIVED, duitnow_type__in=PERSON_DUITNOW_TYPES,
                    application_id__in=app_ids)
            .values('application_id')
            .annotate(total=Sum('amount')))
    # Quantized to the sen: an aggregate is not a column, so a backend may hand back more places
    # than the field holds (SQLite gives `32.3000000000000`), and this figure goes on the wire.
    return {r['application_id']: (r['total'] or _ZERO).quantize(_ZERO) for r in rows}


def student_rows(org, programme=None) -> list:
    """One row per funded student: what they spent, and how much of it is placed.

    ⚠ Names appear here because this is the officer's own organisation's students on an admin-only
    surface. Nothing in this shape may be reused by a sponsor serializer.
    """
    from .models import ScholarshipApplication

    agg: dict[int, dict] = {}
    for app_id, name, category, amount in _txns(org, programme).filter(
            tx_type=TX_SPEND).values_list(
            'application_id', 'application__profile__name', 'category', 'amount'):
        row = agg.setdefault(app_id, {
            'application_id': app_id, 'name': name or '', 'transactions': 0,
            'spent': _ZERO, 'unplaced': _ZERO,
        })
        # ⚠ TRANSACTIONS, not 'payments'. It counts rows in the Vircle export — things the
        # student BOUGHT — and sitting beside a Balance derived from what we PAID them, the
        # old name read as the number of disbursements. Two different money words on one row.
        row['transactions'] += 1
        row['spent'] += amount or _ZERO
        if category in UNPLACED:
            row['unplaced'] += amount or _ZERO
    # ⚠ BALANCE = what we released MINUS what they spent, and it is NOT floored at zero here.
    # The sponsor card floors it, deliberately, because a donor must never read a negative as
    # 'your student overspent your money' — the wallet is the student's own and a parent may
    # top it up. An OFFICER is the person who has to notice that and ask, so they get the
    # real figure. Same reasoning as showing them merchant names and a sponsor none.
    released = _released_by_application(
        _application_scope(org, programme).filter(id__in=list(agg)))
    # The DuitNow column (officer only): why a balance can go below zero. Zero when none came in.
    duitnow = _duitnow_received_by_application(org, programme, list(agg))
    for app_id, row in agg.items():
        paid = released.get(app_id, (_ZERO, None))[0]
        row['paid'] = paid
        row['balance'] = paid - row['spent']
        row['duitnow_received'] = duitnow.get(app_id, _ZERO)
    out = sorted(agg.values(), key=lambda r: (-r['spent'], r['name']))
    return out


def wallet_gaps(org, programme=None) -> dict:
    """What this screen cannot account for. **Three questions, and the FIRST one is new.**

    ⚠⚠ **`unseen_students` IS THE ONE A PERSON ACTUALLY ASKS** (owner, 2026-09-12): *these
    students were paid — where is their spending?* It replaced a list that named students
    with no wallet id **who had never been paid**, which the owner rightly called premature:
    nothing is blocked for a student no money has reached, the Payments screen already
    refuses to pay a student without a wallet, and on the live data that list showed exactly
    two people — one of them a TEST record.

    ⚠ **IT IS COMPUTED AGAINST WHAT WE WERE PAID, NOT AGAINST WHAT WE HOLD.** A student is
    listed when a COMPLETED payment run paid them on or before the newest transaction date
    we have, and we hold no spending row for them. Both halves matter: paying somebody after
    the data window closes is not a gap (ten students were first paid on 1 September, after
    the file ended on 31 August), and a student the sorter simply has nothing for is exactly
    what this is meant to surface.

    `shared_wallets` is unchanged — one wallet claimed by two students is a real fault
    whatever anybody has been paid. The fourth question, a wallet matching NO student, is
    still not derivable here (the row is never stored) and still reaches a human by email.
    """
    from django.db.models import Max

    scope = _application_scope(org, programme)
    # The last day we have any data for. With no data at all nothing can be 'unseen' yet —
    # a screen that listed every funded student the day before the first import would be
    # alarming and wrong.
    newest = _txns(org, programme).aggregate(d=Max('txn_date'))['d']
    unseen = []
    if newest is not None:
        spent_ids = set(_txns(org, programme).values_list('application_id', flat=True))
        # ⚠ THE SAME SOURCE `student_rows` USES — released disbursements, which is what
        # `payments.py` calls the one truth. Counting completed run ITEMS instead (the first
        # draft) agreed today and would drift the moment a tranche was released outside a run.
        released = _released_by_application(scope)
        names = dict(scope.values_list('id', 'profile__name'))
        # ⚠⚠ `spent` IS ZERO BY THE DEFINITION OF THIS LIST, AND THE DEFINITION IS TESTED.
        # The first cut computed it with an aggregate, reasoning that a literal would lie if
        # the rule ever loosened. A bite-check killed that: replacing the aggregate with
        # `Decimal('0.00')` failed NOTHING, because the two can never differ — a row only
        # appears here when `app_id not in spent_ids`, i.e. when the student has no
        # transactions at all. **A computation whose result can never differ from a constant
        # is not a safeguard; it is a constant wearing a costume** (the 2026-09-10 dead-code
        # lesson). What protects the column is the INVARIANT, asserted in
        # `test_a_student_we_were_paid_for_but_cannot_see_is_named`: a student with any
        # spending is never on this list.
        #
        # ⚠ IF THE RULE EVER LOOSENS — "spent less than we released", "nothing this month" —
        # this line must become a real aggregate in the same commit. It is a constant only
        # for as long as the filter below is an exact `not in`.
        unseen = [
            {'application_id': app_id, 'name': names.get(app_id) or '',
             'paid': total, 'spent': _ZERO}
            for app_id, (total, last) in sorted(released.items())
            # Released ON OR BEFORE the newest day we hold data for. Money released after the
            # file ends is not a gap — it is next week's file.
            if app_id not in spent_ids and last is not None
            and timezone.localtime(last).date() <= newest
        ]
        unseen.sort(key=lambda r: (r['name'] or '￿', r['application_id']))
    owners: dict[str, list] = {}
    for app_id, wallet in scope.exclude(vircle_id='').values_list('id', 'vircle_id'):
        key = ''.join(ch for ch in str(wallet or '') if ch.isdigit())
        if key:
            owners.setdefault(key, []).append(app_id)
    return {
        'unseen_students': unseen,
        'shared_wallets': {w: sorted(ids) for w, ids in owners.items() if len(ids) > 1},
        # The last day any data covers — shown beside the list, because 'we cannot see
        # their spending' means nothing without saying up to WHEN we can see anybody's.
        'data_to': newest.isoformat() if newest else None,
    }


def set_owner_category(merchant, category, email, org, programme=None):
    """The one write. A person's verdict, which outranks every rung of the ladder for ever.

    Returns `(rows_changed, error_code)`. The error codes are deliberately narrow — an unknown
    category or a merchant this organisation has never used is a refusal, not a silent no-op.

    ⚠ **THE MERCHANT MUST BE ONE THIS ORGANISATION ACTUALLY USED.** Without that check the endpoint
    would let any tenant's admin write a verdict for any shop in the platform by guessing a name —
    the verdict is global (by design), so the FENCE has to be on who may set it.

    ⚠ Under `ALL_ORGS` that check widens to "a shop SOMEBODY's students used", which is the correct
    reading for a super: the verdict was always global, and a super is the one caller entitled to
    every organisation's list. It is still not a free-text write — an invented shop name is
    `unknown_merchant` for a super exactly as it is for a tenant.

    ⚠ Both stored strings are length-capped to their columns here. `MerchantCategory.reason` is
    varchar(255) and `decided_by_email` varchar(254); a plain `Serializer` does not inherit a
    model's `max_length`, and an over-long value is a rollback rather than a clean 400.
    """
    from django.db import transaction

    from .models import SPEND_CATEGORY_CHOICES, BursarySpendTxn, MerchantCategory

    merchant = norm_text(merchant)
    if not merchant:
        return 0, 'merchant_required'
    if category not in {c for c, _ in SPEND_CATEGORY_CHOICES}:
        return 0, 'unknown_category'

    # ⚠ NARROWED BY THE GIFT TOO. An officer looking at one gift may only correct shops that
    # gift's own students used — the verdict is still global (a shop's category is a fact
    # about the shop), so the fence is on WHO MAY SET IT, and the gift is part of who.
    mine = _txns(org, programme).filter(merchant=merchant)
    if not mine.exists():
        return 0, 'unknown_merchant'

    with transaction.atomic():
        MerchantCategory.objects.update_or_create(
            merchant=merchant,
            defaults={
                'category': category,
                'decided_by': 'owner',
                'reason': '',
                'decided_by_email': (email or '')[:254],
            },
        )
        # The caller was already fenced above — `mine.exists()` proves this organisation actually
        # used the shop. The UPDATE below is global on purpose: a merchant verdict is a fact about
        # the shop, not about a tenant, and leaving another tenant's rows on the old category
        # would make one shop read two ways on two screens with nothing to explain it. It moves a
        # CATEGORY and nothing else; no row crosses a boundary and no tenant reads another's data.
        # Widening this to any other field would be a different decision.
        #
        # ⚠ THE PRAGMA IS ON THE LINE ABOVE THE QUERY BECAUSE THE GUARD LOOKS 200 CHARACTERS. The
        # explanation goes above it, never between — that is what makes this fail, correctly.
        # org-fence: DELIBERATELY CROSS-ORGANISATION; the only such write in the feature.
        changed = BursarySpendTxn.objects.filter(merchant=merchant).update(
            category=category, decided_by='owner')
    return changed, None
