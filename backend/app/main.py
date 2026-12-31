"""FastAPI app. Run with: uvicorn app.main:app"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL

from .broker import Broker
from .schema import schema
from .store import Store


def create_app(db_path: str) -> FastAPI:
    broker = Broker()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = Store(db_path)
        yield
        app.state.store.close()

    app = FastAPI(lifespan=lifespan)
    app.state.broker = broker

    async def context():
        return {"store": app.state.store, "broker": broker}

    app.include_router(
        GraphQLRouter(
            schema,
            context_getter=context,
            subscription_protocols=[GRAPHQL_TRANSPORT_WS_PROTOCOL],
        ),
        prefix="/graphql",
    )
    return app


app = create_app(os.environ.get("CASE_DB", "cases.db"))
