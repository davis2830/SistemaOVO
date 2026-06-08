"""Custom JWT authentication enforcing token invalidation rules.

Rejects access/refresh tokens when:

1. The user is inactive (``is_active=False``).
2. The token was issued *before* the user's ``password_changed_at`` —
   i.e. the password was rotated after the token was minted.

SimpleJWT's defaults validate signatures and expiry but never re-check
the user's state on each request, which means a stolen access token
remains valid for its full lifetime (15 min) even after the user is
disabled or the password is rotated.  That's the gap closed here.
"""
from datetime import datetime, timezone

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed


class StrictJWTAuthentication(JWTAuthentication):
    """JWT auth that also invalidates on password change / deactivation."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)

        if not user.is_active:
            raise AuthenticationFailed(
                "Cuenta desactivada.",
                code="user_inactive",
            )

        pwd_changed = getattr(user, "password_changed_at", None)
        if pwd_changed is not None:
            iat = validated_token.get("iat")
            if iat is not None:
                token_issued = datetime.fromtimestamp(int(iat), tz=timezone.utc)
                # Truncate to the second — SimpleJWT only stores integer seconds
                # in ``iat``, so we compare at the same resolution.
                pwd_changed_truncated = pwd_changed.replace(microsecond=0)
                if token_issued < pwd_changed_truncated:
                    raise AuthenticationFailed(
                        "Token inválido: la contraseña fue cambiada.",
                        code="password_changed",
                    )

        return user
