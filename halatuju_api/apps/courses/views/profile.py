"""The student profile: read, update and the login-time sync."""
from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from halatuju.middleware.supabase_auth import SupabaseIsAuthenticated
from ..bumiputera import foreign_never_bumi, nationality_payload
from .. import blank_guard, profile_sync_rule, results_switch
from ..exam_questions import results_held, third_route_payload
from ..models import StudentProfile
from ..serializers import ProfileUpdateSerializer
from ..stpm_pngk import stpm_cgpa_payload


def _scholarship_public():
    """`apps.scholarship.public`, F2's door, for this file's IC state and the #67 scope 3 name
    lock (`identity.latest_live_ic`, `name_locked`, `name_card_takeable`, `name_change_allowed`,
    `student_name_to_store`).
    One lazy import statement for every use: the app-boundary standard counts each `courses -> scholarship` statement, and a lazy
    one never runs at app-load."""
    from apps.scholarship import public as scholarship_public
    return scholarship_public


def _save_and_note(serializer, overrides):
    """Save the profile, then the reviewer's note on an unlocked profile-side clear of held results
    (Data Safety S3 review round 1, finding 5: on any scored, not-yet-Submitted application, through
    the scholarship door). Review round 2 (item 6): ONE transaction, so the clear never lands without
    its note; the door locks each application row for its notes' read-modify-write."""
    with transaction.atomic():
        profile = serializer.save(**overrides)
        note = getattr(serializer, 'results_switch_note', None)
        if note:
            _scholarship_public().note_profile_switch(profile, **note)
    return profile


def _family_list_errors(profile, validated, open_app=None):
    """Family list P1, the application door's rules read against the stored profile
    (`family.family_save_errors`): the moved-out count may not pass the finished count; on a save
    from the new web only, a family member ADDED now needs a valid name (an old web's save passes as
    before); a copy to `open_app` may not empty its filled list after submit (P2). Returns the 400
    errors, or {} after marking a save that carries "finished" as version 2
    (a null "finished" clears moved out) and trimming each member name (`tidy_member_names`)."""
    family = _scholarship_public()
    errors = family.family_save_errors(validated, profile, open_app)
    if not errors:
        family.apply_split_marker(validated)
        if 'other_family_members' in validated:
            validated['other_family_members'] = family.tidy_member_names(
                validated['other_family_members'])
    return errors


#: Data Safety S2 (F5): the `PUT /profile/` fields a blank may never overwrite once answered. The
#: school and pre-U place keep their own guard (`results_switch.keep_stored_on_blank`, the same rule).
_PUT_GUARDED = (
    'name', 'gender', 'nationality', 'preferred_state', 'preferred_call_language', 'address',
    'postal_code', 'city', 'contact_email', 'contact_phone', 'household_income', 'household_size',
    'angka_giliran',
)
#: D2: the optional profile answers a save may clear, and only by naming them in ``clear_fields``.
_PUT_CLEARABLE = frozenset({'contact_email', 'angka_giliran'})


def _drop_blank_overwrites(profile, data, raw):
    """Data Safety S2 (F5, F16): drop from the PUT's validated ``data`` every blank that would
    overwrite a saved answer (`blank_guard`), unless the field is optional and named in the explicit
    clear flag (read from the ``raw`` payload). A parent's "other job" text clears when that parent's
    job is no longer 'other'; a new pathway makes its old dependants clearable on the profile, and
    they clear only when the save names them too (review round 2; the copy to an application keeps
    its offer guards). Used by PUT and by every sync source. Returns the clear names the roster /
    pathway copies honour."""
    family = _scholarship_public()
    derived = blank_guard.pathway_clears(profile, data)     # profile only: the offer guards stand
    clear = blank_guard.requested_clears(raw) | blank_guard.occupation_other_clears(profile, data)
    blank_guard.drop_blank_overwrites(
        profile, data, _PUT_GUARDED + family.GUARDED_ROSTER_FIELDS + family.PROFILE_PATHWAY_FIELDS,
        _PUT_CLEARABLE | family.ROSTER_CLEARABLE | family.PATHWAY_CLEARABLE | derived, clear)
    return clear


