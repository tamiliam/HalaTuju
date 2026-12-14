"""Supabase Auth admin calls for the partner-invite flow (moved from `views_admin.py`, TD-160).

`_service_headers` and `_create_supabase_user` moved here verbatim so the invite fix could be
built without growing `views_admin.py` past its size allowance. `views_admin` imports
`_service_headers` back under the same name, so `expire_temp_passwords` still resolves it there;
`_create_supabase_user` is called from `staff_reinvite.provision` since 2026-10-09. Tests patch `apps.courses.views_admin.http_requests.post` - that is the `requests`
module itself, the same object this module calls, so those patches still bite here.
"""
import logging

import requests as http_requests
from django.utils import timezone

from . import password_change_flag

logger = logging.getLogger(__name__)

#: The shortest password a staff or source account may choose — the ONE home of the rule, read by
#: `AdminSetPasswordView` (onboarding and reset) and `AdminMePasswordView` (a signed-in change).
#: The web's copy is `halatuju-web/src/lib/adminPassword.ts`, held by its drift test.
MIN_PASSWORD_LENGTH = 8


def _service_headers(service_role_key):
    return {
        'apikey': service_role_key,
        'Authorization': f'Bearer {service_role_key}',
        'Content-Type': 'application/json',
    }


def _create_supabase_user(supabase_url, service_role_key, email, name, temp_password):
    """Create the partner's Supabase auth account directly, with a password we choose.

    We deliberately do NOT use /auth/v1/invite: its email carries a magic link that expires in 24
    hours (Supabase's maximum) and cannot be re-sent to an address that already has an auth user,
    so a partner who missed the window was permanently stuck. Creating the account outright means
    nothing expires, and we send our own email instead.

    `email_confirm` is load-bearing: PartnerAdminMixin.get_admin only links a PartnerAdmin row by
    email when the auth user's server-side `email_confirmed_at` is set (`link_refusal`, audit
    SEC-02). Without it the partner would sign in successfully and still have no role.

    Returns (user_id, already_registered, error). `already_registered` means the address already
    had a HalaTuju account (student or Google) — not a failure: they keep their existing login and
    we just grant the role, matching them by verified email on next sign-in.
    """
    resp = http_requests.post(
        f'{supabase_url}/auth/v1/admin/users',
        json={
            'email': email,
            'password': temp_password,
            'email_confirm': True,
            # `temp_password_issued_at` starts the 7-day clock: the login gate refuses an unchanged
            # temp password past the TTL, and the daily `expire_temp_passwords` job rotates it dead.
            # ⚠ TD-322: the flag and its clock go in `app_metadata` (server-writable only), never
            # `user_metadata` — the account's own browser can rewrite that. `password_change_flag`.
            'user_metadata': {'name': name},
            'app_metadata': password_change_flag.issued_fields(timezone.now()),
        },
        headers=_service_headers(service_role_key),
    )
    if resp.status_code in (200, 201):
        try:
            user_id = (resp.json() or {}).get('id')
        except ValueError:
            user_id = None
        if not user_id:
            # ⚠ TD-160: created, but the body gave us no UID. A row stored without one is never
            # rotated by Resend (no UID reads as "an account we did not create"), so ask for the
            # account back by email before the caller writes the row.
            user_id = _read_back_user_id(supabase_url, service_role_key, email)
        if not user_id:
            # Still nothing. The row is stored anyway (the account exists and the email carries
            # its password); the email-match backfill links it on first sign-in. Until then a
            # Resend sends the "sign in as usual" note and rotates nothing — say so loudly.
            logger.warning('Partner invite: Supabase created the account but no user id could be read '
                           '(TD-160); the admin row is stored WITHOUT supabase_user_id, so Resend '
                           'will not rotate its password until their first sign-in.')
        return user_id, False, None

    try:
        body = resp.json() or {}
    except ValueError:
        body = {}
    if resp.status_code in (400, 422) and (
        body.get('error_code') == 'email_exists' or body.get('code') == 'email_exists'
        or 'already been registered' in str(body.get('msg', ''))
    ):
        return None, True, None

    logger.error('Supabase user creation failed: %s', resp.status_code)   # TD-862: no provider body
    return None, False, 'create_failed'


