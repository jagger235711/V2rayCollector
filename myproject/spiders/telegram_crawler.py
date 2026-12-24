import json
import os
import re
import time
from collections import Counter
from urllib.parse import quote

import pandas as pd
import scrapy
from .. import PROJECT_ROOT, RESULTS_DIR
from ..items import ProxyItem
from ..protocols import ALIASES, PROTOCOLS


# Longest-first so hysteria2 wins over hysteria and ss does not match inside longer schemes.
_SCHEMES = tuple(sorted((*PROTOCOLS, *ALIASES), key=len, reverse=True))
_SCHEME_START_PATTERN = re.compile(
    rf'(?P<scheme>{"|".join(_SCHEMES)})://',
    re.IGNORECASE,
)


def _find_protocol_starts(text: str) -> list[re.Match[str]]:
    return list(_SCHEME_START_PATTERN.finditer(text))


# URI 末尾字符也可能属于用户名、查询值或外围标点；为模糊尾部保留候选变体。
_URI_END_PUNCTUATION = ".,;:!?)]}'，。；：！？、【】「」"
_HARD_URI_BOUNDARY_PATTERN = re.compile(r'[\s<>"#]')

_CJK_BOUNDARY_PUNCTUATION = frozenset('，。；：！？、【】「」')


def _uri_end_variants(candidate: str) -> list[str]:
    """Return the full URI candidate and, for an ambiguous suffix, one trimmed form."""
    for index, char in enumerate(candidate):
        if char in _CJK_BOUNDARY_PUNCTUATION:
            candidate = candidate[:index + 1]
            break

    scheme_end = candidate.find('://') + 3
    trimmed = candidate.rstrip(_URI_END_PUNCTUATION)
    if trimmed != candidate and len(trimmed) > scheme_end:
        return [candidate, trimmed]
    return [candidate]


_BASE64_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=-_')
_VMESS_URI_CHARS = _BASE64_CHARS | set('@:?&%~.')


def _clean_vmess(s: str) -> str:
    """vmess 载荷可为 base64 或 user@host:port 形式，截断到首个非 URI 字符"""
    scheme_end = len('vmess://')
    prefix = s[:scheme_end]
    if prefix.lower() != 'vmess://':
        return s
    rest = s[scheme_end:]
    if not rest or rest[0] in '?#':
        return ''
    end = 0
    for ch in rest:
        if ch in _VMESS_URI_CHARS:
            end += 1
        else:
            break
    return prefix + rest[:end] if end else ''