class ProfileView(APIView):
    """
    GET/PUT /api/v1/profile/

    Requires authentication.
    """
    permission_classes = [SupabaseIsAuthenticated]

    def get(self, request):
        profile, created = StudentProfile.objects.get_or_create(
            supabase_user_id=request.user_id
        )

        # Email comes from Supabase Auth JWT, not the profile model
        email = getattr(request, 'supabase_user', {}).get('email', '')

        contact_email, contact_email_verified = self._contact_email_state(profile, email)
        merit_score = self._merit_score(profile)
        application_open = self._application_open(profile)
        identity_verified, nric_locked, ic_flags, ic_card_nric, ic_card_name = self._identity_state(profile)
        name_locked = self._name_locked(profile)
        name_card_takeable = self._name_card_takeable(profile)

        return Response(self._payload(
            profile, email, contact_email, contact_email_verified, merit_score, application_open,
            identity_verified, nric_locked, ic_flags, ic_card_nric, ic_card_name, name_locked,
            name_card_takeable,
        ))

    @staticmethod
    def _contact_email_state(profile, email):
        """The contact email and whether it counts as verified."""
        # Contact email auto-defaults to the auth email when blank — the auth
        # email is already verified (Google/Supabase). It is ALSO considered verified
        # when the student's saved contact email IS that same Google identity (the
        # common case — they logged in with the address they want contacted on), so
        # it no longer shows a false "Not verified". An explicitly DIFFERENT contact
        # email still needs the verify-email flow.
        contact_email = profile.contact_email or email
        contact_email_verified = bool(
            profile.contact_email_verified
            or (email and contact_email.strip().lower() == email.strip().lower())
        )
        return contact_email, contact_email_verified

    @staticmethod
    def _merit_score(profile):
        """SPM academic merit, computed from the stored grades; None if there are none or it fails."""
        # Shown on the /profile Application Tracking card; tapping it routes to the grades editor.
        merit_score = None
        if profile.grades:
            try:
                from ..eligibility_service import compute_student_merit
                merit_score = round(compute_student_merit({
                    'grades': profile.grades,
                    'coq_score': profile.coq_score if profile.coq_score is not None else 5.0,
                    'stream_subjects': profile.stream_subjects,
                }), 1)
            except Exception:
                merit_score = None
        return merit_score

    @staticmethod
    def _application_open(profile):
        """Is the student's latest B40 application still OPEN (undecided)?"""
        # Tells the FE whether the family/pathway link is live (a small note). Pathway itself now
        # lives on the profile (the durable home), so it's read from the profile columns.
        application_open = False
        try:
            # Read through the reverse relation rather than importing the model: one fewer
            # `courses -> scholarship` edge for an identical queryset (app-boundary standard).
            from apps.scholarship import public as scholarship_public
            DECIDED_STATUSES = scholarship_public.DECIDED_STATUSES
            latest_app = profile.scholarship_applications.order_by('-id').first()
            if latest_app is not None:
                application_open = latest_app.status not in DECIDED_STATUSES
        except Exception:
            application_open = False
        return application_open

    @staticmethod
    def _identity_state(profile):
        """(identity_verified, nric_locked, ic_flags, ic_card_nric, ic_card_name) for the badges."""
        # Identity verified — drives the Name + IC "Verified" badges on /profile. True when
        # the student's uploaded MyKad SCAN confirms both name and IC No against the profile
        # (the "verified with an IC" sense), OR an admin has locked the NRIC at verify-&-accept.
        # The IC lock, and what the card disagrees with (2026-07-29).
        #
        # `nric_locked` is the STORED lock and the only thing the padlock may key on. The
        # separate `identity_verified` below is a DISPLAY badge and deliberately broader — it
        # also greens for a card that matches but has not (yet) locked, e.g. one that was never
        # scored for genuineness. **These are not interchangeable.** Wiring the padlock to the
        # badge would lock students the moment they upload a matching card, with no genuineness
        # check and no admin — and worse, it would UNLOCK again if they deleted the document,
        # because the badge is derived on every read and the lock is not.
        #
        # `ic_flags` is what makes a wrong number fixable at all: until now a student whose
        # typed IC disagreed with their card was told nothing here, and found out only when
        # consent refused them. Codes, not sentences — the screen owns the wording, and must
        # not assert which side is wrong (our OCR mangles names too; see #27 and #118).
        identity_verified = bool(profile.nric_verified)
        # TD-377: an IC held by a "Born in" rule is locked to her too (see `profile_claim`).
        from .. import profile_claim
        nric_locked = (bool(profile.nric_verified)
                       or profile_claim.ic_held_by_birth_state_rule(profile))
        ic_flags, ic_card_nric, ic_card_name = [], '', ''
        try:
            identity_rules = _scholarship_public().identity
            # The student's own live card (one an officer asked for counts): a REPLACED card and a
            # household member's card decide nothing. The name lock reads the same card.
            ic = identity_rules.latest_live_ic(profile)
            if ic is not None and profile.name and profile.nric:
                cmp_ = identity_rules.compare(ic, profile)
                ic_flags = identity_rules.flags(cmp_)
                ic_card_nric, ic_card_name = cmp_['card_nric'], cmp_['card_name']
                if not identity_verified:
                    identity_verified = (cmp_['name'] == 'match' and cmp_['nric'] == 'match')
        except Exception:
            pass
        return identity_verified, nric_locked, ic_flags, ic_card_nric, ic_card_name

    @staticmethod
    def _name_locked(profile):
        """#67 scope 3 (D3): is the NAME held to the IC? The stored IC lock only — never the badge,
        and not the TD-377 "Born in" hold (that holds the number, not the name)."""
        return _scholarship_public().identity.name_locked(profile)

    @staticmethod
    def _name_card_takeable(profile):
        """#67 scope 3: may /profile offer "Use the name on my IC"? Only when the PUT would take it
        (`identity.name_card_takeable`, the server's own rule). A failure offers nothing."""
        try:
            return _scholarship_public().identity.name_card_takeable(profile)
        except Exception:
            return False

    @staticmethod
    def _payload(profile, email, contact_email, contact_email_verified, merit_score, application_open,
                 identity_verified, nric_locked, ic_flags, ic_card_nric, ic_card_name, name_locked=False,
                 name_card_takeable=False):
        """The profile response body (key order is part of the contract the pins freeze)."""
        from django.conf import settings
        return {
            'grades': profile.grades,
            'gender': profile.gender,
            **nationality_payload(profile),     # + the Bumiputera answer (Sprint B), hers only
            'colorblind': profile.colorblind,
            'disability': profile.disability,
            'student_signals': profile.student_signals,
            'preferred_state': profile.preferred_state,
            'preferred_call_language': profile.preferred_call_language,
            'referral_source': profile.referral_source,
            'guardians': profile.guardians,
            'name': profile.name,
            'school': profile.school,
            'nric': profile.nric,
            'nric_verified': profile.nric_verified,
            'identity_verified': identity_verified,
            # The padlock keys on THIS, never on identity_verified above.
            'nric_locked': nric_locked,
            # #67 scope 3: the name is held to the card once the IC lock is on (read-only + padlock).
            'name_locked': name_locked,
            'ic_flags': ic_flags,
            'ic_card_nric': ic_card_nric,
            'ic_card_name': ic_card_name,
            # #67 scope 3: the locked name may be set to the card's in one tap (the server agrees).
            'name_card_takeable': name_card_takeable,
            'angka_giliran': profile.angka_giliran,
            'address': profile.address,
            'postal_code': profile.postal_code,
            'city': profile.city,
            'email': email,
            'contact_email': contact_email,
            'contact_email_verified': contact_email_verified,
            'contact_phone': profile.contact_phone,
            'contact_phone_verified': profile.contact_phone_verified,
            # Whether the student phone-verify control is live (paused by default — see
            # settings.PHONE_VERIFY_ENABLED). The badge still shows for already-verified numbers.
            'phone_verify_enabled': getattr(settings, 'PHONE_VERIFY_ENABLED', False),
            'whatsapp_opt_in': profile.whatsapp_opt_in,
            # TD-061: canonical financial fields (replace legacy family_income/
            # siblings/phone). The /profile family card reads these.
            'household_income': profile.household_income,
            'household_size': profile.household_size,
            # Structured family roster (profile-level home; two-way synced with an open application)
            'father_name': profile.father_name,
            'father_occupation': profile.father_occupation,
            'father_occupation_other': profile.father_occupation_other,
            'mother_name': profile.mother_name,
            'mother_occupation': profile.mother_occupation,
            'mother_occupation_other': profile.mother_occupation_other,
            'other_family_members': profile.other_family_members,
            'siblings_in_school': profile.siblings_in_school,
            'siblings_in_tertiary': profile.siblings_in_tertiary,
            'siblings_finished_tertiary': profile.siblings_finished_tertiary,   # family list P1
            'siblings_finished_away': profile.siblings_finished_away,
            'family_roster_version': profile.family_roster_version,
            # Pathway / "Your Plans" (profile-level home; two-way synced with an open application)
            'pathway_certainty': profile.pathway_certainty,
            'chosen_pathway': profile.chosen_pathway,
            'pre_u_track': profile.pre_u_track,
            'pre_u_institution': profile.pre_u_institution,
            # Pre-U sprint: where pre-U was COMPLETED (not a pathway field), and whether the switch
            # to SPM is refused because an application rests on the held results (`results_switch`).
            'pre_u_studied_at': profile.pre_u_studied_at,
            'held_results_locked': results_switch.held_results_locked(profile),
            'held_results_cleared_at': profile.held_results_cleared_at,   # round 2: the switch's stamp
            'chosen_programme': profile.chosen_programme,
            'pathways_considered': profile.pathways_considered,
            'uncertainty_reasons': profile.uncertainty_reasons,
            'uncertainty_note': profile.uncertainty_note,
            # Application Tracking surfaces: merit (computed) + a back-compat `pathway` alias
            'merit_score': merit_score,
            'pathway': profile.chosen_pathway,
            'application_open': application_open,
            'exam_type': profile.exam_type,
            # TD-218 (2026-10-02): served at last — the web's results-held reader and its login
            # hydrate were written against this key, and it was never on the payload.
            'results_exam_type': profile.results_exam_type,
            'results_held': results_held(profile),       # TD-218 review F1: the ONE rule, served
            'stpm_grades': profile.stpm_grades,
            **stpm_cgpa_payload(profile),       # CGPA sprint C2: stpm_cgpa (from the grades) + _calculated
            'muet_band': profile.muet_band,
            'coq_score': profile.coq_score,
            'spm_prereq_grades': profile.spm_prereq_grades,
            'stream_subjects': profile.stream_subjects,
            'elective_subjects': profile.elective_subjects,
            'spm_elective_subjects': profile.spm_elective_subjects,     # TD-069
            'spm_stream': profile.spm_stream,
            **third_route_payload(profile),      # S2a: higher_*, completed list, overall_cgpa
        }

    def put(self, request):
        profile = StudentProfile.objects.get(
            supabase_user_id=request.user_id
        )

        serializer = ProfileUpdateSerializer(profile, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        # The open application the roster/pathway copy below writes to, read BEFORE anything is
        # saved: a copy that would empty its filled family list after submit refuses the whole PUT.
        open_app = self._open_application(profile, serializer.validated_data)
        # Data Safety S2 review round 2 (F10): complete BEFORE anything is saved, so the copy below
        # un-submits only a case this save took from complete to incomplete, never an old gap.
        was_complete = open_app is not None and _scholarship_public().is_complete_submission(open_app)
        family_errors = _family_list_errors(profile, serializer.validated_data, open_app)
        if family_errors:
            return Response(family_errors, status=status.HTTP_400_BAD_REQUEST)
        # Data Safety S2 (F5): after the family rule (an emptied list is still refused whole, with its
        # message), before anything is saved: a blank never overwrites a saved answer.
        clear = _drop_blank_overwrites(profile, serializer.validated_data, request.data)

        # #67 scope 3 (D3): once the IC lock is on, the name may change only to the card's own.
        # Refused whole (nothing saved), like a locked NRIC — the screen shows the padlock note.
        # Scope 3b (E6): an accepted locked name that is the card's words stores them tidied.
        overrides = {}
        if 'name' in serializer.validated_data:
            from .. import profile_claim
            identity = _scholarship_public().identity
            if not identity.name_change_allowed(profile, serializer.validated_data['name']):
                return Response(dict(profile_claim.NAME_LOCKED), status=status.HTTP_403_FORBIDDEN)
            overrides['name'] = identity.student_name_to_store(
                profile, serializer.validated_data['name'])

        # Data Safety S4 (F17): one trace row for this save (field names, never values).
        trace = _scholarship_public().write_trace.for_profile(profile, 'profile_put', 'page')

        # Capture old contact values before save
        old_contact_email = profile.contact_email
        old_contact_phone = profile.contact_phone

        # Sprint B: a foreign student is never Bumiputera (`bumiputera.foreign_never_bumi`).
        overrides.update(foreign_never_bumi(profile, serializer.validated_data))
        profile = _save_and_note(serializer, overrides)

        # Reset verification when contact details actually change. Data Safety S3 (F5): compared
        # normalised, so the same address or number sent again keeps "verified".
        contact = _scholarship_public().contact_change
        if ('contact_email' in serializer.validated_data
                and contact.email_changed(old_contact_email, profile.contact_email)):
            profile.contact_email_verified = False
            profile.save(update_fields=['contact_email_verified'])
        if ('contact_phone' in serializer.validated_data
                and contact.phone_changed(old_contact_phone, profile.contact_phone)):
            profile.contact_phone_verified = False
            profile.save(update_fields=['contact_phone_verified'])

        # A client-supplied `referral_source` is IGNORED here (two columns, 2026-10-09): it is not on
        # the serializer, so it sets neither the chip, `source` nor `referred_by_org`. No web caller
        # sends it, and a 400 would cost a stale bundle its whole save.

        # The family roster + pathway are two-way linked to an OPEN application: a /profile
        # edit flows into the student's latest undecided application so the two stay
        # identical. Once the application is decided its copy FREEZES (excluded here), and
        # a /profile edit no longer touches it.
        from apps.scholarship import public as scholarship_public
        PROFILE_FAMILY_FIELDS = scholarship_public.PROFILE_FAMILY_FIELDS
        PROFILE_PATHWAY_FIELDS = scholarship_public.PROFILE_PATHWAY_FIELDS
        copy_family_roster = scholarship_public.copy_family_roster
        copy_pathway = scholarship_public.copy_pathway
        vd = serializer.validated_data
        family_changed = any(f in vd for f in PROFILE_FAMILY_FIELDS)
        pathway_changed = any(f in vd for f in PROFILE_PATHWAY_FIELDS)
        if family_changed or pathway_changed:
            if open_app is not None:
                trace.watch(open_app, list(PROFILE_FAMILY_FIELDS + PROFILE_PATHWAY_FIELDS) + ['first_in_family'],
                            prefix='application.')
                fields = []
                if family_changed:
                    # A stale old page on a version 2 application leaves its split and members;
                    # a version 1 profile never overwrites a version 2 application's split.
                    copy_fields = scholarship_public.roster_fields_to_copy(vd, profile, open_app)
                    copy_family_roster(profile, open_app, copy_fields, clear)
                    fields += list(copy_fields)
                    # Family list P1: first-in-family is DERIVED from the roster, as on the
                    # application door; a /profile edit must not leave it stale.
                    if scholarship_public.has_structured_roster(open_app):
                        open_app.first_in_family = scholarship_public.derive_first_in_family(open_app)
                        fields.append('first_in_family')
                if pathway_changed:
                    copy_pathway(profile, open_app, clear); fields += list(PROFILE_PATHWAY_FIELDS)
                open_app.save(update_fields=fields)
                # Data Safety S2 (F10): as on the application door, a submitted case the copy left
                # incomplete goes back to the wizard; only one that was complete before this save
                # (review round 2: never for a gap that was already there).
                if was_complete:
                    scholarship_public.revert_if_profile_incomplete(open_app)

        trace.flush()
        return Response({'message': 'Profile updated'})

    @staticmethod
    def _open_application(profile, validated):
        """The student's latest undecided application when the PUT carries a family or pathway
        field (the two-way copy's target), else None. Reverse relation, not an import: one fewer
        `courses -> scholarship` edge for an identical queryset (app-boundary standard)."""
        scholarship_public = _scholarship_public()
        if not any(f in validated for f in (scholarship_public.PROFILE_FAMILY_FIELDS
                                            + scholarship_public.PROFILE_PATHWAY_FIELDS)):
            return None
        return (profile.scholarship_applications
                .exclude(status__in=scholarship_public.DECIDED_STATUSES).order_by('-id').first())


class ProfileSyncView(APIView):
    """
    POST /api/v1/profile/sync/

    Sync localStorage data to backend profile after first login.
    Accepts grades, demographics, quiz signals, name, and school in one call.
    Creates the profile if it doesn't exist.
    """
    permission_classes = [SupabaseIsAuthenticated]

    def post(self, request):
        # Reject anonymous users — they must claim NRIC first
        supabase_user = getattr(request, 'supabase_user', None) or {}
        if supabase_user.get('is_anonymous', False):
            return Response(
                {'error': 'Anonymous users cannot sync profiles. Please sign in first.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        profile, created = StudentProfile.objects.get_or_create(
            supabase_user_id=request.user_id
        )

        # Seed-only name. This browser sync pre-fills the name from the Google sign-in
        # display name (which can be a handle like "Devika 1204"). It may SEED a blank
        # profile, but must never OVERWRITE a name already on file — the real legal name
        # is set deliberately at apply submit (the declaration signature), and a later
        # re-sign-in through the auth gate must not clobber it back to the Google handle.
        # Explicit edits still go through PUT /profile/, which is unaffected.
        data = request.data.copy()
        source = profile_sync_rule.source_of(data)      # S1 v2: 'signin' / 'page' / 'unmarked'
        if (profile.name or '').strip():
            data.pop('name', None)
        elif 'name' in data:
            # #67 scope 3 (D3): a locked name is held to the card (silently, as above).
            if not _scholarship_public().identity.name_change_allowed(profile, data.get('name')):
                data.pop('name', None)
        # Data Safety S1 v2: the sign-in resend fills only; a page save goes as typed; unmarked = A.
        data, kept = profile_sync_rule.filter_sync(profile, data, source)
        profile_sync_rule.log_kept(kept, source)

        serializer = ProfileUpdateSerializer(profile, data=data, partial=True,
                                             context={'sync_source': source})
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        family_errors = _family_list_errors(profile, serializer.validated_data)   # family list P1
        if family_errors:
            return Response(family_errors, status=status.HTTP_400_BAD_REQUEST)
        # Data Safety S2 review round 1: every source, as on PUT (a page or unmarked save too).
        _drop_blank_overwrites(profile, serializer.validated_data, request.data)

        trace = _scholarship_public().write_trace.for_profile(profile, 'profile_sync', source)   # S4 (F17)
        overrides = foreign_never_bumi(profile, serializer.validated_data)    # Sprint B
        if 'name' in serializer.validated_data:      # scope 3b (E6): the card's words, tidied
            overrides['name'] = _scholarship_public().identity.student_name_to_store(
                profile, serializer.validated_data['name'])
        profile = _save_and_note(serializer, overrides)

        # A `?ref=` code the browser resends on EVERY sign-in: the REFERRAL PARTNER column only,
        # first touch, partner rows only — never the bursary's source (two columns, 2026-10-09).
        from .. import referral_links
        referral_links.apply_ref_code(profile, request.data.get('referral_source'))
        trace.flush()

        return Response({
            'message': 'Profile synced',
            'created': created,
        })
