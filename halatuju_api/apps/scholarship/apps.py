"""B40 Assistance Programme app configuration."""
from django.apps import AppConfig


class ScholarshipConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.scholarship'
    verbose_name = 'B40 Assistance Programme'

    def ready(self):
        # D1 (third results route S4): `results_held` asks this app whether a live document is
        # recognised as STPM results. Registered, not imported there - the courses app imports
        # nothing from scholarship at module level (the app boundary, `test_code_standards`).
        from apps.courses import public
        from .wrong_slip import stpm_results_on_file
        public.register_stpm_document_witness(stpm_results_on_file)
        # Common profile S2: deleting a staff profile row (a deleted account cascades to it) deletes
        # its photo from the bucket after the commit (`staff_photo.on_profile_deleted`).
        from django.db.models.signals import post_delete
        from .models import StaffProfile
        from .staff_photo import on_profile_deleted
        post_delete.connect(on_profile_deleted, sender=StaffProfile,
                            dispatch_uid='staff_photo_on_profile_deleted')
        # Common profile S3: the courses app records its staff actions (first sign-in, a referral
        # partner's profile save) through `staff_activity_hook` — registered here, not imported
        # there, for the same app-boundary reason as the witness above.
        from .staff_activity import record
        public.staff_activity_hook.RECORDER = record
        # M3a review (2026-11-14): the Django admin screen (`apps/courses/admin.py`) audits a role change
        # through the editor's own writer, registered here for the same app-boundary reason.
        from .staff_permissions_admin import record_role_reset
        public.staff_activity_hook.PERMISSION_RECORDER = record_role_reset
        # S6a/S6b merge (2026-12-07): the Django admin screen writes a first
        # sign-in through `invitations.arrive`, registered here for the same app-boundary reason.
        from .invitations import arrive
        public.staff_activity_hook.ARRIVER = arrive
        # TD-584: the courses management commands meter their Gemini calls through this hook.
        from .usage_hook import record_gemini
        public.gemini_usage_hook.RECORDER = record_gemini
        # Family list P2, review round 2 (fix 3): production does not start while the go-live date
        # is still the placeholder (docs/deployment.md, "Family list go-live", step 0).
        from .family_asks import refuse_placeholder_in_production
        refuse_placeholder_in_production()
