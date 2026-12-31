"""A very small graphql-transport-ws client, used by the tests and the timing script."""

import asyncio
import json

from websockets.asyncio.client import connect

EVENTS = """
subscription ($caseId: ID) {
  caseEvents(caseId: $caseId) { kind case { id title status assignee version } }
}
"""


class Subscription:
    def __init__(self, ws):
        self.ws = ws

    @classmethod
    async def open(cls, host: str, case_id: str | None = None, wait_for_sync: bool = True):
        ws = await connect(f"ws://{host}/graphql", subprotocols=["graphql-transport-ws"])
        await ws.send(json.dumps({"type": "connection_init"}))
        ack = json.loads(await asyncio.wait_for(ws.recv(), 5))
        assert ack["type"] == "connection_ack", ack
        payload = {"query": EVENTS, "variables": {"caseId": case_id}}
        await ws.send(json.dumps({"id": "1", "type": "subscribe", "payload": payload}))
        self = cls(ws)
        if wait_for_sync:
            first = await self.next()
            assert first["kind"] == "SYNC", first
        return self

    async def next(self, timeout: float = 5) -> dict:
        message = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
        assert message["type"] == "next", message
        return message["payload"]["data"]["caseEvents"]

    async def close(self) -> None:
        await self.ws.close()
