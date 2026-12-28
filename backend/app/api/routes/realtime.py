"""
The live-updates WebSocket: GET /api/ws?token=<JWT> (upgraded to a WebSocket).

Browsers can't send an Authorization header when opening a WebSocket, so the
token comes in the URL instead. It is checked exactly like on normal requests:
valid signature, not expired, and the user must still exist and be active.

Messages sent to the browser look like:
    {"type": "task_changed", "task_id": 12}  → reload tasks / board
    {"type": "comment", "task_id": 12}       → reload that task's comments
    {"type": "notification"}                 → reload the bell
    {"type": "pong"}                         → answer to the browser's "ping"
"""

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.api.deps import DbSession
from app.core.exceptions import AuthenticationError
from app.core.realtime import hub
from app.core.security import decode_access_token
from app.models import User

router = APIRouter(tags=["Live updates"])


@router.websocket("/ws")
async def live_updates(websocket: WebSocket, db: DbSession, token: str = "") -> None:
    """Keep a connection open and forward this user's events to the browser."""
    user_id = _user_id_from_token(token, db)
    db.close()  # the check is done: give the database connection back while the socket stays open
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)  # "not allowed"
        return

    await websocket.accept()
    connection = hub.connect(user_id)
    try:
        # Run both directions at once; stop as soon as either ends (tab closed).
        sender = asyncio.create_task(_forward_events(websocket, connection.queue))
        receiver = asyncio.create_task(_answer_pings(websocket))
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
    finally:
        hub.disconnect(user_id, connection)


async def _forward_events(websocket: WebSocket, queue: asyncio.Queue) -> None:
    """Send every event that arrives in this connection's queue to the browser."""
    while True:
        event = await queue.get()
        await websocket.send_json(event)


async def _answer_pings(websocket: WebSocket) -> None:
    """Read what the browser sends; reply "pong" to "ping" (keeps proxies from closing idle connections)."""
    try:
        while True:
            if await websocket.receive_text() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        return


def _user_id_from_token(token: str, db) -> int | None:
    """Return the user id for a valid token of an active user, else None."""
    try:
        user_id = decode_access_token(token)
    except AuthenticationError:
        return None
    user = db.get(User, user_id)
    return user.id if user and user.is_active else None
