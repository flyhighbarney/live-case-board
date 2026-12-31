"""SQLite storage and the rules for changing a case. Knows nothing about GraphQL."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

STATUSES = ("NEW", "OPEN", "PENDING", "RESOLVED")
PRIORITIES = ("LOW", "MEDIUM", "HIGH")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    customer    TEXT NOT NULL,
    description TEXT NOT NULL,
    priority    TEXT NOT NULL,
    status      TEXT NOT NULL,
    assignee    TEXT,
    version     INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id INTEGER NOT NULL REFERENCES cases(id),
    at      TEXT NOT NULL,
    actor   TEXT NOT NULL,
    kind    TEXT NOT NULL,
    detail  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS history_case ON history(case_id, id);
"""


class CaseError(Exception):
    code = "ERROR"

    def extensions(self) -> dict:
        return {"code": self.code}


class BadInput(CaseError):
    code = "BAD_INPUT"


class NotFound(CaseError):
    code = "NOT_FOUND"


class Conflict(CaseError):
    code = "CONFLICT"

    def __init__(self, current_version: int):
        super().__init__(
            "Someone else changed this case after you loaded it. "
            "Check the latest values and try again."
        )
        self.current_version = current_version

    def extensions(self) -> dict:
        return {"code": self.code, "currentVersion": self.current_version}


def clean(field: str, value: str, max_length: int, required: bool = True) -> str:
    value = value.strip()
    if required and not value:
        raise BadInput(f"{field} is required.")
    if len(value) > max_length:
        raise BadInput(f"{field} must be at most {max_length} characters.")
    return value


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str):
        # One connection, used only from the server's event loop thread.
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # Reads

    def list_cases(self, status=None, assignee=None, search=None) -> list[sqlite3.Row]:
        where, params = [], []
        if status:
            where.append("status = ?")
            params.append(status)
        if assignee:
            where.append("assignee = ?")
            params.append(assignee.strip())
        if search and search.strip():
            term = clean("Search", search, 100)
            for char in ("\\", "%", "_"):
                term = term.replace(char, "\\" + char)
            where.append("(title LIKE ? ESCAPE '\\' OR customer LIKE ? ESCAPE '\\')")
            params += [f"%{term}%"] * 2
        sql = "SELECT * FROM cases"
        if where:
            sql += " WHERE " + " AND ".join(where)
        return self.db.execute(sql + " ORDER BY id DESC", params).fetchall()

    def get_case(self, case_id) -> sqlite3.Row:
        row = self.db.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise NotFound(f"Case {case_id} does not exist.")
        return row

    def history(self, case_id) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM history WHERE case_id = ? ORDER BY id", (case_id,)
        ).fetchall()

    # Writes. Each one is a single transaction: the change and its history row
    # are saved together or not at all.

    @contextmanager
    def _transaction(self):
        with self.db:
            yield

    def _log(self, case_id, actor: str, kind: str, detail: str) -> None:
        self.db.execute(
            "INSERT INTO history (case_id, at, actor, kind, detail) VALUES (?, ?, ?, ?, ?)",
            (case_id, now(), clean("Your name", actor, 60), kind, detail),
        )

    def create_case(self, title, customer, description, priority, actor) -> sqlite3.Row:
        title = clean("Title", title, 120)
        customer = clean("Customer", customer, 80)
        description = clean("Description", description, 2000, required=False)
        if priority not in PRIORITIES:
            raise BadInput(f"Priority must be one of {', '.join(PRIORITIES)}.")
        stamp = now()
        with self._transaction():
            case_id = self.db.execute(
                "INSERT INTO cases (title, customer, description, priority, status,"
                " version, created_at, updated_at) VALUES (?, ?, ?, ?, 'NEW', 1, ?, ?)",
                (title, customer, description, priority, stamp, stamp),
            ).lastrowid
            self._log(case_id, actor, "CREATED", "Case created")
        return self.get_case(case_id)

    def assign(self, case_id, assignee, expected_version, actor) -> sqlite3.Row:
        assignee = clean("Assignee", assignee or "", 60, required=False) or None
        current = self.get_case(case_id)
        detail = f"Assigned to {assignee}" if assignee else "Unassigned"
        return self._update(current, "assignee", assignee, expected_version, actor, "ASSIGNED", detail)

    def change_status(self, case_id, status, expected_version, actor) -> sqlite3.Row:
        if status not in STATUSES:
            raise BadInput(f"Status must be one of {', '.join(STATUSES)}.")
        current = self.get_case(case_id)
        detail = f"Status changed from {current['status']} to {status}"
        return self._update(current, "status", status, expected_version, actor, "STATUS", detail)

    def _update(self, current, column, value, expected_version, actor, kind, detail) -> sqlite3.Row:
        # Check the version first, so a stale editor is told about the conflict
        # even if the other person happened to set the same value.
        if current["version"] != expected_version:
            raise Conflict(current["version"])
        if current[column] == value:
            raise BadInput("Nothing to change: the case already has that value.")
        with self._transaction():
            # The version is checked again inside the UPDATE itself, so the
            # check and the write cannot be separated. `column` is never user input.
            changed = self.db.execute(
                f"UPDATE cases SET {column} = ?, version = version + 1, updated_at = ?"
                " WHERE id = ? AND version = ?",
                (value, now(), current["id"], expected_version),
            ).rowcount
            if not changed:
                raise Conflict(self.get_case(current["id"])["version"])
            self._log(current["id"], actor, kind, detail)
        return self.get_case(current["id"])

    def add_note(self, case_id, body, actor) -> sqlite3.Row:
        body = clean("Note", body, 2000)
        self.get_case(case_id)
        with self._transaction():
            # Notes only add to the history, so they cannot overwrite anyone's
            # work and do not bump the version.
            self.db.execute("UPDATE cases SET updated_at = ? WHERE id = ?", (now(), case_id))
            self._log(case_id, actor, "NOTE", body)
        return self.get_case(case_id)
