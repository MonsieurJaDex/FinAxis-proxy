"""Validation helpers and interactive startup configuration."""

from urllib import parse

from logger import get_logger

logger = get_logger(__name__)


class Validator:
    """Small, dependency-free validators shared by the services."""

    @staticmethod
    def is_port_valid(port: int) -> bool:
        """Return whether ``port`` is a valid TCP port."""
        return 1 <= port <= 65535

    @staticmethod
    def validate_url(url: str) -> list[str] | None:
        """Validate an HTTP(S) proxy URL with an explicit port."""

        # urlparse raises ValueError for some malformed URLs, e.g. "http://[::1".
        try:
            parsed_url = parse.urlparse(url)
        except ValueError as e:
            return [str(e).lower()]

        errors = []

        # Collect every problem instead of failing on the first one.
        if parsed_url.scheme not in ("http", "https"):
            errors.append("forbidden protocol")

        if not parsed_url.hostname:
            errors.append("forbidden host")

        # .port raises ValueError for malformed or out-of-range ports.
        try:
            port = parsed_url.port
        except ValueError as e:
            errors.append(str(e).lower())
        else:
            if port is None or not Validator.is_port_valid(port):
                errors.append("forbidden port")

        return errors or None


class StartupManager:
    """Collect runtime settings from the terminal."""

    def __init__(self, ask_for_port: bool, ask_for_proxy_url: bool) -> None:
        self.ask_for_port = ask_for_port
        self.ask_for_proxy_url = ask_for_proxy_url

    def run(self) -> tuple[int | None, str | None, list[str] | None]:
        """Prompt for the requested settings.

        Returns ``(port, proxy_url, errors)``. Missing values are ``None``, and
        ``errors`` is ``None`` when validation succeeds.
        """
        port = None
        proxy = None
        errors = []

        if self.ask_for_port:
            try:
                _port = int(input("Enter port: ").strip())
                if not Validator.is_port_valid(_port):
                    errors.append(f"forbidden port: {_port}")
                else:
                    port = _port
            except ValueError:
                errors.append("Not numeric port provided")

        if self.ask_for_proxy_url:
            _proxy = input("Enter proxy url: ").strip()
            proxy_errors = Validator.validate_url(_proxy)
            if proxy_errors:
                # Show details in the terminal and return them to the caller.
                logger.warning("Invalid proxy url. Possible reasons:")
                for error in proxy_errors:
                    logger.warning("* %s", error)
                errors.extend(proxy_errors)
            else:
                proxy = _proxy

        return port, proxy, errors or None
