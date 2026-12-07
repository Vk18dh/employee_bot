"""Employee HR Policy Chat endpoint."""

from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_chat_service, get_employee_user, get_request_id
from app.models.domain import UserContext
from app.schemas.api_schemas import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def ask_policy_question(
    payload: ChatRequest,
    user_context: Annotated[UserContext, Depends(get_employee_user)],
    request_id: Annotated[str, Depends(get_request_id)],
    chat_service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatResponse:
    """Answer an employee HR policy question strictly grounded in indexed documents."""
    return await anyio.to_thread.run_sync(
        chat_service.handle_question,
        payload,
        user_context,
        request_id,
    )
