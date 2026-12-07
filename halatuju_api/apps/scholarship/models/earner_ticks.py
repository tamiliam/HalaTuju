"""A student's "yes, they work" on a disagreeing income tick (TD-754, 2026-12-06) — model 91, NEW.

Request #84 asks before the income step saves a "working" tick the family details disagree with
(`family.earner_tick_conflicts`). Until TD-754 the answer was not kept, so the officer's case page
warned the same whether or not the student had confirmed. This stores the confirmation.

ONE ROW PER APPLICATION (a OneToOne), the confirmed members in ``members``:
``{member: {'kind': 'not_working'|'not_listed', 'occupations': [codes], 'confirmed_at': iso}}``.
A row, not a row per member, ON PURPOSE: the officer detail joins it in the same query that loads
the application (`views_admin/base._get_application`, ``select_related``), so the case page's query
budget (`test_query_budgets.py`) does not move. A row per member would need a prefetch, one query.

WHAT IS CONFIRMED is the member AND the disagreement the student saw (``kind`` + ``occupations``).
A confirmation counts only while the family details still give that same disagreement
(`earner_ticks.mark_confirmed`); after a change it reads as unconfirmed (the entry is kept, so details
that return to exactly that disagreement make it count again). An untick drops the member.

Written ONLY by `apps/scholarship/earner_ticks.sync_confirmations`, behind the student's own two
income doors (the details PATCH and the income-route switch) and from every route switch
(`services.assignment.switch_income_route`, the silent one at consent too). A WARNING's wording only: nothing
that decides what is owed, the blockers or the verdict reads it. Goes with the application (CASCADE).
"""
from django.db import models


class EarnerTickConfirmation(models.Model):
    """The members a student confirmed as working after the income step's #84 question."""
    application = models.OneToOneField(
        'ScholarshipApplication', on_delete=models.CASCADE, related_name='earner_tick_confirmation')
    members = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'earner_tick_confirmations'

    def __str__(self):
        return f'EarnerTickConfirmation app={self.application_id}'
