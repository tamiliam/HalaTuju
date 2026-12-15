"""UTM's private wing written as ONE word, "UTMSPACE", on an offer's READ INSTITUTION field (TD-1089).

UTMSPACE is the fee-paying arm of the public university UTM, so its offer is an IPTS offer ("Rule not met").
The TWO-word form "UTM SPACE" folds to the lone word SPACE and stays where it always was, untouched:
`results_doc._private_arm_offer` on the page and `offer_private.names_private_body` on the read fields.

The one word is also the wing's web and e-mail domain, a campus in a UTM campus list, a building in an address,
a phone line, a copy line, a footer and the place of a preparatory course, all on PUBLIC UTM letters. A wrong
"private" blocks an honest student, so the lead's rule (review round 2, 16 Dec 2026) is narrow: the one word marks
a letter private ONLY as the read institution (`institution_names_wing`, read by `offer_private.names_private_body`).
Nothing on the page, and no issuer or programme field, reads it: those answer exactly as before. Web and e-mail
addresses in the field are masked first. Pure.
"""
import re

# ── Addresses ─────────────────────────────────────────────────────────────────────────────
_TOP = r'(?:edu|com|org|net|gov)'
_ADDRESSES = (
    # The wing's own domain, however OCR spaces or breaks it ("utmspace . edu . my", "utmspace edu my").
    re.compile(rf'\butm\s*space(?:\s*\.\s*{_TOP}\b(?:\s*\.\s*my\b)?|\s+{_TOP}\s+my\b|\.my\b)(?:/\S*)?', re.I),
    re.compile(r'(?:https?://|\bwww\.)\S+', re.I),
    re.compile(r'\S+@[\w-]+(?:\.[\w-]+)+', re.I),
    re.compile(r'@\S+'),                                                 # a handle or a cut e-mail
    re.compile(rf'\b(?:[\w-]+\.)+(?:{_TOP}|my)\b(?:/\S*)?', re.I),       # "space.edu.my", "facebook.com/utmspace"
)
#: A read institution is a short line. Two address patterns take time that grows with the square of the length
#: (review round 3, S1: 16 s for 'a.' * 20000), so only the first _CAP characters are read.
_CAP = 300


def without_addresses(text) -> str:
    """The raw text's first _CAP characters with every web and e-mail address taken out."""
    text = str(text or '')[:_CAP]
    for address in _ADDRESSES:
        text = address.sub(' ', text)
    return text


def institution_names_wing(institution) -> bool:
    """The read INSTITUTION names the wing in one word (an address in it says nothing)."""
    from .results_doc import _norm_fold_upper_alnum
    return ' UTMSPACE ' in f' {_norm_fold_upper_alnum(without_addresses(institution))} '
