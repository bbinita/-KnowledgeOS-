"""LLM-as-judge scoring for answer quality.

This is deliberately small and transparent. It is not a replacement for a
human reading the answers: a judge can be wrong, and a judge built on the same
provider as the generator shares its blind spots. The command stores the raw
judge output alongside the score so a reviewer can audit the decisions.
"""

import json
import re

from apps.integrations.llm import LLMError, get_chat_provider


class JudgeError(Exception):
    """The judge did not return usable JSON."""


JUDGE_SYSTEM_PROMPT = """You are a strict evaluation judge for a retrieval-grounded system.

You receive a question, the expected answer written by a human, the generated
answer, and the passages that the generated answer cited.

Return a JSON object with exactly these keys:
- "faithfulness": number 0.0-1.0 — are the answer's factual claims supported by
  the cited passages?
- "relevance": number 0.0-1.0 — does the answer address the question asked?
- "completeness": number 0.0-1.0 — does it cover the important points in the
  expected answer?
- "citation_support": number 0.0-1.0 — do the cited passages actually support
  the sentences that cite them?
- "unsupported_claims": array of short strings, one per claim that is not
  supported by the cited passages
- "notes": one short sentence

Judge only against the supplied passages and expected answer. Do not use outside
knowledge. If the generated answer is an explicit insufficient-evidence message,
score relevance and completeness against the expected answer but do not invent
support. Return JSON only, no markdown or commentary."""


def judge_answer(
    *,
    question: str,
    expected_answer: str,
    answer: str,
    citations: list[dict],
) -> dict:
    provider = get_chat_provider()
    payload = {
        "question": question,
        "expected_answer": expected_answer,
        "generated_answer": answer,
        "cited_passages": citations,
    }
    completion = provider.complete(
        system=JUDGE_SYSTEM_PROMPT,
        user=json.dumps(payload, ensure_ascii=False),
        temperature=0.0,
        max_tokens=500,
    )
    data = _parse_json(completion.text)
    scores = {
        "faithfulness": _score(data.get("faithfulness")),
        "relevance": _score(data.get("relevance")),
        "completeness": _score(data.get("completeness")),
        "citation_support": _score(data.get("citation_support")),
    }
    if any(value is None for value in scores.values()):
        raise JudgeError(f"The judge returned invalid scores: {completion.text[:400]}")
    unsupported = data.get("unsupported_claims")
    return {
        "scores": scores,
        "unsupported_claims": [str(item)[:300] for item in unsupported if str(item).strip()][:10]
        if isinstance(unsupported, list)
        else [],
        "notes": str(data.get("notes") or "")[:500],
        "judge_model": completion.model,
        "judge_tokens": completion.total_tokens,
    }


def _parse_json(text: str) -> dict:
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise JudgeError(f"The judge did not return valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise JudgeError("The judge returned JSON that is not an object.")
    return data


def _score(value) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if not isinstance(value, (int, float)):
        return None
    number = float(value)
    if 0.0 <= number <= 1.0:
        return number
    # Accept a 1-5 scale from a model that ignored the instruction.
    if 1.0 < number <= 5.0:
        return (number - 1.0) / 4.0
    return None


__all__ = ["JUDGE_SYSTEM_PROMPT", "JudgeError", "judge_answer", "LLMError"]
