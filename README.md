# Kisan Setu Message Feature

A real-time messaging backend for the Kisan Setu platform built using FastAPI, WebSockets, SQLAlchemy, and PostgreSQL.

This service allows farmers, wholesalers, and buyers to chat directly without middlemen.

---

# Features

- Real-time chat using WebSockets
- One-to-one conversations between users
- Automatically creates conversations if they do not exist
- Stores messages in PostgreSQL
- Fetch chat users and recent messages
- Uses the existing `users` table from the main Kisan Setu backend
- Deployable separately from the main Java Spring Boot backend

---

# Tech Stack

- Python
- FastAPI
- WebSockets
- SQLAlchemy
- PostgreSQL
- Uvicorn

---

# Project Structure

```text
.
├── main.py
├── database.py
├── models.py
├── schemas.py
├── requirements.txt
├── Dockerfile
└── README.md
```

---

# Setup Locally

## 1. Clone the Repository

```bash
git clone https://github.com/palpatel0504/kisan-setu-message-feature.git
cd kisan-setu-message-feature
```

## 2. Create Virtual Environment

```bash
python -m venv myenv
```

Activate it:

### macOS / Linux

```bash
source myenv/bin/activate
```

### Windows

```bash
myenv\Scripts\activate
```

## 3. Install Dependencies

```bash
pip install -r requirements.txt
```

## 4. Create Environment Variable

Create a `.env` file or export the variable manually:

```text
DATABASE_URL=postgresql://username:password@host:5432/database_name
```

Example:

```text
DATABASE_URL=postgresql://neondb_owner:your_password@ep-floral-sea-a191wcw1-pooler.ap-southeast-1.aws.neon.tech:5432/neondb?sslmode=require
```

## 5. Run the Server

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The backend will run at:

```text
http://localhost:8000
```

---

# Hosted Backend

```text
https://kisan-setu-message-feature-0nvf.onrender.com
```

WebSocket URL format:

```text
wss://kisan-setu-message-feature-0nvf.onrender.com/ws/chat/{user_id}
```

Example:

```text
wss://kisan-setu-message-feature-0nvf.onrender.com/ws/chat/12
```

---

# Deployment on Render

## Build Command

```text
pip install -r requirements.txt
```

## Start Command

```text
uvicorn main:app --host 0.0.0.0 --port $PORT
```

## Environment Variable

```text
DATABASE_URL=postgresql://username:password@host:5432/database_name
```

---

# WebSocket Endpoint

```text
/ws/chat/{user_id}
```

Example:

```text
wss://your-render-url.onrender.com/ws/chat/12
```

---

# Supported WebSocket Events

## 1. Get Chat Users

```json
{
  "type": "get_chat_users"
}
```

## 2. Create or Fetch Conversation

```json
{
  "type": "get_or_create_conversation",
  "participant_id": 5
}
```

## 3. Get Messages

```json
{
  "type": "get_messages",
  "conversation_id": 1
}
```

## 4. Send Message

```json
{
  "type": "send_message",
  "receiver_id": 5,
  "content": "Hello!"
}
```

---

# Example React WebSocket Connection

```javascript
const socket = new WebSocket("wss://your-render-url.onrender.com/ws/chat/12");

socket.onopen = () => {
  console.log("Connected");

  socket.send(
    JSON.stringify({
      type: "get_chat_users",
    }),
  );
};

socket.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(data);
};
```

---

# Database Tables

The service uses three tables:

- `users`
- `conversations`
- `messages`

`conversations` and `messages` are created automatically when the backend starts.

---

# API Root Endpoint

```text
GET /
```

Response:

```json
{
  "message": "Messaging backend is running in WebSocket mode",
  "websocket": "/ws/chat/{user_id}"
}
```

---

# Author

Pal Patel

Built as part of the Kisan Setu project to connect farmers and buyers directly through real-time communication.
