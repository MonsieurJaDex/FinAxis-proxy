"""Backend service that exposes a stable per-process identifier."""

from __future__ import annotations

import sys
import uuid
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Annotated

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from starlette import status

from database import InMemoryDB
from logger import configure_logging, get_logger
from utils import StartupManager

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(my_app: FastAPI) -> AsyncIterator[None]:
    """Create process-wide state once when the application starts."""
    my_app.state.backend_id = str(uuid.uuid4())
    logger.info("Backend identifier: %s", my_app.state.backend_id)
    yield


app = FastAPI(lifespan=lifespan)


def get_backend_id(request: Request) -> str:
    """FastAPI dependency exposing the current backend identifier."""
    backend_id: str | None = getattr(request.app.state, "backend_id", None)
    if backend_id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Backend identifier is not initialized",
        )
    return backend_id

@app.get("/")
async def root() -> dict[str, str]:
    """Basic service identity endpoint."""
    return {"message": "Backend!"}


@app.post("/handle")
async def handle(
    backend_id: Annotated[str, Depends(get_backend_id)],
) -> dict[str, str]:
    """Return the backend identifier for proxy routing checks."""
    return {"message": "PONG", "backend_id": backend_id}


if __name__ == "__main__":
    # Configure logging before the prompts so their warnings are formatted.
    configure_logging()

    # Set DEBUG off to read the port and proxy URL from stdin.
    DEBUG = True
    port: int = 8080

    if not DEBUG:
        manager = StartupManager(True, True)
        _port, proxy, errors = manager.run()
        if errors:
            sys.exit(1)

        if _port is None or proxy is None:
            logger.error(
                "unknown error caused by attempting to provide port "
                "and proxy those are None type"
            )
            sys.exit(1)

        port = _port

    config = uvicorn.Config(app, host="localhost", port=port)
    uvicorn.Server(config).run()
