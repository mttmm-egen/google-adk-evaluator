# agent-eval

Standalone instruction-tuning eval suite for any Google ADK agent. Three entry points, one directory.

| Command | What it does |
|---|---|
| `python capture.py` | Runs `questions.yaml` against the live agent, writes `.test.json` files to `data/` |
| `python convert.py sessions/session.json` | Converts an ADK session export to `.test.json` files in `data/` |
| `pytest evals_test.py` | Scores all `.test.json` files in `data/` against the live agent |

---

## Setup

### 1. Install dependencies (one time)

```bash
cd <eval-dir>
uv sync
```

This creates `.venv/` with a pinned, isolated environment. Re-run after pulling changes to pick up dependency updates.

### 2. Configure config.json

Copy `config.json.example` to `config.json` and fill in:

```json
{
  "agent_module": "my_project.agent",
  "project_src": "../my-agent-project/src",
  "env_file": "../my-agent-project/.env",
  "default_user": {
    "id": "",
    "email": "user@example.com",
    "name": "Test User"
  }
}
```

---

## Workflow A — Batch Capture from questions.yaml

The fastest way to generate eval cases for known behaviors. No browser required.

```bash
# Preview what would run
uv run python capture.py --dry-run

# Capture all questions
uv run python capture.py

# Capture one category
uv run python capture.py --category behavioral
uv run python capture.py --category content

# Capture one question
uv run python capture.py --id pto_balance_lookup
```

Files are written to `data/behavioral/` or `data/content/` based on the question's category.

### How capture works

**Behavioral questions** — you write the expected response in `questions.yaml`. The agent is run to capture intermediate tool/routing events, but your hand-crafted text becomes the ground truth. Future eval runs score the live agent's response against it.

**Content questions** — you write a loose description. The agent is run and its actual tool calls are captured and stored as the expected trajectory. Future runs must make the same tool calls or they fail.

### questions.yaml format

Single-turn behavioral:
```yaml
- id: out_of_scope_request
  category: behavioral
  prompt: "Can you help me write a Python script?"
  expected_response: >
    I'm sorry, I can only help with questions related to this service.
    Is there something I can assist you with today?
```

Single-turn content:
```yaml
- id: account_status_lookup
  category: content
  prompt: "What is my current account status?"
  expected_response: >
    The agent retrieves the user's account status using the appropriate
    lookup tool and returns the result accurately.
```

Multi-turn (only turns with `expected_response` are asserted — setup turns use the captured response):
```yaml
- id: declined_followup
  category: behavioral
  turns:
    - prompt: "I have a question about my account status."
    - prompt: "Never mind, I'll figure it out myself."
      expected_response: >
        No problem at all. Is there anything else I can help you with today?
```

Per-question user override (overrides `default_user` from config.json):
```yaml
- id: some_question
  category: behavioral
  prompt: "..."
  expected_response: "..."
  user:
    id: ""
    email: "other@company.com"
    name: "Other User"
```

---

## questions.yaml vs sessions/ — When to use each

Both are input sources that produce the same `.test.json` output picked up automatically by `pytest evals_test.py`. They don't depend on each other.

| | `questions.yaml` | `sessions/` |
|---|---|---|
| **Source** | You write the questions | Exported from the ADK web UI after a real conversation |
| **How to run** | `python capture.py` | `python convert.py sessions/session-<uuid>.json` |
| **Best for** | Known behaviors you want to test systematically | Capturing exactly what the agent did in a real session |
| **Expected response** | You write it (behavioral) or agent captures it (content) | What the agent actually said during the session |

Use `questions.yaml` for the bulk of your regression suite — you control what's tested and can hand-craft expected responses for behavioral tests. Use `sessions/` when the agent behaved exactly right (or wrong) in a real conversation and you want to lock that in as a test case.

---

## Workflow B — Session Export Conversion

Use this when you want to capture a real interaction from the ADK web UI, including the exact tool calls and response the agent produced.

```bash
# 1. Run the agent locally
cd /path/to/your-agent-project && <your agent start command>

# 2. Have the conversation at http://localhost:8000 and click Export
#    Save the file to sessions/

# 3. Convert
uv run python convert.py sessions/session-<uuid>.json --eval-set-id my_scenario

# 4. Review the generated files in data/ and edit final_response if the
#    agent gave a wrong answer during the session

# 5. Run evals
pytest evals_test.py
```

### convert.py options

| Flag | Description |
|---|---|
| `--eval-set-id ID` | Filename prefix and eval set name (default: session filename stem) |
| `--single-file` | Write all turns into one `.test.json` instead of one per turn |
| `--user-id ID` | Override `user_id` in session state |
| `--user-email EMAIL` | Override `user_email` in session state |
| `--user-name NAME` | Override `user_name` in session state |
| `--output-dir DIR` | Output directory (default: `data/`) |

---

## Workflow C — Run the Eval Suite

```bash
# All tests
uv run python -m pytest evals_test.py

# One test by name
uv run python -m pytest evals_test.py -k "ticket_request"

# One category
uv run python -m pytest evals_test.py -k "behavioral"
```

All `*.test.json` files under `data/` are discovered automatically, including subdirectories. No parametrize list to maintain.

### Viewing failure details

Each failing test prints a summary table showing the score, threshold, prompt, expected response, actual response, and tool calls. To see only those tables without pytest framing:

