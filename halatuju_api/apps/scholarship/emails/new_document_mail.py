"""The "New on your cases" daily digest to the admin who holds the cases (request #74, 2026-12-10).

Sent once a day (08:00 Malaysia time) by `new_document_digest.send_daily`, ONE email per holder, To = that
holder only. It replaced the instant per-case email.

⚠ IDS AND COUNTS ONLY. No student name, no document, no typed answer: each row says "Case #id", how many
uploads and explanations, and links to the case, where the reader must sign in.

⚠ THE DAILY CAP COUNTS THIS FUNCTION'S NAME. Every send is metered by `_meter_email` as a `usage_events`
row whose `source` is the nearest `send_*` caller: `send_new_document_digest`. The cap counts those rows for
the Malaysian day (`new_document_digest.DIGEST_SOURCE`). Renaming the function resets the count: change
that constant in the same change.

⚠ ENGLISH ONLY: an admin account has no saved language on the server.
"""
from html import escape

from .sending import _send_html
from .shared import _P

#: The footer, word for word as approved.
FOOTER = ('You get this because these cases are assigned to you. A case leaves this email when it reaches '
          'Awaiting QC. No email is sent on a day with nothing new.')


def _plural(n, word):
    return f'{n} {word}' if n == 1 else f'{n} {word}s'


def counts_line(uploads, explanations):
    """'2 uploads · 1 explanation'; a zero part is left out."""
    parts = []
    if uploads:
        parts.append(_plural(uploads, 'upload'))
    if explanations:
        parts.append(_plural(explanations, 'explanation'))
    return ' · '.join(parts)


def _day_label(day):
    """'10 Dec' (no leading zero)."""
    return f'{day.day} {day:%b}'


def case_link(application_id):
    return f'{_P.frontend_url}/admin/scholarship/{application_id}'


def all_cases_link():
    """The applications list, narrowed to the reader's own cases (the bell and the Overview cards use it)."""
    return f'{_P.frontend_url}/admin/scholarship?assigned=me'


def build_new_document_digest(cases, day, since=None):
    """``cases`` = ``[(application_id, uploads, explanations), ...]``; ``day`` = the Malaysian date;
    ``since`` = the Malaysian date a catch-up window starts (a holder missed on an earlier day), else None
    for the usual one-day window ("Since yesterday"). → ``(subject, text_body, html_body)``. Ids and counts
    only."""
    n = len(cases)
    students = _plural(n, 'student')
    subject = f'New on your cases: {students} ({_day_label(day)})'
    when = f'Since {_day_label(since)}' if since else 'Since yesterday'
    intro = f'{when}, {students} on your cases sent something new.'

    text_rows = [f'Case #{app_id}: {counts_line(up, ex)}\n{case_link(app_id)}' for app_id, up, ex in cases]
    text_body = '\n\n'.join(['Good morning', intro, *text_rows,
                             f'See all my cases:\n{all_cases_link()}', FOOTER])

    html_rows = []
    for i, (app_id, up, ex) in enumerate(cases):
        border = 'border-bottom:1px solid #f3f4f6;' if i < n - 1 else ''
        html_rows.append(
            f'<tr><td style="padding:14px 0;{border}">'
            f'<p style="margin:0;font-size:15px;font-weight:600;">Case #{int(app_id)}</p>'
            f'<p style="margin:2px 0 0;font-size:13px;color:#585f6b;">{escape(counts_line(up, ex))}</p></td>'
            f'<td style="padding:14px 0;{border}text-align:right;vertical-align:middle;">'
            f'<a href="{escape(case_link(app_id))}" style="display:inline-block;padding:10px 16px;'
            f'border-radius:8px;border:1px solid #bfdbfe;color:#0d4f99;font-size:14px;font-weight:600;'
            f'text-decoration:none;">Open</a></td></tr>')
    html_body = (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;background:#f3f4f6;">'
        '<div style="max-width:560px;margin:0 auto;padding:24px;font-family:Arial,Helvetica,sans-serif;'
        'color:#111827;">'
        '<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;overflow:hidden;">'
        '<div style="padding:20px 28px;border-bottom:1px solid #f3f4f6;">'
        '<p style="margin:0;font-size:18px;font-weight:700;color:#1066c2;">HalaTuju</p></div>'
        '<div style="padding:24px 28px 8px;">'
        '<h1 style="margin:0;font-size:20px;font-weight:700;">Good morning</h1>'
        f'<p style="margin:6px 0 0;font-size:14px;line-height:1.55;color:#374151;">{escape(intro)}</p></div>'
        '<div style="padding:8px 28px;"><table role="presentation" width="100%" cellpadding="0" '
        f'cellspacing="0" style="border-collapse:collapse;">{"".join(html_rows)}</table></div>'
        '<div style="padding:8px 28px 24px;">'
        f'<a href="{escape(all_cases_link())}" style="display:inline-block;padding:12px 20px;'
        'border-radius:10px;background:#1066c2;color:#ffffff;font-size:14px;font-weight:600;'
        'text-decoration:none;">See all my cases</a></div>'
        '<div style="padding:16px 28px;background:#f9fafb;border-top:1px solid #f3f4f6;">'
        f'<p style="margin:0;font-size:12px;line-height:1.55;color:#585f6b;">{escape(FOOTER)}</p></div>'
        '</div></div></body></html>'
    )
    return subject, text_body, html_body


def send_new_document_digest(to_email, *, cases, day, since=None):
    """One holder's daily digest. To = that holder only. Best-effort → bool."""
    subject, text_body, html_body = build_new_document_digest(cases, day, since)
    return _send_html(to_email, subject, text_body, html_body)
