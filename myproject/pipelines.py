import logging
import os
import shutil
from collections import Counter
from typing import TextIO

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
        self.results_dir = os.path.dirname(os.path.abspath(__file__)).split("myproject")[0]+'results'

        # 每次都新建results目录
        logger.info("results_dir: %s", self.results_dir)
        shutil.rmtree(self.results_dir,ignore_errors=True)
        os.makedirs(self.results_dir)
        
        # 初始化各协议文件
        self.protocol_files = {
            'vmess': open(f'{self.results_dir}/vmess.txt', 'a'),
            'vless': open(f'{self.results_dir}/vless.txt', 'a'),
            'ss': open(f'{self.results_dir}/ss.txt', 'a'),
            'trojan': open(f'{self.results_dir}/trojan.txt', 'a'),
            'hysteria2': open(f'{self.results_dir}/hysteria2.txt', 'a'),
            'hysteria': open(f'{self.results_dir}/hysteria.txt', 'a'),
            'tuic': open(f'{self.results_dir}/tuic.txt', 'a'),
            'juicity': open(f'{self.results_dir}/juicity.txt', 'a'),
            'mixed': open(f'{self.results_dir}/mixed.txt', 'a')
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
