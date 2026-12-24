import argparse
import csv
import logging
import os
import requests
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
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
    seen = {}
    failed_urls = []
    successful_count = 0
    total_urls = 0
    header = None

    def check_url(row):
        url = row[0].strip()
        try:
            start_time = time.time()
            response = requests.get(url, timeout=REQUEST_TIMEOUT)
            elapsed = time.time() - start_time

            if response.status_code == 200:
                if elapsed > SLOW_THRESHOLD_SECONDS:  # 慢速只告警，仍属可用订阅
                    logger.warning("⚠️ %s is slow (took %.2fs)", url, elapsed)
                else:
                    logger.info("✅ %s is reachable (took %.2fs)", url, elapsed)
                return (True, row)
            else:
                logger.warning("❌ %s returned %s", url, response.status_code)
                return (False, row)
        except RequestException as e:
            logger.error("URLException %s: %s", url, str(e))
            return (False, row)

    with open(input_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = [row for row in reader if row]
        
        # 检查是否有表头(第一行与其他行格式不同)
        # if len(rows) > 1 and len(rows[0]) != len(rows[1]):
        if False:
            header = rows[0]
            rows = rows[1:]
        else:
            header
            rows=rows
            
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
                    reachable[index], _ = future.result()
                except Exception as exc:
                    logger.error("Unexpected error processing %s: %s", rows[index], exc)

    temp_path = f"{output_path}.tmp"
    try:
        with open(temp_path, 'w', newline='', encoding='utf-8') as f:
            # 如果有表头先写入表头
            if header:
                f.write(','.join(header) + '\n')
            # 按原始顺序写入去重后的可用内容
            for row, ok in zip(rows, reachable):
                if not ok:
                    continue
                url = row[0].strip()
                if url not in seen:
                    seen[url] = row
                    successful_count += 1
                    f.write(','.join(row) + '\n')
        os.replace(temp_path, output_path)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    logger.info("✅ Completed %s: %s/%s URLs valid", input_path, successful_count, total_urls)

if __name__ == '__main__':
    print(f"Starting deduplication main function process...")
    args = _parse_args()
    setup(args.log_level)
    
    input_path = args.input_file
    output_path = args.output_file
    
    # 创建备份
    backup_path = f"{input_path}.bak"
    shutil.copy2(input_path, backup_path)
    print(f"Created backup at {backup_path}")
    
    try:
        deduplicate_file(input_path, output_path)
        print(f"Successfully deduplicated {input_path} -> {output_path}")
    except Exception as e:
        print(f"Error during deduplication: {str(e)}")
        print(f"Restoring from backup {backup_path}")
        shutil.copy2(backup_path, input_path)
        if os.path.abspath(output_path) != os.path.abspath(input_path):
            shutil.copy2(backup_path, output_path)
        os.remove(backup_path)
        sys.exit(1)
