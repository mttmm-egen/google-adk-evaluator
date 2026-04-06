"""
evals_test.py — auto-discovering instruction-tuning regression suite.

Finds every *.test.json in data/ and its subdirectories, then runs each
against the live agent using AgentEvaluator. The test_config.json in each
directory controls the scoring criteria:

  data/behavioral/test_config.json  →  response_match_score: 0.6
  data/content/test_config.json     →  tool_trajectory_avg_score: 0.7
  data/test_config.json             →  response_match_score: 0.4 (fallback)

No parametrize list to maintain — drop a .test.json anywhere under data/
and it runs automatically.

Run all evals:
    pytest evals_test.py

Run a single file:
    pytest evals_test.py -k "my_question_id"

Run only behavioral tests:
    pytest evals_test.py -k "behavioral"

Capture new test files from questions.yaml:
    python capture.py

Convert a session export:
    python convert.py sessions/session-<uuid>.json --eval-set-id my_scenario
"""

import json
import pathlib

import pytest
from google.adk.evaluation.agent_evaluator import AgentEvaluator

_HERE = pathlib.Path(__file__).parent
DATA_DIR = _HERE / "data"

# Read agent_module from config.json so this file has no hardcoded agent paths
_config_file = _HERE / "config.json"
if _config_file.exists():
    with open(_config_file, encoding="utf-8") as _f:
        _config = json.load(_f)
else:
    _config = {}

_agent_module = _config.get("agent_module", "")
if not _agent_module:
    raise RuntimeError(
        "agent_module is not set in config.json.\n"
        "Add the Python module path to your agent, e.g.:\n"
        '  "agent_module": "my_project.agent"'
    )

# Discover *.test.json in data/ and all subdirectories
_test_files = sorted(DATA_DIR.rglob("*.test.json"))

if not _test_files:
    # Emit a single skipped test rather than silently collecting nothing
    @pytest.mark.skip(reason="No *.test.json files found in data/")
    def test_no_evals():
        pass
else:

    @pytest.mark.parametrize(
        "test_file",
        _test_files,
        ids=[f.stem for f in _test_files],
    )
    @pytest.mark.asyncio(scope="session")
    async def test_eval(test_file: pathlib.Path):
        print(f"\n{'='*60}\nTEST: {test_file.stem}\n{'='*60}")
        await AgentEvaluator.evaluate(
            _agent_module,
            str(test_file),
            print_detailed_results=True,
            num_runs=1,
        )
