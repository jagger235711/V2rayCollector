"""Regression tests for post-speedtest conversion (tool/convert_tested.sh).

Runs the real script with stub curl/docker to verify both subscription formats are
produced and that HTTP errors, empty files, and non-Clash YAML fail the step.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tool" / "convert_tested.sh"

DOCKER_STUB = """#!/usr/bin/env bash
echo "container results listing"
"""

CURL_STUB = r"""#!/usr/bin/env bash
set -e
output=""
url=""
strict=0
for arg in "$@"; do
  case "$arg" in
    -f*|--fail) strict=1 ;;
  esac
done
while (($#)); do
  case "$1" in
    -o) output="$2"; shift 2 ;;
    http://*) url="$1"; shift ;;
    *) shift ;;
  esac
done
echo "$url" >> "$CURL_LOG"
target="${url#*target=}"
target="${target%%&*}"
if [ "$target" = "${FAIL_TARGET:-}" ]; then
  if (( strict )); then
    echo "curl: (22) The requested URL returned error: 500" >&2
    exit 22
  fi
  printf '%s\n' 'error: conversion failed' > "$output"
  exit 0
fi
if [ "$target" = clash ] && [ "${CLASH_BODY+x}" ]; then
  printf '%s' "$CLASH_BODY" > "$output"
elif [ "$target" = mixed ]; then
  printf '%s\n' 'generic-subscription-content' > "$output"
else
  printf '%s\n' 'proxies: []' > "$output"
fi
"""


def _run(
    tmp_path: Path,
    *,
    fail_target: str | None = None,
    clash_body: str | None = None,
    tested_json: bool = True,
) -> tuple[subprocess.CompletedProcess[str], Path, Path]:
    bin_dir = tmp_path / "bin"
    results_dir = tmp_path / "results"
    bin_dir.mkdir()
    results_dir.mkdir()
    if tested_json:
        (results_dir / "mixed_tested.json").write_text("{}\n", encoding="utf-8")

    curl_log = tmp_path / "curl.log"
    for name, content in (("docker", DOCKER_STUB), ("curl", CURL_STUB)):
        path = bin_dir / name
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)

    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bin_dir}:{env['PATH']}",
            "RESULTS_DIR": str(results_dir),
            "SUBCONVERTER_PORT": "25500",
            "SUBCONVERTER_CONTAINER": "subconverter_container",
            "CURL_LOG": str(curl_log),
        }
    )
    if fail_target is not None:
        env["FAIL_TARGET"] = fail_target
    if clash_body is not None:
        env["CLASH_BODY"] = clash_body

    result = subprocess.run(
        ["bash", str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    return result, results_dir, curl_log


def test_convert_produces_generic_and_clash_outputs(tmp_path):
    result, results_dir, curl_log = _run(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (results_dir / "mixed_tested.txt").read_text(encoding="utf-8").strip() == "generic-subscription-content"
    assert (results_dir / "mixed_tested_clash.yaml").read_text(encoding="utf-8").strip() == "proxies: []"
    urls = curl_log.read_text(encoding="utf-8").splitlines()
    assert urls == [
        "http://localhost:25500/sub?target=mixed&url=/subconverter/results/mixed_tested.json",
        "http://localhost:25500/sub?target=clash&url=/subconverter/results/mixed_tested.json",
    ]


def test_convert_fails_when_curl_rejects_clash_request(tmp_path):
    result, _, _ = _run(tmp_path, fail_target="clash")

    assert result.returncode != 0
    assert "curl failed (target=clash)" in result.stdout
    assert "container results listing" in result.stdout


def test_convert_rejects_empty_clash_output(tmp_path):
    result, _, _ = _run(tmp_path, clash_body="")

    assert result.returncode != 0
    assert "Empty conversion output for target=clash" in result.stdout


def test_convert_rejects_non_clash_yaml(tmp_path):
    result, _, _ = _run(tmp_path, clash_body="port: 7890\nmode: rule\n")

    assert result.returncode != 0
    assert "missing 'proxies:' key" in result.stdout


def test_convert_requires_speedtest_json(tmp_path):
    result, _, curl_log = _run(tmp_path, tested_json=False)

    assert result.returncode != 0
    assert "Missing speedtest result" in result.stdout
    assert not curl_log.exists()
