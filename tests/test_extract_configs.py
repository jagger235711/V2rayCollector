r"""vless / hy2 抽取规则的回归测试（P0-2）。

对应历史缺陷（修复前全部失败）：
1. vless 正则以 (?=[\s<>#]) 强制结尾，行尾或后接其他分隔符时整条不匹配；
2. (?:(?!=reality)[^\s<>#])+ 是逐字符断言，任何含 =reality 的 vless 被静默丢弃；
3. 协议表缺少 hy2:// 写法，该类节点全部丢失。
"""

import asyncio
import logging
import urllib.parse

import pytest
from scrapy.http import HtmlResponse, Request

import myproject.pipelines as pipeline_module
from myproject.pipelines import ProxyPipeline
from myproject.protocols import PROTOCOLS
from myproject.spiders.telegram_crawler import TelegramCrawlerSpider, _find_protocol_starts

VLESS_REALITY = (
    "vless://11111111-2222-3333-4444-555555555555@example.com:443"
    "?security=reality&sni=example.com&type=tcp&flow=xtls-rprx-vision#node-1"
)
VLESS_PLAIN = (
    "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:8443"
    "?security=tls&sni=example.com&type=ws&path=%2Fws#node-2"
)


@pytest.fixture(autouse=True)
def isolate_raw_text_path(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_RAW_TEXT_PATH", str(tmp_path / "raw.jsonl"))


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


def test_scheme_attached_to_ascii_word_is_extracted(spider):
    uri = "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:8443?type=ws"
    configs = spider.extract_configs("x" + uri)

    assert [config["config"] for config in configs] == [uri]


def test_scheme_start_adjacent_to_chinese_text_is_extracted(spider):
    uri = "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:8443?type=ws"

    assert spider.extract_configs("节点" + uri) == [{"type": "vless", "config": uri}]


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
def test_hysteria2_hash_truncated_candidate_keeps_parentheses_variants(spider):
    uri = "hysteria2://auth@example.com:443/?sni=example.com&tag=a(b)#display-name"

    configs = spider.extract_configs(uri)

    assert [config["config"] for config in configs] == [
        "hysteria2://auth@example.com:443/?sni=example.com&tag=a(b)",
        "hysteria2://auth@example.com:443/?sni=example.com&tag=a(b",
    ]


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


def test_hash_truncated_candidate_goes_through_terminal_cleanup(spider):
    base = "hysteria2://auth@example.com:443/?sni=example.com"

    configs = spider.extract_configs(base + ",#display-name")

    assert [config["config"] for config in configs] == [base + ",", base]


def test_hash_truncated_candidate_drops_cjk_tail_text(spider):
    base = "hysteria2://auth@example.com:443/?sni=example.com"

    configs = spider.extract_configs(base + "，这个稳#备用")

    assert [config["config"] for config in configs] == [base + "，", base]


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


def test_scheme_start_scan_skips_shorter_scheme_inside_longer_one():
    text = "vless://a vmess://b ss://c"

    starts = _find_protocol_starts(text)

    assert [match.group("scheme").lower() for match in starts] == ["vless", "vmess", "ss"]

    attached = _find_protocol_starts("notvless://a not-vmess://b")

    assert [match.group("scheme").lower() for match in attached] == ["vless", "vmess"]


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


def test_vmess_without_payload_is_not_emitted(spider):
    assert spider.extract_configs("vmess://?note") == []


def test_vmess_userinfo_uri_is_preserved(spider):
    uri = (
        "vmess://5c040f1d-45db-43bd-8d46-e4950e433735@62.93.166.174:1270"
        "?encryption=auto&security=tls&sni=xmfhlpy"
    )

    assert [config["config"] for config in spider.extract_configs(uri + "#备注")] == [uri]


def test_socks_and_anytls_extracted_with_attached_prefix(spider):
    text = (
        "configv2rayngsocks://user@example.com:1080\n"
        "Luxembourganytls://11111111-2222-3333-4444-555555555555@example.com:443?alpn=h2"
    )

    configs = spider.extract_configs(text)

    assert [config["type"] for config in configs] == ["socks", "anytls"]
    assert configs[0]["config"].startswith("socks://")
    assert configs[1]["config"].startswith("anytls://")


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

    with caplog.at_level(logging.DEBUG, logger="telegram_crawler"):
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
    spider.channels_path = str(channel_file)

    async def collect_requests():
        return [request async for request in spider.start()]

    with caplog.at_level(logging.WARNING, logger="myproject.spiders.telegram_crawler"):
        requests = asyncio.run(collect_requests())

    assert requests == []
    assert "No Telegram channels configured" in caplog.text


def test_pipeline_writes_new_protocols_to_protocol_and_mixed_files(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(pipeline_module, "RESULTS_DIR", tmp_path / "results")
    pipeline = ProxyPipeline()
    items = [
        {"type": "hysteria", "config": "hysteria://test-node"},
        {"type": "tuic", "config": "tuic://test-node"},
        {"type": "juicity", "config": "juicity://test-node"},
        {"type": "socks", "config": "socks://test-node"},
        {"type": "anytls", "config": "anytls://test-node"},
    ]

    with caplog.at_level(logging.INFO, logger="myproject.pipelines"):
        pipeline.open_spider(None)
        for item in items:
            assert pipeline.process_item(item, None) is item
        pipeline.close_spider(None)

    for item in items:
        path = tmp_path / "results" / f"{item['type']}.txt"
        assert path.read_text(encoding="utf-8") == item["config"] + "\n"

    # singtools rejects juicity/socks/anytls during content-type detection;
    # they are retained in their own files but must not pollute mixed.txt.
    mixed = tmp_path / "results" / "mixed.txt"
    assert mixed.read_text(encoding="utf-8").splitlines() == [
        "hysteria://test-node",
        "tuic://test-node",
    ]
    assert "pipeline_summary" in caplog.text
    assert "items=5" in caplog.text
    assert "output_bytes=" in caplog.text


def test_extracted_socks_and_anytls_stay_out_of_mixed_txt(spider, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_module, "RESULTS_DIR", tmp_path / "results")
    text = (
        "configv2rayngsocks://user@example.com:1080\n"
        "Luxembourganytls://11111111-2222-3333-4444-555555555555@example.com:443?alpn=h2\n"
        "trojan://password123@example.com:443?sni=example.com\n"
    )
    configs = spider.extract_configs(text)
    assert [config["type"] for config in configs] == ["socks", "anytls", "trojan"]

    pipeline = ProxyPipeline()
    pipeline.open_spider(None)
    try:
        for config in configs:
            pipeline.process_item(config, None)
    finally:
        pipeline.close_spider(None)

    results = tmp_path / "results"
    assert (results / "socks.txt").read_text(encoding="utf-8").startswith("socks://")
    assert (results / "anytls.txt").read_text(encoding="utf-8").startswith("anytls://")
    assert (results / "mixed.txt").read_text(encoding="utf-8") == (
        "trojan://password123@example.com:443?sni=example.com\n"
    )


VMESS_BASE64 = "vmess://eyJ2IjoiMiIsImFkZCI6ImV4YW1wbGUuY29tIn0"


def _assert_named_uri(uri, expected_scheme, expected_name):
    assert uri.count("#") == 1
    parsed = urllib.parse.urlsplit(uri)
    assert parsed.scheme == expected_scheme
    assert parsed.netloc
    assert urllib.parse.unquote(parsed.fragment) == expected_name
    assert urllib.parse.quote(urllib.parse.unquote(parsed.fragment), safe="") == parsed.fragment


def test_add_config_name_appends_encoded_fragment_to_vmess_base64():
    named_spider = TelegramCrawlerSpider(config_names="My Node #1 & 100%")
    named = named_spider.add_config_name(VMESS_BASE64, "vmess")

    assert named.startswith(VMESS_BASE64 + "#")
    _assert_named_uri(named, "vmess", "My Node #1 & 100% - 1")


def test_add_config_name_replaces_existing_fragment_on_vless_with_query():
    named_spider = TelegramCrawlerSpider(config_names="节点 名称/#")
    named = named_spider.add_config_name(VLESS_REALITY, "vless")

    assert named.count("#") == 1
    assert "#node-1" not in named
    _assert_named_uri(named, "vless", "节点 名称/# - 1")
    assert urllib.parse.parse_qs(urllib.parse.urlsplit(named).query)["security"] == ["reality"]


def test_add_config_name_increments_counter_per_protocol():
    named_spider = TelegramCrawlerSpider(config_names="tag")
    assert set(named_spider.config_ids) == set(PROTOCOLS)

    first = named_spider.add_config_name(VLESS_PLAIN, "vless")
    second = named_spider.add_config_name(VLESS_PLAIN, "vless")
    other = named_spider.add_config_name(VMESS_BASE64, "vmess")

    _assert_named_uri(first, "vless", "tag - 1")
    _assert_named_uri(second, "vless", "tag - 2")
    _assert_named_uri(other, "vmess", "tag - 1")


def test_parse_with_config_names_emits_encoded_fragment():
    html = (
        '<div class="tgme_widget_message_text">'
        f'<a href="{VLESS_REALITY.replace("&", "&amp;")}">node</a>'
        '</div>'
    )
    request = Request("https://t.me/s/example/1")
    response = HtmlResponse(request.url, body=html, encoding="utf-8", request=request)
    named_spider = TelegramCrawlerSpider(config_names="公共 节点 #1")

    items = list(named_spider.parse(response))

    assert len(items) == 1
    _assert_named_uri(items[0]["config"], "vless", "公共 节点 #1 - 1")
