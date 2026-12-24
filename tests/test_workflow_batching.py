r"""Regression tests for the real subconverter batch stage (tool/subconverter_batch.sh).

mapfile 生成的是 0-based 数组；历史代码 `for ((i = 1; ...))` 从下标 1 开始切批，
导致 links[0]（subList.csv 第一条订阅）永远不进入任何批次，被静默丢弃。

这些测试用 stub 的 docker/curl 直接运行真实脚本，守护切批覆盖、批次大小、
并发上限与部分失败汇总，而不依赖 Collector.yml 的行格式。
"""

import os
import subprocess
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tool" / "subconverter_batch.sh"
MAX_PER_BATCH = 5
MAX_CONCURRENT = 5

DOCKER_STUB = """#!/usr/bin/env bash
exit 0
"""

CURL_STUB = r"""#!/usr/bin/env bash
if [[ "${1:-}" == "-s" ]]; then
  exit 0
fi
out=""
url=""
while (($#)); do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    http://*) url="$1"; shift ;;
    *) shift ;;
  esac
done
if [[ -n "${FAIL_URL_SUBSTR:-}" && "$url" == *"$FAIL_URL_SUBSTR"* ]]; then
  exit 22
fi
printf '%s\n' "$url" >> "$CURL_LOG"
slot="${CONCURRENCY_DIR}/$BASHPID"
mkdir "$slot"
active=$(find "$CONCURRENCY_DIR" -mindepth 1 -maxdepth 1 -type d | wc -l)
printf '%s\n' "$active" >> "$CONCURRENCY_LOG"
sleep 0.1
printf '%s\n' "$url" > "$out"
rmdir "$slot"
"""


def _run_batch_stage(tmp_path, links, fail_url_substr=None, line_ending="\n"):
    bin_dir = tmp_path / "bin"
    results_dir = tmp_path / "results"
    resource_dir = tmp_path / "resource"
    bin_dir.mkdir()
    results_dir.mkdir()
    resource_dir.mkdir()

    (bin_dir / "docker").write_text(DOCKER_STUB, encoding="utf-8")
    (bin_dir / "curl").write_text(CURL_STUB, encoding="utf-8")
    (bin_dir / "docker").chmod(0o755)
    (bin_dir / "curl").chmod(0o755)
    (resource_dir / "subList.csv").write_text(
        line_ending.join(links) + line_ending, encoding="utf-8"
    )

    curl_log = tmp_path / "curl.log"
    concurrency_dir = tmp_path / "concurrency"
    concurrency_dir.mkdir()
    concurrency_log = tmp_path / "concurrency.log"
    step_summary = tmp_path / "step_summary.md"
    github_env = tmp_path / "github_env"
    for path in (curl_log, concurrency_log, step_summary, github_env):
        path.touch()

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env['PATH']}",
            "RESULTS_DIR": str(results_dir),
            "RESOURCE_DIR": str(resource_dir),
            "CURL_LOG": str(curl_log),
            "CONCURRENCY_DIR": str(concurrency_dir),
            "CONCURRENCY_LOG": str(concurrency_log),
            "GITHUB_STEP_SUMMARY": str(step_summary),
            "GITHUB_ENV": str(github_env),
        }
    )
    if fail_url_substr is not None:
        env["FAIL_URL_SUBSTR"] = fail_url_substr

    result = subprocess.run(
        ["bash", str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    return result, results_dir / "mixed_base64.txt", curl_log, concurrency_log, step_summary, github_env


def _batches_from_result(result_file):
    batches = []
    for line in result_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        encoded = urllib.parse.parse_qs(urllib.parse.urlparse(line).query)["url"][0]
        batches.append(encoded.split("|"))
    return batches


def test_batch_stage_covers_every_link_with_size_and_concurrency_limits(tmp_path):
    links = [f"l{i}" for i in range(27)]

    result, result_file, curl_log, concurrency_log, _, _ = _run_batch_stage(tmp_path, links)

    assert result.returncode == 0, result.stderr
    batches = _batches_from_result(result_file)
    assert [len(batch) for batch in batches] == [MAX_PER_BATCH] * 5 + [2]
    assert [link for batch in batches for link in batch] == links

    active = [int(value) for value in concurrency_log.read_text(encoding="utf-8").split()]
    assert max(active) <= MAX_CONCURRENT
    assert max(active) >= MAX_CONCURRENT
    assert len(curl_log.read_text(encoding="utf-8").splitlines()) == len(batches)


def test_batch_stage_reports_partial_failure_without_dropping_other_batches(tmp_path):
    links = [f"l{i}" for i in range(12)]

    result, result_file, _, _, step_summary, github_env = _run_batch_stage(
        tmp_path, links, fail_url_substr="l7"
    )

    assert result.returncode == 0, result.stderr
    batches = _batches_from_result(result_file)
    assert [link for batch in batches for link in batch] == links[:5] + links[10:]
    assert "PARTIAL_BATCH_SUMMARY=1/3" in github_env.read_text(encoding="utf-8")
    assert "- 失败：1（批次 2）" in step_summary.read_text(encoding="utf-8")


def test_batch_stage_fails_when_all_batches_fail(tmp_path):
    result, _, _, _, _, _ = _run_batch_stage(
        tmp_path, ["l0", "l1"], fail_url_substr="l0"
    )

    assert result.returncode != 0
    assert "All 1 batches failed" in result.stdout


def test_batch_stage_strips_cr_from_crlf_resource_file(tmp_path):
    links = [f"l{i}" for i in range(7)]

    result, result_file, curl_log, _, _, _ = _run_batch_stage(
        tmp_path, links, line_ending="\r\n"
    )

    assert result.returncode == 0, result.stderr
    request_urls = curl_log.read_text(encoding="utf-8").splitlines()
    assert request_urls
    assert all("%0D" not in url and "%0d" not in url for url in request_urls)
    assert [link for batch in _batches_from_result(result_file) for link in batch] == links
