"""Live updates (live-v1): Server-Sent Events from the backend to each signed-in browser.

One in-process broker. Fine for one server; with several servers it would sit behind Redis pub/sub
(same publish/subscribe interface). Events carry only what the page needs to refresh, never message text
from other conversations.
"""

from __future__ import annotations

import asyncio
import threading
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(eq=False)
class Subscriber:
    user_id: str
    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=200))


class Broker:
    def __init__(self) -> None:
        self._subs: dict[str, set[Subscriber]] = defaultdict(set)
        self._lock = threading.Lock()

    def subscribe(self, user_id: str) -> Subscriber:
        sub = Subscriber(user_id, asyncio.get_running_loop())
        with self._lock:
            self._subs[user_id].add(sub)
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        with self._lock:
            self._subs[sub.user_id].discard(sub)
            if not self._subs[sub.user_id]:
                del self._subs[sub.user_id]

    def online(self, user_id: str) -> bool:
        with self._lock:
            return bool(self._subs.get(user_id))

    def publish(self, user_id: str, event: dict) -> None:
        """Safe to call from any thread (request handlers run in a thread pool)."""
        with self._lock:
            subs = list(self._subs.get(user_id, ()))
        for sub in subs:
            def put(s=sub):
                if not s.queue.full():
                    s.queue.put_nowait(event)
            try:
                sub.loop.call_soon_threadsafe(put)
            except RuntimeError:  # loop closed
                pass


broker = Broker()
