"""统一日志等级开关（V2C_LOG_LEVEL）的回归测试。"""

import os
import subprocess
import sys
from pathlib import Path

from myproject.log import log_level
from myproject.spiders.telegram_crawler import TelegramCrawlerSpider

ROOT = Path(__file__).resolve().parents[1]


def test_default_level_is_warning(monkeypatch):
    monkeypatch.delenv("V2C_LOG_LEVEL", raising=False)

    assert log_level() == "WARNING"


def test_env_level_is_uppercased(monkeypatch):
    monkeypatch.setenv("V2C_LOG_LEVEL", "debug")

    assert log_level() == "DEBUG"


def test_cli_level_beats_env(monkeypatch):
    monkeypatch.setenv("V2C_LOG_LEVEL", "DEBUG")

    assert log_level("warning") == "WARNING"


def test_invalid_level_falls_back_to_warning(monkeypatch):
    monkeypatch.setenv("V2C_LOG_LEVEL", "verbose")

    assert log_level() == "WARNING"


def test_setup_applies_env_level_to_root_logger():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import logging; from myproject.log import setup; setup(); print(logging.getLogger().level)",
        ],
        cwd=ROOT,
        env={**os.environ, "V2C_LOG_LEVEL": "WARNING"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "30"


def test_scrapy_settings_follow_env():
    result = subprocess.run(
        [sys.executable, "-c", "from myproject.settings import LOG_LEVEL; print(LOG_LEVEL)"],
        cwd=ROOT,
        env={**os.environ, "V2C_LOG_LEVEL": "ERROR"},
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "ERROR"


def test_spider_does_not_override_log_level():
    assert "LOG_LEVEL" not in (TelegramCrawlerSpider.custom_settings or {})
