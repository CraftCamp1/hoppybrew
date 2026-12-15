"""
Logger configuration module with proper Singleton pattern.

This module provides a centralized logging configuration for the HoppyBrew application.
Uses a thread-safe Singleton pattern to ensure logger is configured only once.
"""

import logging
import os
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional, Tuple

from dotenv import load_dotenv

# Where the log is written when LOG_FILE is not set: the container's own /tmp,
# not a shared host one (bandit B108). config.Settings.LOG_FILE uses the same
# default, and the Activity Log endpoint reads settings.LOG_FILE (#236).
DEFAULT_LOG_FILE = "/tmp/hoppybrew.log"  # nosec B108 # container-private /tmp

#: The level when LOG_LEVEL is not set. config.Settings.LOG_LEVEL uses it too.
DEFAULT_LOG_LEVEL = "INFO"


def resolve_log_level(value: Optional[str]) -> Tuple[int, bool]:
    """``(level, valid)`` for a LOG_LEVEL value such as ``"debug"``.

    Names are case-insensitive. Anything else gives INFO and ``valid=False``,
    so a typo in .env costs detail in the log, never the app's start.
    """
    name = (value or DEFAULT_LOG_LEVEL).strip().upper()
    level = logging.getLevelName(name)
    if isinstance(level, int):
        return level, True
    return logging.INFO, False


class ConsoleOnlyFilter(logging.Filter):
    """Keep records marked ``console_only`` out of the log file.

    The file is what the Activity Log page shows (#236) and it is kept on disk
    for days, so a record that carries a secret meant to be read once -- the
    generated first-run admin password (``modules/admin_account.py``) -- goes
    to the container output only: ``logger.warning(..., extra={"console_only":
    True})``.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        return not getattr(record, "console_only", False)


class LoggerManager:
    """
    Singleton logger manager that ensures logging is configured only once.
    Thread-safe implementation using double-checked locking pattern.
    """

    _instance: Optional["LoggerManager"] = None
    _lock: threading.Lock = threading.Lock()
    _configured: bool = False

    def __new__(cls):
        """Ensure only one instance of LoggerManager exists."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def configure_logger(self) -> logging.Logger:
        """
        Configure the root logger with console and file handlers.
        This method is called only once, even if invoked multiple times.

        Returns:
            logging.Logger: The configured root logger
        """
        if self._configured:
            return logging.getLogger()

        with self._lock:
            if self._configured:
                return logging.getLogger()

            # Read .env first: this runs on the first get_logger() call, which
            # can come before config's own load_dotenv() (#620). It never
            # overrides a variable already set in the environment.
            load_dotenv()
            # From the environment, not config.settings: config imports this
            # module, so it can't be imported here.
            raw_level = os.environ.get("LOG_LEVEL")
            level, level_ok = resolve_log_level(raw_level)
            log_file = os.environ.get("LOG_FILE", DEFAULT_LOG_FILE)

            logger = logging.getLogger()
            # The root level decides what is logged; the handlers pass on
            # whatever reaches them. Set even when another handler is already
            # on the root logger, so LOG_LEVEL always applies.
            logger.setLevel(level)

            # Alembic logs one INFO line per revision, some 75 on a fresh
            # database, which drowns the Activity Log. Its warnings and errors
            # still come through, and the schema step logs its own outcome
            # ("Database schema ready (...)"). LOG_LEVEL=DEBUG shows them all.
            if level > logging.DEBUG:
                logging.getLogger("alembic").setLevel(logging.WARNING)

            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )

            # Console handler — only if nothing is configured yet (avoid
            # duplicating uvicorn's own console output).
            if not logger.handlers:
                console_handler = logging.StreamHandler()
                console_handler.setFormatter(formatter)
                logger.addHandler(console_handler)

            # File handler — add idempotently even when other handlers exist
            # (under uvicorn the root logger already has handlers, so this
            # previously never ran and the Activity Log endpoint had no file).
            has_file_handler = any(
                isinstance(h, RotatingFileHandler) for h in logger.handlers
            )
            if not has_file_handler:
                try:
                    # Settings.ensure_directories runs later than this, so
                    # make the folder here (.env.example uses ./logs/).
                    Path(log_file).parent.mkdir(parents=True, exist_ok=True)
                    file_handler = RotatingFileHandler(
                        log_file, maxBytes=1024 * 1024, backupCount=10
                    )
                    file_handler.setFormatter(formatter)
                    file_handler.addFilter(ConsoleOnlyFilter())
                    logger.addHandler(file_handler)
                except (PermissionError, OSError) as e:
                    logger.warning(
                        f"Could not create file handler: {e}. Using console only."
                    )

            if not level_ok:
                logger.warning(
                    "LOG_LEVEL=%r is not a logging level; using INFO. "
                    "Use DEBUG, INFO, WARNING, ERROR or CRITICAL.",
                    raw_level,
                )

            self._configured = True
            return logger

    def get_logger(self, name: Optional[str] = None) -> logging.Logger:
        """
        Get a logger instance, configuring the root logger if needed.

        Args:
            name: Optional name for the logger. If None, returns root logger.

        Returns:
            logging.Logger: A logger instance
        """
        # Ensure logger is configured
        if not self._configured:
            self.configure_logger()

        if name:
            return logging.getLogger(name)
        return logging.getLogger()


# Global instance for convenient access
_manager = LoggerManager()


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Get a logger instance. Configures logging on first call.

    Args:
        name: Optional name for the logger. If None, returns root logger.

    Returns:
        logging.Logger: A logger instance
    """
    return _manager.get_logger(name)
