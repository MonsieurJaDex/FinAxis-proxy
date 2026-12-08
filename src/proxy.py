"""Backend service that exposes a stable per-process identifier."""

from __future__ import annotations

import sys

import uvicorn
from fastapi import FastAPI, Depends, Response
from starlette import status

from database import InMemoryDB
from logger import configure_logging, get_logger
from model import Register, Unregister
from utils import StartupManager, Validator

logger = get_logger(__name__)

app = FastAPI()
db = InMemoryDB()

def get_database() -> InMemoryDB:
    return db

@app.get("/")
async def root(database: InMemoryDB = Depends(get_database)):
    """Basic service identity endpoint."""
    return {"data": list(database.get_all())}

@app.post("/register")
async def register(
    data: Register,
    response: Response,
    database: InMemoryDB = Depends(get_database)
) -> dict[str, str]:
    url_errors = Validator.validate_url(data.url)
    if url_errors:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": "Incorrect URL: {}".format(",".join(url_errors))}

    service_errors = database.add(data.id, data.url)
    if service_errors:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": "Failed to add backend: {}".format(service_errors)}

    return {"message": "ok"}

@app.post("/unregister")
async def unregister(
    data: Unregister,
    response: Response,
    database: InMemoryDB = Depends(get_database)
) -> dict[str, str]:
    remove_error = database.remove(data.id)
    if remove_error:
        response.status_code = status.HTTP_400_BAD_REQUEST
        return {"message": "Failed to remove backend: {}".format(remove_error)}
    return {"message": "ok"}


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

    config = uvicorn.Config(app, host="localhost", port=port)

    uvicorn.Server(config).run()
