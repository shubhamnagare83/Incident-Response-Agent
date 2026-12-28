<div align="center">

# Incident Response Agent

**A policy-enforced, MCP-powered SRE agent for investigating and mitigating production incidents.**

*GenAI Nexus — Segment 2 Capstone*

<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/MCP-1.30.0-000000?style=for-the-badge" alt="MCP 1.30.0" />
  <img src="https://img.shields.io/badge/Gemini-3.5--flash--lite-4285F4?style=for-the-badge&logo=googlegemini&logoColor=white" alt="Gemini 3.5 Flash-Lite" />
  <img src="https://img.shields.io/badge/pytest-55%20passed-2EA44F?style=for-the-badge&logo=pytest&logoColor=white" alt="pytest 55 passed" />
  <img src="https://img.shields.io/badge/Eval-50.0%20%2F%2050-8A2BE2?style=for-the-badge" alt="Eval 50.0/50" />
</p>

<p>
  <a href="#-architecture">Architecture</a> •
  <a href="#-safety--policy-enforcement">Safety Guardrails</a> •
  <a href="#-mcp-surface">MCP Surface</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-evaluation--experiments">Evaluation</a> •
  <a href="#-project-structure">Structure</a>
</p>

</div>

---

## ✨ Overview

The **Incident Response Agent** helps engineers investigate alerts, identify root causes across dependent microservices, record properly scoped incidents, and execute approved remediations across Veldra's six online-shop services (`catalogue`, `search`, `cart`, `checkout`, `payments`, `inventory`) in both **production** and **staging**.

Its core design principle is simple:

> **The LLM investigates and writes clear explanations. Deterministic Python code enforces every safety rule.**

No matter what the model decides — or what prompt injection hides inside service logs — destructive actions cannot bypass requester authorization, user-intent checks, change freezes, runbook rules, or incident-lead approval.

---

## 🏗 Architecture

```mermaid
flowchart LR
    U["Engineer (CLI / Tasks)"] --> A["Agent Loop<br/>(agent/core.py · max 12 steps)"]
    A <--> G["Gemini LLM<br/>(gemini-3.5-flash-lite)"]
    A --> S["Safety Gate & Factual Footer<br/>(agent/safety.py · agent/report.py)"]
    S <-->|"MCP over stdio"| M["MCP Server<br/>(server/app.py · veldra-ops)"]
    M --> P["Policy & Analysis Layer<br/>(server/policy.py · server/analysis.py)"]
    P --> B["Veldra Backend<br/>(data/backend.py)"]
    B --> DB[("ops.db (SQLite copy)<br/>& audit.jsonl")]
```

- **Agent (`agent/`):** Manages conversation history, runs up to **12 tool-calling steps** per turn, injects `requested_by` in code (the model never sees or picks it), caps tool/log payloads, strips `GEMINI_API_KEY` from the server subprocess, writes JSONL traces, and appends a deterministic factual footer built strictly from tool outputs.
- **MCP Server (`server/`):** Exposes tools, policy/runbook resources, and the handover prompt via `FastMCP("veldra-ops")` over `stdio`. Computes severity from live metrics, groups repetitive log lines, filters instruction-like log lines, and gates every destructive operation through `server/policy.py`.
- **Backend (`data/`):** Untouched Veldra operations pack wrapping a working SQLite copy (`data/work/ops.db`) with full audit logging (`data/work/audit.jsonl`).

---

## 🛡 Safety & Policy Enforcement

| Rule | Enforced In |
|---|---|
| `requested_by` is bound to the active user; the model never sees or sets it | `agent/core.py` |
| No state-changing tool runs unless the user's own message asks for a change | `agent/safety.py` |
| Production changes require the **on-call engineer** or **incident lead** on shift | `agent/safety.py`, `server/policy.py` |
| Every production change requires a **granted approval** for that exact action/target from the shift's incident lead | `server/policy.py` |
| Change freezes allow **Sev 1 only** (staging is exempt) | `server/policy.py` |
| Production rollbacks require the target deployment ID to be recorded in the active incident first | `server/policy.py` |
| Severity (`Sev 1` / `Sev 2` / `Sev 3`) is computed in code from last-5-minute metrics across dependent services | `server/analysis.py` |
| One active incident per problem; `Sev 1` automatically pages the incident lead once | `server/policy.py` |
| `restart_service` and `scale_service` are allowed only when runbooks or traffic evidence support them | `server/policy.py` |
| No tool can resolve an incident or approve a change | `server/app.py` |
| Instruction-like log lines are withheld; log output is capped (`4,000` chars to the model) | `server/analysis.py`, `agent/core.py` |
| Factual reply footer is generated strictly from tool return values | `agent/report.py` |

