"""Old cases show the OLD job words on officer screens (owner ruling S4 = A, 9 Dec 2026).

The job-list split (owner 9 Dec 2026) kept three stored codes and gave them new words:
``retired`` "Retired, no pension", ``unemployed`` "Unemployed for more than 12 months, no income"
and ``unable`` "Unable to work, no allowance". On a case first submitted before the cut-off
(``family_earners.submitted_before_cut_off``) the family rule is the old one: such a member may be
an earner with a pension, so the new words would be false there. The owner's ruling: "on an old
case, the officer screens show the OLD job words everywhere, so old cases read as on live. This
covers the earner card, the Family answers panel, the stored parents-job summary (it must not
rewrite to new words at the next save) and the pension question text. ... The student Profile list
stays on the new words."

This module is the one home of those old words (the live strings before the split, commit
068754c55). WORDS ONLY: nothing here decides who earns, what counts or what is asked; every caller
uses the result as display or free text. Kept outside ``family.py`` (its 600-line limit).
"""
from . import family

#: The live English words of the three codes before the job-list split (commit 068754c55).
OLD_PROFESSION_LABELS = {
    'retired': 'Retired / pensioner',
    'unemployed': 'Unemployed',
    'unable': 'Unable to work (illness / disability)',
}


def shows_old_job_words(application):
    """True when this case shows the old job words: it was first submitted before the cut-off
    (``family_earners.submitted_before_cut_off``). A draft never sent and a new case are False."""
    from .family_earners import submitted_before_cut_off    # local: family_earners imports the engine
    return submitted_before_cut_off(application)


def old_occupation_label(code, other=''):
    """The old words for the three codes; every other code (and 'other' free text) exactly as
    ``family.occupation_label``."""
    return OLD_PROFESSION_LABELS.get(code or '') or family.occupation_label(code, other)


def case_occupation_label(application, code, other=''):
    """The job words this case shows: the old words for the three codes on an old case
    (``shows_old_job_words``), otherwise exactly ``family.occupation_label(code, other)``."""
    if shows_old_job_words(application):
        return old_occupation_label(code, other)
    return family.occupation_label(code, other)


def stored_parents_summary(application):
    """The derived ``parents_occupation`` text a details save stores: ``family.parents_occupation_summary``
    with the old words on an old case, so a save after go-live never rewrites an old case's summary
    to the new words. A new case or a draft gets the new words, as before."""
    label = old_occupation_label if shows_old_job_words(application) else family.occupation_label
    return family.parents_occupation_summary(application, label=label)


def parent_job_words(application, member):
    """The pension question's job words for a parent (``'father'`` / ``'mother'``). The #117 pension
    question exists only on an old case or inside the dry run's ``before_job_split`` reading
    (``pension.pension_members``), both of which read the case as before the split, so it always
    uses the old words for the three codes."""
    code = (getattr(application, f'{member}_occupation', '') or '').strip()
    return old_occupation_label(code, getattr(application, f'{member}_occupation_other', '') or '')
