from datetime import datetime
from typing import Dict, List

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine
from models import Conversation, Message, User
from schemas import (
    ChatUserResponse,
    ConversationResponse,
    MessageResponse,
    WebSocketConversationPayload,
    WebSocketEvent,
    WebSocketMessageCreate,
    WebSocketMessagesPayload,
)

app = FastAPI(title="KisanSetu Chat API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


def get_user(db: Session, user_id: int) -> User | None:
    return db.query(User).filter(User.user_id == user_id).first()


def get_or_create_conversation(db: Session, owner_id: int, participant_id: int) -> tuple[Conversation, bool]:
    user1_id = min(owner_id, participant_id)
    user2_id = max(owner_id, participant_id)

    conversation = db.query(Conversation).filter(
        Conversation.user1_id == user1_id,
        Conversation.user2_id == user2_id,
    ).first()

    if conversation:
        return conversation, True

    conversation = Conversation(user1_id=user1_id, user2_id=user2_id)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation, False


def create_message(db: Session, sender_id: int, receiver_id: int, content: str) -> Message:
    if sender_id == receiver_id:
        raise HTTPException(status_code=400, detail="Sender and receiver cannot be the same user")

    sender = get_user(db, sender_id)
    receiver = get_user(db, receiver_id)

    if not sender or not receiver:
        raise HTTPException(status_code=404, detail="Sender or receiver not found")

    cleaned_content = content.strip()
    if not cleaned_content:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    conversation, _ = get_or_create_conversation(db, sender_id, receiver_id)
    message = Message(
        conversation_id=conversation.id,
        sender_id=sender_id,
        receiver_id=receiver_id,
        content=cleaned_content,
    )

    conversation.last_message_at = datetime.utcnow()
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def get_other_user_id(conversation: Conversation, owner_id: int) -> int:
    return conversation.user2_id if conversation.user1_id == owner_id else conversation.user1_id


def resolve_receiver_id(message: Message, conversation: Conversation | None = None) -> int | None:
    receiver_id = getattr(message, "receiver_id", None)
    if receiver_id is not None:
        return receiver_id

    if conversation is None:
        return None

    if message.sender_id == conversation.user1_id:
        return conversation.user2_id

    return conversation.user1_id


def serialize_message(message: Message, conversation: Conversation | None = None) -> dict:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "receiver_id": resolve_receiver_id(message, conversation),
        "content": message.content,
        "created_at": message.created_at.isoformat(),
    }


def serialize_conversation(
    conversation: Conversation,
    owner_id: int,
    participant_id: int,
    participant_name: str,
    already_exists: bool,
) -> dict:
    return ConversationResponse(
        id=conversation.id,
        owner_id=owner_id,
        participant_id=participant_id,
        participant_name=participant_name,
        created_at=conversation.created_at,
        last_message_at=conversation.last_message_at,
        already_exists=already_exists,
    ).model_dump(mode="json")


def get_chat_users_data(db: Session, owner_id: int) -> list[dict]:
    owner = get_user(db, owner_id)
    if not owner:
        raise HTTPException(status_code=404, detail="Owner not found")

    conversations = db.query(Conversation).filter(
        (Conversation.user1_id == owner_id) | (Conversation.user2_id == owner_id)
    ).order_by(Conversation.last_message_at.desc()).all()

    result = []
    for conversation in conversations:
        other_user_id = get_other_user_id(conversation, owner_id)
        other_user = get_user(db, other_user_id)
        if not other_user:
            continue

        last_message = db.query(Message).filter(
            Message.conversation_id == conversation.id
        ).order_by(Message.created_at.desc()).first()

        result.append(
            ChatUserResponse(
                conversation_id=conversation.id,
                user_id=other_user.user_id,
                name=other_user.full_name,
                email=other_user.email,
                last_message=last_message.content if last_message else "",
                last_message_time=conversation.last_message_at,
            ).model_dump(mode="json")
        )

    return result


