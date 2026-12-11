import base64
import binascii
import hmac
import os
from asgiref.sync import iscoroutinefunction
from django.http import HttpResponse
from django.utils.decorators import sync_and_async_middleware

def rejection(request):
    if os.getenv("STAGING_ACCESS_ENABLED") != "1" or request.path in ("/health/live/", "/health/ready/"):
        return None
    secret = os.getenv("STAGING_ACCESS_PASSWORD", "")
    # Only the staging middleware may consume the Worker-to-Render credential.
    # Using a dedicated header also makes older backend revisions fail closed.
    transport = request.META.pop("HTTP_X_NESTLY_STAGING_TRANSPORT", "")
    auth = request.META.get("HTTP_AUTHORIZATION", "")
    if transport and len(transport) < 8192:
        try:
            decoded_secret = base64.b64decode(transport, validate=True)
            if secret and hmac.compare_digest(decoded_secret, secret.encode()):
                request.META.pop("HTTP_AUTHORIZATION", None)
                return None
        except (ValueError, binascii.Error):
            pass
    try:
        decoded = base64.b64decode(auth[6:], validate=True).decode() if auth.startswith("Basic ") else ""
        username, _, password = decoded.partition(":")
        if secret and username == "nestly" and hmac.compare_digest(password.encode(), secret.encode()):
            # Consume the transport credential here. In public preview the
            # Worker supplies it even for anonymous visitors, so it must never
            # be available to an application authentication backend.
            request.META.pop("HTTP_AUTHORIZATION", None)
            return None
    except (ValueError, UnicodeError, binascii.Error):
        pass
    response = HttpResponse("Restricted staging environment", status=401)
    response["WWW-Authenticate"] = 'Basic realm="Nestly staging"'
    response["Cache-Control"] = "no-store"
    return response

@sync_and_async_middleware
def StagingAccessMiddleware(get_response):
    if iscoroutinefunction(get_response):
        async def middleware(request):
            denied = rejection(request)
            return denied if denied is not None else await get_response(request)
    else:
        def middleware(request):
            denied = rejection(request)
            return denied if denied is not None else get_response(request)
    return middleware
