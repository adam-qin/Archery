# -*- coding: UTF-8 -*-
"""Qiniu SSO integration for Archery.

The Qiniu SSO protocol redirects back with an AES-CFB encrypted token. The
plaintext token is exchanged with the SSO userinfo endpoint and the returned
enterprise email is mapped to an Archery user.
"""

import base64
import hashlib
import logging
import secrets
from urllib.parse import urlencode, urlsplit

import requests
from Crypto.Cipher import AES
from django.conf import settings
from django.contrib.auth import login
from django.http import HttpResponse, HttpResponseRedirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET

from common.auth import init_user
from sql.models import Users

logger = logging.getLogger("default")

_STATE_SESSION_KEY = "qiniu_sso_state"
_NEXT_SESSION_KEY = "qiniu_sso_next"
_STATE_TTL = 300


class QiniuSSOError(Exception):
    """Expected protocol or configuration error."""


def _b64decode(value):
    value = str(value or "").strip()
    if not value or len(value) > 4096:
        raise QiniuSSOError("invalid SSO token")
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (TypeError, ValueError) as exc:
        raise QiniuSSOError("invalid SSO token") from exc


def decrypt_qiniu_token(encrypted_token, secret):
    """Decrypt the documented AES-256-CFB token.

    The reference implementation prefixes the ciphertext with a 16-byte IV
    and applies a trailing length-byte unpadding step.
    """
    key = str(secret or "").encode("utf-8")
    if len(key) != 32:
        raise QiniuSSOError("invalid SSO secret")
    decoded = _b64decode(encrypted_token)
    if len(decoded) <= AES.block_size:
        raise QiniuSSOError("invalid SSO token")
    iv, ciphertext = decoded[: AES.block_size], decoded[AES.block_size :]
    try:
        plaintext = AES.new(key, AES.MODE_CFB, iv=iv, segment_size=128).decrypt(ciphertext)
        if plaintext:
            padding_len = plaintext[-1]
            if 0 < padding_len <= len(plaintext) and plaintext[-padding_len:] == bytes([padding_len]) * padding_len:
                plaintext = plaintext[:-padding_len]
        token = plaintext.decode("utf-8").strip()
    except (UnicodeDecodeError, ValueError, TypeError) as exc:
        raise QiniuSSOError("invalid SSO token") from exc
    if not token or len(token) > 2048:
        raise QiniuSSOError("invalid SSO token")
    return token


def _safe_next(request):
    candidate = request.GET.get("next") or "/"
    allowed_hosts = {request.get_host()}
    if url_has_allowed_host_and_scheme(candidate, allowed_hosts=allowed_hosts, require_https=request.is_secure()):
        return candidate
    return "/"


def _sso_host():
    return str(settings.QINIU_SSO_HOST).rstrip("/")


def _callback_url(request):
    configured = str(getattr(settings, "QINIU_SSO_REDIRECT_URI", "") or "").strip()
    return configured or request.build_absolute_uri("/qiniu-sso/callback/")


def _validate_https_configuration(callback_url):
    if not _sso_host().startswith("https://"):
        raise QiniuSSOError("Qiniu SSO host must use HTTPS")
    if not settings.QINIU_SSO_CLIENT_ID or not callback_url.startswith("https://"):
        raise QiniuSSOError("Qiniu SSO configuration is incomplete")


def _email_to_username(email):
    email = email.strip().lower()
    username = email.split("@", 1)[0]
    if not username or username.lower() in {"admin", "root"}:
        raise QiniuSSOError("SSO user mapping is not allowed")
    if len(username) > 150 or not all(ch.isalnum() or ch in ".-_" for ch in username):
        raise QiniuSSOError("invalid SSO username mapping")
    return username


