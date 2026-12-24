r"""vless / hy2 抽取规则的回归测试（P0-2）。

对应历史缺陷（修复前全部失败）：
1. vless 正则以 (?=[\s<>#]) 强制结尾，行尾或后接其他分隔符时整条不匹配；
2. (?:(?!=reality)[^\s<>#])+ 是逐字符断言，任何含 =reality 的 vless 被静默丢弃；
3. 协议表缺少 hy2:// 写法，该类节点全部丢失。
"""

import pytest
from scrapy.http import HtmlResponse, Request

from myproject.spiders.telegram_crawler import TelegramCrawlerSpider, _find_protocol_starts

VLESS_REALITY = (
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?security=reality&sni=example.com&type=tcp&flow=xtls-rprx-vision#node-1"
)
VLESS_PLAIN = (
    "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:8443"
    "?security=tls&sni=example.com&type=ws&path=%2Fws#node-2"
)


@pytest.fixture()
def spider():
    return TelegramCrawlerSpider()


def test_vless_with_reality_is_extracted(spider):
    configs = spider.extract_configs(VLESS_REALITY)

    assert len(configs) == 1
    assert configs[0]["type"] == "vless"
    assert configs[0]["config"].startswith("vless://")
    assert "security=reality" in configs[0]["config"]


def test_vless_at_end_of_text_is_extracted(spider):
    configs = spider.extract_configs(VLESS_PLAIN)

    assert len(configs) == 1
    assert configs[0]["config"].startswith("vless://")


def test_vless_followed_by_html_tag_is_extracted(spider):
    html = f"<span>{VLESS_REALITY}</span><br/><span>{VLESS_PLAIN}</span>"

    configs = spider.extract_configs(html)

    assert len(configs) == 2
    assert all(c["type"] == "vless" for c in configs)


def test_vless_prefix_must_not_be_word_char(spider):
    configs = spider.extract_configs(
        "xvless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:8443?type=ws"
    )

    assert configs == []


def test_other_protocols_still_extracted(spider):
    text = "\n".join(
        [
            "vmess://eyJhZGQiOiJleGFtcGxlLmNvbSIsInBvcnQiOiI0NDMifQ==",
            "trojan://password123@example.com:443?sni=example.com",
            "hysteria2://password123@example.com:443?sni=example.com",
        ]
    )

    types = {c["type"] for c in spider.extract_configs(text)}

    assert types == {"vmess", "trojan", "hysteria2"}


def test_hy2_scheme_is_collected_as_hysteria2(spider):
    configs = spider.extract_configs("hy2://password123@example.com:443?sni=example.com")

    assert len(configs) == 1
    assert configs[0]["type"] == "hysteria2"
    assert configs[0]["config"].startswith("hy2://")
