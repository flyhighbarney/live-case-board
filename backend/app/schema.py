"""The GraphQL API: types, queries, mutations and the subscription."""

from contextlib import contextmanager
from enum import Enum
from typing import AsyncGenerator, Optional

import strawberry
from graphql import GraphQLError

from .store import PRIORITIES, STATUSES, CaseError

Status = strawberry.enum(Enum("Status", {s: s for s in STATUSES}))
Priority = strawberry.enum(Enum("Priority", {p: p for p in PRIORITIES}))


@strawberry.enum
class CaseEventKind(Enum):
    SYNC = "SYNC"
    CREATED = "CREATED"
    CHANGED = "CHANGED"


@strawberry.type
class HistoryEntry:
    id: strawberry.ID
    at: str
    actor: str
    kind: str
    detail: str


@strawberry.type
class Case:
    id: strawberry.ID
    title: str
    customer: str
    description: str
    priority: Priority
    status: Status
    assignee: Optional[str]
    version: int
    created_at: str
    updated_at: str

    @strawberry.field
    def history(self, info: strawberry.Info) -> list[HistoryEntry]:
        return [
            HistoryEntry(id=str(r["id"]), at=r["at"], actor=r["actor"], kind=r["kind"], detail=r["detail"])
            for r in info.context["store"].history(self.id)
        ]


def to_case(row) -> Case:
    data = dict(row)
    data["id"] = str(data["id"])
    data["priority"] = Priority(data["priority"])
    data["status"] = Status(data["status"])
    return Case(**data)


@strawberry.type
class CaseEvent:
    kind: CaseEventKind
    case: Optional[Case]


@strawberry.input
class NewCase:
    title: str
    customer: str
    description: str = ""
    priority: Priority = Priority.MEDIUM


@contextmanager
def readable_errors():
    """Turn our errors into GraphQL errors with a machine-readable code."""
    try:
        yield
    except CaseError as error:
        raise GraphQLError(str(error), extensions=error.extensions()) from None


def parse_id(value: strawberry.ID) -> int:
    # Anything that is not a small positive number cannot be a case id.
    text = str(value)
    return int(text) if text.isascii() and text.isdigit() and len(text) < 19 else -1


@strawberry.type
class Query:
    @strawberry.field
    def cases(
        self,
        info: strawberry.Info,
        status: Optional[Status] = None,
        assignee: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list[Case]:
        with readable_errors():
            rows = info.context["store"].list_cases(status and status.value, assignee, search)
        return [to_case(r) for r in rows]

    @strawberry.field
    def case(self, info: strawberry.Info, id: strawberry.ID) -> Optional[Case]:
        with readable_errors():
            return to_case(info.context["store"].get_case(parse_id(id)))


def saved(info: strawberry.Info, kind: str, row) -> Case:
    """Tell subscribers about a change that has already been committed."""
    info.context["broker"].publish(kind, row["id"])
    return to_case(row)


@strawberry.type
class Mutation:
    @strawberry.mutation
    def create_case(self, info: strawberry.Info, input: NewCase, actor: str) -> Case:
        with readable_errors():
            row = info.context["store"].create_case(
                input.title, input.customer, input.description, input.priority.value, actor
            )
        return saved(info, "CREATED", row)

    @strawberry.mutation
    def assign_case(
        self,
        info: strawberry.Info,
        id: strawberry.ID,
        assignee: Optional[str],
        expected_version: int,
        actor: str,
    ) -> Case:
        with readable_errors():
            row = info.context["store"].assign(parse_id(id), assignee, expected_version, actor)
        return saved(info, "CHANGED", row)

    @strawberry.mutation
    def change_status(
        self, info: strawberry.Info, id: strawberry.ID, status: Status, expected_version: int, actor: str
    ) -> Case:
        with readable_errors():
            row = info.context["store"].change_status(parse_id(id), status.value, expected_version, actor)
        return saved(info, "CHANGED", row)

    @strawberry.mutation
    def add_note(self, info: strawberry.Info, id: strawberry.ID, body: str, actor: str) -> Case:
        with readable_errors():
            row = info.context["store"].add_note(parse_id(id), body, actor)
        return saved(info, "CHANGED", row)


@strawberry.type
class Subscription:
    @strawberry.subscription
    async def case_events(
        self, info: strawberry.Info, case_id: Optional[strawberry.ID] = None
    ) -> AsyncGenerator[CaseEvent, None]:
        """Cases created and changed. Pass caseId to follow a single case.

        A SYNC event means "refetch": it is sent first, and again if this client
        fell too far behind.
        """
        wanted = None if case_id is None else parse_id(case_id)
        with info.context["broker"].subscribe() as subscriber:
            while True:
                kind, changed_id = await subscriber.queue.get()
                if kind == "SYNC":
                    yield CaseEvent(kind=CaseEventKind.SYNC, case=None)
                elif wanted is None or wanted == changed_id:
                    # Read the row now, so the client gets the latest saved values.
                    row = info.context["store"].get_case(changed_id)
                    yield CaseEvent(kind=CaseEventKind(kind), case=to_case(row))


schema = strawberry.Schema(query=Query, mutation=Mutation, subscription=Subscription)
