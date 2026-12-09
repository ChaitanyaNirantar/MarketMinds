from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class LoginThrottle(AnonRateThrottle):
    scope = "login"


class AIThrottle(UserRateThrottle):
    scope = "ai"

    def allow_request(self, request, view):
        # The SPA polls job history; only starting a generation consumes quota.
        return request.method != "POST" or super().allow_request(request, view)
