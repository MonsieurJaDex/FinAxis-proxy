"""Тесты для Validator.is_port_valid"""

import pytest

from utils import Validator


class TestIsPortValid:
    """Проверки границ и корректности валидного диапазона портов"""

    @pytest.mark.parametrize("port", [1, 80, 443, 8080, 65534, 65535])
    def test_valid_ports(self, port):
        assert Validator.is_port_valid(port) is True

    @pytest.mark.parametrize("port", [0, -1, -100, 65536, 70000, 10**9])
    def test_invalid_ports(self, port):
        assert Validator.is_port_valid(port) is False

    def test_boundary_lower(self):
        """Нижняя граница: 1 — валиден, 0 — нет"""
        assert Validator.is_port_valid(1) is True
        assert Validator.is_port_valid(0) is False

    def test_boundary_upper(self):
        """Верхняя граница: 65535 — валиден, 65536 — нет"""
        assert Validator.is_port_valid(65535) is True
        assert Validator.is_port_valid(65536) is False


class TestValidateUrl:
    """Проверки валидации URL"""

    # ---------- Успешные случаи ----------

    @pytest.mark.parametrize(
        "url",
        [
            "http://example.com:8080",
            "https://example.com:443",
            "http://proxy.local:3128/path?q=1#frag",
            "https://192.168.1.10:8000",
            "http://user:pass@example.com:80",
        ],
    )
    def test_valid_urls_return_none(self, url):
        assert Validator.validate_url(url) is None

    # ---------- Неверный протокол ----------

    @pytest.mark.parametrize(
        "url, scheme",
        [
            ("ftp://example.com:21", "ftp"),
            ("socks5://example.com:1080", "socks5"),
            ("file://example.com:80", "file"),
            ("//example.com:80", ""),  # схема отсутствует
        ],
    )
    def test_forbidden_protocol(self, url, scheme):
        errors = Validator.validate_url(url)
        assert errors is not None
        assert f"forbidden protocol: {scheme}" in errors

    def test_schemaless_host_port_quirk(self):
        """urlparse('example.com:80') принимает 'example.com' за схему —
        тестируем фактическое поведение stdlib."""
        errors = Validator.validate_url("example.com:80")
        assert errors is not None
        assert "forbidden protocol: example.com" in errors

    # ---------- Отсутствие хоста ----------

    def test_missing_host(self):
        errors = Validator.validate_url("http://:8080")
        assert errors is not None
        assert any("forbidden host" in e for e in errors)

    def test_empty_url(self):
        """Пустая строка: ошибка протокола + ошибки хоста и порта"""
        errors = Validator.validate_url("")
        assert errors is not None
        assert len(errors) == 3
        assert "forbidden protocol: " in errors
        assert "forbidden host: " in errors
        assert "forbidden port" in errors

    # ---------- Неверный / отсутствующий порт ----------

    def test_missing_port(self):
        """URL без порта невалиден (порт обязателен)"""
        errors = Validator.validate_url("http://example.com")
        assert errors is not None
        assert errors == ["forbidden port"]

    def test_zero_port(self):
        errors = Validator.validate_url("http://example.com:0")
        assert errors is not None
        assert "forbidden port" in errors

    def test_out_of_range_port(self):
        """Порт вне диапазона -> urlparse бросит ValueError"""
        with pytest.raises(ValueError):
            Validator.validate_url("http://example.com:99999")

    # ---------- Комбинированные ошибки ----------

    def test_multiple_errors(self):
        errors = Validator.validate_url("ftp://")
        assert errors is not None
        assert "forbidden protocol: ftp" in errors
        assert "forbidden host: " in errors
        assert "forbidden port" in errors
        assert len(errors) == 3

    def test_returns_list_of_strings(self):
        errors = Validator.validate_url("not-a-url")
        assert isinstance(errors, list)
        assert all(isinstance(e, str) for e in errors)
