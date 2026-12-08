"""A saved interest quiz is never wiped by an empty one (request #81, 27 Nov 2026).

⚠ THE WIPE THIS STOPS. The web caches the server's `student_signals` in the browser on every
profile load, and the sign-in sync sends that cache back up. A profile with no quiz yet is `{}`,
and `{}` is truthy in JavaScript, so a browser that signed in BEFORE the quiz cached `"{}"`. When
a quiz was then saved to the server while that browser still held `"{}"` (for example a quiz taken
on another device), the next sign-in on that browser sent `student_signals: {}` and the server
stored it. (Corrected by TD-706, 7 Dec 2026: this text used to say the STPM quiz saved its answers
to the server and cached them under its own key. It did not save: its page sent no sign-in token,
and 0 profiles held STPM-shaped signals on 7 Dec. Since TD-706 it does save, and on submit it
clears the main-quiz browser key so a stale copy cannot be sent back over it.)
The scholarship completeness gate reads `bool(profile.student_signals)`, so a submitted case
(case 513) read "quiz not done" and Approve could no longer send it to QC.

The rule lives here, read by `ProfileUpdateSerializer.validate_student_signals`, which is the one
door for both `PUT /profile/` and `POST /profile/sync/`. The quiz endpoints save through
`views.quiz._persist_quiz_signals`, which stores a set only when `has_answers` says it holds an
answer, so a quiz that yields no signals never overwrites a saved set, and a deliberate retake
(which always carries answers) still replaces the old one.
"""


def has_answers(signals):
    """True when ``signals`` holds at least one answered signal: `{}`, `None`, or a set whose every
    category is empty is NO answers (the quiz engines build every category, then fill some)."""
    return isinstance(signals, dict) and any(bool(v) for v in signals.values())


def keep_saved(saved, incoming):
    """What to store for ``incoming``: the ``saved`` set when ``incoming`` carries no answers and
    anything is saved, otherwise ``incoming``. A set WITH answers always wins (a retake, another
    device's newer quiz), so only an empty write over a saved one is refused, silently.

    ⚠ "ANYTHING IS SAVED" IS `bool(saved)`, NOT `has_answers(saved)` (review round 1). The
    completeness gate reads `bool(profile.student_signals)` as "quiz done", so a saved set of
    all-empty categories is a DONE quiz there; protecting it only when it had answers would let an
    incoming `{}` flip that gate back."""
    if not has_answers(incoming) and saved:
        return saved
    return incoming