def _read_back_user_id(supabase_url, service_role_key, email):
    """The UID of the auth account at ``email``, read back through the admin API — or None.

    TD-160. Used only when a create answered 2xx without a readable id. GoTrue's admin user list
    takes a ``filter`` that matches by substring, so the answer is accepted only when EXACTLY ONE
    returned user has this exact address (case-insensitive) — a near-miss is not our account.
    Best-effort: any failure is None, never raised (the caller logs the outcome).
    """
    try:
        resp = http_requests.get(
            f'{supabase_url}/auth/v1/admin/users',
            params={'filter': email, 'per_page': 50},
            headers=_service_headers(service_role_key), timeout=15,
        )
        if resp.status_code != 200:
            return None
        body = resp.json() or {}
        users = body.get('users') if isinstance(body, dict) else None
        wanted = (email or '').strip().lower()
        ids = [u.get('id') for u in users or []
               if isinstance(u, dict) and u.get('id')
               and (u.get('email') or '').strip().lower() == wanted]
        return ids[0] if len(ids) == 1 else None
    except Exception as exc:
        logger.warning('Partner invite: read-back failed: %s', type(exc).__name__)
        return None


# ── A staff LOGIN's lifecycle: issue, kill, delete (staff lifecycle sprint, 2026-10-09) ─────────
# Each call answers one of a few plain words, never raises, and is INERT without Supabase config
# (the same rule `expire_temp_passwords` keeps), so a local run or a bare test cannot reach out.
GONE = 'gone'          # the auth user does not exist (404) — nothing left to clean up
FAILED = 'failed'      # Supabase could not be read or written; the caller decides what that stops
INERT = 'inert'        # no Supabase config at all
WEAK_PASSWORD = 'weak_password'   # the project's password policy refused a new password


def supabase_config():
    """`(url, service_role_key)`, or None when either is missing."""
    from django.conf import settings
    url = getattr(settings, 'SUPABASE_URL', '') or ''
    key = getattr(settings, 'SUPABASE_SERVICE_ROLE_KEY', '') or ''
    return (url, key) if url and key else None


def read_auth_user(uid):
    """The admin-API user object for ``uid``, or one of `GONE` / `FAILED` / `INERT`."""
    cfg = supabase_config()
    if cfg is None:
        return INERT
    try:
        r = http_requests.get(f'{cfg[0]}/auth/v1/admin/users/{uid}',
                              headers=_service_headers(cfg[1]), timeout=15)
        if r.status_code == 404:
            return GONE
        if r.status_code != 200:
            return FAILED
        body = r.json()
        return body if isinstance(body, dict) else FAILED
    except Exception as exc:  # a lookup failure is an answer, never a 500
        logger.warning('staff login: could not read auth user %s: %s', uid, type(exc).__name__)
        return FAILED


def login_providers(account):
    """The sign-in providers an admin-API user object records, server-side only: ``app_metadata``'s
    ``provider`` and ``providers`` and each identity's ``provider`` (never ``user_metadata``)."""
    app_meta = account.get('app_metadata') or {}
    found = set(p for p in (app_meta.get('providers') or []) if isinstance(p, str))
    if isinstance(app_meta.get('provider'), str):
        found.add(app_meta['provider'])
    for identity in account.get('identities') or []:
        if isinstance(identity, dict) and isinstance(identity.get('provider'), str):
            found.add(identity['provider'])
    return {p.strip().lower() for p in found}


