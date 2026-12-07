"""Тесты для StartupManager.run (ввод мокается через monkeypatch)"""

import pytest

import logger as logger_module
from utils import StartupManager


@pytest.fixture(autouse=True)
def capture_logger(caplog):
    """caplog по умолчанию не видит записи логгера проекта — подключаемся к нему"""
    caplog.set_level("DEBUG", logger=logger_module.logger.name)
    return caplog


@pytest.fixture
def fake_input(monkeypatch):
    """Очередь ответов для input(); можно вызыватьmultiple times с разными ответами"""

    def _fake_input(answers: list[str]):
        it = iter(answers)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(it))

    return _fake_input


class TestStartupManagerNoPrompts:
    def test_nothing_asked(self, fake_input):
        """Если ничего не спрашиваем — все значения пустые"""
        fake_input([])
        port, proxy, errors = StartupManager(
            ask_for_port=False, ask_for_proxy_url=False
        ).run()
        assert port is None
        assert proxy is None
        assert errors is None


class TestStartupManagerPort:
    def test_valid_port(self, fake_input):
        fake_input(["8080"])
        port, proxy, errors = StartupManager(True, False).run()
        assert port == 8080
        assert proxy is None
        assert errors is None

    def test_valid_port_with_whitespace(self, fake_input):
        """Пробелы вокруг числа должны обрезаться"""
        fake_input(["  443\n"])
        port, _, errors = StartupManager(True, False).run()
        assert port == 443
        assert errors is None

    @pytest.mark.parametrize("bad", ["0", "-1", "65536", "99999"])
    def test_out_of_range_port(self, fake_input, bad):
        fake_input([bad])
        port, _, errors = StartupManager(True, False).run()
        assert port is None
        assert errors is not None
        assert any("forbidden port" in e for e in errors)

    @pytest.mark.parametrize("bad", ["abc", "", "80.5", "80 81", "None"])
    def test_non_numeric_port(self, fake_input, bad):
        fake_input([bad])
        port, _, errors = StartupManager(True, False).run()
        assert port is None
        assert errors == ["Not numeric port provided"]

    def test_known_bug_error_contains_none(self, fake_input):
        """Баг в исходном коде: в сообщение подставляется `port` (None),
        а не введенное значение `_port`. Тест документирует текущее поведение."""
        fake_input(["70000"])
        _, _, errors = StartupManager(True, False).run()
        assert errors == ["forbidden port: None"]


class TestStartupManagerProxy:
    def test_valid_proxy(self, fake_input):
        fake_input(["http://proxy.example.com:3128"])
        port, proxy, errors = StartupManager(False, True).run()
        assert proxy == "http://proxy.example.com:3128"
        assert port is None
        # ошибки прокси в errors НЕ попадают (текущее поведение) — только лог
        assert errors is None

    def test_invalid_proxy_logs_errors(self, fake_input, caplog):
        fake_input(["ftp://proxy.example.com:21"])
        port, proxy, errors = StartupManager(False, True).run()
        assert proxy is None
        assert port is None
        assert errors is None

        messages = [r.message for r in caplog.records]
        assert "Invalid proxy url. Possible reasons:" in messages
        assert "* forbidden protocol: ftp" in messages

    def test_invalid_proxy_missing_port(self, fake_input, caplog):
        fake_input(["http://proxy.example.com"])
        _, proxy, _ = StartupManager(False, True).run()
        assert proxy is None
        assert "* forbidden port" in [r.message for r in caplog.records]


class TestStartupManagerBoth:
    def test_both_valid(self, fake_input):
        fake_input(["8080", "https://proxy.local:3128"])
        port, proxy, errors = StartupManager(True, True).run()
        assert port == 8080
        assert proxy == "https://proxy.local:3128"
        assert errors is None

    def test_both_invalid(self, fake_input):
        fake_input(["not-a-number", "ftp://bad"])
        port, proxy, errors = StartupManager(True, True).run()
        assert port is None
        assert proxy is None
        assert errors == ["Not numeric port provided"]

    def test_bad_port_valid_proxy(self, fake_input):
        fake_input(["0", "http://good.proxy:8080"])
        port, proxy, errors = StartupManager(True, True).run()
        assert port is None
        assert proxy == "http://good.proxy:8080"
        assert errors is not None
        assert any("forbidden port" in e for e in errors)
