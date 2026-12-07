"""RAG pipeline coordinating retrieval, context assembly, and grounded LLM generation."""

import re

from app.config.settings import AppSettings
from app.core.telemetry import LatencyTimer
from app.models.domain import RAGResult, RetrievedChunk, UserContext
from app.prompts.system_prompts import (
    INSUFFICIENT_EVIDENCE_RESPONSE,
    SYSTEM_PROMPT_V1,
    build_user_prompt,
)
from app.rag.context_builder import ContextBuilder
from app.rag.llm_client import LLMClient
from app.retrieval.search_retriever import SearchRetriever
from app.utils.tokens import count_tokens

_MAX_HISTORY_TURNS = 6
_MAX_HISTORY_TOKENS = 500
_PAGE_REF_RE = re.compile(r"page\s+(\d+)", re.IGNORECASE)
_BRACKET_SOURCE_RE = re.compile(r"\[(?:Source:\s*)?([^\]]+)\]", re.IGNORECASE)
_INLINE_SOURCE_TAG_RE = re.compile(r"[ \t]*\[Source:\s*[^\]]+\]", re.IGNORECASE)


class RAGPipeline:
    """Executes retrieval-augmented answer generation strictly grounded in policy chunks."""

    def __init__(
        self,
        settings: AppSettings,
        retriever: SearchRetriever,
        llm_client: LLMClient,
    ) -> None:
        self._retriever = retriever
        self._llm_client = llm_client
        self._context_builder = ContextBuilder(max_context_tokens=settings.MAX_CONTEXT_TOKENS)

    def run(
        self,
        question: str,
        user_context: UserContext,
        conversation_history: list[dict[str, str]] | None = None,
        policy_category: str | None = None,
    ) -> RAGResult:
        """Retrieve relevant policy chunks and generate a grounded response."""
        with LatencyTimer() as retrieval_timer:
            retrieval_query = _contextualize_query(question, conversation_history or [])
            retrieved = self._retriever.retrieve(
                query=retrieval_query,
                user_context=user_context,
                policy_category=policy_category,
            )

        if not retrieved:
            return RAGResult(
                status="insufficient_evidence",
                answer=INSUFFICIENT_EVIDENCE_RESPONSE,
                retrieved_chunks=[],
                retrieval_latency_ms=retrieval_timer.elapsed_ms,
                llm_latency_ms=0,
            )

        context_xml, included_chunks = self._context_builder.build(retrieved)
        messages = _assemble_messages(
            context_xml=context_xml,
            question=question,
            history=conversation_history or [],
        )

        with LatencyTimer() as llm_timer:
            answer, token_usage = self._llm_client.generate(messages)

        return RAGResult(
            status="answered",
            answer=answer,
            retrieved_chunks=included_chunks,
            token_usage=token_usage,
            retrieval_latency_ms=retrieval_timer.elapsed_ms,
            llm_latency_ms=llm_timer.elapsed_ms,
        )


def _contextualize_query(question: str, history: list[dict[str, str]]) -> str:
    """Append the most recent prior user topic if the current query is a short follow-up."""
    if not history or len(question.split()) > 6:
        return question
    prior_users = [turn["content"] for turn in history if turn.get("role") == "user"]
    if not prior_users:
        return question
    return f"{prior_users[-1]} {question}"


def _assemble_messages(
    context_xml: str,
    question: str,
    history: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Build bounded chat messages with isolated system prompt and context tags."""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT_V1}]

    bounded_history = history[-_MAX_HISTORY_TURNS:]
    kept_history: list[dict[str, str]] = []
    history_tokens = 0
    for turn in reversed(bounded_history):
        role = turn.get("role", "")
        content = turn.get("content", "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        t_count = count_tokens(content)
        if history_tokens + t_count > _MAX_HISTORY_TOKENS:
            break
        kept_history.append({"role": role, "content": content})
        history_tokens += t_count

    messages.extend(reversed(kept_history))
    messages.append(
        {
            "role": "user",
            "content": build_user_prompt(context_xml=context_xml, user_question=question),
        }
    )
    return messages


def deduplicate_citations(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """Deduplicate retrieved chunks by (source_filename, page_number), keeping top score."""
    seen: set[tuple[str, int | None]] = set()
    unique: list[RetrievedChunk] = []
    for chunk in sorted(chunks, key=lambda item: item.score, reverse=True):
        key = (chunk.source_filename, chunk.page_number)
        if key not in seen:
            seen.add(key)
            unique.append(chunk)
    return unique


def filter_used_citations(
    answer_text: str,
    chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Return deduplicated chunks that were actually cited in the generated answer."""
    if not chunks:
        return []

    unique = deduplicate_citations(chunks)
    bracket_refs = _BRACKET_SOURCE_RE.findall(answer_text)
    matched: list[RetrievedChunk] = []

    if bracket_refs:
        matched = _match_bracket_citations(bracket_refs, unique)

    if not matched:
        lowered_answer = answer_text.lower()
        matched = [
            chunk for chunk in unique if chunk.source_filename.lower() in lowered_answer
        ]
        # For non-paginated docs (DOCX/TXT) mentioned in prose, keep top match per file
        matched = _keep_one_per_file_when_unpaginated(matched)

    return matched or [unique[0]]


def strip_inline_source_tags(
    answer_text: str,
    chunks: list[RetrievedChunk],
) -> str:
    """Remove inline [Source: ...] / [filename] tags from answer prose after citation extraction."""
    cleaned = _INLINE_SOURCE_TAG_RE.sub("", answer_text)
    if chunks:
        filenames = [re.escape(chunk.source_filename) for chunk in chunks if chunk.source_filename]
        if filenames:
            bare_file_re = re.compile(
                r"[ \t]*\[[^\]]*(?:" + "|".join(filenames) + r")[^\]]*\]",
                re.IGNORECASE,
            )
            cleaned = bare_file_re.sub("", cleaned)
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _match_bracket_citations(
    bracket_refs: list[str],
    unique_chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Match explicit [Source: filename, Page N] citations precisely."""
    selected: list[RetrievedChunk] = []
    seen_keys: set[tuple[str, int | None]] = set()

    for ref in bracket_refs:
        ref_lower = ref.lower()
        page_match = _PAGE_REF_RE.search(ref)
        cited_page = int(page_match.group(1)) if page_match else None

        for chunk in unique_chunks:
            if chunk.source_filename.lower() not in ref_lower:
                continue
            if cited_page is not None and chunk.page_number != cited_page:
                continue
            if cited_page is None and chunk.section_title:
                if chunk.section_title.lower() not in ref_lower and any(
                    other.source_filename == chunk.source_filename
                    and other.section_title
                    and other.section_title.lower() in ref_lower
                    for other in unique_chunks
                ):
                    continue
            key = (chunk.source_filename, chunk.page_number)
            if key not in seen_keys:
                seen_keys.add(key)
                selected.append(chunk)
            if cited_page is None:
                break

    return selected


def _keep_one_per_file_when_unpaginated(
    chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Ensure DOCX/TXT files without page numbers do not repeat per chunk."""
    seen_files: set[str] = set()
    kept: list[RetrievedChunk] = []
    for chunk in chunks:
        if chunk.page_number is None:
            if chunk.source_filename in seen_files:
                continue
            seen_files.add(chunk.source_filename)
        kept.append(chunk)
    return kept