def _fetch_user_email(encrypted_token):
    real_token = decrypt_qiniu_token(encrypted_token, settings.QINIU_SSO_SECRET)
    try:
        response = requests.get(
            f"{_sso_host()}/api/userinfo",
            params={"token": real_token, "client_id": settings.QINIU_SSO_CLIENT_ID},
            timeout=settings.QINIU_SSO_REQUEST_TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        body = response.json()
    except requests.RequestException as exc:
        raise QiniuSSOError("Qiniu SSO user info unavailable") from exc
    except (TypeError, ValueError) as exc:
        raise QiniuSSOError("invalid Qiniu SSO user info") from exc

    if not isinstance(body, dict) or body.get("code", 0) not in (0, None):
        raise QiniuSSOError("Qiniu SSO user info rejected")
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    raw_email = str(data.get("email") or "").strip().lower()
    if "@" not in raw_email:
        raise QiniuSSOError("Qiniu SSO email is not allowed")
    account, domain = raw_email.rsplit("@", 1)
    domains = {
        str(item).strip().lower().lstrip("@")
        for item in getattr(settings, "QINIU_SSO_ALLOWED_EMAIL_DOMAINS", [])
        if str(item).strip()
    }
    if not account or not domain or domain not in domains:
        raise QiniuSSOError("Qiniu SSO email is not allowed")
    email = f"{account}@{domain}"
    if len(email) > 320:
        raise QiniuSSOError("Qiniu SSO email is not allowed")
    return email


@require_GET
def qiniu_login(request):
    """Start Qiniu SSO login and bind a one-time state to the browser session."""
    callback_url = _callback_url(request)
    try:
        _validate_https_configuration(callback_url)
    except QiniuSSOError:
        logger.exception("Qiniu SSO configuration is invalid")
        return HttpResponse("Qiniu SSO configuration is invalid", status=503)

    state = secrets.token_urlsafe(32)
    request.session[_STATE_SESSION_KEY] = state
    request.session[_NEXT_SESSION_KEY] = _safe_next(request)
    request.session.set_expiry(_STATE_TTL)
    query = urlencode({"client_id": settings.QINIU_SSO_CLIENT_ID, "redirect": callback_url, "state": state})
    return HttpResponseRedirect(f"{_sso_host()}?{query}")


@require_GET
def qiniu_callback(request):
    """Validate the callback, resolve the user, and create a Django session."""
    expected_state = request.session.pop(_STATE_SESSION_KEY, None)
    next_path = request.session.pop(_NEXT_SESSION_KEY, "/")
    state = request.GET.get("state")
    encrypted_token = request.GET.get("token")
    if not expected_state or not state or not secrets.compare_digest(str(expected_state), str(state)):
        return HttpResponse("Invalid SSO state", status=403)
    if not encrypted_token:
        return HttpResponse("Invalid SSO token", status=400)

    try:
        email = _fetch_user_email(encrypted_token)
        username = _email_to_username(email)
        user, created = Users.objects.get_or_create(
            username=username,
            defaults={"email": email, "display": username, "is_active": True},
        )
        if not created and user.email and user.email.strip().lower() != email:
            return HttpResponse("SSO username is already bound to another email", status=403)
        if not user.is_active:
            return HttpResponse("SSO user is disabled", status=403)
        changed = []
        if user.email != email:
            user.email = email
            changed.append("email")
        if not user.display:
            user.display = username
            changed.append("display")
        if created:
            init_user(user)
        elif changed:
            user.save(update_fields=changed)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    except QiniuSSOError as exc:
        logger.warning("Qiniu SSO rejected: %s", exc)
        return HttpResponse(str(exc), status=403)
    except Exception:
        logger.exception("Qiniu SSO callback failed")
        return HttpResponse("Qiniu SSO login failed", status=503)

    return HttpResponseRedirect(next_path if next_path.startswith("/") else "/")


def qiniu_logout_url(request):
    """Return the provider logout URL for callers that need SSO logout."""
    target = request.build_absolute_uri("/login/")
    parsed = urlsplit(target)
    if parsed.scheme != "https" or parsed.query or parsed.fragment:
        return "/login/"
    return f"{_sso_host()}/signout?{urlencode({'redirect': target})}"


def email_digest(email):
    return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()
