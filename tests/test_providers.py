import json

import httpx

from rag_sin.providers import Providers


def test_generation_receives_documentary_text_without_internal_metadata(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-secret")

    def respond(request):
        body = json.loads(request.content)
        payload = json.loads(body["messages"][1]["content"])
        assert payload["evidencia"] == [{
            "id": "P1",
            "norma": "Resolución 25/2020",
            "pagina_pdf": 2,
            "fragmento": "Se autoriza la ejecución de una obra.",
        }]
        result = {"estado": "abstencion", "afirmaciones": [],
                  "evidencia_faltante": "Falta el acta de recepción de la obra."}
        return httpx.Response(200, json={"choices": [{
            "finish_reason": "stop", "message": {"content": json.dumps(result)}
        }]})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = Providers(client).answer("¿Cuándo se recibió la obra?", [{
            "id": "P1", "documento": "123-456", "norma": "Resolución 25/2020",
            "articulo": "7", "pagina_pdf": 2,
            "fragmento": "Se autoriza la ejecución de una obra.",
        }])
    assert result["estado"] == "abstencion"
    assert not result["afirmaciones"]
