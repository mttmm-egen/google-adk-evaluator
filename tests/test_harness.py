"""
tests/test_harness.py — self-tests for the agent-eval harness.

All tests here run without a live agent or config.json.
They verify that customer-specific references have been removed and that key
harness functions behave correctly with synthetic data.
"""

import pathlib
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# Task 1 & 2: conftest.py / capture.py — no customer-specific imports
# ---------------------------------------------------------------------------


def test_no_hr_agentic_ai_core_in_conftest():
    """conftest.py must not reference hr_agentic_ai_core."""
    src = (REPO_ROOT / "conftest.py").read_text(encoding="utf-8")
    assert "hr_agentic_ai_core" not in src, (
        "conftest.py still references hr_agentic_ai_core"
    )


def test_no_shared_clients_in_conftest():
    """conftest.py must not reference tools.clients.shared_clients."""
    src = (REPO_ROOT / "conftest.py").read_text(encoding="utf-8")
    assert "shared_clients" not in src, (
        "conftest.py still references shared_clients"
    )


def test_no_hr_agentic_ai_core_in_capture():
    """capture.py must not reference hr_agentic_ai_core."""
    src = (REPO_ROOT / "capture.py").read_text(encoding="utf-8")
    assert "hr_agentic_ai_core" not in src, (
        "capture.py still references hr_agentic_ai_core"
    )


def test_no_shared_clients_in_capture():
    """capture.py must not reference tools.clients.shared_clients."""
    src = (REPO_ROOT / "capture.py").read_text(encoding="utf-8")
    assert "shared_clients" not in src, (
        "capture.py still references shared_clients"
    )


# ---------------------------------------------------------------------------
# Task 3: convert.py — generic app_name fallback, no customer content
# ---------------------------------------------------------------------------


def test_no_reception_agent_hardcode_in_convert():
    """convert.py must not hardcode 'reception_agent' as app_name fallback."""
    src = (REPO_ROOT / "convert.py").read_text(encoding="utf-8")
    assert "reception_agent" not in src, (
        "convert.py still has 'reception_agent' hardcoded — use a generic fallback"
    )


def test_no_humana_in_convert_docstring():
    """convert.py docstring must not reference humana.com email addresses."""
    src = (REPO_ROOT / "convert.py").read_text(encoding="utf-8")
    assert "humana" not in src.lower(), (
        "convert.py still references Humana-specific content"
    )


def test_no_hrai_in_convert_docstring():
    """convert.py docstring must not reference 'hrai-eval' by name."""
    src = (REPO_ROOT / "convert.py").read_text(encoding="utf-8")
    assert "hrai" not in src.lower(), (
        "convert.py still references 'hrai-eval' — update line 3 to 'agent-eval'"
    )


def test_convert_session_app_name_fallback():
    """convert_session uses a generic fallback when appName is absent."""
    sys.path.insert(0, str(REPO_ROOT))
    from convert import convert_session

    session = {
        "state": {},
        "events": [
            {
                "invocationId": "inv1",
                "author": "user",
                "content": {"parts": [{"text": "hello"}]},
                "timestamp": 0,
            },
            {
                "invocationId": "inv1",
                "author": "agent",
                "content": {"parts": [{"text": "hi there"}]},
                "timestamp": 1,
            },
        ],
    }
    cases = convert_session(session, eval_set_id="test")
    assert len(cases) == 1
    app_name = cases[0]["eval_cases"][0]["session_input"]["app_name"]
    assert app_name != "reception_agent", (
        f"app_name fallback should not be 'reception_agent', got {app_name!r}"
    )
    # Should be a generic fallback
    assert app_name == "agent", f"expected 'agent', got {app_name!r}"


def test_convert_session_uses_explicit_app_name():
    """convert_session uses appName from session when present."""
    sys.path.insert(0, str(REPO_ROOT))
    from convert import convert_session

    session = {
        "appName": "my_custom_agent",
        "state": {},
        "events": [
            {
                "invocationId": "inv1",
                "author": "user",
                "content": {"parts": [{"text": "hello"}]},
                "timestamp": 0,
            },
            {
                "invocationId": "inv1",
                "author": "agent",
                "content": {"parts": [{"text": "hi"}]},
                "timestamp": 1,
            },
        ],
    }
    cases = convert_session(session, eval_set_id="test")
    app_name = cases[0]["eval_cases"][0]["session_input"]["app_name"]
    assert app_name == "my_custom_agent"


# ---------------------------------------------------------------------------
# Task 4: questions.yaml — no customer strings, both categories, multi-turn
# ---------------------------------------------------------------------------

CUSTOMER_STRINGS = [
    "humana", "servicenow", "workday", "hr4u", "unum", "fmla",
    "cloud30", "reception_agent", "hrai", "kpeace",
    "1-888-431-4748", "1-866-860-2060",
]


def test_no_customer_strings_in_questions_yaml():
    """questions.yaml must not contain customer-specific strings."""
    src = (REPO_ROOT / "questions.yaml").read_text(encoding="utf-8").lower()
    violations = [s for s in CUSTOMER_STRINGS if s in src]
    assert not violations, (
        f"questions.yaml contains customer-specific strings: {violations}"
    )


