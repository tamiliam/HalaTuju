"""The Action Centre resolution item serializer. Moved out of documents.py by TD-1054 (which added
``counted``) so that file stays under the 600-line standard; nothing else changed."""

from rest_framework import serializers
from ..models import ResolutionItem


class ResolutionItemSerializer(serializers.ModelSerializer):
    """A resolution ticket (S3). Read-only to the client; the `code` resolves to
    `admin.scholarship.verdict.item.<code>` copy on the frontend (officer items
    carry their own `prompt`)."""
    vircle_expected = serializers.SerializerMethodField()
    decline_reasons = serializers.SerializerMethodField()
    decline_list = serializers.SerializerMethodField()
    weight = serializers.SerializerMethodField()
    numbers_changed = serializers.SerializerMethodField()
    counted = serializers.SerializerMethodField()
    # #74: when the STUDENT answered (an upload, a typed answer or a confirm, "I don't have this"); None for a
    # system or admin resolve and for an open (or re-opened) item. `created_at` is when it was asked.
    answered_at = serializers.SerializerMethodField()

    class Meta:
        model = ResolutionItem
        fields = [
            'id', 'fact', 'code', 'params', 'prompt', 'kind', 'doc_type',
            'status', 'source', 'resolution_text', 'created_at', 'resolved_at', 'answered_at',
            'vircle_expected', 'decline_reasons', 'decline_list', 'weight', 'numbers_changed',
            'counted',
        ]
        read_only_fields = fields

    def get_answered_at(self, obj):
        if obj.resolved_by != 'student' or obj.resolved_at is None:
            return None
        return serializers.DateTimeField().to_representation(obj.resolved_at)

    def get_weight(self, obj):
        """Income S2: 'important' or 'useful' (the owner-approved tier table). The student's Action
        Centre sorts, groups and counts by it; the reviewer's Outstanding panel tags Useful items.
        Tone, order and fold only: nothing on the server reads it (ask_tiers.py)."""
        from ..ask_tiers import weight_for
        return weight_for(obj)

    def get_numbers_changed(self, obj):
        """A student-confirmed ``household_size_confirm`` whose numbers are no longer today's (the
        cockpit gives it no tick): the officer's answered list shows a grey note on it. False else."""
        if (obj.code != 'household_size_confirm' or obj.status != 'resolved'
                or obj.resolved_by != 'student'):
            return False
        from ..check2_confirms import household_size_confirmed_now
        return not household_size_confirmed_now(obj.application, item=obj)

    def get_counted(self, obj):
        """TD-1054 / TD-1310: on a ``household_size_confirm`` or ``household_roster_undercount`` ask, who the N it shows are, by role only
        (``[{'who', 'n'}]``); None on any other ask or when the list would not add up to N. Display
        only. Reads the family fields of ``obj.application``, which a list from
        ``app.resolution_items`` already holds: no extra query."""
        from ..household_counted import counted_for_ask
        return counted_for_ask(obj)

    def get_decline_reasons(self, obj):
        """H7 + income S1b: the reason keys a Check 2 document ask accepts for "I don't have this"; []
        when it cannot be declined (a post-award task, a non-document ask, one the student cannot see)."""
        from ..optional_asks import reasons_for
        return reasons_for(obj)

    def get_decline_list(self, obj):
        """Income S1b: which reason list those keys belong to (a document type, or 'general'); the
        front end's label key. None when the ask cannot be declined."""
        from ..optional_asks import is_declinable, list_for
        return list_for(obj) if is_declinable(obj) else None

    def get_vircle_expected(self, obj):
        """Vircle setup task only: the account type Vircle's own birth-year rule expects —
        'principal' (born 2008 or earlier) or 'child'. SERVED, not derived in the browser,
        because the rule lives in vircle.can_register (owner-confirmed against Vircle's
        1-January counting: born 31/12/2008 is 18, born 1/1/2009 is not). None elsewhere."""
        from ..resolution import VIRCLE_CODE
        if obj.code != VIRCLE_CODE:
            return None
        from ..vircle import can_register
        return 'principal' if can_register(obj.application) else 'child'
