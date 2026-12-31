import httpx
import pytest

from app.main import create_app
from scripts.server import running_server


class Api:
    def __init__(self, host, app):
        self.host = host
        self.app = app
        self.http = httpx.Client(base_url=f"http://{host}", timeout=5)

    def run(self, query, **variables):
        return self.http.post("/graphql", json={"query": query, "variables": variables}).json()

    def ok(self, query, **variables):
        body = self.run(query, **variables)
        assert "errors" not in body, body["errors"]
        return body["data"]

    def error(self, query, **variables):
        return self.run(query, **variables)["errors"][0]

    def create(self, title="Printer offline", customer="Acme", priority="MEDIUM"):
        return self.ok(
            "mutation($input: NewCase!) { createCase(input: $input, actor: \"tester\")"
            " { id version status } }",
            input={"title": title, "customer": customer, "priority": priority},
        )["createCase"]


STATUS = """
mutation($id: ID!, $status: Status!, $v: Int!) {
  changeStatus(id: $id, status: $status, expectedVersion: $v, actor: "tester") { id status version }
}
"""

ASSIGN = """
mutation($id: ID!, $assignee: String, $v: Int!) {
  assignCase(id: $id, assignee: $assignee, expectedVersion: $v, actor: "tester") { id assignee version }
}
"""

NOTE = """
mutation($id: ID!, $body: String!) {
  addNote(id: $id, body: $body, actor: "tester") { id version history { kind detail actor } }
}
"""


@pytest.fixture
def api(tmp_path):
    app = create_app(str(tmp_path / "test.db"))
    with running_server(app) as host:
        client = Api(host, app)
        yield client
        client.http.close()
