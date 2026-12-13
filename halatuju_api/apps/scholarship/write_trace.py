"""Data Safety S4 (F17, 11 Dec 2026): a wiped field can be traced to its writer.

Before this, a profile or details write left no trace, so case 458's blank mother's job could not be
tied to a save. Now every write that changes something leaves ONE ``record_written`` row on the
student's file (`student_activity`, staff-only), naming the FIELDS that changed, the DOOR that wrote
them and the SOURCE of the call. NEVER a value: field names only, so the row holds no personal data.

* door: ``profile_put`` (PUT /profile/), ``profile_sync`` (POST /profile/sync/) or ``details`` (the
  story / details save and the application PATCH, one writer).
* source: ``page`` (a deliberate save), ``signin`` (the sign-in resend) or ``unmarked`` (an old cached
  web bundle).
* field names: an application column as is; ``profile.<column>``; ``funding_need.<column>``.

Use: take a `Trace`, ``watch`` the objects the save will write BEFORE it writes, then ``flush``
AFTER. One snapshot per object (in memory, no query), one comparison, and ONE row per save, never one
per field; a save that changed nothing writes nothing. The row goes on the student's latest
application: a profile with no application yet has no file to write on, so it gets no row (nothing is
lost that a file could have held).

A failed log write never fails the student's save (it is already stored): it is logged and dropped.
The SETUP is guarded the same way: if ``for_profile`` or ``watch`` raises (a lookup query, a deepcopy),
the exception class is logged and the trace goes inert (``_dead``): later calls do nothing and
``flush`` returns None, so the save before or after it still runs whole.
"""
import logging
from copy import deepcopy

from django.db import transaction

from . import activity
from .models.activity import EVENT_RECORD_WRITTEN

logger = logging.getLogger(__name__)

DOOR_PROFILE_PUT, DOOR_PROFILE_SYNC, DOOR_DETAILS = 'profile_put', 'profile_sync', 'details'
SOURCE_PAGE, SOURCE_SIGNIN, SOURCE_UNMARKED = 'page', 'signin', 'unmarked'

#: Columns that move on every save or are the row's own key: never a change worth naming.
_HOUSEKEEPING = frozenset({'id', 'created_at', 'updated_at', 'supabase_user_id'})
#: A cap so one row stays small (a whole-profile write names a few dozen at most).
_MAX_FIELDS = 80


def all_columns(obj):
    """Every stored column of ``obj`` that can carry an answer (a profile write may touch derived
    columns the serializer never named, so the whole row is watched)."""
    return [f.attname for f in obj._meta.concrete_fields if f.attname not in _HOUSEKEEPING]


def _empty_as_none(value):
    """Empty values (None, blank text, empty list or dict) all count as 'nothing there'."""
    return None if value in (None, '', [], {}) else value


def latest_application(profile):
    """The student's newest application, or None: the file the row is written on."""
    if profile is None:
        return None
    return profile.scholarship_applications.order_by('-id').first()


class Trace:
    """Snapshot before, compare after, write at most one row. See the module note."""

    def __init__(self, application, door, source, actor_email=''):
        self.application = application
        self.door, self.source, self.actor_email = door, source, actor_email
        self._watched = []      # (prefix, names, before, getter)
        self._dead = False      # set when the setup failed: the trace then does nothing

    def watch(self, obj, names=None, prefix='', getter=None):
        """Remember ``names`` of ``obj`` (all its columns when None) as they are now. ``obj`` may be
        None (a row that does not exist yet); then ``getter`` fetches it again at ``flush``."""
        if self._dead:
            return self
        try:
            if names is None:
                names = all_columns(obj)
            # A row that does not exist yet is compared against empty values, so a first save names
            # only the keys that really received a value.
            before = {n: deepcopy(getattr(obj, n, None)) if obj is not None else None for n in names}
            self._watched.append((prefix, list(names), before, getter or (lambda: obj)))
        except Exception as exc:     # a failing snapshot must never fail the save
            logger.warning('record_written trace setup failed: %s', type(exc).__name__)
            self._dead = True
        return self

    def changed(self):
        """Sorted field names whose value differs from the snapshot."""
        out = set()
        for prefix, names, before, getter in self._watched:
            now = getter()
            for n in names:
                if _empty_as_none(getattr(now, n, None)) != _empty_as_none(before[n]):
                    out.add(prefix + n)
        return sorted(out)

    def flush(self):
        """Write the one row (or none). Returns the row, or None."""
        if self.application is None or self._dead:
            return None
        try:
            fields = self.changed()
            if not fields:
                return None
            shown = fields[:_MAX_FIELDS]
            body = f'Saved via {self.door} ({self.source}): {", ".join(shown)}'
            with transaction.atomic():
                return activity.log_event(
                    self.application, EVENT_RECORD_WRITTEN, actor_email=self.actor_email, internal=True,
                    body=body, meta={'fields': shown, 'door': self.door, 'source': self.source})
        except Exception as exc:     # the save is stored; a trace failure must not undo it
            logger.warning('record_written trace failed: %s', type(exc).__name__)
            return None


def for_profile(profile, door, source, actor_email=''):
    """A `Trace` on the student's latest application with the whole profile already watched."""
    try:
        trace = Trace(latest_application(profile), door, source, actor_email)
    except Exception as exc:     # the lookup query failed: an inert trace, the save goes on
        logger.warning('record_written trace setup failed: %s', type(exc).__name__)
        trace = Trace(None, door, source, actor_email)
        trace._dead = True
        return trace
    if trace.application is not None:
        trace.watch(profile, prefix='profile.')
    return trace


def log_backfill(application, door, changes):
    """F11: one ``record_written`` row for a command that rewrote columns with ``.update()``.
    ``changes`` is ``{column: (old, new)}``; the figures are scores, never personal identifiers, and
    are stored as text. Returns the row, or None when there is no application to write on."""
    if application is None or not changes:
        return None
    fields = sorted(changes)
    meta = {'fields': fields, 'door': door, 'source': 'backfill',
            'changes': {k: {'old': None if o is None else str(o), 'new': None if n is None else str(n)}
                        for k, (o, n) in changes.items()}}
    body = f'Saved via {door} (backfill): {", ".join(fields)}'
    return activity.log_event(application, EVENT_RECORD_WRITTEN, internal=True, body=body, meta=meta)