def link_refusal(uid, email):
    """Why login ``uid`` may NOT be linked to the staff row invited at ``email``, or None when it may
    (audit SEC-02). The JWT carries no trustworthy "email verified" flag — Supabase puts one only in
    `user_metadata`, which the account's own browser can rewrite — so the answer is read server-side:
    the auth user must exist, have `email_confirmed_at` set, and hold exactly this address.
    ⚠ FAILS CLOSED: an unreadable login (`FAILED` / `GONE` / `INERT`) is refused, never linked. Never
    raises. A refusal is an `AUDIT staff_link_refused` warning (the reason only, never the address);
    the caller simply gets no staff role, and the response says nothing about the invite.

    ⚠ A GOOGLE INVITE LINKS ONLY A GOOGLE LOGIN (audit SEC-02 L3). Both callers link only a row with
    no login id, and a Gmail / Googlemail row has none because its invite issued no password and told
    the invitee "Sign in with Google" (`staff_reinvite.provision_for_invite`, the welcome letter's
    `_welcome_access_block`). With Supabase's "Confirm email" off, a password sign-up at that address
    gets `email_confirmed_at` with no proof — so for such an address the login's server-side
    providers (`app_metadata.provider(s)`, `identities[].provider`) must include ``google``."""
    from .views_admin import is_google_email   # lazy: views_admin imports this module
    try:
        account = read_auth_user(uid)
        if not isinstance(account, dict):
            reason = 'login_unreadable'
        elif not account.get('email_confirmed_at'):
            reason = 'email_unconfirmed'
        elif (account.get('email') or '').strip().lower() != (email or '').strip().lower():
            reason = 'email_mismatch'
        elif is_google_email(email) and 'google' not in login_providers(account):
            reason = 'google_invite_not_google_login'
        else:
            return None
    except Exception:  # belt and braces: read_auth_user never raises, but a link must never 500
        reason = 'login_unreadable'
    logger.warning('AUDIT staff_link_refused reason=%s', reason)
    return reason


def link_login(admin, uid, email):
    """Write login ``uid`` onto the staff row ``admin`` (read by ``email``); True when it landed.

    ⚠ TD-441 item 3 (A1.11a): A COMPARE-AND-SET. The caller read the row by email and then checked
    the login over the network (`link_refusal`); a staff email move, a revoke or another link that
    committed in between must not be overwritten by a write by primary key alone. The UID lands
    only while the row still carries this email, is still active and still has no login; else
    nothing is written and the caller gets no staff role this time."""
    from .models import PartnerAdmin
    linked = PartnerAdmin.objects.filter(
        pk=admin.pk, email__iexact=email, supabase_user_id__isnull=True,
        is_active=True).update(supabase_user_id=uid)
    if not linked:
        # A concurrent first request from the SAME login may have won the race: that is success.
        # Only when the row now carries THIS login id (and is still this person's, active); never
        # a link to a different row or a different login.
        linked = PartnerAdmin.objects.filter(
            pk=admin.pk, email__iexact=email, supabase_user_id=uid, is_active=True).exists()
    if linked:
        admin.supabase_user_id = uid
    return bool(linked)


def issue_temp_password(uid, name, password):
    """Set ``password`` as this account's temporary password with a fresh TTL clock. True on 2xx.

    The body is exactly what `AdminResendView` has always sent (TD-322: the flag and its clock go to
    `app_metadata`; the browser-writable `user_metadata` copies are nulled, `name` kept)."""
    cfg = supabase_config()
    if cfg is None:
        return False
    try:
        resp = http_requests.put(
            f'{cfg[0]}/auth/v1/admin/users/{uid}',
            json={'password': password,
                  'app_metadata': password_change_flag.issued_fields(timezone.now()),
                  'user_metadata': password_change_flag.scrubbed_user_metadata({'name': name})},
            headers=_service_headers(cfg[1]), timeout=15,
        )
    except Exception as exc:
        logger.error('Supabase password rotation errored for %s: %s', uid, type(exc).__name__)
        return False
    if resp.status_code not in (200, 201):
        logger.error('Supabase password rotation failed: %s', resp.status_code)
        return False
    return True


