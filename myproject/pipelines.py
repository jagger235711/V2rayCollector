import logging
import os
import shutil
from collections import Counter
from typing import TextIO

from myproject import PROJECT_ROOT

logger = logging.getLogger(__name__)

class ProxyPipeline:
    results_dir: str
    protocol_files: dict[str, TextIO]
    items_by_protocol: Counter[str]

    def __init__(self) -> None:
        self.results_dir = ""
        self.protocol_files = {}
        self.items_by_protocol = Counter[str]()

    def open_spider(self, spider):
        self.results_dir = str(PROJECT_ROOT / 'results')

        # 每次都新建results目录
        logger.info("results_dir: %s", self.results_dir)
        shutil.rmtree(self.results_dir,ignore_errors=True)
        os.makedirs(self.results_dir)
        
        # 初始化各协议文件
        self.protocol_files = {
            name: open(os.path.join(self.results_dir, f'{name}.txt'), 'a')
            for name in (
                'vmess', 'vless', 'ss', 'trojan', 'hysteria2',
                'hysteria', 'tuic', 'juicity', 'mixed',
            )
        }
        self.items_by_protocol = Counter[str]()

    def close_spider(self, spider):
        for file in self.protocol_files.values():
            file.close()
        output_bytes = {
            name: os.path.getsize(file.name)
            for name, file in self.protocol_files.items()
        }
        logger.info(
            "pipeline_summary items=%d by_protocol=%s output_bytes=%s",
            sum(self.items_by_protocol.values()),
            dict(sorted(self.items_by_protocol.items())),
            dict(sorted(output_bytes.items())),
        )

    def process_item(self, item, spider):
        config = item['config'] + '\n'
        self.protocol_files[item['type']].write(config)
        self.protocol_files['mixed'].write(config)
        self.items_by_protocol[item['type']] += 1
        return item
