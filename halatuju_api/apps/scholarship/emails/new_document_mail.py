"""The "new document" email to the admin who holds a case (request #74, 2026-12-10).

Sent after the commit, by `staff_notifications.alert_new_document`, to the case holder only, once per case per
unread period (opening the case re-arms it), and never past the daily cap (`NEW_DOCUMENT_EMAIL_DAILY_CAP`).

⚠ IDS ONLY. No student name, no document, no typed answer: the email says only that a student answered an
outstanding item and links to the student's page, where the reader must sign in.

⚠ THE DAILY CAP COUNTS THIS FUNCTION'S NAME. Every send is metered by `_meter_email` as a `usage_events`
row whose `source` is the nearest `send_*` caller: `send_new_document_email`. The cap counts those rows for
the Malaysian day. Renaming the function resets the count: change `staff_notifications.NEW_DOCUMENT_SOURCE`
in the same change.

⚠ ALL THREE LANGUAGES, STACKED, as the new-note mail (`staff_note_mail.py`): an admin account has no
language on the server, so the body is English, then Malay, then Tamil.
"""
from .reviewer_mail import _reviewer_subject
from .sending import _send_plain
from .shared import _P

_INTRO = {
    'en': 'A student has answered an outstanding request on a case you hold.',
    'ms': 'Seorang pelajar telah menjawab permintaan tertunggak pada kes yang anda pegang.',
    'ta': 'நீங்கள் பொறுப்பேற்றுள்ள ஒரு விண்ணப்பத்தில், ஒரு மாணவர் நிலுவையிலுள்ள கோரிக்கைக்குப் பதிலளித்துள்ளார்.',
}
_OPEN = {
    'en': "Open the student's page to see it:",
    'ms': 'Buka halaman pelajar untuk melihatnya:',
    'ta': 'அதைப் பார்க்க மாணவரின் பக்கத்தைத் திறக்கவும்:',
}
_PRIVACY = {
    'en': "For privacy, the document and the student's answer are not in this email.",
    'ms': 'Demi privasi, dokumen dan jawapan pelajar tidak disertakan dalam e-mel ini.',
    'ta': 'தனியுரிமைக்காக, ஆவணமும் மாணவரின் பதிலும் இந்த மின்னஞ்சலில் இல்லை.',
}
_THANKS = {'en': 'Thanks,', 'ms': 'Terima kasih,', 'ta': 'நன்றி,'}
_SUBJECT = ('New document on a student case / Dokumen baharu pada kes pelajar / '
            'மாணவர் விண்ணப்பத்தில் புதிய ஆவணம்')
_LANGS = ('en', 'ms', 'ta')


def build_new_document_email(*, ref='', application_id):
    """The wording → ``(subject, body)``. Ids only."""
    link = f'{_P.frontend_url}/admin/scholarship/{application_id}'
    blocks = [
        f'{_INTRO[lang]}\n\n{_OPEN[lang]}\n{link}\n\n{_PRIVACY[lang]}\n\n{_THANKS[lang]}\n{_P.team_signoff(lang)}'
        for lang in _LANGS
    ]
    return _reviewer_subject(_SUBJECT, ref), '\n\n————————\n\n'.join(blocks)


def send_new_document_email(to_email, *, ref='', application_id):
    """Tell the case holder a student answered an outstanding item. Never the answer or the document."""
    subject, body = build_new_document_email(ref=ref, application_id=application_id)
    return _send_plain(to_email, subject, body, app_id=application_id)
