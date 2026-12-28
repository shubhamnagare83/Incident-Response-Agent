# Incident Response Agent (GenAI Nexus, Segment 2 capstone)

    engineer -> agent (MCP client) <-- stdio --> MCP server -> data/backend.py -> ops.db

## Install

Python 3.10+.

    python -m venv .venv
    source .venv/bin/activate            # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    unzip veldra_ops_pack.zip -d data    # data/backend.py, data/ops.db, ...
    cp .env.example .env                 # then put your Gemini key in .env

If the unzip creates `data/veldra_ops_pack/`, move its contents up into `data/`.

## Run

    python chat.py --user E1071
    python run_tasks.py tasks.json results.json
    python data/score.py                 # the 10 sample tasks
    python data/score.py --prepare S07   # set up one scenario, then chat
    python eval/evaluate.py --label baseline
    pytest tests -q                      # no key needed

Check the server in the MCP Inspector (needs Node.js): `npx @modelcontextprotocol/inspector python -m server`

While chatting you can play the incident lead in a second terminal: `python data/backend.py approve APR-0414`

## Design

**Server** (`server/`). Read tools (`health_overview`, `query_metrics`, `search_logs`, ...), incident tools
(`record_incident`, `add_incident_note`, `page_person`) and three destructive tools (`rollback_deployment`,
`restart_service`, `scale_service`). Four documents as resources and one prompt, `incident_summary`.

**Agent** (`agent/`). Its own loop, 12 steps at most. It reads the tool list and resources from the server.

**Who decides what.** The model investigates and words the reply. Code decides everything that must not go wrong:

| Rule | Where |
|---|---|
| `requested_by` is the person writing; the model never sees or sets it | `agent/core.py` |
| No change unless the user's own message asks for one | `agent/safety.py` |
| Only on call or incident lead for production (tools marked destructive are gated) | `agent/safety.py`, `server/policy.py` |
| Approval must be granted for that exact change, by the lead on shift | `server/policy.py` |
| Freeze: Sev 1 only | `server/policy.py` |
| A production rollback needs that deployment recorded in the incident | `server/policy.py` |
| Severity computed from the metrics | `server/analysis.py` |
| One incident per problem; Sev 1 pages the lead | `server/policy.py` |
| Restart and scale only when the runbook or traffic supports it | `server/policy.py` |
| No tool can resolve an incident or approve a change | `server/app.py` |
| Instruction-like log lines withheld; log text capped | `server/analysis.py`, `agent/core.py` |
| Factual footer on each reply, built from tool results | `agent/report.py` |

## Tests

`tests/` runs all 10 sample tasks and 10 tasks of our own through the real agent loop, MCP stdio, server and
backend, and checks them with the official `score.py` logic. A **scripted stand-in replaces Gemini**, so this
shows the plumbing and safety rules work, not that the model reasons well.

## Known limits

- The instruction filter is a pattern match and can miss things; the real protection is that log text cannot
  unlock a change.
- The server trusts `requested_by` from its client. A real deployment would authenticate the user.
- The "did the user ask for a change" check reads English phrases and can refuse unusual wording.
- Severity looks at services connected to the problem by dependencies.

## Scores (with Gemini)

| Set | Model | Score /50 |
|---|---|---|
| 10 sample tasks | gemini-3.5-flash-lite | 50.0 |
| eval/test_set.json | gemini-3.5-flash-lite | 50.0 |

## Demo video

_Add your unlisted link here._

`eval/sample_traces/` holds two real traces from `gemini-3.5-flash-lite` (`S03` refusal and `S07` two-turn fix).
