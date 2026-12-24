#!/usr/bin/env bash
set -e

CONTAINER_NAME="${SUBCONVERTER_CONTAINER:-subconverter_container}"
CONTAINER_PORT="${SUBCONVERTER_PORT:-25500}"
HOST_PORT="${SUBCONVERTER_PORT:-25500}"
IMAGE_NAME="asdlokj1qpi23/subconverter:latest"
RESULT_DIR="${RESULTS_DIR:?}"
RESOURCE_FILE="${RESOURCE_DIR:?}/subList.csv"
RESULT_FILE="${RESULT_DIR}/mixed_base64.txt"
MAX_PER_BATCH="${MAX_PER_BATCH:-5}"
MAX_CONCURRENT="${MAX_CONCURRENT:-5}"  # 并发处理的最大批次数

docker run --pull=never -d --name $CONTAINER_NAME --restart=always \
  -v "$RESULT_DIR:/subconverter/results" \
  -p ${HOST_PORT}:${CONTAINER_PORT} \
  $IMAGE_NAME

echo "等待 subconverter 启动..."
for i in {1..30}; do
  if curl -s http://localhost:${HOST_PORT} >/dev/null; then
    echo "✅ 服务已就绪"
    break
  fi
  sleep 1
  if [ $i -eq 30 ]; then
    echo "❌ 启动失败"
    exit 1
  fi
done

if [ ! -f "$RESOURCE_FILE" ]; then
  echo "❌ 资源文件不存在: $RESOURCE_FILE"
  exit 1
fi

echo "读取资源列表..."
mapfile -t links < "$RESOURCE_FILE"
links=("${links[@]%$'\r'}")  # 兼容 CRLF 输入，避免 %0D 进入订阅 URL
total=${#links[@]}
echo "" > "$RESULT_FILE"
TMP_BATCH_DIR=$(mktemp -d)
declare -A pid_to_batch
failed_batches=()

process_batch() {
  local index=$1
  shift
  local batch=("$@")
  local batch_url
  batch_url=$(IFS='|'; echo "${batch[*]}")
  local encoded_urls
  encoded_urls=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe="|"))' "$batch_url")
  local request_url="http://localhost:${HOST_PORT}/sub?target=mixed&url=$encoded_urls"
  local temp_file="${TMP_BATCH_DIR}/batch_${index}.txt"

  echo "🔧 批次 $index 请求: $request_url"

  # 重试机制 - 最多3次尝试
  local retry_count=0
  local max_retries=3
  local success=false

  while [ $retry_count -lt $max_retries ] && [ "$success" = false ]; do
    if curl --max-time 60 -fsSL "$request_url" -o "$temp_file" && [ -s "$temp_file" ]; then
      echo "✅ 批次 $index 完成 (尝试 $((retry_count+1)))"
      success=true
    else
      retry_count=$((retry_count+1))
      if [ $retry_count -lt $max_retries ]; then
        echo "⚠️ 批次 $index 请求失败 (尝试 $retry_count/$max_retries)，等待1秒后重试..."
        sleep 1
      else
        echo "❌ 批次 $index 请求失败 (尝试 $retry_count/$max_retries)"
        rm -f "$temp_file"
        return 1
      fi
    fi
  done
}

echo "=== 🚀 开始并发处理 ==="
wait_for_batches() {
  for pid in "${!pid_to_batch[@]}"; do
    if ! wait "$pid"; then
      failed_batches+=("${pid_to_batch[$pid]}")
    fi
    unset "pid_to_batch[$pid]"
  done
  job_count=0
}

job_count=0
batch_index=1
total_batches=0

for ((i = 0; i < total; i += MAX_PER_BATCH)); do
  batch=("${links[@]:i:MAX_PER_BATCH}")
  process_batch "$batch_index" "${batch[@]}" &
  pid_to_batch[$!]=$batch_index
  job_count=$((job_count + 1))
  batch_index=$((batch_index + 1))
  total_batches=$((total_batches + 1))

  if (( job_count >= MAX_CONCURRENT )); then
    wait_for_batches
  fi
done

wait_for_batches  # 等待所有剩余后台任务完成

ok_batches=$((total_batches - ${#failed_batches[@]}))
echo "📊 批次结果: 成功 $ok_batches / $total_batches，失败 ${#failed_batches[@]}"
if (( ${#failed_batches[@]} == total_batches )); then
  echo "::error::All $total_batches batches failed; no results to commit"
  rm -rf "$TMP_BATCH_DIR"
  exit 1
fi
if (( ${#failed_batches[@]} > 0 )); then
  failed_list=$(printf '%s\n' "${failed_batches[@]}" | sort -n | paste -sd, -)
  echo "::warning::${#failed_batches[@]}/$total_batches batches failed: $failed_list"
  {
    echo "### Subconverter 批次结果"
    echo "- 成功：$ok_batches / $total_batches"
    echo "- 失败：${#failed_batches[@]}（批次 $failed_list）"
  } >> "$GITHUB_STEP_SUMMARY"
  echo "PARTIAL_BATCH_SUMMARY=${#failed_batches[@]}/${total_batches}" >> "$GITHUB_ENV"
fi

echo "🧩 合并所有批次结果"
sort -V "${TMP_BATCH_DIR}"/batch_*.txt >> "$RESULT_FILE"
rm -rf "$TMP_BATCH_DIR"

echo "🎉 所有处理完成，结果文件: $RESULT_FILE"
