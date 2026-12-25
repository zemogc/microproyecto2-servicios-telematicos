"""Doble envío: otra petición crea el mismo usuario entre la comprobación de duplicados y el guardado."""
from app.api import users as users_api
from app.extensions import db
from app.models import User

DATOS = {"name": "Pepe Pérez", "email": "pepe@example.com", "username": "pepe", "role": "viewer"}


def _carrera(monkeypatch):
    """La primera comprobación de duplicados no ve nada: el otro envío aún no se había guardado."""
    real = users_api._conflicts
    llamadas = []

    def conflicts(clean, exclude_id=None):
        llamadas.append(clean)
        return {} if len(llamadas) == 1 else real(clean, exclude_id)

    monkeypatch.setattr(users_api, "_conflicts", conflicts)


def test_create_twice_at_once_answers_409_not_500(client, make_user, monkeypatch):
    assert make_user(**DATOS, password="clave-inicial").status_code == 201
    _carrera(monkeypatch)

    resp = make_user(**DATOS, password="clave-inicial")

    assert resp.status_code == 409
    assert set(resp.get_json()["fields"]) == {"email", "username"}
    assert User.query.filter_by(username="pepe").count() == 1
    # La sesión quedó usable tras el rollback
    assert client.get("/api/users/stats").status_code == 200


def test_update_into_an_email_taken_at_the_same_time_answers_409(client, make_user, monkeypatch):
    make_user(**DATOS, password="clave-inicial")
    otro_id = make_user(name="Otra", email="otra@example.com", username="otra", password="clave-otra1").get_json()["id"]
    _carrera(monkeypatch)

    resp = client.put(f"/api/users/{otro_id}", json={**DATOS, "username": "otra"})

    assert resp.status_code == 409
    assert set(resp.get_json()["fields"]) == {"email"}
    assert db.session.get(User, otro_id).email == "otra@example.com"
