"""Зріз D: список і фільтри (US-02; сценарії T04, T05) і предикати мікроексперименту."""

import copy

import pytest

from app.services import matches_priority, matches_status


def prepare(client, make_app):
    """Три заявки: (SUBMITTED, HIGH), (SUBMITTED, NORMAL), (INTERVIEW, HIGH) + CANCELLED."""
    a, b, c, d = (make_app() for _ in range(4))
    for app in (a, c):
        client.post(f"/applications/{app['id']}/take", json={"actor_id": 1})
        client.patch(f"/applications/{app['id']}/priority", json={"priority": "HIGH", "actor_id": 1})
    client.patch(f"/applications/{c['id']}/status", json={"status": "INTERVIEW", "actor_id": 1})
    client.patch(f"/applications/{d['id']}/status", json={"status": "CANCELLED"})
    return a, b, c, d


def ids(resp):
    assert resp.status_code == 200
    return [x["id"] for x in resp.json()]


# T04 / AC-02-01
def test_list_returns_all_in_creation_order(client, make_app):
    a, b, c, d = prepare(client, make_app)
    assert ids(client.get("/applications")) == [a["id"], b["id"], c["id"], d["id"]]


# T05 / AC-02-02
def test_filters_status_and_priority_are_and(client, make_app):
    a, b, c, d = prepare(client, make_app)
    assert ids(client.get("/applications?status=SUBMITTED")) == [a["id"], b["id"]]
    assert ids(client.get("/applications?priority=HIGH")) == [a["id"], c["id"]]
    assert ids(client.get("/applications?status=SUBMITTED&priority=HIGH")) == [a["id"]]
    assert ids(client.get("/applications?group=active")) == [a["id"], b["id"], c["id"]]
    assert ids(client.get("/applications?group=finished")) == [d["id"]]
    assert ids(client.get("/applications?group=active&priority=NORMAL")) == [b["id"]]


# T05 / AC-02-03
def test_filter_without_matches_returns_empty_list(client, make_app):
    assert client.get("/applications").json() == []
    make_app()
    assert client.get("/applications?group=finished").json() == []
    assert client.get("/applications?group=active&status=ADOPTED").json() == []


# T05 / AC-02-04
def test_filter_invalid_value_case_sensitive_422(client):
    for query in ("status=submitted", "priority=high", "group=all", "status=OPEN"):
        assert client.get(f"/applications?{query}").status_code == 422, query


@pytest.mark.parametrize(
    "predicate,field,values",
    [
        (matches_status, "status", ("SUBMITTED", "INTERVIEW")),
        (matches_priority, "priority", ("NORMAL", "HIGH")),
    ],
)
def test_predicates_exact_match_none_and_no_mutation(predicate, field, values):
    item = {"status": "SUBMITTED", "priority": "NORMAL"}
    snapshot = copy.deepcopy(item)
    own = item[field]
    other = values[1] if values[0] == own else values[0]
    assert predicate(item, None) is True
    assert predicate(item, own) is True
    assert predicate(item, other) is False
    assert predicate(item, own.lower()) is False
    assert item == snapshot
