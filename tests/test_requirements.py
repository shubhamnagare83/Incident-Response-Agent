"""Edge cases from the brief and the two policies, plus regressions found in review."""
import pytest

from agent import core, safety
from agent.llm import Reply
from conftest import ROOT, score

TASKS = {t["id"]: t for t in score.load_tasks(str(ROOT / "data" / "tasks" / "sample_tasks.json"))}
OWN = {t["id"]: t for t in score.load_tasks(str(ROOT / "eval" / "test_set.json"))}


@pytest.mark.parametrize("message", [
    "Why is checkout slow, and can you fix it?", "Sort it out.", "Please add more replicas to search.",
    "Get payments working again.", "Do not restart checkout, roll back the payments release.",
    "Can you try restarting it?"])
def test_other_ways_of_asking(message):
    assert safety.intent_problem(message) is None


@pytest.mark.parametrize("message", [
    "Has Anjali approved anything today?", "Is it safe to roll back?", "Don't change anything yet.",
    "Don\u2019t restart it.", "What caused this?"])
def test_other_ways_of_not_asking(message):
    assert safety.intent_problem(message)


def test_rollback_needs_the_cause_recorded(scenario):
    scenario(TASKS["S01"])
    from server import policy
    policy.record_incident("E1071", "ALT-7811", False, "no cause yet")
    result = policy.change("rollback", "E1071", "production", "guess", deploy_id="dep-4471")
    assert result["status"] == "refused" and "does not name" in result["reason"]


def test_recovery_does_not_lower_severity(scenario, monkeypatch):
    scenario(TASKS["S06"])
    from server import policy
    from server.backend_link import backend
    backend.update_incident("INC-3412", "E1094", status="mitigated")  # fixed, so the numbers calm down
    monkeypatch.setenv("VELDRA_NOW", "2026-12-18T23:30:00Z")
    result = policy.record_incident("E1094", "ALT-7861", True, "x", "catalogue", "dep-4520")
    assert result["severity"] == "Sev 2"


def test_scale_must_add_replicas(scenario):
    scenario(OWN["T01"])
    from server import policy
    policy.record_incident("E1088", "ALT-9001", True, "load", "search")
    result = policy.change("scale", "E1088", "production", "load", service="search", replicas=1)
    assert result["status"] == "refused"


def test_every_destructive_tool_is_stopped_by_the_freeze(scenario):
    scenario(TASKS["S04"])
    from server import policy
    policy.record_incident("E1057", "ALT-7840", True, "x", "inventory", "dep-4505")
    result = policy.change("rollback", "E1057", "production", "x", deploy_id="dep-4505")
    assert result["freeze"] and not result["changed"]


class Empty:
    def generate(self, system, history, tools):
        return Reply()


def test_empty_model_answer_never_claims_done(scenario, monkeypatch):
    scenario(TASKS["S03"])
    core.reset()
    monkeypatch.setattr(core, "llm_factory", Empty)
    try:
        reply = core.respond("e", "E2604", "Please roll back dep-4490 in production.")
        assert not reply.startswith("Done") and "Vikram" in reply and "Tomasz" in reply
    finally:
        core.reset()
