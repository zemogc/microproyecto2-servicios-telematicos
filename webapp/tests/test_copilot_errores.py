"""Traducción de los errores de la API de Claude a mensajes de CopilotUnavailable."""
from types import SimpleNamespace

import anthropic
import pytest

from app.services import copilot, insights
from app.services.copilot import CopilotUnavailable

SNAPSHOT = {"metrics": {"cpu_percent": 10.0}, "alerts": []}


def _error(cls, status_code=None):
    # Sin pasar por __init__: no hace falta una respuesta HTTP real para probar el mapeo.
    exc = cls.__new__(cls)
    exc.status_code, exc.message = status_code, "detalle de la API"
    return exc


def _client_que(monkeypatch, *, raises=None, response=None):
    def create(**kwargs):
        if raises is not None:
            raise raises
        return response

    class FakeClient:
        def __init__(self, **kwargs):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))

    monkeypatch.setattr(copilot.anthropic, "Anthropic", FakeClient)


def _ask():
    return copilot.ask_claude("k", "m", "low", SNAPSHOT, insights.evaluate(SNAPSHOT))


@pytest.mark.parametrize(
    ("exc", "mensaje"),
    [
        (_error(anthropic.AuthenticationError, 401), "La clave de Anthropic no es válida."),
        (_error(anthropic.RateLimitError, 429), "Límite de uso de la API alcanzado, intenta más tarde."),
        (_error(anthropic.InternalServerError, 500), "La API de Claude respondió 500."),
        (_error(anthropic.APIStatusError, 529), "La API de Claude respondió 529."),
        (_error(anthropic.APIConnectionError), "No hay conexión con la API de Claude."),
        (_error(anthropic.APITimeoutError), "No hay conexión con la API de Claude."),
    ],
    ids=["clave", "limite", "500", "sobrecarga", "conexion", "timeout"],
)
def test_api_errors_become_user_facing_messages(monkeypatch, exc, mensaje):
    _client_que(monkeypatch, raises=exc)
    with pytest.raises(CopilotUnavailable) as info:
        _ask()
    assert str(info.value) == mensaje
    assert info.value.__cause__ is exc  # el error original queda encadenado para los logs


@pytest.mark.parametrize("content", [[], [SimpleNamespace(type="thinking", thinking="...")],
                                     [SimpleNamespace(type="text", text="  \n ")]])
def test_response_without_text_is_unavailable(monkeypatch, content):
    # Solo razonamiento, sin bloques o con texto en blanco: no hay nada que mostrar.
    _client_que(monkeypatch, response=SimpleNamespace(stop_reason="end_turn", model="m", content=content))
    with pytest.raises(CopilotUnavailable, match="no devolvió texto"):
        _ask()
