"""Event manager for broadcasting SSE events to frontend clients."""
import asyncio
import json
from typing import Dict, List
from app.schemas.schemas import AgentEvent


class EventManager:
    """In-memory event broadcaster for Server-Sent Events."""

    def __init__(self):
        # run_id -> list of subscriber queues
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def subscribe(self, run_id: str) -> asyncio.Queue:
        async with self._lock:
            if run_id not in self._subscribers:
                self._subscribers[run_id] = []
            queue = asyncio.Queue(maxsize=100)
            self._subscribers[run_id].append(queue)
            return queue

    async def unsubscribe(self, run_id: str, queue: asyncio.Queue):
        async with self._lock:
            if run_id in self._subscribers:
                if queue in self._subscribers[run_id]:
                    self._subscribers[run_id].remove(queue)
                if not self._subscribers[run_id]:
                    del self._subscribers[run_id]

    async def emit(self, event: AgentEvent):
        """Broadcast an event to all subscribers of the run."""
        run_id = event.run_id
        async with self._lock:
            subscribers = self._subscribers.get(run_id, []).copy()

        event_payload = json.dumps(event.model_dump())
        for queue in subscribers:
            try:
                queue.put_nowait(event_payload)
            except asyncio.QueueFull:
                pass


event_manager = EventManager()