class TelegramCrawlerSpider(scrapy.Spider):
    name = "telegram_crawler"
    allowed_domains = ["t.me"]

    async def start(self):
        try:
            start_urls = pd.read_csv(self.channelsPath, usecols=[0], header=None)[0].tolist()
        except pd.errors.EmptyDataError:
            start_urls = []

        start_urls = [url.strip() for url in start_urls if isinstance(url, str) and url.strip()]
        self._crawl_counts["channels"] = len(start_urls)
        if not start_urls:
            self.logger.warning("No Telegram channels configured; skipping Telegram crawl")
            return

        self.logger.info("Telegram channels configured: %d", len(start_urls))
        for url in start_urls:
            yield scrapy.Request(self.change_url_to_telegram_web_url(url))
    
    custom_settings = {
        'RETRY_TIMES': 3,
        'DOWNLOAD_TIMEOUT': 30,
    }

    def __init__(self, config_names="", *args, **kwargs):
        super(TelegramCrawlerSpider, self).__init__(*args, **kwargs)
        self.config_names = config_names
        self.channelsPath = str(PROJECT_ROOT / 'resource' / 'channels.csv')
        self.seen_configs: set[str] = set()  # 用于去重
        self.config_ids = {protocol: 0 for protocol in PROTOCOLS}
        self._crawl_counts: Counter[str] = Counter()
        self._candidate_counts: Counter[str] = Counter()
        raw_path = os.environ.get("TELEGRAM_RAW_TEXT_PATH")
        if raw_path is None:
            self._raw_text_path: str = str(RESULTS_DIR / "telegram_raw_text.jsonl")
        else:
            self._raw_text_path = raw_path if os.path.isabs(raw_path) else str(PROJECT_ROOT / raw_path)
        self._raw_text_written: bool = False
        self._parsed_messages: int = 0

    def _save_raw_text(self, hrefs: list[str], text: str) -> None:
        parent = os.path.dirname(self._raw_text_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        mode = "a" if self._raw_text_written else "w"
        with open(self._raw_text_path, mode, encoding="utf-8") as raw_file:
            print(json.dumps({"hrefs": hrefs, "text": text}, ensure_ascii=False), file=raw_file)
        self._raw_text_written = True

    def closed(self, reason: str) -> None:
        crawler = getattr(self, "crawler", None)
        stats = getattr(crawler, "stats", None)
        pages = stats.get_value("downloader/response_count", 0) if stats else 0
        counts = self._crawl_counts
        protocols = dict(sorted(self._candidate_counts.items()))
        self.logger.info(
            "telegram_crawl_summary reason=%s pages=%d channels=%d messages=%d hrefs=%d "
            "candidates=%d unique=%d duplicates=%d by_protocol=%s",
            reason,
            pages,
            counts["channels"],
            counts["messages"],
            counts["hrefs"],
            counts["candidates"],
            counts["unique"],
            counts["duplicates"],
            protocols,
        )

    def parse(self, response):
        # 检查页面是否包含有效内容
        if "This channel is private" in response.text:
            self.logger.error("Channel is private, please join the channel first")
            return
        elif "This channel doesn't exist" in response.text:
            self.logger.error("Channel does not exist, please check the URL")
            return
        elif "Cloudflare" in response.text:
            self.logger.error("Blocked by Cloudflare protection")
            return
            
        # 检查是否被重定向
        if response.url != response.request.url:
            self.logger.warning(f"Redirected from {response.request.url} to {response.url}")
            
        messages = response.css('.tgme_widget_message_text')
        self._crawl_counts["messages"] += len(messages)

        for message in messages:
            hrefs = message.css('a::attr(href)').getall()
            text = message.xpath('string(.)').get(default='')
            self._save_raw_text(hrefs, text)
            self._crawl_counts["hrefs"] += len(hrefs)
            self._parsed_messages += 1
            if self._parsed_messages % 100 == 0:
                self.logger.debug(
                    "Processed %d messages: hrefs=%d text_chars=%d",
                    self._parsed_messages,
                    len(hrefs),
                    len(text),
                )
            configs = [config for href in hrefs for config in self.extract_configs(href)]
            configs.extend(self.extract_configs(text))
            self._crawl_counts["candidates"] += len(configs)

            for config in configs:
                self._candidate_counts[config['type']] += 1
                if config['config'] in self.seen_configs:
                    self._crawl_counts["duplicates"] += 1
                    continue

                self.seen_configs.add(config['config'])
                self._crawl_counts["unique"] += 1
                final_config = self.add_config_name(config['config'], config['type'])
                yield ProxyItem(
                    type=config['type'],
                    config=final_config,
                    source=response.url,
                    timestamp=int(time.time())
                )

    def add_config_name(self, config, config_type):
        """添加配置名称，类似go的AddConfigNames函数"""
        if not self.config_names:
            return config
        self.config_ids[config_type] += 1
        name = quote(f"{self.config_names} - {self.config_ids[config_type]}", safe='')
        return f"{config.split('#', 1)[0]}#{name}"

    def extract_configs(self, text):
        configs = []
        starts = _find_protocol_starts(text)

        for index, start in enumerate(starts):
            next_start = starts[index + 1].start() if index + 1 < len(starts) else len(text)
            scope = text[start.start():next_start]
            scheme_length = start.end() - start.start()
            boundary = _HARD_URI_BOUNDARY_PATTERN.search(scope[scheme_length:])
            candidate = scope[:scheme_length + boundary.start()] if boundary else scope

            if len(candidate) <= scheme_length:
                continue
            proto = start.group('scheme').lower()
            normalized_proto = ALIASES.get(proto, proto)

            if proto == 'vmess':
                variants = [_clean_vmess(candidate)]
            else:
                variants = _uri_end_variants(candidate)

            for config in variants:
                if config:
                    configs.append({'type': normalized_proto, 'config': config})

        return configs
   
    def change_url_to_telegram_web_url(self,input_str):
        if '/s/' not in input_str:
            index = input_str.find('/t.me/')
            if index != -1:
                modified_url = input_str[:index + len('/t.me/')] + 's/' + input_str[index + len('/t.me/'):]
                return modified_url
        return input_str    