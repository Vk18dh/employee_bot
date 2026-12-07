"""Employee response feedback endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_employee_user, get_feedback_service
from app.models.domain import UserContext
from app.schemas.api_schemas import FeedbackRequest, FeedbackResponse
from app.services.feedback_service import FeedbackService

router = APIRouter(prefix="/feedback", tags=["Feedback"])


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_202_ACCEPTED)
async def submit_feedback(
    payload: FeedbackRequest,
    _user: Annotated[UserContext, Depends(get_employee_user)],
    feedback_service: Annotated[FeedbackService, Depends(get_feedback_service)],
) -> FeedbackResponse:
    """Record employee feedback tied to a chat response request_id."""
    return feedback_service.record_feedback(payload)