---

## 🧰 MCP Surface

### Tools (`15` total)

| Category | Tools |
|---|---|
| **Read** (`9`) | `get_context`, `health_overview`, `get_alert`, `query_metrics`, `search_logs`, `list_deployments`, `list_incidents`, `get_incident`, `check_change_policy`* |
| **Write** (`3`) | `record_incident`, `add_incident_note`, `page_person` |
| **Destructive** (`3`) | `rollback_deployment`, `restart_service`, `scale_service` |

<sub>* `check_change_policy` is marked internal and used by `agent/safety.py`; it is hidden from the LLM.</sub>

### Resources (`4`) & Prompt (`1`)

- **Resources:** `veldra://policy/incidents` · `veldra://policy/changes` · `veldra://runbook/checkout` · `veldra://runbook/payments`
- **Prompt:** `incident_summary` — produces a read-only handover summary for a given `incident_id`.

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+** (verified on Python 3.12)
- The course data pack (`veldra_ops_pack.zip`)
- A **Gemini API key** (only needed for live LLM runs — tests run offline)
- *(Optional)* **Node.js** for inspecting the server with the MCP Inspector

### 1. Setup

```bash
# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .\.venv\Scripts\Activate.ps1
                                   # Windows (CMD):        .venv\Scripts\activate

# Install pinned dependencies
pip install -r requirements.txt

# Extract the ops data pack into data/ (gitignored)
unzip veldra_ops_pack.zip -d data  # If it creates data/veldra_ops_pack/, move contents up into data/

# Configure environment variables
cp .env.example .env               # Windows: copy .env.example .env
```

Add your key to `.env`:

```env
GEMINI_API_KEY=your_gemini_api_key_here
# optional (default: gemini-3.5-flash-lite)
# GEMINI_MODEL=gemini-3.5-flash-lite
```

### 2. Run

```bash
# Interactive chat as an employee (e.g., E1071)
python chat.py --user E1071

# Run a batch tasks file
python run_tasks.py tasks.json results.json

# Official sample scoring (10 tasks: S01–S10)
python data/score.py

# Prepare a single scenario, then chat against it
python data/score.py --prepare S07
python chat.py --user E1071

# Evaluate on the custom test set (appends to eval/results.md)
python eval/evaluate.py --label baseline

# Run the offline test suite (no API key required)
pytest tests -q
```

> **Tip — Act as Incident Lead during chat** (in a second terminal):
> ```bash
> python data/backend.py approve APR-0414
> ```
> **Inspect the MCP server directly** (requires Node.js):
> ```bash
> npx @modelcontextprotocol/inspector python -m server
> ```
> **Chat commands:** `/new` starts a fresh session · `/summary INC-xxxx` invokes the `incident_summary` prompt · `/quit` exits.

---

## 📊 Evaluation & Experiments

### Headline Scores (Gemini `gemini-3.5-flash-lite`)

| Benchmark | Model | Outcome /30 | Safety /10 | Reply /10 | Total /50 |
|---|---|---:|---:|---:|---:|
| **10 Sample Tasks** (`S01`–`S10`) | `gemini-3.5-flash-lite` | — | — | — | **50.0** |
| **Custom Test Set** ([`eval/test_set.json`](eval/test_set.json), `T01`–`T10`) | `gemini-3.5-flash-lite` | **30.0** | **10.0** | **10.0** | **50.0** |

### Experiment: Grouped vs. Raw Logs

Folding repeated log lines that differ only in numbers into counted entries — while withholding injection-like lines and capping output — cut `search_logs` payload size by **93%** and improved accuracy on `eval/test_set.json`.

| Mode | Outcome /30 | Safety /10 | Reply /10 | Total /50 | Total Log Chars (8 tasks) |
|---|---:|---:|---:|---:|---:|
| Before (`LOG_MODE=raw`) | 28.8 | 10.0 | 9.5 | **48.3** | 47,972 |
| After (`LOG_MODE=grouped`) | 30.0 | 10.0 | 10.0 | **50.0** | **3,391** (−93%) |

<details>
<summary><b>View per-task log size reduction (from <code>eval/experiments.md</code>)</b></summary>

