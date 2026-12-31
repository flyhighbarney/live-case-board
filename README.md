# Live case board

A small support-case board that updates live on every open screen through GraphQL
subscriptions. It is a local demo, built to practise GraphQL and real-time behaviour.
It was built with Claude Code.

![Two separate browser clients showing the same board](docs/two-clients.png)

## What it does

- A board of cases in four columns (New, Open, Pending, Resolved), with search and an assignee filter.
- A case page with status and assignee changes, notes and history.
- A change made in one browser appears in the others without a reload.
- A visible connection state. After a disconnect the client reconnects and refetches, so
  missed changes appear.
- Two people editing the same case: the second save is refused with a conflict message,
  and a warning appears while the form is still open.
- A client that falls behind is told to refetch; publishing never waits for it.

**Stack:** Python, FastAPI, Strawberry GraphQL, SQLite; React, TypeScript, Vite,
Apollo Client, graphql-ws. Types are generated from the schema.

## Run it

Needs Python 3.12 or newer and Node.js 22 or newer. Tested on Windows 11 with
Python 3.14.4 and Node 24.15.0. Commands are for PowerShell, starting in the project folder.

**Terminal 1, API:**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

**Terminal 2, web app:**

```powershell
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:5173> in two windows. Data is kept in `backend/cases.db`;
delete that file to start again. GraphiQL is at <http://127.0.0.1:8000/graphql>.

On macOS or Linux use `.venv/bin/python` instead (not tested).

To see catch-up: press **Pause live updates** in one window, change something in the
other, then press **Resume live updates**.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest
```

```powershell
cd frontend
npm test
npm run build
```

Results on 30 December 2026:

| Check | Result |
| --- | --- |
| Backend (pytest) | 22 passed |
| Frontend (Vitest, Testing Library) | 7 passed |
| TypeScript check and production build | no errors |

The backend tests run a real uvicorn server and use real WebSocket connections. They
cover two clients receiving the same events, reconnect and refetch, version conflicts,
input errors, and a client that stops reading.

A separate manual check with a throwaway script (not part of this repository) drove two
isolated browser sessions in headless Microsoft Edge: create and status change seen in
the other session, a refused stale edit, pause and catch-up, and a server stop and
restart followed by reconnect. All passed. The screenshot above is from that run.

After changing the schema or `src/operations.graphql`:

```powershell
cd backend
.\.venv\Scripts\python -m scripts.export_schema
```

```powershell
cd frontend
npm run codegen
```

## Delivery time (local measurement)

Time from just before a mutation is sent until a subscriber has received the event.

| Subscribers | Events | Samples | Median | p95 |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 200 | 400 | 14.1 ms | 18.5 ms |
| 10 | 200 | 2000 | 15.8 ms | 21.2 ms |
| 50 | 200 | 10000 | 29.7 ms | 46.8 ms |

A second run gave medians of 14.7, 16.6 and 27.7 ms and p95 of 19.1, 22.1 and 42.2 ms.

How it was measured (`python -m scripts.measure` from `backend/`):

- One Windows 11 PC, 16 logical CPUs, Python 3.14.4. Server and clients on the same
  machine, over loopback. **This says nothing about a real network.**
- The server ran in its own process with a new temporary database for each row. All
  subscribers ran in one Python process, so their own work is included in the numbers.
- Every subscriber followed the same case. Changes were notes, sent one at a time, so
  this is delivery delay and not throughput.
- The time includes the HTTP request, the SQLite write, publishing, reading the row for
  each subscriber and sending it. The stages were not timed separately.
- The browser and React rendering are not included.

## What it does not do

- **Local demo only.** It is not deployed and is not ready to be.
- **No login or permissions.** The "Your name" box is only a label in the history.
- **Do not expose it to a network.** The server does not check where a WebSocket comes
  from, so while it runs, a web page open in your browser could reach it.
- **One server process.** Live events are held in memory. With two processes, clients on
  one would miss changes made on the other; that would need something like Redis or
  PostgreSQL `LISTEN/NOTIFY`.
- **No pagination.** Lists and histories are returned whole.
- **No event replay.** After a disconnect the client refetches current data.
- **A narrow timing gap in the UI:** if a slow refetch response arrives after a newer live
  event, the screen can show the older values until the next change or refetch. Saving
  from that state is still refused by the version check.
- No database migrations, query depth limits or rate limits.
- No deleting cases or editing their title, customer, description or priority.
- No AI features and no CRM integration.

## Not tested

- Real networks, proxies, sleep and wake, or mobile browsers.
- Slow clients under real TCP back-pressure. The queue limit is tested directly; the
  WebSocket test only shows that a client which never reads does not stop another.
- Heavy load, many writers at once, or more than 50 subscribers.
- Browsers other than Edge; accessibility; macOS and Linux.
