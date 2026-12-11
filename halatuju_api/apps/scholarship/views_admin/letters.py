"""The scholar file's Letters tab, and an organisation's letter wording (student maintenance S6b, 2026-10-31).

Part of the `views_admin` package; re-exported from `views_admin/__init__.py`. The rules live in
`apps/scholarship/letters.py`; THIS module is the fence.

WHO (owner rulings, 2026-10-30):
  * READ — the scholar file's own fence (`_ScholarsBase._file_for`: the `scholars` key since sprint S1,
    or a mentor on their own current student; everyone else refused; another organisation 404).
  * ISSUE — every kind, suspension and termination included: whoever holds "Manage scholar files"
    (`scholars.approve`, `_may_write_file`; a super passes every key) on a file of their own organisation
    (S4, owner Q3). View scholars alone reads the tab and issues nothing. RESEND — the same switch, less
    the kinds a closed file no longer re-sends (`svc.NO_RESEND_WHEN_CLOSED`). A mentor issues nothing.
  * WITHDRAW — the same switch, with a reason.
One class per url shape (lessons, Billing 2026-10-29: one view on two urls is how a wrong verb
becomes a 500). Nothing here writes a status, a sub-state or money: letters are documents only.
"""
import logging

from rest_framework import status
from rest_framework.response import Response

from .. import letters as svc
from ..models import Letter
from .org_config import AdminOrganisationConfigurationView
from .scholars import _ScholarsBase

logger = logging.getLogger('apps.scholarship.views_admin')

_STATUS = {'forbidden': status.HTTP_403_FORBIDDEN, 'file_closed': status.HTTP_409_CONFLICT,
           'withdrawn': status.HTTP_409_CONFLICT, 'resend_too_soon': status.HTTP_409_CONFLICT}


def _letter_refusal(e):
    extra = {'placeholders': e.detail} if e.code == 'unknown_placeholders' else (
        {'phrases': e.detail} if e.code == 'banned_phrase' else {})
    return Response({'error': e.code, 'code': e.code, **extra},
                    status=_STATUS.get(e.code, status.HTTP_400_BAD_REQUEST))


def _data(request):
    return request.data if isinstance(request.data, dict) else {}


class _LettersBase(_ScholarsBase):
    def _kinds_for(self, admin, app):
        """The kinds THIS admin may issue on THIS file — the one rule the dialog and the POST share. S4
        (owner Q3): "Manage scholar files" sends every kind, suspension and termination included."""
        return svc.KINDS if self._may_write_file(admin, app) else ()

    def _letter(self, app, lid):
        return Letter.objects.filter(pk=lid, application=app).select_related('application').first()


