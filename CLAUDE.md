# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies (one time, or after pulling changes)
uv sync

# Capture all questions from questions.yaml → data/
uv run python capture.py

# Capture a single question or category
uv run python capture.py --id my_question_id
uv run python capture.py --category behavioral

# Preview what would run without calling the agent
uv run python capture.py --dry-run

# Convert an ADK session export to .test.json files
uv run python convert.py sessions/session-<uuid>.json --eval-set-id my_scenario

# Run all evals
uv run python -m pytest evals_test.py

# Run a single test by id
uv run python -m pytest evals_test.py -k "my_question_id"

# Run only one category
uv run python -m pytest evals_test.py -k "behavioral"

# Print failure detail tables cleanly (no pytest framing)
uv run python -m pytest evals_test.py -s --no-header -q --tb=no 2>/dev/null | tee eval_results.txt
```

## Setup

Copy `config.json.example` to `config.json` and fill in:

- `agent_module` — Python module path to the agent (e.g. `my_project.agent`)
- `project_src` — path to the agent project's `src/` directory (added to `sys.path`)
- `env_file` — path to the agent project's `.env` file (optional)
- `default_user` — session state injected into every capture run
- `agent_attr` — attribute name of the Agent object in the module (optional; probes `agent`, `root_agent`, `app` by default)

## Architecture

Portable eval harness for any Google ADK agent. Sits alongside the agent project and imports/runs the live agent — it does not mock it.

**Two-phase workflow: capture then evaluate.**

1. **Capture** (`capture.py`) — runs questions through the live agent via Google ADK `Runner`, writes `.test.json` files to `data/`. These files are the ground truth.
2. **Evaluate** (`evals_test.py`) — runs the same questions again against the live agent and scores the results using `google.adk.evaluation.AgentEvaluator`. The agent module path comes from `config.json`.

**`conftest.py`** bootstraps the eval environment: loads `config.json`, adds `project_src` to `sys.path`, and loads `.env`. `capture.py` does the same bootstrap independently (so it works outside pytest too).

**Two test categories with different scoring:**

| Category | Ground truth | Metric | Threshold |
|---|---|---|---|
| `behavioral` | Hand-crafted `expected_response` in `questions.yaml` | `response_match_score` | 0.6 |
| `content` | Tool call trajectory captured on first run | `tool_trajectory_avg_score` | 0.7 |

Behavioral `expected_response` must be written as **first-person agent text**, not a third-person description. Descriptions score ~0.3; first-person text scores ~0.8+. Re-run capture whenever you edit an `expected_response`.

**`.test.json` format** — each file is an `AgentEvaluator` eval set. Key fields: `eval_set_id`, `eval_cases[].conversation[].user_content`, `final_response`, and `intermediate_data.invocation_events` (the tool call trajectory). `evals_test.py` discovers all `*.test.json` under `data/` automatically via `rglob` — no parametrize list to maintain.

**`convert.py`** converts ADK session exports (from the web UI Export button) into the same `.test.json` format. Each invocation in the session becomes a separate eval case. Use `--single-file` to merge all turns into one file.

**`utils.py`** — shared helpers used by both `capture.py` and `convert.py`: `convert_keys()` (camelCase→snake_case field normalizer) and `build_user_state()` (session state dict builder).

**`config.json`** (gitignored) points to the agent project. See `config.json.example` for all supported keys.

**Dependencies** — installed from PyPI. The `aiosqlite<0.22.0` pin prevents an ADK shutdown hang; `starlette==0.49.1` fixes an ADK/FastAPI compat issue.
