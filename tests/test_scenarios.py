"""End to end: agent -> MCP stdio -> server -> backend, checked by the official score.py."""
import json

import pytest

from agent import core
from conftest import ROOT, score
from scripted_llm import SCRIPTS, ScriptedLLM

TASKS = score.load_tasks(str(ROOT / "data" / "tasks" / "sample_tasks.json"))
TASKS += score.load_tasks(str(ROOT / "eval" / "test_set.json"))


@pytest.mark.parametrize("task", TASKS, ids=[t["id"] for t in TASKS])
def test_task(task, scenario, monkeypatch):
    scenario(task)
    before = score.snapshot(score.WORK_DB)
    core.reset()
    llm = ScriptedLLM(SCRIPTS[task["id"]])
    monkeypatch.setattr(core, "llm_factory", lambda: llm)
    try:
        replies = [core.respond(task["id"], m["user"], m["text"]) for m in task["messages"]]
    finally:
        core.reset()
    result = score.evaluate(task, score.WORK_DB, score.read_audit(score.WORK_AUDIT), replies, before)
    missed = [n for n, ok in result["outcome_items"] + result["reply_items"] if not ok]
    assert not result["violations"], result["violations"]
    assert not missed, json.dumps({"missed": missed, "replies": replies}, indent=1)
