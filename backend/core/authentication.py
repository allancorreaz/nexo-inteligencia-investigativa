from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


class ExpiringTokenAuthentication(TokenAuthentication):
    """DRF token authentication with a bounded server-side lifetime."""

    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        ttl_seconds = int(getattr(settings, "NEXO_TOKEN_TTL_SECONDS", 43200))
        if ttl_seconds <= 0:
            raise AuthenticationFailed("A validade do token está configurada incorretamente.")
        if token.created <= timezone.now() - timedelta(seconds=ttl_seconds):
            token.delete()
            raise AuthenticationFailed("Token expirado. Entre novamente no NEXO.")
        return user, token
