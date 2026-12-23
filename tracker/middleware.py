from django.conf import settings


class RealIPMiddleware:
    """Behind our own reverse proxy every request arrives from the proxy's address, which would make the sign-in and
    sign-up limits shared by everyone. Trust the proxy's X-Real-IP only when told to, and only when the app is not
    reachable except through that proxy."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        real = request.META.get("HTTP_X_REAL_IP", "").strip()
        if settings.TRUST_PROXY and real:
            request.META["REMOTE_ADDR"] = real
        return self.get_response(request)
