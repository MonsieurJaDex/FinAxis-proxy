from urllib import parse

from logger import logger


class Validator:
    """simple validator for common checks"""

    @staticmethod
    def is_port_valid(port: int) -> bool:
        return 1 <= port <= 65535

    @staticmethod
    def validate_url(url: str) -> list[str] | None:
        """url validation method"""

        parsed_url = parse.urlparse(url)
        errors = []

        # Проверяем протокол
        if parsed_url.scheme not in ["http", "https"]:
            errors.append("forbidden protocol")

        # Проверяем наличие хоста
        host = parsed_url.hostname
        if not host:
            errors.append("forbidden host")

        # Проверяем порт
        port = parsed_url.port
        if not port or not Validator.is_port_valid(port):
            errors.append("forbidden port")

        return errors or None


class StartupManager:
    def __init__(self, ask_for_port: bool, ask_for_proxy_url: bool) -> None:
        self.ask_for_port = ask_for_port
        self.ask_for_proxy_url = ask_for_proxy_url

    def run(self) -> tuple[int | None, str | None, list[str] | None]:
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
                logger.warning("Invalid proxy url. Possible reasons:")
                for error in proxy_errors:
                    logger.warning("* " + error)
                errors.extend(proxy_errors)
            else:
                proxy = _proxy

        return port, proxy, errors or None
