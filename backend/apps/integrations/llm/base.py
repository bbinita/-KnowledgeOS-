from abc import ABC, abstractmethod
from dataclasses import dataclass


class LLMError(Exception):
    """A generation failure with a message safe to show to an end user."""

    def __init__(self, message: str, *, retryable: bool = False):
        self.message = message
        self.retryable = retryable
        super().__init__(message)


class LLMNotConfigured(LLMError):
    """Raised when the provider has no key/endpoint, so the request cannot run."""


@dataclass(frozen=True)
class ChatResult:
    text: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    latency_ms: int


class ChatProvider(ABC):
    @abstractmethod
    def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult:
        """Generate one assistant response from a system and user message."""
