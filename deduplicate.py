import argparse
import csv
import logging
import os
import requests
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.exceptions import RequestException

from myproject.log import setup

logger = logging.getLogger(__name__)

MAX_WORKERS = 10
REQUEST_TIMEOUT = 5
SLOW_THRESHOLD_SECONDS = 1


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description="对订阅 URL 列表去重并做可用性检查")
    parser.add_argument("input_file")
    parser.add_argument("output_file")
    parser.add_argument("--log-level", dest="log_level", default=None,
                        help="CRITICAL/ERROR/WARNING/INFO/DEBUG，默认取 V2C_LOG_LEVEL")
    return parser.parse_args(argv)


def deduplicate_file(input_path, output_path):
    seen: set[str] = set()
    successful_count = 0
    total_urls = 0

    def check_url(row) -> bool:
        url = row[0].strip()
        response = None
        try:
            start_time = time.time()
            response = requests.get(url, timeout=REQUEST_TIMEOUT, stream=True)
            elapsed = time.time() - start_time

            if response.status_code == 200:
                if elapsed > SLOW_THRESHOLD_SECONDS:  # 慢速只告警，仍属可用订阅
                    logger.warning("⚠️ %s is slow (took %.2fs)", url, elapsed)
                else:
                    logger.info("✅ %s is reachable (took %.2fs)", url, elapsed)
                return True
            logger.warning("❌ %s returned %s", url, response.status_code)
            return False
        except RequestException as e:
            logger.error("URLException %s: %s", url, str(e))
            return False
        finally:
            if response is not None:
                response.close()

    with open(input_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = [row for row in reader if row]
        total_urls = len(rows)
        logger.info("Total URLs to process: %s", total_urls)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            future_to_index = {
                executor.submit(check_url, row): index
                for index, row in enumerate(rows)
            }
            reachable = [False] * len(rows)
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    reachable[index] = future.result()
                except RequestException as exc:
                    logger.error("Unexpected error processing %s: %s", rows[index], exc)

    temp_path = f"{output_path}.tmp"
    try:
        with open(temp_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, lineterminator='\n')
            # 按原始顺序写入去重后的可用内容
            for row, ok in zip(rows, reachable):
                if not ok:
                    continue
                url = row[0].strip()
                if url not in seen:
                    seen.add(url)
                    successful_count += 1
                    writer.writerow(row)
        os.replace(temp_path, output_path)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    logger.info("✅ Completed %s: %s/%s URLs valid", input_path, successful_count, total_urls)


def _run_cli(args):
    setup(args.log_level)
    input_path = args.input_file
    output_path = args.output_file

    logger.info("Starting deduplication main function process...")
    backup_path = f"{input_path}.bak"
    shutil.copy2(input_path, backup_path)
    logger.info("Created backup at %s", backup_path)

    try:
        deduplicate_file(input_path, output_path)
    except Exception:
        logger.exception("Error during deduplication; restoring from backup %s", backup_path)
        shutil.copy2(backup_path, input_path)
        os.remove(backup_path)
        raise
    logger.info("Successfully deduplicated %s -> %s", input_path, output_path)


if __name__ == '__main__':
    try:
        _run_cli(_parse_args())
    except Exception as exc:
        logger.error("Deduplication failed: %s", exc)
        sys.exit(1)
