"""Rate limits for expensive or abuse-prone endpoints.

Throttle scopes are named so the rates can be tuned per environment without
editing view code. DRF stores counters in the configured cache; production uses
Redis so limits are shared across gunicorn workers, while tests use locmem.
"""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    """Login/registration attempts by client address."""

    scope = "auth"


class AskRateThrottle(UserRateThrottle):
    """Questions and chat turns, which trigger provider calls."""

    scope = "ask"


class UploadRateThrottle(UserRateThrottle):
    """Document uploads, which trigger ingestion and embedding work."""

    scope = "upload"


class ResearchRateThrottle(UserRateThrottle):
    """Brief/report generation, which fans out into several provider calls."""

    scope = "research"


class FeedbackRateThrottle(UserRateThrottle):
    """Feedback writes; cheap, but still an authenticated mutation."""

    scope = "feedback"
