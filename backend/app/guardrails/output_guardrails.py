"""Post-generation grounding, citation, conflict, and leakage guardrails."""

import re

from app.models.domain import GuardrailDecision, RetrievedChunk
from app.prompts.system_prompts import (
    CONFLICT_NOTICE_PREFIX,
    INSUFFICIENT_EVIDENCE_RESPONSE,
)

_LEAKAGE_MARKERS = ("<retrieved_policies>", "</retrieved_policies>", "SYSTEM_PROMPT_V1")
_NUMERIC_RULE_RE = re.compile(
    r"\b(\d+)\s+(days?|hours?|minutes?|weeks?|months?|years?|percent|%)\b",
    re.IGNORECASE,
)
_TOPIC_KEYWORDS = (
    "annual leave",
    "sick leave",
    "notice period",
    "work from home",
    "remote work",
    "grace period",
    "casual leave",
    "maternity",
    "paternity",
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_MODIFIER_CLAUSE_RE = re.compile(
    r"\b(carry\s*over|paid\s+out|payout|exceeding|within|prior|advance\s+notice|substitute)\b",
    re.IGNORECASE,
)


class OutputGuardrail:
    """Validates generated answers against retrieved evidence before returning to users."""

    def evaluate(
        self,
        answer_text: str,
        retrieved_chunks: list[RetrievedChunk],
    ) -> GuardrailDecision:
        """Verify non-empty grounding, prompt leakage, citations, and conflicting rules."""
        cleaned = answer_text.strip()
        if not retrieved_chunks:
            return GuardrailDecision(
                allowed=True,
                status="insufficient_evidence",
                sanitized_text=INSUFFICIENT_EVIDENCE_RESPONSE,
            )

        if not cleaned or any(marker in cleaned for marker in _LEAKAGE_MARKERS):
            return GuardrailDecision(
                allowed=True,
                status="insufficient_evidence",
                sanitized_text=INSUFFICIENT_EVIDENCE_RESPONSE,
                warnings=["Response failed output safety verification and was safely replaced."],
            )

        lowered = cleaned.lower()
        is_refusal = (
            "cannot find sufficient information" in lowered
            or "not contain sufficient information" in lowered
            or "contact human resources" in lowered
            or "contact hr" in lowered
        )
        if is_refusal and not _has_source_reference(cleaned, retrieved_chunks):
            return GuardrailDecision(
                allowed=True,
                status="insufficient_evidence",
                sanitized_text=cleaned,
            )

        warnings: list[str] = []
        status = "answered"

        if not _has_source_reference(cleaned, retrieved_chunks):
            top_source = retrieved_chunks[0].source_filename
            cleaned = f"{cleaned}\n\n[Source: {top_source}]"
            warnings.append(
                "Source citation was appended automatically from top retrieved context."
            )

        conflict_detail = _detect_numeric_conflict(retrieved_chunks)
        if conflict_detail:
            status = "policy_conflict"
            warnings.append(f"{CONFLICT_NOTICE_PREFIX} ({conflict_detail})")

        return GuardrailDecision(
            allowed=True,
            status=status,
            warnings=warnings,
            sanitized_text=cleaned,
        )


def _has_source_reference(answer_text: str, chunks: list[RetrievedChunk]) -> bool:
    """Check whether answer mentions at least one retrieved source filename."""
    lowered = answer_text.lower()
    return any(chunk.source_filename.lower() in lowered for chunk in chunks)


def _detect_numeric_conflict(chunks: list[RetrievedChunk]) -> str:
    """Detect divergent baseline numeric entitlements for the same policy topic across documents."""
    by_topic_unit: dict[tuple[str, str], dict[str, set[str]]] = {}
    for chunk in chunks:
        for sentence in _SENTENCE_SPLIT_RE.split(chunk.content):
            if _MODIFIER_CLAUSE_RE.search(sentence):
                continue
            lower_sentence = sentence.lower()
            matched_topics = [topic for topic in _TOPIC_KEYWORDS if topic in lower_sentence]
            if not matched_topics:
                continue
            for value, raw_unit in _NUMERIC_RULE_RE.findall(sentence):
                unit = raw_unit.lower().rstrip("s")
                for topic in matched_topics:
                    by_topic_unit.setdefault((topic, unit), {}).setdefault(
                        chunk.source_filename, set()
                    ).add(value)

    for (topic, unit), doc_values in by_topic_unit.items():
        if len(doc_values) < 2:
            continue
        distinct_sets = {frozenset(vals) for vals in doc_values.values()}
        if len(distinct_sets) > 1:
            docs = ", ".join(sorted(doc_values.keys()))
            return f"Differing '{unit}' figures for '{topic}' across: {docs}"
    return ""
