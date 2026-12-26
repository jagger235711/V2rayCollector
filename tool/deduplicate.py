import argparse
import csv
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import requests

# 允许直接以 python tool/deduplicate.py 运行时导入共享日志配置
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from myproject.log import setup

logger = logging.getLogger(__name__)

MAX_WORKERS = 10
REQUEST_TIMEOUT = 5
SLOW_THRESHOLD_SECONDS = 1


@dataclass(frozen=True)
class _Args:
    input_file: str
    output_file: str
    log_level: str | None


def _parse_args(argv: list[str] | None = None) -> _Args:
    parser = argparse.ArgumentParser(description="对订阅 URL 列表去重并做可用性检查")
    _ = parser.add_argument("input_file")
    _ = parser.add_argument("output_file")
    _ = parser.add_argument("--log-level", dest="log_level", default=None,
                            help="CRITICAL/ERROR/WARNING/INFO/DEBUG，默认取 V2C_LOG_LEVEL")
    ns = parser.parse_args(argv)
    return _Args(
        cast(str, ns.input_file),
        cast(str, ns.output_file),
        cast(str | None, ns.log_level),
    )


def _load_rows(path: str | Path) -> list[list[str]]:
    """按首次出现顺序保留唯一、非空的 URL 行。"""
    with open(path, "r", encoding="utf-8") as f:
        rows = [row for row in csv.reader(f) if row and row[0].strip()]
    seen: set[str] = set()
    unique: list[list[str]] = []
    for row in rows:
        url = row[0].strip()
        if url not in seen:
            seen.add(url)
            unique.append(row)
    return unique


def _check_url(row: list[str]) -> bool:
    url = row[0].strip()
    response = None
    try:
        start = time.monotonic()
        response = requests.get(url, timeout=REQUEST_TIMEOUT, stream=True)
        elapsed = time.monotonic() - start
        if response.status_code == 200:
            if elapsed > SLOW_THRESHOLD_SECONDS:
                logger.warning("⚠️ %s is slow (took %.2fs)", url, elapsed)
            else:
                logger.info("✅ %s is reachable (took %.2fs)", url, elapsed)
            return True
        logger.warning("❌ %s returned %s", url, response.status_code)
        return False
    except requests.RequestException as e:
        logger.error("URLException %s: %s", url, e)
        return False
    finally:
        if response is not None:
            response.close()


def _probe_urls(rows: list[list[str]]) -> list[bool]:
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_index = {
            executor.submit(_check_url, row): index
            for index, row in enumerate(rows)
        }
        reachable = [False] * len(rows)
        for future in as_completed(future_to_index):
            reachable[future_to_index[future]] = future.result()
    return reachable


def _write_rows(rows: list[list[str]], reachable: list[bool], output_path: str | Path) -> int:
    temp_path = Path(f"{output_path}.tmp")
    written = 0
    try:
        with open(temp_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            for row, ok in zip(rows, reachable):
                if not ok:
                    continue
                writer.writerow(row)
                written += 1
        os.replace(temp_path, output_path)
    finally:
        temp_path.unlink(missing_ok=True)
    return written


def deduplicate_file(input_path: str | Path, output_path: str | Path) -> None:
    rows = _load_rows(input_path)
    logger.info("Total URLs to process: %s", len(rows))
    reachable = _probe_urls(rows)
    count = _write_rows(rows, reachable, output_path)
    logger.info("✅ Completed %s: %s/%s URLs valid", input_path, count, len(rows))


def _run_cli(args: _Args) -> None:
    setup(args.log_level)
    logger.info("Starting deduplication main function process...")
    deduplicate_file(args.input_file, args.output_file)
    logger.info("Successfully deduplicated %s -> %s", args.input_file, args.output_file)


if __name__ == '__main__':
    try:
        _run_cli(_parse_args())
    except Exception as exc:  # noqa: BLE001 - CLI 顶层兜底，确保非零退出码
        logger.error("Deduplication failed: %s", exc)
        sys.exit(1)
