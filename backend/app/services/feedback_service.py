"""Feedback recording service emitting structured audit and telemetry events."""

from app.core.telemetry import record_feedback_telemetry
from app.schemas.api_schemas import FeedbackRequest, FeedbackResponse


class FeedbackService:
    """Records employee quality feedback via structured telemetry events."""

    def record_feedback(self, request: FeedbackRequest) -> FeedbackResponse:
        """Emit feedback telemetry event without requiring an MVP database."""
        record_feedback_telemetry(
            request_id=request.request_id,
            rating=request.rating,
            category=request.category,
            has_comment=bool(request.comment),
        )
        return FeedbackResponse(status="recorded", request_id=request.request_id)
