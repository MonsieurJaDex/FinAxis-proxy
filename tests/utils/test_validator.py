"""Тесты для Validator из src/utils.py."""

import pytest

from utils import Validator


class TestIsPortValid:
    """Проверки допустимого диапазона портов 1..65535."""

    @pytest.mark.parametrize("port", [1, 2, 80, 443, 3128, 8080, 65534, 65535])
    def test_valid_ports(self, port):
        assert Validator.is_port_valid(port) is True

    @pytest.mark.parametrize("port", [-65535, -1, 0, 65536, 70000, 10**9])
    def test_invalid_ports(self, port):
        assert Validator.is_port_valid(port) is False

    def test_lower_boundary(self):
        """1 — минимальный валидный порт, 0 — уже нет."""
        assert Validator.is_port_valid(1) is True
        assert Validator.is_port_valid(0) is False

    def test_upper_boundary(self):
        """65535 — максимальный валидный порт, 65536 — уже нет."""
        assert Validator.is_port_valid(65535) is True
        assert Validator.is_port_valid(65536) is False


class TestValidateUrl:
    """Проверки validate_url. Порт в URL обязателен и должен быть в 1..65535."""

    @pytest.mark.parametrize(
        "url",
        [
            "http://example.com:8080",
            "https://example.com:443",
            "http://proxy.local:3128/path?q=1#frag",
            "https://192.168.1.10:8000",
            "http://user:pass@example.com:80",
            "http://[::1]:8080",
            "http://example.com:1",
            "https://example.com:65535",
        ],
    )
    def test_valid_urls_return_none(self, url):
        assert Validator.validate_url(url) is None

    def test_scheme_is_case_insensitive(self):
        """urlparse приводит схему и хост к нижнему регистру."""
        assert Validator.validate_url("HTTP://EXAMPLE.COM:80") is None

    @pytest.mark.parametrize(
        "url",
        [
            "ftp://example.com:21",
            "socks5://example.com:1080",
            "file://example.com:80",
            "ws://example.com:80",
            "//example.com:80",
        ],
    )
    def test_forbidden_protocol(self, url):
        """Неподдерживаемая схема — единственная ошибка, если хост и порт в порядке."""
        assert Validator.validate_url(url) == ["forbidden protocol"]

    def test_missing_scheme_quirk(self):
        """urlparse принимает 'example.com' из 'example.com:80' за схему."""
        assert Validator.validate_url("example.com:80") == [
            "forbidden protocol",
            "forbidden host",
            "forbidden port",
        ]

    def test_missing_host(self):
        assert Validator.validate_url("http://:8080") == ["forbidden host"]

    def test_missing_host_and_port(self):
        assert Validator.validate_url("http:///path") == [
            "forbidden host",
            "forbidden port",
        ]

    @pytest.mark.parametrize(
        "url",
        [
            "http://example.com",
            "http://example.com/",
            "http://example.com:",
            "http://example.com:0",
        ],
    )
    def test_missing_or_zero_port(self, url):
        """Порт обязателен; 0 также считается невалидным."""
        assert Validator.validate_url(url) == ["forbidden port"]

    @pytest.mark.parametrize("url", ["", "ftp://", "not-a-url"])
    def test_multiple_errors_in_order(self, url):
        assert Validator.validate_url(url) == [
            "forbidden protocol",
            "forbidden host",
            "forbidden port",
        ]

    def test_errors_are_list_of_strings(self):
        errors = Validator.validate_url("not-a-url")
        assert isinstance(errors, list)
        assert all(isinstance(error, str) for error in errors)

    @pytest.mark.parametrize(
        "url",
        [
            "http://example.com:-1",
            "http://example.com:65536",
            "http://example.com:abc",
        ],
    )
    def test_unparsable_port_returns_error(self, url):
        errors = Validator.validate_url(url)
        assert len(errors) == 1
        assert "port" in errors[0]

    def test_unparsable_url_returns_error(self):
        """urlparse сам падает на незакрытой скобке IPv6."""
        assert Validator.validate_url("http://[::1") == ["invalid ipv6 url"]

    def test_unparsable_port_keeps_other_errors(self):
        errors = Validator.validate_url("ftp://:abc")
        assert errors[:2] == ["forbidden protocol", "forbidden host"]
        assert len(errors) == 3
        assert "port" in errors[2]
