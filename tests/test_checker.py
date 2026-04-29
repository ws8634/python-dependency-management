"""Tests for depharmony checker."""

import json
import subprocess
import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).parent.parent
SAMPLES_DIR = PROJECT_ROOT / "samples"
GOLDEN_DIR = SAMPLES_DIR / "golden"
DRIFT_DIR = SAMPLES_DIR / "drift"


def run_depharmony_check(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run depharmony check command."""
    cmd = [sys.executable, "-m", "depharmony", "check"] + args
    return subprocess.run(
        cmd,
        cwd=cwd or PROJECT_ROOT,
        capture_output=True,
        text=True,
    )


class TestGoldenSample:
    """Tests for the golden sample with consistent dependencies."""

    def test_golden_check_passes(self):
        """Golden sample should pass consistency check."""
        result = run_depharmony_check(
            [
                "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
            ]
        )

        assert result.returncode == 0, f"Expected exit code 0, got {result.returncode}\nstdout: {result.stdout}\nstderr: {result.stderr}"
        assert "✓" in result.stdout

    def test_golden_check_json_output(self):
        """Golden sample JSON output should be consistent."""
        result = run_depharmony_check(
            [
                "--json",
                "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
            ]
        )

        assert result.returncode == 0
        data = json.loads(result.stdout)

        assert data["consistent"] is True
        assert "issues" in data
        assert data["issues"] == []

        assert "requirements" in data
        assert "pipenv" in data
        assert "poetry" in data

        req_deps = data["requirements"]["direct_dependencies"]
        pipenv_deps = data["pipenv"]["direct_dependencies"]
        poetry_deps = data["poetry"]["direct_dependencies"]

        req_names = set(d["normalized_name"] for d in req_deps.values())
        pipenv_names = set(d["normalized_name"] for d in pipenv_deps.values())
        poetry_names = set(d["normalized_name"] for d in poetry_deps.values())

        assert req_names == pipenv_names == poetry_names
        assert "requests" in req_names
        assert "click" in req_names
        assert "pydantic" in req_names


class TestDriftSample:
    """Tests for the drift sample with inconsistent dependencies."""

    def test_drift_check_fails(self):
        """Drift sample should fail consistency check due to pydantic version mismatch."""
        result = run_depharmony_check(
            [
                "--requirements-path", str(DRIFT_DIR / "requirements.txt"),
                "--pipenv-path", str(DRIFT_DIR / "Pipfile.lock"),
                "--poetry-path", str(DRIFT_DIR / "poetry.lock"),
            ]
        )

        assert result.returncode == 1, f"Expected exit code 1, got {result.returncode}\nstdout: {result.stdout}\nstderr: {result.stderr}"
        assert "✗" in result.stdout or "mismatch" in result.stdout.lower()

    def test_drift_check_json_output(self):
        """Drift sample JSON output should contain version mismatch issue."""
        result = run_depharmony_check(
            [
                "--json",
                "--requirements-path", str(DRIFT_DIR / "requirements.txt"),
                "--pipenv-path", str(DRIFT_DIR / "Pipfile.lock"),
                "--poetry-path", str(DRIFT_DIR / "poetry.lock"),
            ]
        )

        assert result.returncode == 1
        data = json.loads(result.stdout)

        assert data["consistent"] is False
        assert "issues" in data
        assert len(data["issues"]) > 0

        version_issues = [i for i in data["issues"] if i.get("type") == "version_mismatch"]
        assert len(version_issues) > 0, f"Expected version_mismatch issues, got: {data['issues']}"

        pydantic_issues = [i for i in version_issues if "pydantic" in i.get("package", "").lower()]
        assert len(pydantic_issues) > 0, f"Expected pydantic version mismatch, got: {version_issues}"

        for issue in pydantic_issues:
            assert "type" in issue
            assert "package" in issue
            assert "message" in issue
            assert "2" in issue["message"] or "1" in issue["message"]


class TestExitCodes:
    """Tests for CLI exit codes."""

    def test_missing_lock_file_returns_exit_code_1(self):
        """Missing lock files should return exit code 1 (configuration error)."""
        result = run_depharmony_check(
            [
                "--requirements-path", "/nonexistent/requirements.txt",
                "--pipenv-path", "/nonexistent/Pipfile.lock",
                "--poetry-path", "/nonexistent/poetry.lock",
            ]
        )

        assert result.returncode == 1
        assert "depharmony:" in result.stderr

    def test_stderr_format(self):
        """Error messages should have 'depharmony:' prefix on each line."""
        result = run_depharmony_check(
            [
                "--requirements-path", "/nonexistent/file.txt",
                "--pipenv-path", "/nonexistent/Pipfile.lock",
                "--poetry-path", "/nonexistent/poetry.lock",
            ]
        )

        stderr_lines = result.stderr.strip().split("\n")
        for line in stderr_lines:
            if line.strip():
                assert line.strip().startswith("depharmony:"), f"Line missing prefix: {line}"


class TestNormalizer:
    """Tests for package name normalization."""

    def test_pip_compile_style_requirements(self):
        """Test that pip-compile style requirements are parsed correctly."""
        from depharmony.parsers.requirements import parse_requirements_lock

        result = parse_requirements_lock(GOLDEN_DIR / "requirements.txt")

        assert len(result.direct_dependencies) > 0
        direct_names = {d.name for d in result.direct_dependencies.values()}
        assert "requests" in direct_names
        assert "click" in direct_names
        assert "pydantic" in direct_names

        for dep in result.direct_dependencies.values():
            assert dep.is_direct is True


class TestHelpOutput:
    """Tests for help output."""

    def test_help_includes_exit_codes(self):
        """Help should document exit codes."""
        result = subprocess.run(
            [sys.executable, "-m", "depharmony", "check", "--help"],
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0
        assert "Exit codes:" in result.stdout
        assert "0" in result.stdout
        assert "1" in result.stdout
        assert "2" in result.stdout
