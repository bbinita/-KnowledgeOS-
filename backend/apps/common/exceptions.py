import logging

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("apps.common")


class Conflict(APIException):
    """HTTP 409 for requests that clash with existing state (e.g. duplicate upload)."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with existing data."
    api_code = "conflict"

    def __init__(self, detail=None, extra: dict | None = None):
        super().__init__(detail)
        self.extra = extra or {}


class InvalidCredentials(APIException):
    """HTTP 401 that survives DRF's session-auth 401→403 rewrite.

    DRF rewrites AuthenticationFailed to 403 because SessionAuthentication
    cannot send a WWW-Authenticate header. Login failures are still 401.
    """

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid email or password."
    api_code = "invalid_credentials"


class ServiceUnavailable(APIException):
    """HTTP 503 for a dependency the user can retry (e.g. the LLM provider)."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "The service is temporarily unavailable."
    api_code = "service_unavailable"

    def __init__(self, detail=None, *, api_code: str | None = None):
        super().__init__(detail)
        if api_code:
            self.api_code = api_code


def api_exception_handler(exc, context):
    """Normalise every API error into one envelope:

    {"error": {"message": str, "code": str, "fields": {...}?}}
    """
    response = exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled API exception", exc_info=exc)
        return Response(
            {"error": {"message": "Internal server error.", "code": "server_error"}},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    data = response.data
    payload: dict = {
        "code": getattr(exc, "api_code", "request_failed"),
        "message": "Request failed.",
    }

    if isinstance(data, dict) and set(data) == {"detail"}:
        payload["message"] = str(data["detail"])
    elif isinstance(data, dict):
        payload["message"] = "Validation failed."
        payload["fields"] = data
    elif isinstance(data, list):
        payload["message"] = "; ".join(str(item) for item in data)
    else:
        payload["message"] = str(data)

    if isinstance(exc, Conflict):
        payload.update(exc.extra)

    response.data = {"error": payload}
    return response
