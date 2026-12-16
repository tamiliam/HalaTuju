"""
Django Admin configuration for courses app.
"""
import re
from datetime import date

from django import forms
from django.contrib import admin
from django.utils import timezone

from . import student_delete_guard
from .models import (
    FieldTaxonomy,
    Course, CourseRequirement, CourseTag,
    Institution, CourseInstitution,
    StudentProfile, SavedCourse,
    PartnerOrganisation, PartnerAdmin
)


@admin.register(FieldTaxonomy)
class FieldTaxonomyAdmin(admin.ModelAdmin):
    list_display = ['key', 'name_ms', 'name_en', 'parent_key', 'image_slug', 'sort_order']
    list_filter = ['parent_key']
    search_fields = ['key', 'name_en', 'name_ms', 'name_ta']
    ordering = ['sort_order']


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ['course_id', 'course', 'level', 'field', 'field_key']
    list_filter = ['level', 'field_key', 'wbl']
    search_fields = ['course_id', 'course', 'department', 'field']
    ordering = ['course_id']


@admin.register(CourseRequirement)
class CourseRequirementAdmin(admin.ModelAdmin):
    list_display = [
        'course', 'source_type', 'min_credits', 'merit_cutoff',
        'req_malaysian', 'pass_bm', 'credit_math'
    ]
    list_filter = ['source_type', 'req_malaysian', 'no_colorblind']
    search_fields = ['course__course_id', 'course__course']


@admin.register(CourseTag)
class CourseTagAdmin(admin.ModelAdmin):
    list_display = [
        'course', 'work_modality', 'people_interaction',
        'cognitive_type', 'environment'
    ]
    list_filter = ['work_modality', 'environment', 'outcome']


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = [
        'institution_id', 'institution_name', 'acronym',
        'type', 'state'
    ]
    list_filter = ['type', 'category', 'state']
    search_fields = ['institution_id', 'institution_name', 'acronym']
    ordering = ['state', 'institution_name']


@admin.register(CourseInstitution)
class CourseInstitutionAdmin(admin.ModelAdmin):
    list_display = ['course', 'institution']
    list_filter = ['institution__state', 'institution__type']
    search_fields = ['course__course_id', 'institution__institution_name']


#: An IC as staff may type it: twelve digits, with or without the two dashes. ASCII digits only:
#: `\d` would also take full-width and Arabic-Indic digits, and save them as the IC (batch 32).
_ADMIN_IC_SHAPE = re.compile(r'^([0-9]{6})-?([0-9]{2})-?([0-9]{4})$')


def _read_in_1900s(yymmdd):
    """The birth date in these six digits read in the 1900s, or None when there is no such day."""
    try:
        return date(1900 + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))
    except ValueError:
        return None


class StudentProfileAdminForm(forms.ModelForm):
    """TD-1101: a staff edit of the IC number must be a well-formed IC (ASCII digits) with a real
    birth date that is not after today.

    Staff must never lose the ability to save a valid IC, so this is NOT the student's own check
    (`profile_claim.validate_nric`): the student age window in `ic_age.py` is not applied (a
    student who has turned 26 keeps a valid number). A number typed without dashes is saved in
    the stored form, YYMMDD-PB-NNNN, the form `validate_nric` asks of the student side. An
    unchanged value is not checked again (so an old odd value, or an already blank one, still
    lets staff save the other fields); a number may not be changed to blank here."""

    class Meta:
        model = StudentProfile
        fields = '__all__'

    def clean_nric(self):
        from .ic_age import birth_date
        typed = (self.cleaned_data.get('nric') or '').strip()
        before = (self.instance.nric or '') if self.instance.pk else ''
        if typed == before:
            return before
        if not typed:
            raise forms.ValidationError('An IC number cannot be cleared here')
        shape = _ADMIN_IC_SHAPE.match(typed)
        if not shape:
            raise forms.ValidationError('Invalid NRIC format')
        nric = '-'.join(shape.groups())
        if nric == before:
            return nric
        today = timezone.localdate()
        born = birth_date(shape.group(1), today)
        if born is None:
            raise forms.ValidationError('Invalid NRIC: date portion is not valid')
        # `birth_date` reads the 2000s once that year has started, so late in a year a date still
        # to come in it (31 Dec typed on 16 Dec 2026) reads as a birth date in the future. That
        # holder was born in the 1900s (31 Dec 1926, batch 33): read the same digits there, and
        # refuse only when that reading is no real day or is in the future too.
        if born > today:
            born = _read_in_1900s(shape.group(1))
            if born is None or born > today:
                raise forms.ValidationError('Invalid NRIC: birth date is in the future')
        return nric


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    form = StudentProfileAdminForm
    list_display = ['supabase_user_id', 'gender', 'nationality', 'created_at']
    list_filter = ['gender', 'nationality']
    readonly_fields = ['created_at', 'updated_at']
    # Bumi coverage Sprint B: the Bumiputera answer is course-guide only — staff never see it.
    exclude = ['bumiputera']

    def get_deleted_objects(self, objs, request):
        """Data Safety S3 review round 1 (finding 3): a protected student (`student_delete_guard`)
        is listed as PROTECTED, so the delete page and the bulk action both refuse it (the model's
        own guard stops every other path)."""
        deleted, counts, perms_needed, protected = super().get_deleted_objects(objs, request)
        refused = [f'{obj}: {refusal["error"]}' for obj in objs
                   for refusal in [student_delete_guard.delete_refusal(obj)] if refusal]
        return deleted, counts, perms_needed, list(protected) + refused


