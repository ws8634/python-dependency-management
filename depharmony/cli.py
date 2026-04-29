"""CLI interface for depharmony."""

import sys
from pathlib import Path

import click

from depharmony.checker import check_consistency
from depharmony.errors import ConfigError, ExitCode, LockFileNotFoundError, ToolNotFoundError
from depharmony.tools import check_all_tools_available


EPILOG = """\
Exit codes:
  0   All three tracks have consistent direct dependencies at normalized package name level
  1   Configuration or parsing errors (e.g., invalid lock file format), or inconsistency detected
  2   Required tools (pipenv or poetry) not found in PATH, or other runtime errors
"""


@click.group()
@click.version_option(version="0.1.0", prog_name="depharmony")
def cli():
    """Dependency Harmony - Check consistency across requirements.txt, Pipenv, and Poetry."""
    pass


@cli.command(epilog=EPILOG)
@click.option(
    "--json",
    "json_output",
    is_flag=True,
    default=False,
    help="Output results in JSON format instead of human-readable summary",
)
@click.option(
    "--requirements-path",
    type=str,
    default=None,
    help="Path to requirements.txt lock file",
)
@click.option(
    "--pipenv-path",
    type=str,
    default=None,
    help="Path to Pipfile.lock",
)
@click.option(
    "--poetry-path",
    type=str,
    default=None,
    help="Path to poetry.lock",
)
@click.option(
    "--project-dir",
    type=str,
    default=".",
    help="Project directory to search for lock files (default: current directory)",
)
@click.pass_context
def check(
    ctx: click.Context,
    json_output: bool,
    requirements_path: str | None,
    pipenv_path: str | None,
    poetry_path: str | None,
    project_dir: str,
):
    """Check consistency across three dependency management tracks.

    Verifies that requirements.txt, Pipenv, and Poetry have consistent
    direct dependencies after normalizing package names.

    Before performing any parsing or comparison, this command checks that
    both 'pipenv' and 'poetry' executables are available in the system PATH.
    If either tool is missing, the command exits with code 2.
    """
    exit_code = ExitCode.RUNTIME_ERROR

    try:
        all_available, missing_tools = check_all_tools_available()
        if not all_available:
            tools_str = ", ".join(f"'{t}'" for t in missing_tools)
            raise ToolNotFoundError(
                f"Required tool(s) not found in PATH: {tools_str}\n"
                "Please install pipenv and poetry before running this command."
            )

        validate_path(requirements_path, "--requirements-path")
        validate_path(pipenv_path, "--pipenv-path")
        validate_path(poetry_path, "--poetry-path")
        validate_path(project_dir, "--project-dir", is_dir=True)

        result = check_consistency(
            requirements_path=requirements_path,
            pipenv_path=pipenv_path,
            poetry_path=poetry_path,
            project_dir=project_dir,
        )

        if json_output:
            click.echo(result.to_json())
        else:
            click.echo(result.to_human_readable())

        if result.consistent:
            exit_code = ExitCode.SUCCESS
        else:
            exit_code = ExitCode.CONFIG_ERROR

    except ToolNotFoundError as e:
        error_message = str(e)
        prefix = "depharmony:"
        for line in error_message.splitlines():
            if line.strip():
                print(f"{prefix} {line}", file=sys.stderr)
        exit_code = ExitCode.RUNTIME_ERROR

    except ConfigError as e:
        error_message = str(e)
        prefix = "depharmony:"
        for line in error_message.splitlines():
            if line.strip():
                print(f"{prefix} {line}", file=sys.stderr)
        exit_code = ExitCode.CONFIG_ERROR

    except Exception as e:
        error_message = str(e)
        prefix = "depharmony:"
        for line in error_message.splitlines():
            if line.strip():
                print(f"{prefix} {line}", file=sys.stderr)
        exit_code = ExitCode.RUNTIME_ERROR

    sys.exit(exit_code)


def validate_path(path: str | None, option_name: str, is_dir: bool = False) -> None:
    """Validate that a path exists if provided.

    Raises:
        LockFileNotFoundError: If path is provided but does not exist.
    """
    if path is None:
        return

    p = Path(path)
    if not p.exists():
        raise LockFileNotFoundError(f"Path '{path}' does not exist (for option {option_name})")

    if is_dir and not p.is_dir():
        raise LockFileNotFoundError(f"Path '{path}' is not a directory (for option {option_name})")

    if not is_dir and not p.is_file():
        raise LockFileNotFoundError(f"Path '{path}' is not a file (for option {option_name})")


def main():
    """Main entry point."""
    return cli()
