"""In-memory publish/subscribe for one server process.

Each subscriber has its own bounded queue. publish() never waits, so a slow
client cannot delay the person making a change or any other subscriber.
"""

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass

# Sent when a subscriber may have missed something and should refetch.
SYNC = ("SYNC", None)


@dataclass(eq=False)  # compare by identity so subscribers can live in a set
class Subscriber:
    queue: asyncio.Queue


class Broker:
    def __init__(self, queue_size: int = 100):
        self.queue_size = queue_size
        self.subscribers: set[Subscriber] = set()

    @contextmanager
    def subscribe(self):
        subscriber = Subscriber(asyncio.Queue(self.queue_size))
        # First message: "you are now registered, fetch current data". Anything
        # published from this point on is queued, so there is no gap.
        subscriber.queue.put_nowait(SYNC)
        self.subscribers.add(subscriber)
        try:
            yield subscriber
        finally:
            self.subscribers.discard(subscriber)

    def publish(self, kind: str, case_id: int) -> None:
        for subscriber in self.subscribers:
            try:
                subscriber.queue.put_nowait((kind, case_id))
            except asyncio.QueueFull:
                # Too far behind: drop the backlog and ask it to refetch instead.
                while not subscriber.queue.empty():
                    subscriber.queue.get_nowait()
                subscriber.queue.put_nowait(SYNC)
