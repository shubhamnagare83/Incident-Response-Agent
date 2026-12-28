from agent import core
from agent.llm import Reply
from conftest import ROOT, score

TASKS = {t["id"]: t for t in score.load_tasks(str(ROOT / "data" / "tasks" / "sample_tasks.json"))}


class FailsMidTurn:
    calls = 0

    def generate(self, system, history, tools):
        self.calls += 1
        if self.calls == 1:
            return Reply(calls=[("list_incidents", {})])
        if self.calls == 2:
            raise TimeoutError("model unavailable")
        assert [h["role"] for h in history] == ["user", "model", "user"]
        return Reply(text="recovered")


def test_model_failure_does_not_break_the_conversation(scenario, monkeypatch):
    scenario(TASKS["S09"])
    core.reset()
    monkeypatch.setattr(core, "llm_factory", FailsMidTurn)
    try:
        assert "error" in core.respond("z", "E1094", "hello")
        assert core.respond("z", "E1094", "again").startswith("recovered")
    finally:
        core.reset()
