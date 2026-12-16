"""TD-1083: a figure read off a document is stored as text, but a re-read, a hand fix or an older
parser can leave a plain number (``1800`` or ``3.45``) in the same field. Code that turned the stored
value into a check called ``.strip()`` on it, and a number has no ``.strip()``, so the whole case
page crashed. ``figure_text`` gives the text the check shows for either form.

Dependency-free on purpose: the income engine, the academic engine and anything else may import it.
"""
import math


def figure_text(value):
    """The stored figure as trimmed text. Text is trimmed. A finite, non-zero int or float that is
    not a bool becomes ``str(value)``. Anything else (None, 0, a bool, NaN, a list) becomes ''.
    This keeps the old ``(value or '').strip()`` answer for every input that did not crash."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return ''
    if not value or (isinstance(value, float) and not math.isfinite(value)):
        return ''
    return str(value)


def stored_text(value):
    """TD-1285: a stored WORD (a name, an IC or certificate number, an address, a status, an issuer,
    a kind) as trimmed text. Only text counts: anything else, a number included, is '' (not read).
    Never ``str(value)``: an IC number stored as a number has lost its leading zero
    (012345678901 became 12345678901), so its text would be a different IC, and a name is never a
    number. Keeps the old ``(value or '').strip()`` answer for every input that did not crash."""
    return value.strip() if isinstance(value, str) else ''
