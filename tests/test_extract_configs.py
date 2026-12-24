r"""vless / hy2 抽取规则的回归测试（P0-2）。

对应历史缺陷（修复前全部失败）：
1. vless 正则以 (?=[\s<>#]) 强制结尾，行尾或后接其他分隔符时整条不匹配；
2. (?:(?!=reality)[^\s<>#])+ 是逐字符断言，任何含 =reality 的 vless 被静默丢弃；
3. 协议表缺少 hy2:// 写法，该类节点全部丢失。
"""

import asyncio
import logging

import pytest
from scrapy.http import HtmlResponse, Request

import myproject.pipelines as pipeline_module
from myproject.pipelines import ProxyPipeline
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


# These are grammar fixtures derived from URI syntax, not claimed as real proxy nodes.
def test_hysteria2_keeps_legal_parentheses_and_truncates_fragment(spider):
    uri = "hysteria2://auth@example.com:443/?sni=example.com&tag=a(b)#display-name"

    configs = spider.extract_configs(uri)

    assert len(configs) == 1
    assert configs[0]["config"] == "hysteria2://auth@example.com:443/?sni=example.com&tag=a(b)"


def test_hysteria1_candidate_is_kept_without_port(spider):
    uri = "hysteria://node.example?auth=long-enough-auth&upmbps=50&downmbps=100"

    assert spider.extract_configs(uri) == [{"type": "hysteria", "config": uri}]


def test_juicity_candidate_is_kept_without_documented_userinfo(spider):
    uri = "juicity://uuid-only@example.com:443?congestion_control=bbr&sni=example.com"

    assert spider.extract_configs(uri) == [{"type": "juicity", "config": uri}]


def test_hysteria2_candidate_is_kept_with_unvalidated_ipv6_authority(spider):
    uri = "hysteria2://auth@[2001:db8::zz]:443/?sni=example.com"

    assert spider.extract_configs(uri) == [{"type": "hysteria2", "config": uri}]


def test_short_candidate_is_not_dropped_by_length_threshold(spider):
    uri = "tuic://x"

    assert spider.extract_configs(uri) == [{"type": "tuic", "config": uri}]


def test_unmarked_candidate_returns_complete_scope(spider):
    uri = "hysteria2://host.example:443?auth=x"

    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == [uri]


def test_hash_marker_disables_terminal_punctuation_variants(spider):
    uri = "hysteria2://auth@example.com:443/?sni=example.com,#display-name"

    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == [uri.split("#", 1)[0]]


def test_unmarked_candidate_scope_keeps_both_cjk_boundary_forms(spider):
    base = "hysteria2://host.example:443?auth=x"

    configs = spider.extract_configs(base + "，说明")

    assert [config["config"] for config in configs] == [base + "，", base]


def test_ambiguous_terminal_run_emits_full_and_trimmed_candidates(spider):
    base = "hysteria2://host.example:443?auth=x"
    uri = base + "?,"

    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == [uri, base]


def test_scheme_start_scan_finds_all_protocol_prefixes_without_partial_overlap():
    text = "vless://a vmess://b ss://c hysteria2://d hysteria://e hy2://f"

    starts = _find_protocol_starts(text)

    assert [match.group("scheme").lower() for match in starts] == [
        "vless", "vmess", "ss", "hysteria2", "hysteria", "hy2"
    ]


def test_scheme_start_scan_rejects_protocol_names_inside_words():
    text = "notvless://a not-vmess://b vless://c"

    starts = _find_protocol_starts(text)

    assert [match.group("scheme").lower() for match in starts] == ["vless"]


def test_adjacent_protocol_starts_are_not_swallowed(spider):
    configs = spider.extract_configs("tuic://x,ss://y")

    assert [config["type"] for config in configs] == ["tuic", "tuic", "ss"]


def test_hash_truncates_fragment_before_following_space(spider):
    uri = "hysteria2://host.example:443?auth=x#display name"

    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == ["hysteria2://host.example:443?auth=x"]


@pytest.mark.parametrize("uri", ["VMESS://QUJD,tail", "VmEsS://QUJD,tail"])
def test_vmess_cleanup_is_case_insensitive_and_preserves_scheme_case(spider, uri):
    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == [uri.rsplit(",", 1)[0]]


def test_vmess_without_base64_payload_is_not_emitted(spider):
    assert spider.extract_configs("vmess://?note") == []


def test_parse_uses_decoded_anchor_href_boundaries(spider):
    uri = "hysteria2://host.example:443?auth=x&sni=node.example"
    html = (
        '<div class="tgme_widget_message_text">'
        '<a href="hysteria2://host.example:443?auth=x&amp;sni=node.example">node</a>'
        '</div>'
    )
    request = Request("https://t.me/s/example/1")
    response = HtmlResponse(request.url, body=html, encoding="utf-8", request=request)
    spider.seen_configs = set()

    items = list(spider.parse(response))

    assert [item["config"] for item in items] == [uri]


def test_parse_logs_aggregate_counts_without_message_text(spider, caplog):
    uri = "hysteria2://host.example:443?auth=x&sni=node.example"
    encoded_uri = uri.replace("&", "&amp;")
    html = (
        '<div class="tgme_widget_message_text">'
        f'<a href="{encoded_uri}">node</a>'
        '</div>'
    )
    request = Request("https://t.me/s/example/1")
    response = HtmlResponse(request.url, body=html, encoding="utf-8", request=request)
    spider.seen_configs = set()

    with caplog.at_level(logging.DEBUG, logger="myproject.spiders.telegram_crawler"):
        list(spider.parse(response))
        spider.closed("finished")

    assert "telegram_crawl_summary" in caplog.text
    assert "messages=1" in caplog.text
    assert "hrefs=1" in caplog.text
    assert "candidates=1" in caplog.text
    assert "unique=1" in caplog.text
    assert uri not in caplog.text


def test_empty_channel_file_logs_and_skips(spider, tmp_path, caplog):
    channel_file = tmp_path / "channels.csv"
    channel_file.write_text("")
    spider.channelsPath = str(channel_file)

    async def collect_requests():
        return [request async for request in spider.start()]

    with caplog.at_level(logging.WARNING, logger="myproject.spiders.telegram_crawler"):
        requests = asyncio.run(collect_requests())

    assert requests == []
    assert "No Telegram channels configured" in caplog.text


def test_pipeline_writes_new_protocols_to_protocol_and_mixed_files(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(
        pipeline_module,
        "__file__",
        str(tmp_path / "myproject" / "pipelines.py"),
    )
    pipeline = ProxyPipeline()
    items = [
        {"type": "hysteria", "config": "hysteria://test-node"},
        {"type": "tuic", "config": "tuic://test-node"},
        {"type": "juicity", "config": "juicity://test-node"},
    ]

    with caplog.at_level(logging.INFO, logger="myproject.pipelines"):
        pipeline.open_spider(None)
        for item in items:
            assert pipeline.process_item(item, None) is item
        pipeline.close_spider(None)

    for item in items:
        path = tmp_path / "results" / f"{item['type']}.txt"
        assert path.read_text(encoding="utf-8") == item["config"] + "\n"

    mixed = tmp_path / "results" / "mixed.txt"
    assert mixed.read_text(encoding="utf-8").splitlines() == [item["config"] for item in items]
    assert "pipeline_summary" in caplog.text
    assert "items=3" in caplog.text
    assert "output_bytes=" in caplog.text
