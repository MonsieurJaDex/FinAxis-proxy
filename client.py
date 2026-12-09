"""HTTP client that sends a PING request to the proxy and prints the answer."""

from __future__ import annotations

import sys

import httpx

from logger import configure_logging, get_logger
from utils import StartupManager

logger = get_logger(__name__)


def main() -> int:
    """Ask for the proxy URL, send POST /handle, print the response."""
    configure_logging()

    _port, proxy_url, errors = StartupManager(
        ask_for_port=False,
        ask_for_proxy_url=True,
    ).run()

    if errors:
        logger.error("Некорректный URL прокси: %s", ", ".join(errors))
        return 1
    if proxy_url is None:
        logger.error("URL прокси не задан")
        return 1

    handle_url = f"{proxy_url.rstrip('/')}/handle"

    try:
        response = httpx.post(
            handle_url,
            json={"message": "PING"},
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        print(  # noqa: T201
            f"Прокси вернул HTTP-ошибку {exc.response.status_code}: {exc.response.text}"
        )
        return 1
    except httpx.RequestError as exc:
        print(f"Не удалось обратиться к прокси {proxy_url}: {exc}")  # noqa: T201
        return 1

    try:
        data = response.json()
    except ValueError:
        print(f"Прокси вернул не-JSON ответ: {response.text}")  # noqa: T201
        return 1

    print(data)  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
