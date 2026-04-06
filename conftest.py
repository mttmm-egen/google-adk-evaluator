"""
conftest.py — agent-eval pytest configuration.

Reads config.json to find the agent's source directory and .env file,
then adds the source to sys.path and loads credentials so AgentEvaluator
can import and run the live agent.
"""

import json
import pathlib
import sys

import dotenv
import pytest

_HERE = pathlib.Path(__file__).parent
_CONFIG_FILE = _HERE / "config.json"


def _load_config() -> dict:
    if not _CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"config.json not found at {_CONFIG_FILE}\n"
            "Copy config.json.example and set agent_module, project_src, and env_file."
        )
    with open(_CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)


# Only bootstrap sys.path and env when config.json is present.
# Tests in tests/test_harness.py do not require it.
_config: dict | None = None
if _CONFIG_FILE.exists():
    _config = _load_config()

    # ── sys.path + env ────────────────────────────────────────────────────────
    _project_src = pathlib.Path(_config["project_src"])
    if not _project_src.is_absolute():
        _project_src = (_HERE / _project_src).resolve()
    if str(_project_src) not in sys.path:
        sys.path.insert(0, str(_project_src))

    _env_file = pathlib.Path(_config.get("env_file", ""))
    if not _env_file.is_absolute():
        _env_file = (_HERE / _env_file).resolve()
    if _env_file.exists():
        dotenv.load_dotenv(_env_file, override=True)


@pytest.fixture(scope="session")
def eval_config():
    """Expose the loaded config to tests that want it.

    Raises FileNotFoundError if config.json is absent — this gates the eval
    suite (evals_test.py) which requires a configured live agent.
    """
    if _config is None:
        raise FileNotFoundError(
            f"config.json not found at {_CONFIG_FILE}\n"
            "Copy config.json.example and set agent_module, project_src, and env_file."
        )
    return _config
