import pytest

from app.extensions import db
from app.models import User


def test_create_user_hashes_password_and_hides_it(client, make_user):
    resp = make_user()
    assert resp.status_code == 201
    body = resp.get_json()
    assert "password" not in body and "password_hash" not in body

    user = db.session.get(User, body["id"])
    assert user.password_hash != "supersecreta"
    assert user.check_password("supersecreta")


def test_validation_errors_are_reported_per_field(client):
    resp = client.post("/api/users", json={"name": "A", "email": "nope", "username": "x", "password": "123"})
    assert resp.status_code == 422
    fields = resp.get_json()["fields"]
    assert set(fields) == {"name", "email", "username", "password"}


def test_non_text_fields_are_validation_errors(client):
    resp = client.post("/api/users", json={"name": 123, "email": ["a@b.co"], "username": {"x": 1},
                                           "role": 7, "password": 12345678})
    assert resp.status_code == 422
    assert set(resp.get_json()["fields"]) == {"name", "email", "username", "role", "password"}


def test_rejects_non_json_body(client):
    resp = client.post("/api/users", data="hola", content_type="text/plain")
    assert resp.status_code == 400


def test_duplicate_email_and_username_conflict(client, make_user):
    make_user()
    resp = make_user(name="Otra Persona")
    assert resp.status_code == 409
    assert set(resp.get_json()["fields"]) == {"email", "username"}


def test_list_search_and_filter(client, make_user):
    make_user()
    make_user(name="Grace Hopper", email="grace@example.com", username="grace", role="devops")

    data = client.get("/api/users").get_json()
    assert data["total"] == 3  # incluye la cuenta admin inicial

    data = client.get("/api/users?q=grace").get_json()
    assert [u["username"] for u in data["items"]] == ["grace"]

    data = client.get("/api/users?role=devops").get_json()
    assert [u["username"] for u in data["items"]] == ["grace"]


def test_search_treats_percent_and_underscore_as_text(client, make_user):
    make_user(name="Ana_Pérez", email="ana@example.com", username="ana_p")
    make_user(name="Anaxperez", email="anax@example.com", username="anax")

    data = client.get("/api/users?q=a_p").get_json()
    assert [u["username"] for u in data["items"]] == ["ana_p"]
    assert client.get("/api/users?q=%25").get_json()["total"] == 0


@pytest.mark.parametrize("page", ["922337203685477581", "99999999999999999999"])
def test_page_beyond_the_last_one_is_empty_not_500(client, make_user, page):
    # El OFFSET (page - 1) * per_page no cabía en un entero de la base: OverflowError y 500.
    make_user()
    resp = client.get(f"/api/users?page={page}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["items"] == [] and data["total"] == 2 and data["pages"] == 1
    assert client.get("/api/users?page=2&per_page=1").get_json()["items"] != []


def test_update_keeps_password_when_omitted(client, make_user):
    user_id = make_user().get_json()["id"]
    resp = client.put(f"/api/users/{user_id}", json={
        "name": "Ada King", "email": "ada@example.com", "username": "ada", "role": "devops",
    })
    assert resp.status_code == 200
    assert resp.get_json()["role"] == "devops"
    assert db.session.get(User, user_id).check_password("supersecreta")


def test_delete_and_404(client, make_user):
    user_id = make_user().get_json()["id"]
    assert client.delete(f"/api/users/{user_id}").status_code == 200
    assert client.get(f"/api/users/{user_id}").status_code == 404
    assert client.delete(f"/api/users/{user_id}").status_code == 404


def test_stats_counts_by_role(client, make_user):
    make_user()
    stats = client.get("/api/users/stats").get_json()
    assert stats["total"] == 2
    assert stats["by_role"]["admin"] == 2
    assert stats["by_role"]["viewer"] == 0
