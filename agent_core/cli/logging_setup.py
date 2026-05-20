import logging
import os
import sys
from typing import Optional


_CONFIGURED_ROOT = False


def configure_logging(output_dir: str, level: str = "INFO", log_file_name: str = "runner.log") -> str:
    """Configure root logger with console + file handlers.

    Idempotent: a second call with a new output_dir adds a fresh FileHandler
    pointing to the new path, but does not duplicate console handlers.

    Returns the absolute path of the log file.
    """
    global _CONFIGURED_ROOT

    os.makedirs(output_dir, exist_ok=True)
    log_file_path = os.path.join(output_dir, log_file_name)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    file_formatter = logging.Formatter(
        '%(asctime)s - [FILE] - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s'
    )
    console_formatter = logging.Formatter(
        '%(asctime)s - [SCREEN] - %(name)s - %(levelname)s - %(message)s'
    )

    if not _CONFIGURED_ROOT:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(_level_from_str(level))
        console_handler.setFormatter(console_formatter)
        console_handler.set_name("openapa_console")
        root_logger.addHandler(console_handler)
        _CONFIGURED_ROOT = True

    # Always attach a fresh file handler for the new output_dir so
    # consecutive `openapa run`s (e.g. inside batch) get their own log file.
    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)
    file_handler.set_name(f"openapa_file::{log_file_path}")
    root_logger.addHandler(file_handler)

    # Suppress noisy third-party loggers (carried over from klick_runner.py).
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)

    return log_file_path


def detach_file_handler(log_file_path: str) -> None:
    """Remove a file handler previously attached for log_file_path.

    Used by batch runner between tasks so the per-task log file is closed
    cleanly before moving on to the next task.
    """
    name = f"openapa_file::{log_file_path}"
    root_logger = logging.getLogger()
    for h in list(root_logger.handlers):
        if h.get_name() == name:
            try:
                h.flush()
                h.close()
            finally:
                root_logger.removeHandler(h)


def set_console_level(level: str) -> None:
    """Adjust the console handler level after initial configuration."""
    root_logger = logging.getLogger()
    for h in root_logger.handlers:
        if h.get_name() == "openapa_console":
            h.setLevel(_level_from_str(level))


def _level_from_str(level: str) -> int:
    if isinstance(level, int):
        return level
    return getattr(logging, str(level).upper(), logging.INFO)
