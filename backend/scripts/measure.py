"""Time from sending a mutation to each subscriber receiving the event.

Starts its own server (separate process, temporary database) on this computer.
Run from backend/:  python -m scripts.measure
"""

import asyncio
import os
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import time

import httpx

from scripts.client import Subscription

EVENTS = 200
CLIENT_COUNTS = (2, 10, 50)
NOTE = 'mutation($id: ID!) { addNote(id: $id, body: "timing", actor: "measure") { id } }'
CREATE = 'mutation { createCase(input: {title: "t", customer: "c"}, actor: "measure") { id } }'


async def measure(host: str, clients: int) -> list[float]:
    async with httpx.AsyncClient(base_url=f"http://{host}", timeout=10) as http:
        created = (await http.post("/graphql", json={"query": CREATE})).json()
        case_id = created["data"]["createCase"]["id"]
        subscriptions = [await Subscription.open(host, case_id) for _ in range(clients)]
        delays = []

        async def receive(subscription, started):
            await subscription.next()
            delays.append((time.perf_counter() - started) * 1000)

        # One change at a time: this measures delivery delay, not throughput.
        for _ in range(EVENTS):
            started = time.perf_counter()
            receivers = [asyncio.create_task(receive(s, started)) for s in subscriptions]
            reply = await http.post("/graphql", json={"query": NOTE, "variables": {"id": case_id}})
            assert "errors" not in reply.json(), reply.text
            await asyncio.gather(*receivers)
        for subscription in subscriptions:
            await subscription.close()
    return delays


def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    host = f"127.0.0.1:{port}"
    print(f"{platform.system()} {platform.release()}, Python {platform.python_version()}, "
          f"{os.cpu_count()} logical CPUs; server and clients on the same machine")
    print("clients  events  samples  median ms  p95 ms")
    for clients in CLIENT_COUNTS:
        # A fresh server and database for every client count.
        with tempfile.TemporaryDirectory() as folder:
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"],
                env={**os.environ, "CASE_DB": os.path.join(folder, "measure.db")},
            )
            try:
                wait_for(port)
                delays = asyncio.run(measure(host, clients))
            finally:
                stop(server)
        p95 = statistics.quantiles(delays, n=100)[94]
        print(f"{clients:>7}  {EVENTS:>6}  {len(delays):>7}  {statistics.median(delays):>9.1f}  {p95:>6.1f}")


def stop(server: subprocess.Popen) -> None:
    if os.name == "nt":
        # A venv's python.exe starts a child process, so end the whole tree.
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(server.pid)], capture_output=True)
    else:
        server.terminate()
    server.wait(10)


def wait_for(port: int) -> None:
    deadline = time.monotonic() + 10
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.05)


if __name__ == "__main__":
    main()
