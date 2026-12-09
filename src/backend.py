"""Backend service that exposes a stable per-process identifier."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Annotated

import httpx
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from starlette import status

from logger import configure_logging, get_logger
from model import Unregister
from utils import StartupManager

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(my_app: FastAPI) -> AsyncIterator[None]:
    """Create process-wide state once when the application starts."""
    my_app.state.backend_id = str(uuid.uuid4())
    my_app.state.registered = False
    logger.info("Backend identifier: %s", my_app.state.backend_id)
    yield
    if getattr(my_app.state, "registered", False):
        proxy_url: str | None = getattr(my_app.state, "proxy_url", None)
        if proxy_url is not None:
            unregister_url = f"{proxy_url.rstrip('/')}/unregister"
            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        unregister_url,
                        json=Unregister(id=my_app.state.backend_id).model_dump(),
                        timeout=5.0,
                    )
                    resp.raise_for_status()
                logger.info("Successfully unregistered from proxy %s", proxy_url)
            except httpx.HTTPError as exc:
                logger.warning("Failed to unregister from proxy %s: %s", proxy_url, exc)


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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/handle")
async def handle(
    backend_id: Annotated[str, Depends(get_backend_id)],
) -> dict[str, str]:
    """Return the backend identifier for proxy routing checks."""
    return {"message": "PONG", "backend_id": backend_id}


def register_worker(my_app: FastAPI, proxy_url: str, self_url: str) -> None:
    base_url = self_url.rstrip("/")
    health_url = f"{base_url}/health"
    proxy_register_url = f"{proxy_url.rstrip('/')}/register"

    while True:
        try:
            health_resp = httpx.get(health_url, timeout=1.0)
            if health_resp.status_code == 200:
                logger.info("Local service is healthy (%s)", health_url)
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.1)

    backend_id: str = my_app.state.backend_id

    for attempt in range(1, 11):
        try:
            resp = httpx.post(
                proxy_register_url,
                json={
                    "url": base_url,
                    "id": backend_id,
                },
                timeout=5.0,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning(
                "Attempt %d/10 failed to register at proxy (%s): %s",
                attempt,
                proxy_url,
                exc,
            )
            if attempt < 10:
                time.sleep(0.1)
        else:
            logger.info(
                "Successfully registered at proxy %s with id %s",
                proxy_url,
                backend_id,
            )
            my_app.state.registered = True
            return
    logger.error("Proxy %s is unavailable after 10 attempts. Exiting.", proxy_url)

    logging.shutdown()
    os._exit(1)


if __name__ == "__main__":
    # Configure logging before the prompts so their warnings are formatted.
    configure_logging()

    manager = StartupManager(True, True)
    port, proxy, errors = manager.run()
    if errors:
        sys.exit(1)

    if port is None or proxy is None:
        logger.error(
            "unknown error caused by attempting to provide port "
            "and proxy those are None type"
        )
        sys.exit(1)

    app.state.proxy_url = proxy

    config = uvicorn.Config(app, host="127.0.0.1", port=port)

    self_url = f"http://127.0.0.1:{port}"
    threading.Thread(
        target=register_worker,
        args=(app, proxy, self_url),
        daemon=True,
    ).start()

    uvicorn.Server(config).run()
