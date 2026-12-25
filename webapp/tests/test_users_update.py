"""PUT/GET de /api/users/<id>: cambios de contraseña, conflictos y errores de entrada."""
from app.extensions import db
from app.models import User

from conftest import login

DATOS = {"name": "Pepe Pérez", "email": "pepe@example.com", "username": "pepe", "role": "viewer"}


def test_password_change_via_api_replaces_it_and_closes_open_sessions(app, client, make_user):
    user_id = make_user(**DATOS, password="clave-inicial").get_json()["id"]
    sesion = app.test_client()
    login(sesion, "pepe", "clave-inicial")
    assert sesion.get("/api/auth/me").status_code == 200

    resp = client.put(f"/api/users/{user_id}", json={**DATOS, "password": "clave-nueva-123"})
    assert resp.status_code == 200
    assert "password" not in resp.get_json() and "password_hash" not in resp.get_json()

    assert sesion.get("/api/auth/me").status_code == 401  # la sesión abierta ya no vale
    assert login(app.test_client(), "pepe", "clave-inicial").status_code == 401
    assert login(app.test_client(), "pepe", "clave-nueva-123").status_code == 302


def test_short_password_on_update_is_rejected_and_old_one_kept(client, make_user):
    user_id = make_user(**DATOS, password="clave-inicial").get_json()["id"]
    resp = client.put(f"/api/users/{user_id}", json={**DATOS, "password": "corta"})
    assert resp.status_code == 422
    assert set(resp.get_json()["fields"]) == {"password"}
    assert db.session.get(User, user_id).check_password("clave-inicial")


def test_update_cannot_take_another_users_email_or_username(client, make_user):
    make_user()  # ada / ada@example.com
    user_id = make_user(**DATOS, password="clave-inicial").get_json()["id"]
    resp = client.put(f"/api/users/{user_id}", json={**DATOS, "email": "ADA@example.com", "username": "ada"})
    assert resp.status_code == 409
    assert set(resp.get_json()["fields"]) == {"email", "username"}
    assert db.session.get(User, user_id).email == "pepe@example.com"


def test_get_by_id_unknown_user_and_non_json_body(client, make_user):
    assert client.get("/api/users/9999").status_code == 404
    assert client.put("/api/users/9999", json=DATOS).status_code == 404
    user_id = make_user().get_json()["id"]
    detalle = client.get(f"/api/users/{user_id}").get_json()
    assert (detalle["id"], detalle["username"]) == (user_id, "ada")
    assert not {"password", "password_hash"} & set(detalle)
    resp = client.put(f"/api/users/{user_id}", data="no es json", content_type="text/plain")
    assert resp.status_code == 400
