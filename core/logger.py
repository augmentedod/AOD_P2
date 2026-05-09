# core/logger.py
"""
AOD — Centralized logging using loguru.

Usage (anywhere in the project):
    from core.logger import get_logger
    logger = get_logger(__name__)
    logger.info("Task enqueued: {}", task_id)
    logger.error("Something broke: {}", e)

Features:
- Colored console output
- Rotating file logs (logs/aod_info.log, logs/aod_errors.log)
- Separate error log file
- Startup banner logged automatically
- Exception catching helper
"""

import sys
import os
from pathlib import Path

try:
    from loguru import logger as _loguru_logger
    _HAS_LOGURU = True
except ImportError:
    _HAS_LOGURU = False

# Log directory — relative to project root
_LOG_DIR = Path(__file__).parent.parent / "logs"
_LOG_DIR.mkdir(exist_ok=True)

_CONFIGURED = False


def _configure():
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True

    if not _HAS_LOGURU:
        return

    # Remove default handler
    _loguru_logger.remove()

    # --- Console handler (colored, readable) ---
    _loguru_logger.add(
        sys.stderr,
        level="INFO",
        colorize=True,
        format=(
            "<green>{time:HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{line}</cyan> — "
            "<level>{message}</level>"
        ),
        backtrace=False,
        diagnose=False,
    )

    # --- Info log file (rotating, 10MB, keep 7 days) ---
    _loguru_logger.add(
        str(_LOG_DIR / "aod_info.log"),
        level="INFO",
        rotation="10 MB",
        retention="7 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} — {message}",
        encoding="utf-8",
    )

    # --- Error log file (rotating, 5MB, keep 30 days) ---
    _loguru_logger.add(
        str(_LOG_DIR / "aod_errors.log"),
        level="ERROR",
        rotation="5 MB",
        retention="30 days",
        compression="zip",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} — {message}\n{exception}",
        encoding="utf-8",
        backtrace=True,
        diagnose=True,
    )


class _StdlibFallbackLogger:
    """
    Minimal fallback logger using stdlib logging.
    Used if loguru is not installed.
    """
    import logging as _logging

    def __init__(self, name: str):
        import logging
        self._log = logging.getLogger(name)
        if not self._log.handlers:
            handler = logging.StreamHandler(sys.stderr)
            handler.setFormatter(logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d — %(message)s",
                datefmt="%H:%M:%S"
            ))
            self._log.addHandler(handler)
            self._log.setLevel(logging.INFO)

    def info(self, msg, *args, **kwargs):
        self._log.info(str(msg).format(*args) if args else str(msg))

    def debug(self, msg, *args, **kwargs):
        self._log.debug(str(msg).format(*args) if args else str(msg))

    def warning(self, msg, *args, **kwargs):
        self._log.warning(str(msg).format(*args) if args else str(msg))

    def error(self, msg, *args, **kwargs):
        self._log.error(str(msg).format(*args) if args else str(msg))

    def critical(self, msg, *args, **kwargs):
        self._log.critical(str(msg).format(*args) if args else str(msg))

    def exception(self, msg, *args, **kwargs):
        self._log.exception(str(msg).format(*args) if args else str(msg))

    def bind(self, **kwargs):
        return self  # no-op for compatibility


def get_logger(name: str = "aod"):
    """
    Get a logger instance.

    Args:
        name: Module name, typically __name__

    Returns:
        loguru logger (with .bind(name=name)) if available,
        else stdlib fallback logger.
    """
    _configure()

    if _HAS_LOGURU:
        return _loguru_logger.bind(name=name)
    else:
        return _StdlibFallbackLogger(name)


def log_startup(version: str = "v2"):
    """Log AOD startup banner — call once from aod.py main()."""
    logger = get_logger("aod.startup")
    logger.info("=" * 50)
    logger.info("AOD {} starting up", version)
    logger.info("Logs directory: {}", str(_LOG_DIR.resolve()))
    if not _HAS_LOGURU:
        logger.warning("loguru not installed — using stdlib fallback. Run: pip install loguru")
    logger.info("=" * 50)