@admin.register(SavedCourse)
class SavedCourseAdmin(admin.ModelAdmin):
    list_display = ['student', 'course', 'saved_at']
    list_filter = ['saved_at']


@admin.register(PartnerOrganisation)
class PartnerOrganisationAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'is_active', 'created_at']
    list_filter = ['is_active']


@admin.register(PartnerAdmin)
class PartnerAdminAdmin(admin.ModelAdmin):
    list_display = ['name', 'email', 'org', 'role', 'created_at']
    list_filter = ['role', 'org']
    search_fields = ['name', 'email']
    # Request #39: read-only here until Sprint 4's editor, which enforces the rules (lead tier,
    # qc => see_all, open cases, history). A hand edit here would bypass every one of them.
    readonly_fields = ['permissions']

    def save_model(self, request, obj, form, change):
        """M3a review (2026-11-14): `role` stays editable here, so a save that CHANGES it also sets
        `permissions` to the new role's preset and writes one `staff_permission_changes` row (kind 'role_change', as
        `staff_lifecycle.change_role`). Since M3a an organisation admin STORES its keys; without the reset
        they would carry over to the new role. S6a: the keys are always written as a list (`_stored_preset`):
        a team role gets its preset, a promoted organisation admin `ORG_ADMIN_FULL`, a create its role's
        preset too, a bare account `[]`.

        S6b (owner, 6 Dec: Invite > Sign-in > Membership > Role): the membership moves by EXPLICIT join /
        leave, never `sync` (D1 only), in the same transaction (`_membership_follows`):
          - a role change by a MEMBER (signed in, not archived) leaves the old role and joins the new one
            (`switch_label`, as `change_role`); a not-yet-member joins nothing (they join at sign-in);
          - a first-seen stamp written here (on a new or never-signed-in, unarchived row) IS a first sign-in
            (owner Q3): it goes through `invitations.arrive`, exactly as `AdminRoleView` does
            (stamp, accept, join the intended role) — all or nothing;
          - an archive here closes every open row (as `staff_archive`); a first-seen stamp cleared here
            closes them too (a never-signed-in person holds no role);
          - an un-archive here joins nothing (as Restore): an org admin Adds them back.
        A delete here is refused by the membership's PROTECT (S6a review F4, TD in
        `docs/technical-debt.md`): the erase path is the Team page, never this screen."""
        from django.db import transaction
        with transaction.atomic():
            old = PartnerAdmin.objects.select_for_update().get(pk=obj.pk) if change else None
            stamp = None
            if (obj.first_seen_at is not None and obj.archived_at is None
                    and (old is None or old.first_seen_at is None)):
                stamp, obj.first_seen_at = obj.first_seen_at, None   # Q3: `arrive` writes it below
            if change and 'role' in form.changed_data:
                from types import SimpleNamespace
                from . import staff_activity_hook
                obj.permissions = _stored_preset(obj.role)
                super().save_model(request, obj, form, change)
                user = request.user
                by = SimpleNamespace(email=getattr(user, 'email', '') or getattr(user, 'username', ''),
                                     is_super=False, role='django_admin')
                staff_activity_hook.record_role_reset(old, obj, by=by)
            else:
                if not change and obj.permissions is None:
                    obj.permissions = _stored_preset(obj.role)   # S6a re-review: a create stores a list too
                super().save_model(request, obj, form, change)
            _membership_follows(old, obj, role_changed=change and 'role' in form.changed_data)
            if stamp is not None:
                from . import staff_activity_hook
                staff_activity_hook.arrive(obj, now=stamp)   # `invitations.arrive`, registered (app boundary)


def _member(row):
    """Signed in and not archived: a team MEMBER (S6b; revoke never ends membership, R3)."""
    return row is not None and row.first_seen_at is not None and row.archived_at is None


def _membership_follows(old, obj, *, role_changed):
    """S6b: the Django admin's save moves the stored membership by explicit join / leave (no staff actor),
    never `sync`. See `PartnerAdminAdmin.save_model`. A first sign-in here is `arrive`'s, not this."""
    from . import staff_membership, staff_tables
    if _member(old) and not _member(obj):
        staff_membership.close_all(obj, None)   # archived, or the first-seen stamp cleared
    elif role_changed and _member(old) and obj.role == staff_tables.BARE_ROLE:
        # Back to a bare account: no role at all, mentoring included (`mentors_now` reads no label now).
        staff_membership.close_all(obj, None)
        from .views_admin import staff_mentor_leaves
        staff_mentor_leaves(obj, by='')
    elif role_changed and _member(old):
        staff_membership.switch_label(obj, old.role, obj.role)   # leave the old role, join the new one


def _stored_preset(role):
    """The explicit list a row of ``role`` stores (S6a: never NULL for a team or lead role; S6b: a bare
    account `[]`, as `staff_tables.invite_account` writes it)."""
    from . import staff_permissions as sp
    from . import staff_tables
    if role == sp.LEAD_ROLE:
        return staff_tables.invite_permissions(role)
    if role == staff_tables.BARE_ROLE:
        return []
    return list(sp.preset_for(role)) if role in sp.TEAM_ROLES else None