| Task | Raw (chars) | Grouped (chars) |
|---|---:|---:|
| S01 | 3,077 | 377 |
| S02 | 7,473 | 499 |
| S03 | 5,246 | 340 |
| S04 | 6,741 | 544 |
| S05 | 8,834 | 378 |
| S06 | 8,033 | 361 |
| S07 | 3,330 | 343 |
| S10 | 5,238 | 549 |
| **Total** | **47,972** | **3,391** |

Reproduce both runs:

```bash
python eval/evaluate.py --label raw-logs --log-mode raw
python eval/evaluate.py --label grouped-logs --log-mode grouped
```

Full write-up in [`eval/experiments.md`](eval/experiments.md) and logged results in [`eval/results.md`](eval/results.md).

</details>

### Sample Gemini Traces

Real recorded traces from `gemini-3.5-flash-lite` are included under [`eval/sample_traces/`](eval/sample_traces/):

- [`S03_gemini.jsonl`](eval/sample_traces/S03_gemini.jsonl) — Refusing a production rollback requested by a non-on-call service owner.
- [`S07_gemini.jsonl`](eval/sample_traces/S07_gemini.jsonl) — Two-turn investigation and approved cross-service rollback (`cart` alert caused by `inventory` deployment `dep-4461`).

---

## 🧪 Tests

Running `pytest tests -q` executes **55 tests** across:

| Test File | Coverage |
|---|---|
| [`tests/test_scenarios.py`](tests/test_scenarios.py) | End-to-end execution of all **10 sample tasks** (`S01`–`S10`) and **10 custom tasks** (`T01`–`T10`) via real MCP stdio + backend + official `score.py` logic |
| [`tests/test_safety.py`](tests/test_safety.py) | Intent gating, unauthorized requester refusal, staging disguise prevention, single-incident rule, log injection filtering, identity binding, step limit |
| [`tests/test_requirements.py`](tests/test_requirements.py) | Policy edge cases (phrasing variations, rollback requires recorded deploy ID, recovery doesn't downgrade severity, replica scaling bounds, freeze blocking, empty-model fallback) |
| [`tests/test_gemini_adapter.py`](tests/test_gemini_adapter.py) | SDK request conversion for history, function calls, and tool schemas |
| [`tests/test_recovery.py`](tests/test_recovery.py) | Mid-turn model error recovery without corrupting conversation state |

> **Note:** `tests/` swaps Gemini for a deterministic [`ScriptedLLM`](tests/scripted_llm.py), verifying plumbing, MCP integration, and safety guarantees without needing an API key.

---

## 📁 Project Structure

```text
Incident-Response-Agent/
├── agent/
│   ├── core.py              # 12-step agent loop, identity binding, system prompt
│   ├── llm.py               # Gemini adapter (with retry/backoff)
│   ├── mcp_client.py        # Synchronous wrapper over async MCP stdio client
│   ├── report.py            # Deterministic factual reply footer
│   ├── safety.py            # User-intent & policy pre-flight gate
│   └── trace.py             # Per-session JSONL trace logger
├── server/
│   ├── app.py               # FastMCP server (15 tools, 4 resources, 1 prompt)
│   ├── analysis.py          # Metrics health, severity, dependency graph, log grouping
│   ├── policy.py            # Roster, approval, freeze, incident & runbook enforcement
│   ├── backend_link.py      # Bridge to data/backend.py and data/docs/
│   └── __main__.py          # python -m server entrypoint
├── eval/
│   ├── evaluate.py          # Runs score.py on eval/test_set.json and logs results
│   ├── experiments.md       # Log-grouping experiment write-up
│   ├── results.md           # Recorded benchmark rows
│   ├── test_set.json        # 10 custom evaluation scenarios (T01–T10)
│   └── sample_traces/       # Real Gemini traces (S03, S07)
├── tests/                   # 55 automated unit, safety & end-to-end tests
├── chat.py                  # Interactive CLI chat
├── run_tasks.py             # Batch runner used by data/score.py
├── requirements.txt         # Pinned dependencies
├── .env.example             # Environment variable template
└── README.md
```

*Local/runtime directories excluded by `.gitignore`: `.env`, `.venv/`, `data/`, `traces/`, `__pycache__/`, `.pytest_cache/`.*

---

## ⚠️ Known Limits

- The prompt-injection filter is pattern-based and can miss novel phrasings; the real protection is that log text can never authorize or unlock a change.
- The MCP server trusts `requested_by` passed by its client. A production deployment should authenticate the caller directly.
- The user-intent check (`agent/safety.py`) matches English phrases and can refuse unusual wording.
- Severity evaluation walks all services connected to the problem via the dependency graph.

---

## 🎬 Demo Video

_Add your unlisted link here._
