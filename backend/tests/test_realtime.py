"""Subscriptions over real WebSocket connections to a real uvicorn server."""

import asyncio

from app.broker import SYNC, Broker
from scripts.client import Subscription
from tests.conftest import ASSIGN, NOTE, STATUS


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 30))


def test_two_clients_see_the_same_created_and_changed_events(api):
    async def scenario():
        a = await Subscription.open(api.host)
        b = await Subscription.open(api.host)

        case = await asyncio.to_thread(api.create, "Shared case")
        created = [await a.next(), await b.next()]
        await asyncio.to_thread(api.ok, STATUS, id=case["id"], status="OPEN", v=1)
        changed = [await a.next(), await b.next()]

        await a.close()
        await b.close()
        return created, changed

    created, changed = run(scenario())
    assert created[0] == created[1]
    assert created[0]["kind"] == "CREATED"
    assert created[0]["case"]["title"] == "Shared case"
    assert changed[0] == changed[1]
    assert changed[0]["kind"] == "CHANGED"
    assert (changed[0]["case"]["status"], changed[0]["case"]["version"]) == ("OPEN", 2)


def test_every_kind_of_change_is_published(api):
    async def scenario():
        case = await asyncio.to_thread(api.create)
        sub = await Subscription.open(api.host)
        await asyncio.to_thread(api.ok, ASSIGN, id=case["id"], assignee="Sam", v=1)
        assigned = await sub.next()
        await asyncio.to_thread(api.ok, NOTE, id=case["id"], body="hi")
        noted = await sub.next()
        await sub.close()
        return assigned, noted

    assigned, noted = run(scenario())
    assert assigned["case"]["assignee"] == "Sam"
    assert noted["kind"] == "CHANGED"


def test_following_one_case_ignores_the_others(api):
    async def scenario():
        mine = await asyncio.to_thread(api.create, "Mine")
        other = await asyncio.to_thread(api.create, "Other")
        sub = await Subscription.open(api.host, case_id=mine["id"])
        await asyncio.to_thread(api.ok, STATUS, id=other["id"], status="OPEN", v=1)
        await asyncio.to_thread(api.ok, STATUS, id=mine["id"], status="PENDING", v=1)
        event = await sub.next()
        await sub.close()
        return event

    assert run(scenario())["case"]["title"] == "Mine"


def test_rejected_change_publishes_nothing(api):
    async def scenario():
        case = await asyncio.to_thread(api.create)
        sub = await Subscription.open(api.host)
        await asyncio.to_thread(api.error, STATUS, id=case["id"], status="OPEN", v=99)
        await asyncio.to_thread(api.ok, NOTE, id=case["id"], body="next real change")
        event = await sub.next()
        await sub.close()
        return event

    assert run(scenario())["case"]["version"] == 1


def test_reconnecting_client_is_told_to_refetch_and_catches_up(api):
    async def scenario():
        case = await asyncio.to_thread(api.create)
        first = await Subscription.open(api.host)
        await first.close()  # the connection drops

        await asyncio.to_thread(api.ok, STATUS, id=case["id"], status="RESOLVED", v=1)  # missed

        second = await Subscription.open(api.host, wait_for_sync=False)
        sync = await second.next()
        data = await asyncio.to_thread(api.ok, "{ cases { status version } }")
        await second.close()
        return sync, data

    sync, data = run(scenario())
    assert sync == {"kind": "SYNC", "case": None}
    assert data["cases"] == [{"status": "RESOLVED", "version": 2}]


def test_closed_clients_are_removed(api):
    async def scenario():
        sub = await Subscription.open(api.host)
        assert len(api.app.state.broker.subscribers) == 1
        await sub.close()
        for _ in range(200):
            if not api.app.state.broker.subscribers:
                return
            await asyncio.sleep(0.01)
        raise AssertionError("subscriber was not removed")

    run(scenario())


def test_a_client_that_stops_reading_does_not_hold_up_others(api):
    async def scenario():
        slow = await Subscription.open(api.host)  # never reads again
        fast = await Subscription.open(api.host)
        case = await asyncio.to_thread(api.create)
        await fast.next()
        for number in range(150):
            await asyncio.to_thread(api.ok, NOTE, id=case["id"], body=f"note {number}")
            assert (await fast.next())["kind"] == "CHANGED"
        await fast.close()
        await slow.close()

    run(scenario())


def test_broker_drops_the_backlog_of_a_slow_subscriber():
    async def scenario():
        broker = Broker(queue_size=5)
        with broker.subscribe() as slow, broker.subscribe() as fast:
            fast.queue.get_nowait()  # its initial SYNC
            received = []
            for case_id in range(20):
                broker.publish("CHANGED", case_id)  # returns without waiting
                received.append(fast.queue.get_nowait()[1])
            backlog = [slow.queue.get_nowait() for _ in range(slow.queue.qsize())]
        return received, backlog, broker.subscribers

    received, backlog, remaining = asyncio.run(scenario())
    assert received == list(range(20))
    assert len(backlog) <= 5
    assert SYNC in backlog  # it will be told to refetch
    assert remaining == set()
