"""
Live updates: push small events to logged-in browsers over WebSockets.

How it works:
    1. When a page opens, the browser connects to /api/ws?token=<JWT>.
    2. The hub remembers that connection under the user's id.
    3. When something changes (a task is assigned, moved, commented on...),
       the service calls `hub.publish([user ids], {"type": ..., ...})`.
    4. Every open connection of those users receives the event, and the
       frontend reloads what changed. No page refresh needed.

Thread safety:
    Our routes are normal (sync) functions, so FastAPI runs them in worker
    threads, while WebSockets live on the event loop. `publish` therefore hands
    each message to the loop with `call_soon_threadsafe`, which is safe to call
    from any thread.

Limitation (good to say in a review): connections are kept in this process's
memory, so this works with one backend process. With several processes you'd
put a message broker such as Redis pub/sub between them.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

logger = logging.getLogger("taskflow.realtime")


@dataclass(eq=False)  # eq=False: compare connections by identity, so they can live in a set
class Connection:
    """One open browser tab: its message queue and the event loop it lives on."""

    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    loop: asyncio.AbstractEventLoop = field(default_factory=asyncio.get_running_loop)


class RealtimeHub:
    """Keeps track of open connections per user and delivers events to them."""

    def __init__(self) -> None:
        """Start with no connections."""
        self._connections: dict[int, set[Connection]] = defaultdict(set)

    def connect(self, user_id: int) -> Connection:
        """Register a new connection for a user (called from the WebSocket route)."""
        connection = Connection()
        self._connections[user_id].add(connection)
        return connection

    def disconnect(self, user_id: int, connection: Connection) -> None:
        """Forget a connection when the browser tab closes."""
        self._connections[user_id].discard(connection)
        if not self._connections[user_id]:
            del self._connections[user_id]

    def online_user_ids(self) -> set[int]:
        """Ids of users with at least one open tab (handy for tests and debugging)."""
        return set(self._connections)

    def publish(self, user_ids: Iterable[int], event: dict) -> None:
        """
        Send an event to every open tab of the given users.

        Safe to call from any thread. Never raises: a live update failing must
        not break the request that caused it.
        """
        for user_id in set(user_ids):
            for connection in list(self._connections.get(user_id, ())):
                try:
                    connection.loop.call_soon_threadsafe(connection.queue.put_nowait, event)
                except RuntimeError:  # the loop already closed: the tab is gone
                    logger.debug("Dropping event for closed connection of user %s", user_id)


# One shared hub for the whole app.
hub = RealtimeHub()
