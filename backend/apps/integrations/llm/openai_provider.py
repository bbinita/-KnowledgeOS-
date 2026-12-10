import logging
import time

from django.conf import settings

from .base import ChatProvider, ChatResult, LLMError, LLMNotConfigured

logger = logging.getLogger("apps.integrations.llm")


class OpenAIChatProvider(ChatProvider):
    """OpenAI-compatible chat completions.

    The same class talks to OpenAI, Groq, Gemini's OpenAI compatibility layer
    and Ollama. Only `OPENAI_BASE_URL`, `OPENAI_CHAT_MODEL` and the key change.
    """

    def __init__(self) -> None:
        self.model = settings.OPENAI_CHAT_MODEL
        self._client = None

    def _get_client(self):
        if not settings.OPENAI_API_KEY:
            raise LLMNotConfigured(
                "Answer generation is not configured. Add OPENAI_API_KEY to .env, "
                "or switch RAG_CHAT_PROVIDER to a local provider."
            )
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=settings.OPENAI_API_KEY,
                base_url=settings.OPENAI_BASE_URL or None,
                timeout=settings.OPENAI_TIMEOUT_SECONDS,
                max_retries=1,
            )
        return self._client

    def complete(
        self,
        *,
        system: str,
        user: str,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult:
        client = self._get_client()
        started = time.perf_counter()

        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as exc:
            raise self._translate_error(exc) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)
        if not response.choices:
            raise LLMError("The AI provider returned an empty response.", retryable=True)

        text = (response.choices[0].message.content or "").strip()
        usage = response.usage
        result = ChatResult(
            text=text,
            model=response.model or self.model,
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
            total_tokens=getattr(usage, "total_tokens", None),
            latency_ms=latency_ms,
        )

        if not text:
            raise LLMError(
                "The AI provider returned an empty answer. Try a different model "
                "or increase RAG_MAX_OUTPUT_TOKENS.",
                retryable=True,
            )

        logger.info(
            "llm.completed",
            extra={
                "model": result.model,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "latency_ms": result.latency_ms,
            },
        )
        return result

    def _translate_error(self, exc: Exception) -> LLMError:
        """Map SDK exceptions to messages that are useful without leaking secrets."""
        try:
            import openai
        except ImportError:  # pragma: no cover - dependency is installed
            return LLMError("The AI provider failed.", retryable=True)

        if isinstance(exc, openai.AuthenticationError):
            return LLMNotConfigured(
                "The AI provider rejected the API key. Check OPENAI_API_KEY in .env."
            )
        if isinstance(exc, openai.RateLimitError):
            return LLMError(
                "The AI provider is rate limiting requests. Wait a moment and try again.",
                retryable=True,
            )
        if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError)):
            return LLMError(
                "Could not reach the AI provider. Check your connection and try again.",
                retryable=True,
            )
        if isinstance(exc, openai.APIStatusError):
            request_id = getattr(exc, "request_id", None)
            logger.error(
                "llm.provider_error",
                extra={
                    "status_code": getattr(exc, "status_code", None),
                    "request_id": request_id,
                    "provider_message": str(exc)[:500],
                },
            )
            if exc.status_code in {429, 500, 502, 503, 504}:
                return LLMError(
                    "The AI provider is temporarily unavailable. Try again shortly.",
                    retryable=True,
                )
            return LLMError("The AI provider rejected the request.")
        logger.exception("llm.unexpected_error")
        return LLMError("The AI provider failed unexpectedly.", retryable=True)
