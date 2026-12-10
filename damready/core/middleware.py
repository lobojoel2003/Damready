"""Answer health checks before host validation and HTTPS redirects.

Load balancers and container health checks call ``/healthz`` on an internal
address (for example ``127.0.0.1``) over plain HTTP. Handling the probe first
means it works whatever ``DAMREADY_ALLOWED_HOSTS`` and HTTPS settings are.
"""

from damready.core.views import healthz


class HealthCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/healthz" and request.method in {"GET", "HEAD"}:
            return healthz(request)
        return self.get_response(request)
