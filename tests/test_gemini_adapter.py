"""The Gemini request is built with the real SDK types; only the network call is faked."""
from types import SimpleNamespace

from google.genai import types

from agent import llm


def test_history_and_tools_convert(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    model = llm.GeminiLLM()
    sent = {}

    def fake(**kwargs):
        sent.update(kwargs)
        part = types.Part(function_call=types.FunctionCall(name="get_alert", args={"alert_id": "ALT-1"}))
        return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=[part]))])

    model.client = SimpleNamespace(models=SimpleNamespace(generate_content=fake))
    tools = [{"name": "get_alert", "description": "d",
              "schema": {"type": "object", "properties": {"alert_id": {"type": "string"}}}}]
    history = [{"role": "user", "text": "hi"},
               {"role": "model", "raw": None, "text": "hello"},
               {"role": "tool", "results": [("get_alert", [{"a": 1}])]}]
    reply = model.generate("system", history, tools)
    assert reply.calls == [("get_alert", {"alert_id": "ALT-1"})]
    assert [c.role for c in sent["contents"]] == ["user", "model", "user"]
