import uuid

from fastapi import APIRouter, Depends, status

from app.config.internal import verify_internal_service_key
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService

router = APIRouter(
    prefix="/api/chat",
    tags=["chat"],
    dependencies=[Depends(verify_internal_service_key)],
)

chat_service = ChatService()


@router.post(
    "/projects/{project_id}/",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
)
async def chat(project_id: uuid.UUID, body: ChatRequest):
    """Send a message to the analytics assistant for a specific project."""
    reply = await chat_service.chat(message=body.message, project_id=project_id)
    return ChatResponse(reply=reply)
