"""Feedback recording service emitting structured audit events."""

from app.core.logging import get_logger
from app.schemas.api_schemas import FeedbackRequest, FeedbackResponse

logger = get_logger(__name__)


class FeedbackService:
    """Records employee quality feedback via structured telemetry logs."""

    def record_feedback(self, request: FeedbackRequest) -> FeedbackResponse:
        """Emit feedback audit log event without requiring an MVP database."""
        logger.info(
            "user_feedback request_id=%s rating=%s category=%s has_comment=%s",
            request.request_id,
            request.rating,
            request.category or "none",
            bool(request.comment),
        )
        return FeedbackResponse(status="recorded", request_id=request.request_id)
