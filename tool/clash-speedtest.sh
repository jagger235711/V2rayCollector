#!/usr/bin/env bash
set -euo pipefail

# 从配置文件读取 clash-speedtest 参数并构造 argv，避免在 CI 或本地命令中硬编码测速参数。
# 用法: bash tool/clash-speedtest.sh <conf> <input.yaml> <output.yaml>
usage="用法: bash tool/clash-speedtest.sh <conf> <input.yaml> <output.yaml>"
conf_file="${1:?$usage}"
input_yaml="${2:?$usage}"
output_yaml="${3:?$usage}"

if [ ! -f "$conf_file" ]; then
  echo "::error::Missing clash-speedtest config: $conf_file"
  exit 1
fi

args=()
while IFS= read -r line || [ -n "$line" ]; do
  line="${line%$'\r'}"  # 兼容 CRLF 配置文件
  if [[ "$line" =~ ^[[:space:]]*(#|$) ]]; then
    continue
  fi
  if [[ "$line" != *=* ]]; then
    echo "::error::Invalid clash-speedtest config line (expected key=value): $line"
    exit 1
  fi
  key="${line%%=*}"
  value="${line#*=}"
  key="${key#"${key%%[![:space:]]*}"}"
  key="${key%"${key##*[![:space:]]}"}"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  if [[ ! "$key" =~ ^[a-zA-Z][a-zA-Z0-9-]*$ ]]; then
    echo "::error::Invalid clash-speedtest flag name: $key"
    exit 1
  fi
  # Go flag 包统一支持 -name=value（含 bool 的 -rename=false）；逐元素传参，不经 shell 分词或 eval
  args+=("-${key}=${value}")
done < "$conf_file"

exec clash-speedtest "${args[@]}" -c "$input_yaml" -output "$output_yaml"
