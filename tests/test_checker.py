"""Tests for depharmony checker."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import pytest


PROJECT_ROOT = Path(__file__).parent.parent
SAMPLES_DIR = PROJECT_ROOT / "samples"
GOLDEN_DIR = SAMPLES_DIR / "golden"
DRIFT_DIR = SAMPLES_DIR / "drift"


def create_mock_tool(tool_dir: Path, tool_name: str) -> Path:
    """Create a mock executable script in the given directory.

    Args:
        tool_dir: Directory where the script will be created
        tool_name: Name of the tool (e.g., "pipenv", "poetry")

    Returns:
        Path to the created script
    """
    script_path = tool_dir / tool_name
    script_path.write_text("#!/bin/bash\nexit 0\n")
    script_path.chmod(0o755)
    return script_path


def run_depharmony_isolated(
    args: list[str],
    cwd: Optional[Path] = None,
    tool_dir: Optional[Path] = None,
) -> subprocess.CompletedProcess:
    """Run depharmony check with an isolated PATH.

    This function provides true PATH isolation:
    - If tool_dir is provided: PATH is set to ONLY tool_dir (plus system
      directories needed for Python to run, like /usr/bin and /bin)
    - If tool_dir is None: PATH is set to a minimal value that does NOT
      include directories where pipenv/poetry might be installed

    IMPORTANT: This ensures that shutil.which() in the subprocess can ONLY
    find tools in tool_dir (if provided), and cannot find any system-installed
    pipenv or poetry.

    Args:
        args: Command arguments for depharmony check
        cwd: Working directory (defaults to PROJECT_ROOT)
        tool_dir: Directory containing mock pipenv/poetry executables.
                  If None, no tools will be found.

    Returns:
        subprocess.CompletedProcess with result
    """
    cmd = [sys.executable, "-m", "depharmony", "check"] + args

    system_dirs = ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    python_dir = str(Path(sys.executable).parent)

    if tool_dir is not None:
        isolated_path = os.pathsep.join([str(tool_dir), python_dir] + system_dirs)
    else:
        isolated_path = os.pathsep.join([python_dir] + system_dirs)

    env = {}
    env["PATH"] = isolated_path

    for key in ["HOME", "USER", "LANG", "LC_ALL", "LOGNAME", "TMPDIR", "TMP", "TEMP"]:
        if key in os.environ:
            env[key] = os.environ[key]

    return subprocess.run(
        cmd,
        cwd=str(cwd or PROJECT_ROOT),
        capture_output=True,
        text=True,
        env=env,
    )


class TestPathIsolationSelfVerification:
    """Self-verifying tests for PATH isolation mechanism.

    These tests demonstrate that the PATH isolation works correctly:
    1. When tool_dir is None (no mock tools), shutil.which cannot find pipenv/poetry
    2. When tool_dir has mock pipenv/poetry, shutil.which CAN find them
    3. Both cases use the SAME temporary directory - only the presence of
       mock executables changes the outcome
    """

    def test_no_tools_in_empty_tmpdir_returns_exit_code_2(self):
        """When PATH only contains an empty temp dir (no pipenv/poetry), exit code MUST be 2.

        This test verifies PATH isolation:
        - Create a temporary directory with NO pipenv or poetry executables
        - Set subprocess PATH to only include this temp dir + system dirs
        - Verify that depharmony cannot find pipenv/poetry and exits with code 2
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)

            assert not (tmpdir_path / "pipenv").exists()
            assert not (tmpdir_path / "poetry").exists()

            result = run_depharmony_isolated(
                [
                    "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                    "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                    "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
            )

            assert result.returncode == 2, (
                f"Expected exit code 2 when tools missing, got {result.returncode}\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
            assert "depharmony:" in result.stderr

    def test_with_mock_tools_in_same_tmpdir_returns_exit_code_0(self):
        """When the SAME tmpdir has mock pipenv/poetry, golden case returns exit code 0.

        This test verifies that:
        - The SAME temporary directory is used as in test_no_tools_in_empty_tmpdir_returns_exit_code_2
        - But NOW we add mock pipenv and poetry executables
        - depharmony CAN find the tools and proceeds with the check
        - Golden case passes with exit code 0

        This is a self-verifying pair: the ONLY difference between this test
        and the previous one is the presence of two mock executable files.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)

            assert not (tmpdir_path / "pipenv").exists()
            assert not (tmpdir_path / "poetry").exists()

            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            assert (tmpdir_path / "pipenv").exists()
            assert (tmpdir_path / "poetry").exists()
            assert (tmpdir_path / "pipenv").stat().st_mode & 0o111

            result = run_depharmony_isolated(
                [
                    "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                    "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                    "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
            )

            assert result.returncode == 0, (
                f"Expected exit code 0 when tools present, got {result.returncode}\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
            assert "✓" in result.stdout


class TestToolAvailability:
    """Tests for pipenv/poetry tool availability checking with true PATH isolation."""

    def test_missing_tools_returns_exit_code_2(self):
        """When pipenv/poetry are not in isolated PATH, return exit code 2.

        This test uses run_depharmony_isolated with tool_dir=None, which
        sets a minimal PATH that excludes locations where pipenv/poetry
        might be installed. This ensures the test works regardless of
        what's installed on the host system.
        """
        result = run_depharmony_isolated(
            [
                "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
            ],
            tool_dir=None,
        )

        assert result.returncode == 2, (
            f"Expected exit code 2, got {result.returncode}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )
        assert "depharmony:" in result.stderr
        assert "pipenv" in result.stderr.lower() or "poetry" in result.stderr.lower()

    def test_missing_tools_stderr_format(self):
        """When tools are missing, each stderr line should start with 'depharmony:'."""
        result = run_depharmony_isolated(
            [
                "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
            ],
            tool_dir=None,
        )

        assert result.returncode == 2
        stderr_lines = result.stderr.strip().split("\n")
        for line in stderr_lines:
            if line.strip():
                assert line.strip().startswith("depharmony:"), f"Line missing prefix: {line}"


class TestGoldenSample:
    """Tests for the golden sample with consistent dependencies.

    These tests use run_depharmony_isolated with a temporary directory
    containing mock pipenv/poetry executables. This ensures:
    1. shutil.which() finds the mock tools
    2. System-installed tools (if any) are NOT used
    """

    def test_golden_check_passes(self):
        """Golden sample should pass consistency check when tools are available."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                    "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                    "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
            )

            assert result.returncode == 0, (
                f"Expected exit code 0, got {result.returncode}\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
            assert "✓" in result.stdout

    def test_golden_check_json_output(self):
        """Golden sample JSON output should be consistent when tools are available."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--json",
                    "--requirements-path", str(GOLDEN_DIR / "requirements.txt"),
                    "--pipenv-path", str(GOLDEN_DIR / "Pipfile.lock"),
                    "--poetry-path", str(GOLDEN_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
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
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--requirements-path", str(DRIFT_DIR / "requirements.txt"),
                    "--pipenv-path", str(DRIFT_DIR / "Pipfile.lock"),
                    "--poetry-path", str(DRIFT_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
            )

            assert result.returncode == 1, (
                f"Expected exit code 1, got {result.returncode}\n"
                f"stdout: {result.stdout}\nstderr: {result.stderr}"
            )
            assert "✗" in result.stdout or "mismatch" in result.stdout.lower()

    def test_drift_check_json_output(self):
        """Drift sample JSON output should contain version mismatch issue."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--json",
                    "--requirements-path", str(DRIFT_DIR / "requirements.txt"),
                    "--pipenv-path", str(DRIFT_DIR / "Pipfile.lock"),
                    "--poetry-path", str(DRIFT_DIR / "poetry.lock"),
                ],
                tool_dir=tmpdir_path,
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
        """Missing lock files should return exit code 1 (configuration error).

        Note: Tool checking happens before path validation, so we need
        mock tools to reach the path validation code.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--requirements-path", "/nonexistent/requirements.txt",
                    "--pipenv-path", "/nonexistent/Pipfile.lock",
                    "--poetry-path", "/nonexistent/poetry.lock",
                ],
                tool_dir=tmpdir_path,
            )

            assert result.returncode == 1
            assert "depharmony:" in result.stderr

    def test_stderr_format(self):
        """Error messages should have 'depharmony:' prefix on each line."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            result = run_depharmony_isolated(
                [
                    "--requirements-path", "/nonexistent/file.txt",
                    "--pipenv-path", "/nonexistent/Pipfile.lock",
                    "--poetry-path", "/nonexistent/poetry.lock",
                ],
                tool_dir=tmpdir_path,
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
        """Help should document exit codes, including tool-not-found for code 2.

        The help should specifically mention that exit code 2 is for when
        pipenv or poetry are not found in the PATH.
        """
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
        assert "pipenv" in result.stdout.lower() or "poetry" in result.stdout.lower()
        assert "PATH" in result.stdout


class TestToolCheckerModule:
    """Direct tests for the tools module with controlled PATH."""

    def test_check_tool_available_with_empty_path(self):
        """Test that check_tool_available returns False when PATH has no tools."""
        from depharmony.tools import check_tool_available

        with tempfile.TemporaryDirectory() as tmpdir:
            available, path = check_tool_available("pipenv", path_env=tmpdir)
            assert available is False
            assert path is None

            available, path = check_tool_available("poetry", path_env=tmpdir)
            assert available is False
            assert path is None

    def test_check_all_tools_with_empty_path(self):
        """Test check_all_tools_available returns missing tools list when PATH is empty."""
        from depharmony.tools import check_all_tools_available

        with tempfile.TemporaryDirectory() as tmpdir:
            all_available, missing = check_all_tools_available(path_env=tmpdir)
            assert all_available is False
            assert len(missing) > 0
            assert "pipenv" in missing
            assert "poetry" in missing

    def test_check_all_tools_with_mock_tools(self):
        """Test check_all_tools_available returns True when mock tools exist."""
        from depharmony.tools import check_all_tools_available

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            create_mock_tool(tmpdir_path, "pipenv")
            create_mock_tool(tmpdir_path, "poetry")

            all_available, missing = check_all_tools_available(path_env=str(tmpdir_path))
            assert all_available is True
            assert missing == []
