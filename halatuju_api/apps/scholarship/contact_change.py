"""Data Safety S3 (F5): a contact email or phone counts as CHANGED only when its normalised value
changes, so the same address or number sent again keeps its "verified" flag.

Both doors that reset the flags ask here: `PUT /profile/` (`apps/courses/views/profile.py`, through
`public.contact_change`) and the apply write-back (`services/profile_sync.write_back_to_profile`).
They used to compare the raw strings, so ``Ali@Mail.com `` after ``ali@mail.com``, or
``012-345 6789`` after ``0123456789``, read as a new value and the student lost the verified badge
for the address she had already proved.

* Email: trimmed and lower-cased.
* Phone: `whatsapp.normalise_msisdn` (E.164, the shape verification sends to). A value it cannot
  read falls back to its digits, so two unreadable spellings of the same digits still match and any
  other difference still resets.
"""
from .text import digits_only
from .whatsapp import normalise_msisdn


def _email_key(value):
    return (value or '').strip().lower()


def _phone_key(value):
    return normalise_msisdn(value) or digits_only(value or '')


def email_changed(old, new):
    """True when ``new`` is a different email address from ``old`` (not merely spelt differently)."""
    return _email_key(old) != _email_key(new)


def phone_changed(old, new):
    """True when ``new`` is a different phone number from ``old`` (not merely formatted differently)."""
    return _phone_key(old) != _phone_key(new)
