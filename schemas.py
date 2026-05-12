from datetime import datetime
from pydantic import BaseModel


class WebSocketMessageCreate(BaseModel):
    type: str
    receiver_id: int
    content: str


class WebSocketEvent(BaseModel):
    type: str


class WebSocketConversationPayload(WebSocketEvent):
    participant_id: int


class WebSocketMessagesPayload(WebSocketEvent):
    conversation_id: int


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    receiver_id: int
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    id: int
    owner_id: int
    participant_id: int
    participant_name: str
    created_at: datetime
    last_message_at: datetime
    already_exists: bool


class ChatUserResponse(BaseModel):
    conversation_id: int
    user_id: int
    name: str
    email: str
    last_message: str
    last_message_time: datetime