def get_messages_data(db: Session, conversation_id: int) -> list[dict]:
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = db.query(Message).filter(
        Message.conversation_id == conversation.id
    ).order_by(Message.created_at.asc()).all()

    return [serialize_message(message, conversation) for message in messages]


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: Dict[int, List[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.setdefault(user_id, []).append(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket) -> None:
        connections = self.active_connections.get(user_id, [])
        if websocket in connections:
            connections.remove(websocket)
        if not connections and user_id in self.active_connections:
            del self.active_connections[user_id]

    async def send_to_user(self, user_id: int, payload: dict) -> None:
        for connection in list(self.active_connections.get(user_id, [])):
            await connection.send_json(payload)

    async def broadcast_message(self, sender_id: int, receiver_id: int, payload: dict) -> None:
        for user_id in {sender_id, receiver_id}:
            await self.send_to_user(user_id, payload)


manager = ConnectionManager()


async def send_error(websocket: WebSocket, message: str) -> None:
    await websocket.send_json({"type": "error", "message": message})


@app.websocket("/ws/chat/{user_id}")
async def websocket_chat(user_id: int, websocket: WebSocket):
    db = SessionLocal()
    try:
        user = get_user(db, user_id)
        if not user:
            await websocket.close(code=1008, reason="User not found")
            return

        await manager.connect(user_id, websocket)
        await websocket.send_json(
            {
                "type": "connection_established",
                "user_id": user_id,
                "available_events": [
                    "get_chat_users",
                    "get_or_create_conversation",
                    "get_messages",
                    "send_message",
                ],
            }
        )

        while True:
            raw_payload = await websocket.receive_json()

            try:
                event = WebSocketEvent.model_validate(raw_payload)
            except ValidationError:
                await send_error(websocket, "Invalid payload. Missing event type.")
                continue

            try:
                if event.type == "get_chat_users":
                    await websocket.send_json(
                        {
                            "type": "chat_users",
                            "data": get_chat_users_data(db, user_id),
                        }
                    )

                elif event.type == "get_or_create_conversation":
                    payload = WebSocketConversationPayload.model_validate(raw_payload)
                    if payload.participant_id == user_id:
                        await send_error(websocket, "A user cannot start a conversation with themselves")
                        continue

                    participant = get_user(db, payload.participant_id)
                    if not participant:
                        await send_error(websocket, "Participant not found")
                        continue

                    conversation, already_exists = get_or_create_conversation(db, user_id, payload.participant_id)
                    await websocket.send_json(
                        {
                            "type": "conversation",
                            "data": serialize_conversation(
                                conversation=conversation,
                                owner_id=user_id,
                                participant_id=payload.participant_id,
                                participant_name=participant.full_name,
                                already_exists=already_exists,
                            ),
                        }
                    )

                elif event.type == "get_messages":
                    payload = WebSocketMessagesPayload.model_validate(raw_payload)
                    await websocket.send_json(
                        {
                            "type": "messages",
                            "conversation_id": payload.conversation_id,
                            "data": get_messages_data(db, payload.conversation_id),
                        }
                    )

                elif event.type == "send_message":
                    payload = WebSocketMessageCreate.model_validate(raw_payload)
                    message = create_message(
                        db=db,
                        sender_id=user_id,
                        receiver_id=payload.receiver_id,
                        content=payload.content,
                    )
                    outgoing_payload = {
                        "type": "new_message",
                        "message": serialize_message(message),
                    }
                    await manager.broadcast_message(user_id, payload.receiver_id, outgoing_payload)

                else:
                    await send_error(
                        websocket,
                        "Unsupported event type. Use get_chat_users, get_or_create_conversation, get_messages, or send_message.",
                    )

            except ValidationError:
                await send_error(websocket, f"Invalid payload for event '{event.type}'.")
            except HTTPException as exc:
                await send_error(websocket, exc.detail)

    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)
    finally:
        manager.disconnect(user_id, websocket)
        db.close()


@app.get("/")
def root():
    return {
        "message": "Messaging backend is running in WebSocket mode",
        "websocket": "/ws/chat/{user_id}",
        "events": [
            "get_chat_users",
            "get_or_create_conversation",
            "get_messages",
            "send_message",
        ],
    }
