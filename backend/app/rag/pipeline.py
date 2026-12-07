"""RAG pipeline coordinating retrieval, context assembly, and grounded LLM generation."""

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
