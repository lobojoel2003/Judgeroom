"""Sign-in links for judges and committee members.

Judges sign in by tapping a link on their phone instead of choosing a password.
A link is a signed, expiring token tied to the user's current password hash, so
setting a password or pressing "reset link" invalidates every earlier link.
"""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.urls import reverse

SALT = "judgeroom.accounts.login-link"


def _fingerprint(user) -> str:
    return hashlib.sha256(f"{user.pk}:{user.password}".encode()).hexdigest()[:16]


def make_login_token(user) -> str:
    return signing.dumps({"u": user.pk, "f": _fingerprint(user)}, salt=SALT, compress=True)


def read_login_token(token: str):
    """Return the user for a valid token, or ``None``."""
    max_age = settings.JUDGEROOM_INVITE_MAX_AGE_DAYS * 24 * 60 * 60
    try:
        data = signing.loads(token, salt=SALT, max_age=max_age)
    except signing.BadSignature:
        return None
    user = get_user_model().objects.filter(pk=data.get("u"), is_active=True).first()
    if user is None or _fingerprint(user) != data.get("f"):
        return None
    return user


def login_url(user, request=None) -> str:
    path = reverse("accounts:link-login", args=[make_login_token(user)])
    if settings.JUDGEROOM_PUBLIC_URL:
        return settings.JUDGEROOM_PUBLIC_URL + path
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def reset_login_links(user) -> None:
    """Invalidate all existing sign-in links for a user without a password."""
    if not user.has_usable_password():
        user.set_unusable_password()
        user.save(update_fields=["password"])
