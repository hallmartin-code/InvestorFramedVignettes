"""What the deployment actually receives.

These tests exist because of a real outage. `.gitignore` carried `output/` to
exclude generated one-pagers; without a leading slash that pattern matches at
every level, so it also excluded `app/output/` - the PDF renderer, the layout
engine and the document structure contract. Everything worked locally, where
the files sit on disk, and the container died on boot with
`ModuleNotFoundError: No module named 'app.output'`.

A test suite that only ever imports from the working tree cannot see that class
of bug. These assert against `git ls-files` instead.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# Directories whose contents are genuinely generated, not source.
GENERATED = {"__pycache__", ".pytest_cache", "output", ".venv", "venv"}


def _tracked() -> set[str]:
    result = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def _is_generated(path: Path) -> bool:
    return any(part in GENERATED for part in path.relative_to(ROOT).parts[:-1])


@pytest.fixture(scope="module")
def tracked() -> set[str]:
    try:
        return _tracked()
    except (subprocess.CalledProcessError, FileNotFoundError):  # pragma: no cover
        pytest.skip("not a git checkout")


def test_every_source_module_is_committed(tracked):
    """Any .py under app/, web/ or tools/ must be in the repo."""
    missing = []
    for directory in ("app", "web", "tools"):
        for path in (ROOT / directory).rglob("*.py"):
            if _is_generated(path):
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel not in tracked:
                missing.append(rel)
    assert not missing, f"source files not committed: {missing}"


def test_every_package_has_a_committed_init(tracked):
    """A package missing __init__.py imports locally but not always elsewhere."""
    for directory in ("app", "web"):
        for path in (ROOT / directory).rglob("*.py"):
            if _is_generated(path):
                continue
            init = (path.parent / "__init__.py").relative_to(ROOT).as_posix()
            assert init in tracked, f"{path.parent} has no committed __init__.py"


def test_runtime_data_files_are_committed(tracked):
    """Prompts, templates and served icons are code as far as the app cares."""
    # Derived, not hardcoded: a renamed prompt must not quietly pass this test.
    for prompt in (ROOT / "app" / "prompts").glob("*.txt"):
        rel = prompt.relative_to(ROOT).as_posix()
        assert rel in tracked, f"prompt not committed: {rel}"

    required = [
        "templates/DOCUMENT_STRUCTURE.md",
        "web/static/favicon.svg",
        "web/static/favicon.ico",
        "web/static/favicon.png",
        "web/static/apple-touch-icon.png",
        "requirements.txt",
        "railway.json",
        "Procfile",
    ]
    missing = [path for path in required if path not in tracked]
    assert not missing, f"runtime files not committed: {missing}"


def test_ignore_rules_do_not_swallow_source():
    """The exact bug: an unanchored directory pattern matching nested source."""
    for name in (".gitignore", ".railwayignore"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for line in text.splitlines():
            rule = line.strip()
            if not rule or rule.startswith("#") or rule.startswith("!"):
                continue
            # A bare "output/" matches app/output/ too; "/output/" does not.
            if rule.rstrip("/") in {"output", "tests", "static", "templates", "tools"}:
                assert rule.startswith("/"), (
                    f"{name}: '{rule}' is unanchored and will match nested "
                    f"source directories - write '/{rule}' instead"
                )


def test_secrets_are_never_tracked(tracked):
    assert ".env" not in tracked
    assert not [p for p in tracked if p.endswith(".key")]


def test_the_committed_tree_can_import_the_web_app(tmp_path):
    """Export HEAD and import the ASGI app from it, with nothing else on the path.

    This is the check that would have caught the outage: it fails whenever a
    module the app imports is missing from the commit, regardless of what is
    sitting in the working tree.
    """
    export = tmp_path / "head"
    export.mkdir()
    archive = subprocess.run(
        ["git", "archive", "HEAD"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(export)], input=archive, check=True)

    probe = "import web.server as s; assert s.app is not None; print('ok')"
    result = subprocess.run(
        ["python", "-c", probe],
        cwd=export,
        capture_output=True,
        text=True,
        env={"PATH": __import__("os").environ.get("PATH", ""), "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")},
    )
    assert result.returncode == 0, (
        "the committed tree cannot import the web app:\n" + result.stderr[-2000:]
    )


def _railway_rules() -> list[str]:
    text = (ROOT / ".railwayignore").read_text(encoding="utf-8")
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _ships(path: str, rules: list[str]) -> bool:
    """Whether a repo-relative path survives the .railwayignore rules."""
    excluded = any(rule == "*.png" and path.endswith(".png") for rule in rules)
    reincluded = any(
        rule.startswith("!") and path.startswith(rule[1:].rstrip("*/")) for rule in rules
    )
    return reincluded or not excluded


def test_runtime_assets_survive_the_railway_upload(tracked):
    """Assets the app reads at render time must reach the container.

    `.railwayignore` excludes `*.png` for screenshots. The footer logo is a
    .png the DOCX renderer loads at runtime, so without an explicit exemption
    the deployed document silently loses its logo - and nothing else breaks,
    which is what makes it hard to notice.
    """
    rules = _railway_rules()
    runtime_assets = [
        "app/assets/TEN_Capital_logo_footer.png",
        "web/static/favicon.png",
        "web/static/apple-touch-icon.png",
    ]
    for asset in runtime_assets:
        assert asset in tracked, f"{asset} is not committed"
        assert _ships(asset, rules), f"{asset} would be stripped from the Railway image"


def test_generated_previews_are_still_excluded():
    """The exemptions must not accidentally ship every screenshot."""
    assert not _ships("output/preview.png", _railway_rules())