def test_questions_yaml_has_both_categories():
    """questions.yaml must have at least one behavioral and one content question."""
    import yaml
    doc = yaml.safe_load((REPO_ROOT / "questions.yaml").read_text(encoding="utf-8"))
    questions = doc.get("questions", [])
    categories = {q.get("category") for q in questions}
    assert "behavioral" in categories, "questions.yaml has no behavioral questions"
    assert "content" in categories, "questions.yaml has no content questions"


def test_questions_yaml_has_multi_turn():
    """questions.yaml must include at least one multi-turn example."""
    import yaml
    doc = yaml.safe_load((REPO_ROOT / "questions.yaml").read_text(encoding="utf-8"))
    questions = doc.get("questions", [])
    has_multi_turn = any("turns" in q for q in questions)
    assert has_multi_turn, "questions.yaml has no multi-turn question examples"


# ---------------------------------------------------------------------------
# Task 5: TEST_QUESTIONS.md — no customer strings
# ---------------------------------------------------------------------------


def test_no_customer_strings_in_test_questions_md():
    """TEST_QUESTIONS.md must not contain customer-specific strings."""
    src = (REPO_ROOT / "TEST_QUESTIONS.md").read_text(encoding="utf-8").lower()
    violations = [s for s in CUSTOMER_STRINGS if s in src]
    assert not violations, (
        f"TEST_QUESTIONS.md contains customer-specific strings: {violations}"
    )


# ---------------------------------------------------------------------------
# Task 6: HOWTO.md — no customer-specific or machine-specific strings
# ---------------------------------------------------------------------------

HOWTO_CUSTOMER_STRINGS = [
    "humana", "cloud30", "hrai-eval", "hr ai agent",
    "/users/matt",  # machine-specific absolute path
]


def test_no_customer_strings_in_howto():
    """HOWTO.md must not contain customer-specific or machine-specific strings."""
    src = (REPO_ROOT / "HOWTO.md").read_text(encoding="utf-8").lower()
    violations = [s for s in HOWTO_CUSTOMER_STRINGS if s in src]
    assert not violations, (
        f"HOWTO.md contains customer/machine-specific strings: {violations}"
    )


# ---------------------------------------------------------------------------
# Task 7: CLAUDE.md — no references to removed optional integrations
# ---------------------------------------------------------------------------


def test_no_customer_strings_in_claude_md():
    """CLAUDE.md must not reference removed optional integrations."""
    src = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "hr_agentic_ai_core" not in src, "CLAUDE.md still references hr_agentic_ai_core"
    assert "shared_clients" not in src, "CLAUDE.md still references shared_clients"


# ---------------------------------------------------------------------------
# Task 8: Static sweep — no customer strings in any harness source file
# ---------------------------------------------------------------------------

_SWEEP_EXCLUDE_DIRS = {"data", "sessions", ".venv", "docs", ".worktrees", ".claude"}

_SWEEP_STRINGS = [
    "hr_agentic_ai_core",
    "shared_clients",
    "humana",
    "cloud30",
    "reception_agent",
    "kpeace",
    "1-888-431-4748",
    "1-866-860-2060",
    "unum.com",
    "hrai",
    "hr agent",  # catches "live HR agent" in argparse descriptions etc.
]

_SWEEP_EXTENSIONS = {".py", ".yaml", ".yml", ".md", ".json"}


def _harness_source_files():
    """Yield source files to sweep, excluding generated/external dirs and this file."""
    _this_file = pathlib.Path(__file__).resolve()
    for p in REPO_ROOT.rglob("*"):
        if p.is_file() and p.suffix in _SWEEP_EXTENSIONS:
            parts = set(p.relative_to(REPO_ROOT).parts)
            if parts & _SWEEP_EXCLUDE_DIRS:
                continue
            # Skip uv.lock and gitignored config.json (may contain real credentials)
            if p.name in {"uv.lock", "config.json"}:
                continue
            # Skip this file — it necessarily contains the pattern strings
            if p.resolve() == _this_file:
                continue
            yield p


def test_no_customer_strings_anywhere():
    """No customer-specific string may appear in any harness source file."""
    violations = []
    for path in _harness_source_files():
        try:
            src = path.read_text(encoding="utf-8").lower()
        except Exception:
            continue
        for s in _SWEEP_STRINGS:
            if s in src:
                violations.append(f"{path.relative_to(REPO_ROOT)}: contains '{s}'")
    assert not violations, "Customer-specific strings found:\n" + "\n".join(violations)


# ---------------------------------------------------------------------------
# Task 9: CLI smoke test — capture.py --dry-run
# ---------------------------------------------------------------------------


def test_capture_dry_run_succeeds():
    """capture.py --dry-run must exit 0 and list questions (no config.json required)."""
    result = subprocess.run(
        ["uv", "run", "python", "capture.py", "--dry-run"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"capture.py --dry-run failed:\n{result.stdout}\n{result.stderr}"
    )
    assert "behavioral" in result.stdout or "content" in result.stdout