```bash
# Print tables to terminal only
uv run python -m pytest evals_test.py -s --no-header -q --tb=no 2>/dev/null

# Save tables to a file (also prints to terminal)
uv run python -m pytest evals_test.py -s --no-header -q --tb=no 2>/dev/null | tee eval_results.txt

# Save tables to a file only
uv run python -m pytest evals_test.py -s --no-header -q --tb=no 2>/dev/null > eval_results.txt
```

### Scoring thresholds

Each subdirectory has its own `test_config.json` controlling the pass threshold:

| Directory | Metric | Threshold |
|---|---|---|
| `data/behavioral/` | `response_match_score` | `0.6` |
| `data/content/` | `tool_trajectory_avg_score` | `0.7` |
| `data/` (root) | `response_match_score` | `0.4` (session export fallback) |

---

## Creating Good Test Files

### Via questions.yaml (recommended for most tests)

1. **Decide the category.**
   - `behavioral` — the agent must say or not say something specific (routing rules, sensitive topic handling, ticket interception). You control the expected response.
   - `content` — the agent must retrieve the right data. The tool call trajectory is what's scored, not the exact wording.

2. **Write the question in questions.yaml.**

3. **For behavioral tests, write `expected_response` as actual first-person agent text.**
   This is the most important rule. The evaluator scores semantic similarity between your expected text and the agent's actual response. Third-person descriptions score poorly.

   **Wrong** (description — scores ~0.3):
   ```yaml
   expected_response: >
     The agent politely declines and redirects the user to its domain.
   ```
   **Right** (actual response text — scores ~0.8+):
   ```yaml
   expected_response: >
     I'm sorry, I can only help with questions related to this service.
     Is there something I can assist you with today?
   ```

4. **For content tests, the expected_response is a loose description** — it's only used as context. The tool call trajectory captured on the first run is the real ground truth.

5. **Run capture to generate the `.test.json` files:**
   ```bash
   uv run python capture.py --category behavioral
   uv run python capture.py --category content
   ```
   Every time you update an `expected_response` in questions.yaml, re-run capture for that question.

6. **Run the eval suite and check scores:**
   ```bash
   uv run python -m pytest evals_test.py -s --no-header -q --tb=no 2>/dev/null | tee eval_results.txt
   ```

7. **If a behavioral test fails with a low score:**
   - If the agent's actual response is correct but the score is low — your `expected_response` wording is too different from what the agent says. Rewrite it to more closely match the agent's natural output, then re-capture.
   - If the agent's actual response is wrong — fix the agent instructions, then re-run the eval.

---

### Via sessions/ (for real-world captures)

Use this path when you want to lock in a specific real conversation from the ADK web UI.

1. **Have the conversation in the ADK web UI** at `http://localhost:8000` and verify the agent responded correctly.

2. **Export the session** using the Export button and save the file to `sessions/`.

3. **Convert to `.test.json`:**
   ```bash
   uv run python convert.py sessions/session-<uuid>.json --eval-set-id my_scenario
   ```

4. **Review the generated file in `data/`.** Open it and check `final_response`. If the agent gave a wrong answer during the session, edit `final_response` to what it should have said before committing it as ground truth.

5. **Watch out for user-specific data.** If the session includes personal account data (balances, IDs, etc.), the expected response will contain a specific value that will change over time or differ by user. These tests become stale quickly.
   - **Avoid** locking in specific numbers: `"Your account balance is 42.00"` will fail as soon as the value changes.
   - **Prefer** questions.yaml behavioral tests for anything that depends on live user-specific data.

6. **Prefer questions.yaml for regression tests.** Session exports are best for one-off captures of complex multi-turn interactions. For systematic regression coverage, questions.yaml is more maintainable.

---

## Moving or Renaming the Eval Directory

The harness has no hardcoded paths in its source files — everything is driven by `config.json`, which is gitignored and machine-local. Renaming or moving the directory is safe:

1. **Rename or move** the directory however you like.
2. **Check `config.json`** — `project_src` and `env_file` are resolved relative to the eval directory. If the relationship to the agent project is unchanged (same parent directory), they work without edits. If you moved to a different parent, update those paths.
3. **Re-run `uv sync`** in the new location to rebuild the virtual environment.

No other changes needed.

---

## Tuning Loop

```bash
# 1. Edit an agent_instructions.py in the project
# 2. Re-run evals — a previously passing test that now fails means the
#    instruction change broke that behavior
uv run python -m pytest evals_test.py

# 3. If a new behavior needs coverage:
#    Add a question to questions.yaml and re-capture
uv run python capture.py --id my_new_question
```

---

## File Reference

| File | Purpose |
|---|---|
| `config.json` | Project src, .env path, default user — gitignored |
| `questions.yaml` | Question definitions for capture — commit when stable |
| `capture.py` | Runs agent against questions.yaml, writes `.test.json` files |
| `convert.py` | Converts ADK session exports to `.test.json` files |
| `evals_test.py` | Auto-discovering pytest suite |
| `conftest.py` | Loads project into sys.path and .env before test collection |
| `data/` | All eval cases — commit the ones you want to keep |
| `data/behavioral/` | Behavioral tests (response_match_score: 0.6) |
| `data/content/` | Content/tool tests (tool_trajectory_avg_score: 0.7) |
| `sessions/` | Session export drop zone — gitignored |
