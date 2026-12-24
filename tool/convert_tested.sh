#!/usr/bin/env bash
set -euo pipefail

RESULTS_DIR="${RESULTS_DIR:?}"
SUBCONVERTER_PORT="${SUBCONVERTER_PORT:-25500}"
SUBCONVERTER_CONTAINER="${SUBCONVERTER_CONTAINER:-subconverter_container}"

tested_json="${RESULTS_DIR}/mixed_tested.json"
if [ ! -f "$tested_json" ]; then
  echo "::error::Missing speedtest result: $tested_json"
  exit 1
fi

convert() {
  local target="$1" output="$2"
  local url="http://localhost:${SUBCONVERTER_PORT}/sub?target=${target}&url=/subconverter/results/mixed_tested.json"
  echo "正在请求: $url"
  if ! curl -fsS -o "$output" "$url"; then
    echo "curl failed (target=$target): $(docker exec "$SUBCONVERTER_CONTAINER" ls -l /subconverter/results)"
    exit 1
  fi
  if [ ! -s "$output" ]; then
    echo "::error::Empty conversion output for target=$target: $output"
    exit 1
  fi
}

convert mixed "${RESULTS_DIR}/mixed_tested.txt"
convert clash "${RESULTS_DIR}/mixed_tested_clash.yaml"

if ! grep -Eq '^[[:space:]]*proxies:' "${RESULTS_DIR}/mixed_tested_clash.yaml"; then
  echo "::error::Clash conversion output is not a Clash config (missing 'proxies:' key)"
  exit 1
fi
