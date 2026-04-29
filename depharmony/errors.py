"""Error definitions and exit codes for depharmony."""


class ExitCode:
    """Exit codes for depharmony CLI."""

    SUCCESS = 0
    CONFIG_ERROR = 1
    RUNTIME_ERROR = 2


class DepharmonyError(Exception):
    """Base exception for depharmony errors."""

    exit_code = ExitCode.RUNTIME_ERROR


class ConfigError(DepharmonyError):
    """Configuration or parsing error."""

    exit_code = ExitCode.CONFIG_ERROR


class RuntimeError(DepharmonyError):
    """Runtime error (e.g., tools not found)."""

    exit_code = ExitCode.RUNTIME_ERROR


class ToolNotFoundError(RuntimeError):
    """Required tool (pipenv or poetry) not found."""

    pass


class LockFileNotFoundError(ConfigError):
    """Lock file not found."""

    pass


class LockFileParseError(ConfigError):
    """Error parsing lock file."""

    pass
