"""Тесты для StartupManager из src/utils.py."""

import logging

import pytest

import logger as logger_module
from utils import StartupManager


@pytest.fixture
def fake_input(monkeypatch):
    """Подменяет input(): ответы выдаются по порядку, промпты записываются."""

    def _fake_input(answers):
        responses = iter(answers)
        prompts = []

        def _input(prompt=""):
            prompts.append(prompt)
            return next(responses)

        monkeypatch.setattr("builtins.input", _input)
        return prompts

    return _fake_input


@pytest.fixture
def logs(caplog):
    """Логгер проекта — обычный logging.Logger, поэтому включаем его в caplog."""
    caplog.set_level(logging.WARNING, logger=logger_module.logger.name)
    return caplog


class TestStartupManagerNoPrompts:
    def test_returns_empty_result(self, fake_input):
        """Если ничего не спрашиваем — все значения пустые."""
        prompts = fake_input([])
        result = StartupManager(ask_for_port=False, ask_for_proxy_url=False).run()
        assert result == (None, None, None)
        assert prompts == []


class TestStartupManagerPort:
    @pytest.mark.parametrize(
        ("answer", "expected"),
        [("8080", 8080), ("1", 1), ("65535", 65535), ("  443\n", 443)],
    )
    def test_valid_port(self, fake_input, answer, expected):
        prompts = fake_input([answer])
        assert StartupManager(True, False).run() == (expected, None, None)
        assert prompts == ["Enter port: "]

    @pytest.mark.parametrize(
        ("answer", "expected_error"),
        [
            ("0", "forbidden port: 0"),
            ("-1", "forbidden port: -1"),
            ("65536", "forbidden port: 65536"),
            ("99999", "forbidden port: 99999"),
        ],
    )
    def test_out_of_range_port(self, fake_input, answer, expected_error):
        fake_input([answer])
        port, proxy, errors = StartupManager(True, False).run()
        assert port is None
        assert proxy is None
        assert errors == [expected_error]

    @pytest.mark.parametrize(
        "answer",
        ["abc", "", "   ", "80.5", "80 81", "None", "0x50"],
    )
    def test_non_numeric_port(self, fake_input, answer):
        fake_input([answer])
        port, proxy, errors = StartupManager(True, False).run()
        assert port is None
        assert proxy is None
        assert errors == ["Not numeric port provided"]


class TestStartupManagerProxy:
    @pytest.mark.parametrize(
        "answer",
        [
            "http://proxy.example.com:3128",
            "https://proxy.example.com:443",
            "  http://proxy.example.com:8080\n",
            "http://user:pass@proxy.example.com:80",
            "http://[::1]:8080",
        ],
    )
    def test_valid_proxy(self, fake_input, logs, answer):
        prompts = fake_input([answer])
        result = StartupManager(False, True).run()
        assert result == (None, answer.strip(), None)
        assert prompts == ["Enter proxy url: "]
        assert logs.records == []

    def test_invalid_protocol(self, fake_input, logs):
        fake_input(["ftp://proxy.example.com:21"])
        result = StartupManager(False, True).run()
        assert result == (None, None, ["forbidden protocol"])
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden protocol",
        ]

    def test_missing_host(self, fake_input, logs):
        fake_input(["http://:8080"])
        result = StartupManager(False, True).run()
        assert result == (None, None, ["forbidden host"])
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden host",
        ]

    def test_missing_port(self, fake_input, logs):
        fake_input(["http://proxy.example.com"])
        result = StartupManager(False, True).run()
        assert result == (None, None, ["forbidden port"])
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden port",
        ]

    def test_multiple_errors(self, fake_input, logs):
        """Все ошибки прокси логируются и попадают в возвращаемый список."""
        fake_input(["ftp://"])
        port, proxy, errors = StartupManager(False, True).run()
        assert port is None
        assert proxy is None
        assert errors == [
            "forbidden protocol",
            "forbidden host",
            "forbidden port",
        ]
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden protocol",
            "* forbidden host",
            "* forbidden port",
        ]

    def test_out_of_range_port_raises(self, fake_input):
        """StartupManager не перехватывает ValueError из urlparse.port."""
        fake_input(["http://proxy.example.com:65536"])
        with pytest.raises(ValueError):
            StartupManager(False, True).run()


class TestStartupManagerBoth:
    def test_both_valid(self, fake_input):
        prompts = fake_input(["8080", "https://proxy.local:3128"])
        result = StartupManager(True, True).run()
        assert result == (8080, "https://proxy.local:3128", None)
        assert prompts == ["Enter port: ", "Enter proxy url: "]

    def test_invalid_port_valid_proxy(self, fake_input):
        fake_input(["0", "http://good.proxy:8080"])
        result = StartupManager(True, True).run()
        assert result == (None, "http://good.proxy:8080", ["forbidden port: 0"])

    def test_valid_port_invalid_proxy(self, fake_input, logs):
        fake_input(["8080", "ftp://bad"])
        result = StartupManager(True, True).run()
        assert result == (
            8080,
            None,
            ["forbidden protocol", "forbidden port"],
        )
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden protocol",
            "* forbidden port",
        ]

    def test_both_invalid_combines_errors(self, fake_input, logs):
        fake_input(["not-a-number", "ftp://bad"])
        result = StartupManager(True, True).run()
        assert result == (
            None,
            None,
            ["Not numeric port provided", "forbidden protocol", "forbidden port"],
        )
        assert logs.messages == [
            "Invalid proxy url. Possible reasons:",
            "* forbidden protocol",
            "* forbidden port",
        ]
