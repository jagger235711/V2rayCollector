import logging
import os

ENV_VAR = "V2C_LOG_LEVEL"
DEFAULT_LEVEL = "WARNING"
_VALID_LEVELS = ("CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET")
_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def log_level(cli_level: str | None = None) -> str:
    """命令行 > 环境变量 > 默认；非法值回落默认。"""
    raw = cli_level or os.environ.get(ENV_VAR) or DEFAULT_LEVEL
    level = str(raw).strip().upper()
    return level if level in _VALID_LEVELS else DEFAULT_LEVEL


def setup(level: str | None = None) -> None:
    """为独立脚本（tool/deduplicate.py）初始化 root logger。"""
    logging.basicConfig(level=log_level(level), format=_LOG_FORMAT, datefmt=_DATE_FORMAT)
