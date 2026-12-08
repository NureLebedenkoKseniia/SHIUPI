"""Зріз C: коментарі (US-07; сценарії T14, T15)."""


def take(client, app_id, actor=1):
    assert client.post(f"/applications/{app_id}/take", json={"actor_id": actor}).status_code == 200


def comment(client, app_id, text="Співбесіду призначено", author=1):
    return client.post(f"/applications/{app_id}/comments", json={"author_id": author, "text": text})


# T14 / AC-07-01
def test_assigned_volunteer_adds_comment_listed_in_order(client, make_app):
    app = make_app()
    take(client, app["id"])
    first = comment(client, app["id"], "Перший")
    second = comment(client, app["id"], "  Другий  ")
    assert first.status_code == 201 and second.status_code == 201
    assert set(first.json()) == {"id", "application_id", "author_id", "text", "created_at"}
    listed = client.get(f"/applications/{app['id']}/comments").json()
    assert [c["text"] for c in listed] == ["Перший", "Другий"]
    assert listed[0] == first.json()


# T14 / AC-07-02
def test_comment_blank_2000_2001_boundaries(client, make_app):
    app = make_app()
    take(client, app["id"])
    assert comment(client, app["id"], "   ").status_code == 422
    assert comment(client, app["id"], "").status_code == 422
    assert comment(client, app["id"], "к" * 2001).status_code == 422
    assert comment(client, app["id"], "к" * 2000).status_code == 201
    assert len(client.get(f"/applications/{app['id']}/comments").json()) == 1


# T15 / AC-07-03
def test_unassigned_or_other_volunteer_comment_403(client, make_app):
    app = make_app()
    resp = comment(client, app["id"])
    assert resp.status_code == 403 and resp.json()["detail"]["code"] == "ACTOR_NOT_ALLOWED"
    take(client, app["id"], actor=2)
    assert comment(client, app["id"], author=1).status_code == 403
    assert comment(client, app["id"], author=3).status_code == 422
    assert client.get(f"/applications/{app['id']}/comments").json() == []


# T15 / AC-07-04
def test_comment_unknown_application_404(client):
    assert comment(client, 999).status_code == 404
    assert client.get("/applications/999/comments").status_code == 404


# T15 / AC-07-05
def test_comment_on_finished_allowed_no_state_change(client, make_app):
    app = make_app()
    take(client, app["id"])
    client.patch(f"/applications/{app['id']}/status",
                 json={"status": "REJECTED", "actor_id": 1, "reason": "Не підходить"})
    before = client.get(f"/applications/{app['id']}").json()
    assert comment(client, app["id"], "Повідомили заявника").status_code == 201
    assert client.get(f"/applications/{app['id']}").json() == before
