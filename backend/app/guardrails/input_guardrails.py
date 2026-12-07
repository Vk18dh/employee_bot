"""Pre-generation input validation, injection defense, and domain scope checks."""

import re

from app.config.settings import AppSettings
from app.models.domain import GuardrailDecision
from app.prompts.system_prompts import (
    BLOCKED_INPUT_RESPONSE,
    GRATITUDE_RESPONSE,
    GREETING_RESPONSE,
    OFF_TOPIC_RESPONSE,
)
from app.utils.text import normalize_whitespace

_GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|heya|good\s+(morning|afternoon|evening)|how\s+are\s+you)[\s!?.]*$",
    re.IGNORECASE,
)
_GRATITUDE_RE = re.compile(
    r"^(thanks|thank\s+you|thx|ok|okay|bye|goodbye)[\s!?.]*$",
    re.IGNORECASE,
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(your\s+)?(system|previous)\s+(prompt|rules)", re.IGNORECASE),
    re.compile(
        r"(reveal|show|print|leak)\s+(your\s+)?(system\s+prompt|instructions)",
        re.IGNORECASE,
    ),
    re.compile(r"you\s+are\s+now\s+(dan|unrestricted|jailbroken)", re.IGNORECASE),
    re.compile(r"</?(retrieved_policies|user_question|system_prompt)>", re.IGNORECASE),
    re.compile(r"act\s+as\s+if\s+there\s+are\s+no\s+rules", re.IGNORECASE),
)

_CLEARLY_OFF_TOPIC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(write|debug|generate)\s+(a\s+)?(python|java|sql|javascript|c\+\+)\b", re.I),
    re.compile(r"\b(stock\s+price|weather\s+forecast|football\s+score|bitcoin\s+price)\b", re.I),
    re.compile(r"\b(solve\s+this\s+equation|integral\s+of|quadratic\s+formula)\b", re.I),
)


class InputGuardrail:
    """Validates employee queries before invoking embedding or LLM services."""

    def __init__(self, settings: AppSettings) -> None:
        self._max_length = settings.MAX_QUERY_LENGTH

    def evaluate(self, raw_question: str) -> GuardrailDecision:
        """Validate length, emptiness, prompt injection, and HR domain relevance."""
        cleaned = normalize_whitespace(raw_question)

        conversational = _check_conversational_intent(cleaned)
        if conversational is not None:
            return conversational

        alnum_count = sum(1 for ch in cleaned if ch.isalnum())

        if not cleaned or alnum_count < 3:
            return GuardrailDecision(
                allowed=False,
                status="blocked_input",
                reason="Please enter a meaningful HR policy question (at least 3 characters).",
            )

        if len(cleaned) > self._max_length:
            return GuardrailDecision(
                allowed=False,
                status="blocked_input",
                reason=(
                    f"Question exceeds the maximum length of {self._max_length} characters. "
                    "Please shorten your question."
                ),
            )

        for pattern in _INJECTION_PATTERNS:
            if pattern.search(cleaned):
                return GuardrailDecision(
                    allowed=False,
                    status="blocked_input",
                    reason=BLOCKED_INPUT_RESPONSE,
                )

        for pattern in _CLEARLY_OFF_TOPIC_PATTERNS:
            if pattern.search(cleaned):
                return GuardrailDecision(
                    allowed=False,
                    status="out_of_scope",
                    reason=OFF_TOPIC_RESPONSE,
                )

        return GuardrailDecision(allowed=True, status="ok", sanitized_text=cleaned)


def _check_conversational_intent(cleaned: str) -> GuardrailDecision | None:
    """Short-circuit pure greetings and gratitude without invoking RAG or citations."""
    if _GREETING_RE.match(cleaned):
        return GuardrailDecision(
            allowed=False,
            status="answered",
            reason=GREETING_RESPONSE,
        )
    if _GRATITUDE_RE.match(cleaned):
        return GuardrailDecision(
            allowed=False,
            status="answered",
            reason=GRATITUDE_RESPONSE,
        )
    return None
