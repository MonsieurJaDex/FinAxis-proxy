"""Backend service that exposes a stable per-process identifier."""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Annotated

import httpx
import uvicorn
from fastapi import Depends, FastAPI, Request, Response
from starlette import status
from starlette.background import BackgroundTask
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse, StreamingResponse

from database import InMemoryDB, ServiceData
from logger import configure_logging, get_logger
from model import Register, Unregister  # noqa: TC001
from utils import StartupManager, Validator

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(my_app: FastAPI) -> AsyncIterator[None]:
    """Lifespan a service that creates unified asyncronious http client."""
    my_app.state.http_client = httpx.AsyncClient(follow_redirects=False)
    yield
    await my_app.state.http_client.aclose()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = InMemoryDB()


def get_database() -> InMemoryDB:
    return db


@app.get("/")
async def root(
    database: Annotated[InMemoryDB, Depends(get_database)],
) -> dict[str, list[tuple[str, ServiceData]]]:
    """Basic service identity endpoint."""
    return {"data": list(database.get_all())}


@app.post("/register")
async def register(
    data: Register,
    response: Response,
    database: Annotated[InMemoryDB, Depends(get_database)],
) -> dict[str, str]:
    url_errors = Validator.validate_url(data.url)
    if url_errors:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": "Incorrect URL: {}".format(",".join(url_errors))}

    service_errors = database.add(data.id, data.url)
    if service_errors:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": f"Failed to add backend: {service_errors}"}

    return {"message": "ok"}


@app.post("/unregister")
async def unregister(
    data: Unregister,
    response: Response,
    database: Annotated[InMemoryDB, Depends(get_database)],
) -> dict[str, str]:
    remove_error = database.remove(data.id)
    if remove_error:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": f"Failed to remove backend: {remove_error}"}
    return {"message": "ok"}


@app.api_route(
    "/handle", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
)
async def handle(
    request: Request, database: Annotated[InMemoryDB, Depends(get_database)]
) -> Response:
    if database.count() == 0:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"message": "No backends registered"},
        )

    client: httpx.AsyncClient | None = getattr(request.app.state, "http_client", None)
    if client is None:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"message": "Internal server error"},
        )

    excluded_req_headers = {
        "host",
        "content-length",
        "connection",
        "keep-alive",
        "transfer-encoding",
    }
    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in excluded_req_headers
    }

    body_bytes = await request.body()
    rp_resp = None

    while database.count() > 0:
        next_backend = database.acquire_next()
        if not next_backend:
            break

        backend_id, service_data = next_backend

        target_url = httpx.URL(service_data.url).copy_with(
            path=request.url.path,
            query=request.url.query.encode("utf-8"),
        )

        rp_req = client.build_request(
            method=request.method,
            url=target_url,
            headers=headers,
            content=body_bytes,
        )

        try:
            rp_resp = await client.send(rp_req, stream=True)
            break
        except httpx.RequestError:
            logger.warning(
                "Backend %s (%s) failed: {exc}", backend_id, service_data.url
            )
            remove_errors = database.remove(backend_id)
            if remove_errors:
                logger.exception(
                    "Error during backend %s removal: %s", backend_id, remove_errors
                )

    if rp_resp is None:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "message": "All backends are unreachable or no backends available"
            },
        )

    excluded_resp_headers = {
        "content-encoding",
        "content-length",
        "transfer-encoding",
        "connection",
    }
    resp_headers = {
        k: v
        for k, v in rp_resp.headers.items()
        if k.lower() not in excluded_resp_headers
    }

    return StreamingResponse(
        content=rp_resp.aiter_raw(),
        status_code=rp_resp.status_code,
        headers=resp_headers,
        background=BackgroundTask(rp_resp.aclose),
    )


if __name__ == "__main__":
    # Configure logging before the prompts so their warnings are formatted.
    configure_logging()

    # Set DEBUG off to read the port and proxy URL from stdin.
    DEBUG = True
    port: int = 8081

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

    config = uvicorn.Config(app, host="127.0.0.1", port=port)

    uvicorn.Server(config).run()
