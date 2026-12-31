import pytest

from tests.conftest import ASSIGN, NOTE, STATUS


def test_create_then_read_one_case_with_history(api):
    created = api.create(title="  Login fails  ")
    case = api.ok(
        "query($id: ID!) { case(id: $id) { title status version history { kind actor } } }",
        id=created["id"],
    )["case"]
    assert case == {
        "title": "Login fails",
        "status": "NEW",
        "version": 1,
        "history": [{"kind": "CREATED", "actor": "tester"}],
    }


def test_list_filters_by_status_assignee_and_search(api):
    first = api.create(title="Refund request", customer="Acme")
    second = api.create(title="Login fails", customer="Globex")
    api.ok(STATUS, id=first["id"], status="OPEN", v=1)
    api.ok(ASSIGN, id=second["id"], assignee="Sam", v=1)

    def titles(args):
        return [c["title"] for c in api.ok("{ cases(%s) { title } }" % args)["cases"]]

    assert titles("status: OPEN") == ["Refund request"]
    assert titles('assignee: "Sam"') == ["Login fails"]
    assert titles('search: "globex"') == ["Login fails"]
    assert titles('search: "%"') == []  # a wildcard is searched for literally


def test_changes_are_recorded_in_history(api):
    case = api.create()
    api.ok(STATUS, id=case["id"], status="OPEN", v=1)
    api.ok(ASSIGN, id=case["id"], assignee="Sam", v=2)
    history = api.ok(NOTE, id=case["id"], body="Called the customer")["addNote"]["history"]
    assert [h["kind"] for h in history] == ["CREATED", "STATUS", "ASSIGNED", "NOTE"]
    assert history[1]["detail"] == "Status changed from NEW to OPEN"


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("title", "   ", "Title is required."),
        ("title", "x" * 121, "Title must be at most 120 characters."),
        ("customer", "", "Customer is required."),
        ("description", "x" * 2001, "Description must be at most 2000 characters."),
    ],
)
def test_create_rejects_bad_input(api, field, value, message):
    error = api.error(
        'mutation($input: NewCase!) { createCase(input: $input, actor: "tester") { id } }',
        input={"title": "t", "customer": "c", field: value},
    )
    assert error["message"] == message
    assert error["extensions"]["code"] == "BAD_INPUT"
    assert api.ok("{ cases { id } }")["cases"] == []


@pytest.mark.parametrize("case_id", ["999", "abc", "9" * 40])
def test_unknown_case_is_not_found(api, case_id):
    error = api.error(NOTE, id=case_id, body="hello")
    assert error["extensions"]["code"] == "NOT_FOUND"


def test_empty_note_and_no_op_change_are_rejected(api):
    case = api.create()
    assert api.error(NOTE, id=case["id"], body=" ")["message"] == "Note is required."
    error = api.error(STATUS, id=case["id"], status="NEW", v=1)
    assert error["extensions"]["code"] == "BAD_INPUT"


def test_second_editor_with_a_stale_version_gets_a_conflict(api):
    case = api.create()
    api.ok(STATUS, id=case["id"], status="OPEN", v=1)  # first editor wins

    error = api.error(ASSIGN, id=case["id"], assignee="Sam", v=1)  # second is stale

    assert error["extensions"] == {"code": "CONFLICT", "currentVersion": 2}
    assert "Someone else changed this case" in error["message"]
    saved = api.ok("query($id: ID!) { case(id: $id) { assignee version } }", id=case["id"])
    assert saved["case"] == {"assignee": None, "version": 2}


def test_a_note_does_not_cause_a_conflict(api):
    case = api.create()
    api.ok(NOTE, id=case["id"], body="looking into it")
    assert api.ok(STATUS, id=case["id"], status="OPEN", v=1)["changeStatus"]["version"] == 2


def test_data_survives_a_restart(tmp_path):
    from app.store import Store

    path = str(tmp_path / "keep.db")
    store = Store(path)
    store.create_case("Kept", "Acme", "", "LOW", "tester")
    store.close()
    assert [row["title"] for row in Store(path).list_cases()] == ["Kept"]
