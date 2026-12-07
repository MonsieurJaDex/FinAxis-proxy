"""Application logging integrated with the uvicorn/FastAPI logger."""

from __future__ import annotations

import logging
from copy import deepcopy
from logging.config import dictConfig

from uvicorn.config import LOGGING_CONFIG as UVICORN_LOGGING_CONFIG

APP_NAME = "finaxis_proxy"
APP_LOGGER_NAME = f"uvicorn.{APP_NAME}"


def get_logger(name: str | None = None) -> logging.Logger:
    """Return an application logger that inherits uvicorn's logging setup."""
    if not name or name in {APP_NAME, APP_LOGGER_NAME}:
        return logging.getLogger(APP_LOGGER_NAME)

    if name.startswith(f"{APP_LOGGER_NAME}."):
        logger_name = name
    elif name.startswith(f"{APP_NAME}."):
        logger_name = f"uvicorn.{name}"
    else:
        logger_name = f"{APP_LOGGER_NAME}.{name}"

    return logging.getLogger(logger_name)


def configure_logging(level: str | int = logging.INFO) -> None:
    """Apply uvicorn's logging config outside of ``uvicorn.run()``."""
    config = deepcopy(UVICORN_LOGGING_CONFIG)
    config["loggers"]["uvicorn"]["level"] = level
    dictConfig(config)


logger = get_logger()

__all__ = [
    "APP_LOGGER_NAME",
    "APP_NAME",
    "configure_logging",
    "get_logger",
    "logger",
]
