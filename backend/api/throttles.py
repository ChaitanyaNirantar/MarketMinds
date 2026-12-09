"""Basic process-local abuse protection; use a shared cache for multiple servers."""
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class LoginThrottle(SimpleRateThrottle):
    scope = "login"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class SignupThrottle(LoginThrottle):
    scope = "signup"


class AIThrottle(UserRateThrottle):
    scope = "ai"

    def allow_request(self, request, view):
        # Polling must not consume the generation quota.
        return request.method != "POST" or super().allow_request(request, view)