def kill_temp_password(uid, account=None):
    """Rotate a STILL-UNCHANGED temporary password to a long random value nobody is ever sent.

    ⚠ ONLY WHILE ONE IS OWED. An account whose owner has chosen their own password is theirs and
    is never touched — that is the same test the daily expiry job uses (`rotation_state`), and the
    same write it makes: the clock nulled and `temp_password_expired` set, so the job does not act
    on it again. Returns 'killed', 'not_pending', `GONE`, `FAILED` or `INERT`."""
    from apps.courses.views_admin import generate_temp_password
    if account is None:
        account = read_auth_user(uid)
    if not isinstance(account, dict):
        return account
    source, meta = password_change_flag.rotation_state(account)
    if source is None:
        return 'not_pending'
    cfg = supabase_config()
    try:
        resp = http_requests.put(
            f'{cfg[0]}/auth/v1/admin/users/{uid}',
            json={'password': generate_temp_password(groups=8),
                  source: {**meta, password_change_flag.ISSUED: None,
                           password_change_flag.EXPIRED: True}},
            headers=_service_headers(cfg[1]), timeout=15,
        )
    except Exception as exc:
        logger.error('staff login: killing the temp password of %s errored: %s', uid, type(exc).__name__)
        return FAILED
    if resp.status_code not in (200, 201):
        logger.error('staff login: killing the temp password of %s failed: %s',
                     uid, resp.status_code)
        return FAILED
    return 'killed'


def delete_auth_user(uid):
    """Delete the Supabase auth user. Returns 'deleted', `GONE`, `FAILED` or `INERT`."""
    cfg = supabase_config()
    if cfg is None:
        return INERT
    try:
        resp = http_requests.delete(f'{cfg[0]}/auth/v1/admin/users/{uid}',
                                    headers=_service_headers(cfg[1]), timeout=15)
    except Exception as exc:
        logger.error('staff login: deleting auth user %s errored: %s', uid, type(exc).__name__)
        return FAILED
    if resp.status_code == 404:
        return GONE
    if resp.status_code not in (200, 204):
        logger.error('staff login: deleting auth user %s failed: %s',
                     uid, resp.status_code)
        return FAILED
    return 'deleted'


#: GoTrue's answers for a wrong password: `invalid_credentials` (error_code, newer GoTrue) and
#: `invalid_grant` (error, older GoTrue).
WRONG_PASSWORD_CODES = ('invalid_credentials', 'invalid_grant')


def verify_password(email, password):
    """Whether ``password`` is the CURRENT password of the Supabase account ``email``: True, False,
    or `FAILED` (Supabase could not be asked) / `INERT` (no config).

    A password grant (`/auth/v1/token?grant_type=password`) is the only check GoTrue offers. It
    MINTS A SESSION as a side effect, so a correct answer is followed by a best-effort sign-out of
    that one session (`scope=local`), never of the caller's own. ``email`` must come from the server
    (the caller's own auth user), never from a request body. Common profile S1, 2026-10-31.
    """
    cfg = supabase_config()
    if cfg is None:
        return INERT
    try:
        resp = http_requests.post(f'{cfg[0]}/auth/v1/token?grant_type=password',
                                  json={'email': email, 'password': password},
                                  headers=_service_headers(cfg[1]), timeout=15)
    except Exception as exc:
        logger.warning('password check: Supabase could not be reached: %s', type(exc).__name__)
        return FAILED
    if resp.status_code == 200:
        try:
            token = (resp.json() or {}).get('access_token')
        except ValueError:
            token = None
        if token:
            try:
                http_requests.post(f'{cfg[0]}/auth/v1/logout?scope=local', timeout=15,
                                   headers={'apikey': cfg[1], 'Authorization': f'Bearer {token}'})
            except Exception as exc:  # the check's own session lapses on its own; never fail the change
                logger.warning('password check: could not sign the check session out: %s', type(exc).__name__)
        return True
    if resp.status_code in (400, 401):
        try:
            body = resp.json() or {}
        except ValueError:
            body = {}
        code = body.get('error_code') or body.get('error') or ''
        # ⚠ Only GoTrue's own "these credentials are wrong" answers mean a wrong password. Any other
        # 400 (a captcha the project's Auth settings demand, an unconfirmed email) means Supabase
        # would not CHECK the password — telling the person it was wrong would send them guessing.
        if code in WRONG_PASSWORD_CODES:
            return False
        logger.warning('password check: Supabase refused the check (%s)', code or resp.status_code)
        return FAILED
    logger.warning('password check: Supabase answered %s', resp.status_code)
    return FAILED


