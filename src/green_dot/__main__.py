"""Entry point for GreenDot."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys

from . import config, win32_api
from .tray import TrayApp


def setup_logging() -> None:
    """Configure minimal rotating file logging for pythonw background execution."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.WARNING)
    root_logger.handlers.clear()

    base_dir = os.environ.get("LOCALAPPDATA")
    if base_dir:
        log_dir = Path(base_dir) / config.APP_NAME
    else:
        log_dir = Path.home() / f".{config.APP_NAME.lower()}"

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir / config.LOG_FILE_NAME,
            maxBytes=config.LOG_MAX_BYTES,
            backupCount=config.LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        root_logger.addHandler(handler)
    except OSError:
        root_logger.addHandler(logging.NullHandler())


def main() -> int:
    setup_logging()
    logger = logging.getLogger(__name__)

    mutex_handle = win32_api.acquire_single_instance_mutex(config.MUTEX_NAME)
    if mutex_handle is None:
        return 0

    try:
        app = TrayApp()
        app.run()
        return 0
    except Exception:
        logger.exception("Unhandled fatal error in GreenDot")
        return 1
    finally:
        win32_api.release_mutex(mutex_handle)


if __name__ == "__main__":
    sys.exit(main())
