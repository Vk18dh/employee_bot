"""Chat orchestration service coordinating guardrails, RAG, and telemetry."""

from app.core.telemetry import LatencyTimer, RequestMetrics, record_chat_telemetry
from app.guardrails.input_guardrails import InputGuardrail
from app.guardrails.output_guardrails import OutputGuardrail
from app.models.domain import UserContext
from app.rag.pipeline import RAGPipeline, filter_used_citations, strip_inline_source_tags
from app.schemas.api_schemas import (
    ChatMetadataSchema,
    ChatRequest,
    ChatResponse,
    CitationSchema,
    TokenUsageSchema,
)
from app.utils.text import truncate_excerpt


class ChatService:
    """Coordinates employee Q&A requests across guardrails and the RAG pipeline."""

    def __init__(
        self,
        input_guardrail: InputGuardrail,
        output_guardrail: OutputGuardrail,
        rag_pipeline: RAGPipeline,
    ) -> None:
        self._input_guardrail = input_guardrail
        self._output_guardrail = output_guardrail
        self._rag_pipeline = rag_pipeline

    def handle_question(
        self,
        request: ChatRequest,
        user_context: UserContext,
        request_id: str,
    ) -> ChatResponse:
        """Validate question, run RAG pipeline, verify output, and record telemetry."""
        with LatencyTimer() as total_timer:
            input_decision = self._input_guardrail.evaluate(request.question)
            if not input_decision.allowed:
                response = ChatResponse(
                    request_id=request_id,
                    status=input_decision.status,  # type: ignore[arg-type]
                    answer=input_decision.reason,
                    citations=[],
                    warnings=[],
                    metadata=ChatMetadataSchema(total_latency_ms=total_timer.elapsed_ms),
                )
                record_chat_telemetry(
                    RequestMetrics(request_id=request_id, total_latency_ms=total_timer.elapsed_ms),
                    response.status,
                )
                return response

            history = [
                {"role": turn.role, "content": turn.content}
                for turn in request.conversation_history
            ]
            rag_result = self._rag_pipeline.run(
                question=input_decision.sanitized_text,
                user_context=user_context,
                conversation_history=history,
                policy_category=request.policy_category,
            )

            output_decision = self._output_guardrail.evaluate(
                answer_text=rag_result.answer,
                retrieved_chunks=rag_result.retrieved_chunks,
            )

            final_answer = output_decision.sanitized_text
            citations: list[CitationSchema] = []
            if output_decision.status in ("answered", "policy_conflict"):
                used_chunks = filter_used_citations(
                    final_answer,
                    rag_result.retrieved_chunks,
                )
                final_answer = strip_inline_source_tags(
                    final_answer,
                    rag_result.retrieved_chunks,
                )
                citations = [
                    CitationSchema(
                        document_id=chunk.document_id,
                        source_filename=chunk.source_filename,
                        page_number=chunk.page_number,
                        section_title=chunk.section_title,
                        excerpt=truncate_excerpt(chunk.content),
                        relevance_score=round(chunk.score, 4),
                    )
                    for chunk in used_chunks
                ]

        metrics = RequestMetrics(
            request_id=request_id,
            retrieval_latency_ms=rag_result.retrieval_latency_ms,
            llm_latency_ms=rag_result.llm_latency_ms,
            total_latency_ms=total_timer.elapsed_ms,
            prompt_tokens=rag_result.token_usage.prompt_tokens,
            completion_tokens=rag_result.token_usage.completion_tokens,
            total_tokens=rag_result.token_usage.total_tokens,
        )
        record_chat_telemetry(metrics, output_decision.status)

        return ChatResponse(
            request_id=request_id,
            status=output_decision.status,  # type: ignore[arg-type]
            answer=final_answer,
            citations=citations,
            warnings=output_decision.warnings,
            metadata=ChatMetadataSchema(
                retrieval_latency_ms=rag_result.retrieval_latency_ms,
                llm_latency_ms=rag_result.llm_latency_ms,
                total_latency_ms=total_timer.elapsed_ms,
                token_usage=TokenUsageSchema(
                    prompt_tokens=rag_result.token_usage.prompt_tokens,
                    completion_tokens=rag_result.token_usage.completion_tokens,
                    total_tokens=rag_result.token_usage.total_tokens,
                ),
            ),
        )