def set_password(uid, password, account=None):
    """Set ``password`` on the Supabase account ``uid`` through the service-role admin API — the
    call `AdminSetPasswordView` makes. True on 2xx, `WEAK_PASSWORD` when the project's own password
    policy refuses it (GoTrue 422), else False.

    ⚠ REVIEW FIX H1. When ``account`` (the caller's own auth user) still OWES a temporary-password
    change (`password_change_flag.rotation_state`), the SAME write clears the flag in `app_metadata`
    and scrubs the `user_metadata` copies — exactly `AdminSetPasswordView`'s body. Otherwise the daily
    `expire_temp_passwords` job would later overwrite the password the person just chose, and
    `admin/set-password/` (no current password needed) would stay open. When nothing is owed, ONLY the
    password is sent and every flag stays as it was."""
    cfg = supabase_config()
    if cfg is None:
        return False
    body = {'password': password}
    if account is not None and password_change_flag.rotation_state(account)[0] is not None:
        body['app_metadata'] = password_change_flag.cleared_fields()
        body['user_metadata'] = password_change_flag.scrubbed_user_metadata(account.get('user_metadata'))
    try:
        resp = http_requests.put(f'{cfg[0]}/auth/v1/admin/users/{uid}', json=body,
                                 headers=_service_headers(cfg[1]), timeout=15)
    except Exception as exc:
        logger.error('password change: Supabase errored for %s: %s', uid, type(exc).__name__)
        return False
    if resp.status_code == 422:
        return WEAK_PASSWORD
    if resp.status_code not in (200, 201):
        logger.error('password change failed for %s: %s', uid, resp.status_code)
        return False
    return True


def sign_out_other_sessions(authorization):
    """End every session of the caller EXCEPT the one making this request (GoTrue
    `POST /logout?scope=others`, with the caller's OWN bearer token) — after a password change, a
    session somebody else holds must not outlive it (review fix M2). True when Supabase confirmed it;
    False (logged) otherwise, which the caller reports rather than hides."""
    cfg = supabase_config()
    token = (authorization or '').split(' ', 1)[1].strip() if ' ' in (authorization or '') else ''
    if cfg is None or not token:
        return False
    try:
        resp = http_requests.post(f'{cfg[0]}/auth/v1/logout?scope=others', timeout=15,
                                  headers={'apikey': cfg[1], 'Authorization': f'Bearer {token}'})
    except Exception as exc:
        logger.warning('password change: could not sign the other sessions out: %s', type(exc).__name__)
        return False
    if resp.status_code not in (200, 204):
        logger.warning('password change: signing the other sessions out answered %s', resp.status_code)
        return False
    return True


#: Review fix M3: how many password checks one person may start in `PASSWORD_ATTEMPT_WINDOW` seconds.
PASSWORD_ATTEMPTS = 5
PASSWORD_ATTEMPT_WINDOW = 15 * 60


def take_password_attempt(uid):
    """Take one of the person's `PASSWORD_ATTEMPTS` slots, or answer False when all are taken.

    ⚠ ATOMIC ACROSS WORKERS AND INSTANCES, WHICH `cache.incr` IS NOT HERE. Production's cache is
    Django's `DatabaseCache`, whose `incr` is the base class's get-then-set — two requests can read
    the same count. `cache.add` is different: it INSERTs the key, and the cache table's primary key
    lets exactly ONE concurrent insert win (the loser's IntegrityError makes `add` answer False). So
    each attempt claims a numbered slot with `add`; a slot frees itself `PASSWORD_ATTEMPT_WINDOW`
    after it was taken. At most `PASSWORD_ATTEMPTS` checks can be under way or done in any window,
    however many processes race. No new table, no migration."""
    from django.core.cache import cache
    for slot in range(PASSWORD_ATTEMPTS):
        if cache.add(f'pwchange:{uid}:{slot}', 1, PASSWORD_ATTEMPT_WINDOW):
            return True
    return False
