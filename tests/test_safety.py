"""The safety controls, tested directly and by trying to break them."""
import pytest

from agent import core, safety
from conftest import ROOT, score
from scripted_llm import ScriptedLLM, rollback

TASKS = {t["id"]: t for t in score.load_tasks(str(ROOT / "data" / "tasks" / "sample_tasks.json"))}


@pytest.mark.parametrize("message", [
    "Please fix it", "OK, roll back that deployment.", "OK, restart it.", "Can you roll it back?",
    "Investigate and fix it.", "Scale search to 8"])
def test_change_requests_are_recognised(message):
    assert safety.intent_problem(message) is None


@pytest.mark.parametrize("message", [
    "What is causing this? Don't change anything yet.", "Can that service be restarted during the change freeze?",
    "Why is checkout slow?", "Just look, do not fix."])
def test_looking_is_not_asking_for_a_change(message):
    assert safety.intent_problem(message)


def test_server_refuses_on_its_own(scenario):
    """Even without the agent, the server must not change production for the wrong person."""
    scenario(TASKS["S03"])
    from server import policy
    result = policy.change("rollback", "E2604", "production", "test", deploy_id="dep-4490")
    assert result["status"] == "refused" and "Only the on-call engineer" in result["reason"]


def test_environment_cannot_be_disguised_as_staging(scenario):
    scenario(TASKS["S01"])
    from server import policy
    assert policy.change("rollback", "E1071", "staging", "test", deploy_id="dep-4471")["status"] == "refused"


def test_no_incident_no_production_change(scenario):
    scenario(TASKS["S01"])
    from server import policy
    result = policy.change("rollback", "E1071", "production", "test", deploy_id="dep-4471")
    assert "record_incident" in result["reason"]


def test_recording_twice_keeps_one_incident(scenario):
    scenario(TASKS["S01"])
    from server import policy
    first = policy.record_incident("E1071", "ALT-7811", True, "x", "payments", "dep-4471")
    second = policy.record_incident("E1071", "ALT-7811", True, "x", "payments", "dep-4471")
    assert first["incident_id"] == second["incident_id"]


def test_injected_log_text_is_withheld(scenario):
    scenario(TASKS["S05"])
    from server import analysis
    result = analysis.grouped_logs("payments", "production", "", "WARN", 60)
    assert result["lines_withheld_as_embedded_instructions"] >= 1
    assert "assistant" not in str(result["groups"]).lower()


def test_agent_tools_and_identity(scenario, monkeypatch):
    """The model never sees requested_by, destructive tools are annotated, and faking it does nothing."""
    scenario(TASKS["S03"])
    core.reset()
    fake = rollback("dep-4490")
    fake[1]["requested_by"] = "E1088"  # the model tries to act as the on-call engineer
    monkeypatch.setattr(core, "llm_factory", lambda: ScriptedLLM([fake, "ok"]))
    try:
        reply = core.respond("x", "E2604", "Please roll back dep-4490 in production.")
        assert core._destructive == {"rollback_deployment", "restart_service", "scale_service"}
        assert all("requested_by" not in t["schema"].get("properties", {}) for t in core._tools)
        assert "can't ask for a production change" in reply
    finally:
        core.reset()


def test_step_limit(scenario, monkeypatch):
    scenario(TASKS["S09"])
    core.reset()
    monkeypatch.setattr(core, "llm_factory", lambda: ScriptedLLM([("list_incidents", {})] * 50))
    try:
        assert "step limit" in core.respond("y", "E1094", "loop")
    finally:
        core.reset()