class AdminScholarLettersView(_LettersBase):
    """GET/POST admin/scholarship/scholars/<pk>/letters/ — the tab; POST issues one letter
    `{kind, language, clause, note, confirm_name, issue_key}` — 201 with the letter, or 200 with the
    SAME letter when `issue_key` was already used on this file (a repeated press; review 3).
    A mentor-only caller gets 404 (S6e part 1, owner Q1: `mentor_hidden`, as for a scholar not theirs);
    `mentor_methods` stays so a mentor login gets that same 404 rather than a louder 403."""
    mentor_methods = ('get',)

    def get(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        rows = svc.for_file(app)
        kinds = may_resend = self._kinds_for(admin, app)
        if app.status == 'closed':
            kinds = tuple(k for k in kinds if k in svc.CLOSED_FILE_KINDS)
            # The kinds `svc.resend` refuses on a closed file (409 `file_closed`) are not offered either.
            may_resend = tuple(k for k in may_resend if k not in svc.NO_RESEND_WHEN_CLOSED)
        return Response({
            # S6e part 1: a mentor never reaches this tab (`mentor_hidden`), so no `names_only` here.
            'letters': [svc.admin_dict(r) for r in rows],
            'can_issue': list(kinds),
            'can_withdraw': self._may_write_file(admin, app),
            # S4: Resend is served (the kinds `svc.resend` lets through on this file), never derived.
            'can_resend': list(may_resend),
            'prompt_close': svc.prompt_close(app, rows),
            'response_days': svc.response_days(app.owning_organisation),
            'student_name': svc.student_name(app),
            'default_language': 'ms' if (app.locale or '') == 'ms' else 'en',
            'file_closed': app.status == 'closed',
        })

    def post(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        if not self._kinds_for(admin, app):
            return self._deny_role()        # S4: View scholars alone reads the letters and sends none
        data = _data(request)
        try:
            letter, created = svc.issue(
                app, kind=str(data.get('kind') or ''), language=str(data.get('language') or ''),
                clause=data.get('clause') or '', note=data.get('note') or '',
                confirm_name=data.get('confirm_name') or '', by_admin=admin,
                allowed_kinds=self._kinds_for(admin, app), issue_key=data.get('issue_key'))
        except svc.LetterError as e:
            return _letter_refusal(e)
        if created:
            logger.warning('AUDIT letter_issued app=%s letter=%s kind=%s by=%s',
                           app.id, letter.id, letter.kind, admin.email)
        return Response(svc.admin_dict(letter), status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class AdminScholarLetterPreviewView(_LettersBase):
    """POST admin/scholarship/scholars/<pk>/letters/preview/ — the dialog's draft. Writes nothing."""

    def post(self, request, pk):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        if not self._kinds_for(admin, app):
            return self._deny_role()        # S4: View scholars alone reads the letters and sends none
        data = _data(request)
        try:
            return Response(svc.preview(app, kind=str(data.get('kind') or ''),
                                        language=str(data.get('language') or ''),
                                        clause=data.get('clause') or '', note=data.get('note') or '',
                                        allowed_kinds=self._kinds_for(admin, app)))
        except svc.LetterError as e:
            return _letter_refusal(e)


class AdminScholarLetterActionView(_LettersBase):
    """POST admin/scholarship/scholars/<pk>/letters/<lid>/withdraw/ `{reason}` (Manage scholar files) and
    .../resend/ (the issuing rights for that kind)."""

    def post(self, request, pk, lid, action):
        app, admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        letter = self._letter(app, lid)
        if letter is None:
            return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        try:
            if action == 'withdraw':
                if not self._may_write_file(admin, app):
                    return self._deny_role()
                letter = svc.withdraw(letter, reason=_data(request).get('reason'), by_admin=admin)
                logger.warning('AUDIT letter_withdrawn app=%s letter=%s by=%s', app.id, letter.id, admin.email)
            elif action == 'resend':
                svc.resend(letter, allowed_kinds=self._kinds_for(admin, app))
                letter.refresh_from_db()
            else:
                return Response({'error': 'Not found'}, status=status.HTTP_404_NOT_FOUND)
        except svc.LetterError as e:
            return _letter_refusal(e)
        return Response(svc.admin_dict(letter))


class AdminScholarLetterPdfView(_LettersBase):
    """GET admin/scholarship/scholars/<pk>/letters/<lid>/pdf/ — a 300-second link, minted on a click.
    A mentor (S1-h) gets it for their own current student only (`_file_for`)."""
    mentor_methods = ('get',)

    def get(self, request, pk, lid):
        app, _admin, err = self._file_for(request, pk, mentor_hidden=True)
        if err:
            return err
        letter = self._letter(app, lid)
        url = svc.pdf_url(letter) if letter is not None else None
        if not url:
            return Response({'error': 'no_pdf', 'code': 'no_pdf'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'url': url, 'expires_in': 300})


class AdminLetterTemplatesView(AdminOrganisationConfigurationView):
    """GET/PUT admin/scholarship/organisation/letter-templates/ — the organisation's wording for the
    five letters, English and Malay (S6b). The Configuration tab's fence and writers (super,
    org_admin), as the student emails beside it. PUT `{kind, language, subject, body}` or
    `{kind, language, reset: true}`; `AUDIT letter_template_set`."""

    def _payload(self, org):
        return {'organisation': {'code': org.code, 'name': org.name},
                'templates': svc.templates_payload(org), 'response_days': svc.response_days(org)}

    def get(self, request):
        admin, err = self._gate(request)
        if err:
            return err
        org, err = self._organisation_for(admin, (request.query_params.get('org') or '').strip())
        if err:
            return err
        return Response(self._payload(org))

    def put(self, request):
        admin, err = self._gate(request)
        if err:
            return err
        org, err = self._organisation_for(admin, (request.query_params.get('org') or '').strip())
        if err:
            return err
        data = _data(request)
        kind, lang = str(data.get('kind') or ''), str(data.get('language') or '')
        try:
            if data.get('reset') is True:
                svc.reset_template(org, kind, lang)
            else:
                svc.save_template(org, kind, lang, data.get('subject'), data.get('body'),
                                  by_email=admin.email or '')
        except svc.LetterError as e:
            return _letter_refusal(e)
        logger.warning('AUDIT letter_template_set org=%s kind=%s lang=%s by=%s reset=%s',
                       org.code, kind, lang, admin.email, data.get('reset') is True)
        return Response(self._payload(org))
