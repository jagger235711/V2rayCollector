"""deduplicate.py 命令行日志等级开关回归测试。"""

from pathlib import Path

import deduplicate

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "Collector.yml"


def test_log_level_arg_defaults_to_none():
    assert deduplicate._parse_args(["in.csv", "out.csv"]).log_level is None


def test_log_level_arg_is_parsed():
    assert deduplicate._parse_args(["in.csv", "out.csv", "--log-level", "DEBUG"]).log_level == "DEBUG"


def test_workflow_exposes_log_level_key():
    text = WORKFLOW.read_text(encoding="utf-8")

    assert "V2C_LOG_LEVEL" in text
    assert "log_level:" in text
