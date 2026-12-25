# 🚀 V2rayCollector - 智能节点爬取与测速工具

<div align="center">

![GitHub Workflow Status](https://img.shields.io/github/actions/workflow/status/jagger235711/V2rayCollector/Collector.yml)
![GitHub License](https://img.shields.io/github/license/jagger235711/V2rayCollector)
![Python Version](https://img.shields.io/badge/python-3.10%2B-blue)
![Stars](https://img.shields.io/github/stars/jagger235711/V2rayCollector)

一个全自动化的Telegram频道节点爬虫 + 订阅链接收集 + 节点去重 + 速度测试 + 订阅转换工具

[English](./README.en.md) | 简体中文

</div>

---

## 📋 项目简介

**V2rayCollector** 是一个强大的、全自动化的节点收集和管理工具，集成了爬虫、去重、测速和格式转换等功能。它能够：

- 🕷️ **自动爬取** Telegram频道中的V2ray节点配置
- 🔗 **汇总处理** 来自多个订阅链接的节点
- 🧹 **智能去重** 支持并发检测，排除无效和慢速链接
- ⚡ **高效测速** 使用 clash-speedtest 进行批量节点速度测试（基于 Clash YAML 配置）
- 🔄 **格式转换** 基于subconverter支持多种订阅格式
- ⏰ **自动更新** 通过GitHub Actions每天定时运行
- 📊 **结果分类** 按协议类型分类输出结果

### ✅ 支持的协议类型

归一化协议清单定义于 `myproject/protocols.py`（`hy2` 是 `hysteria2` 的别名）：

| 协议 | 说明 |
|------|------|
| **vmess** | 支持AEAD加密 |
| **vless** | 支持Reality等高级功能 |
| **ss** | Shadowsocks |
| **trojan** | TLS 1.3 & 完整加密 |
| **hysteria2** | 基于QUIC的新一代协议（`hy2` 别名） |
| **hysteria** | Hysteria 1 |
| **tuic** | 基于QUIC的代理协议 |
| **juicity** | 基于QUIC的代理协议 |
| **socks** | SOCKS 代理 |
| **anytls** | AnyTLS |

各协议分别写入同名 `.txt` 文件；`mixed.txt` 排除 clash-speedtest 不兼容的 `socks`、`anytls`、`juicity`。

---

## 🏗️ 项目架构

```
输入来源
├─ Telegram频道 (channels.csv)
└─ 订阅链接 (subList.csv)
    │
    ▼
[1] URL有效性检测 (deduplicate.py)
    - 并发检测 (10个线程)
    - 超时检测 (5秒)
    - 慢速检测 (>1秒)
    │
    ▼
[2] Telegram爬虫 (Scrapy + telegram_crawler.py)
    - 正则提取配置
    - 自动去重
    - 协议分类 (10种归一化协议，见 myproject/protocols.py)
    │
    ▼
[3] 订阅处理 (subconverter Docker)
    - 批量处理订阅链接
    - 并发请求 (5个并发)
    - 重试机制 (3次重试)
    - Base64编码
    │
    ▼
[4] 合并与去重
    - 混合所有来源节点
    - 清理空行和格式
    │
    ▼
[5] 转换与测速 (subconverter + clash-speedtest)
    - 先由 subconverter 将 mixed.txt 转换为 Clash YAML (mixed.yaml, target=clash)
    - 并发测速 (clash-speedtest 只接收本地 mixed.yaml，不做节点转换/重命名；CI 运行时拉取最新 Release；软件参数由 tool/clash-speedtest.conf 注入：parallel=32 并行测试节点，concurrent=2 单节点下载连接并发，max-latency=100ms 延迟阈值，min-download-speed=0 禁用速度阈值，自动跳过无效/重复节点)
    - 输出 Clash YAML 结果 (mixed_tested.yaml)
    - 再经 subconverter 转换为最终订阅
    │
    ▼
输出结果 (results/)
├─ mixed.txt                 # 原始混合节点
├─ mixed_base64.txt          # subconverter 批次结果
├─ mixed.yaml                # 测速输入（Clash YAML）
├─ mixed_tested.yaml         # 测速输出（Clash YAML）
├─ mixed_tested.txt          # 测速后节点（通用格式）
├─ mixed_tested_clash.yaml   # 测速后节点（Clash 订阅格式）
├─ telegram_raw_text.jsonl   # 爬取的频道原始文本
├─ vmess.txt/vless.txt/...   # 按协议分类
备份文件 (*.bak) 位于 resource/
```

---

## 📦 项目结构

```
V2rayCollector/
├── .github/
│   └── workflows/
│       └── Collector.yml              # ⭐ GitHub Actions自动化工作流
│
├── myproject/                         # Scrapy爬虫项目
│   ├── spiders/
│   │   └── telegram_crawler.py        # Telegram频道爬虫核心
│   ├── items.py                       # 数据模型定义
│   ├── pipelines.py                   # 数据处理管道
│   ├── protocols.py                   # 协议注册表
│   └── settings.py                    # 爬虫配置
│
├── resource/                          # 配置资源文件
│   ├── channels.csv                   # Telegram频道列表
│   ├── subList.csv                    # 订阅链接列表
│   └── *.bak                          # 去重前备份文件
│
├── results/                           # 输出结果目录
│   ├── mixed.txt                      # 混合节点列表
│   ├── mixed_base64.txt               # subconverter 批次结果
│   ├── mixed.yaml                     # 测速输入（Clash YAML）
│   ├── mixed_tested.yaml              # 测速输出（Clash YAML）
│   ├── mixed_tested.txt               # 测速后节点（通用格式）
│   ├── mixed_tested_clash.yaml        # 测速后节点（Clash 订阅格式）
│   ├── telegram_raw_text.jsonl        # 频道原始文本
│   └── vmess.txt / vless.txt / ...    # 按协议分类
│
├── tool/                              # 辅助脚本（不附带测速二进制）
│   ├── subconverter_batch.sh          # subconverter 批量处理脚本（TARGET=mixed|clash）
│   ├── convert_tested.sh              # 测速结果订阅转换脚本
│   ├── clash-speedtest.conf           # clash-speedtest 软件配置参数（CI 与本地共用）
│   ├── clash-speedtest.sh             # 读取上述配置并调用 clash-speedtest
│   └── (subconverter运行在Docker中，clash-speedtest在CI运行时获取)
│
├── deduplicate.py                     # 🔑 URL去重工具
├── pyproject.toml                     # 项目配置
├── requirements.txt                   # Python依赖
├── scrapy.cfg                         # Scrapy配置
└── README.md                          # 项目文档
```

---

## 🚀 快速开始

### 环境要求

- **Python** 3.10+
- **Docker** (用于subconverter)
- **clash-speedtest** (本地运行时从 [faceair/clash-speedtest](https://github.com/faceair/clash-speedtest) 的 Release 下载；CI 自动获取)
- **Git** (可选，用于版本控制)

### 安装步骤

#### 1️⃣ 克隆仓库
```bash
git clone https://github.com/jagger235711/V2rayCollector.git
cd V2rayCollector
```

#### 2️⃣ 安装依赖
使用 pip：
```bash
pip install -r requirements.txt
```

或使用 uv (更快)：
```bash
uv pip install -r requirements.txt
```

#### 3️⃣ 配置输入资源

编辑 `resource/channels.csv`，添加Telegram频道：
```csv
https://t.me/s/channel_name
https://t.me/another_channel
```

编辑 `resource/subList.csv`，添加订阅链接：
```csv
https://example.com/subscribe/user123
https://another.example.com/sub/abc
```

---

## 📖 使用方法

### 方式 1️⃣：本地运行

#### 步骤 1: 去重输入列表
```bash
python deduplicate.py resource/channels.csv resource/channels.csv
python deduplicate.py resource/subList.csv resource/subList.csv
```

#### 步骤 2: 运行Telegram爬虫
```bash
scrapy crawl telegram_crawler
```

#### 步骤 3: 启动subconverter容器
```bash
docker run -d --name subconverter \
  -v $(pwd)/results:/subconverter/results \
  -p 25500:25500 \
  asdlokj1qpi23/subconverter:latest
```

#### 步骤 4: 处理订阅链接
```bash
# 批量请求subconverter API处理订阅链接
# (详见 tool/subconverter_batch.sh)
```

#### 步骤 5: 转换为 Clash YAML 并执行测速
```bash
# 先由并发 subconverter (TARGET=clash) 将 results/mixed.txt 批量转换为本地 Clash YAML
export RESULTS_DIR="$(pwd)/results"
export SUBCONVERTER_CONTAINER=subconverter
export SUBCONVERTER_PORT=25500
export MAX_PER_BATCH=100
export INPUT_FILE="$RESULTS_DIR/mixed.txt"
export TARGET=clash
export OUTPUT_FILE="$RESULTS_DIR/mixed.yaml"
bash tool/subconverter_batch.sh
# 从 https://github.com/faceair/clash-speedtest/releases 下载对应平台的最新二进制并放入 PATH
# clash-speedtest 只读取本地 mixed.yaml 做测速/过滤，不做节点转换或重命名；
# 软件参数统一从 tool/clash-speedtest.conf 注入（与 CI 共用同一份配置）
bash tool/clash-speedtest.sh tool/clash-speedtest.conf "$RESULTS_DIR/mixed.yaml" "$RESULTS_DIR/mixed_tested.yaml"
# 再通过 tool/convert_tested.sh 调用 subconverter 生成
# results/mixed_tested.txt (mixed) 和 results/mixed_tested_clash.yaml (Clash)
```

#### 旧 singtools 配置 → clash-speedtest v1.9.0 参数对照

以下参数统一定义在 `tool/clash-speedtest.conf`（键名为去掉前导 `-` 的上游 flag 名），由 `tool/clash-speedtest.sh` 注入；`-c` / `-output` 由调用方按实际路径传入：

| 旧 `config.json` / CLI | clash-speedtest v1.9.0（`tool/clash-speedtest.conf`） | 说明 |
|---|---|---|
| `pingUrl: https://www.gstatic.com/generate_204` | 合并到 `server-url` 的 HEAD 探测 | `generate_204` 无下载体，不能作为下载源 |
| `downloadUrl: https://download.microsoft.com/.../officedeploymenttool_18129-20030.exe` | `server-url=https://download.microsoft.com/.../officedeploymenttool_18129-20030.exe` | 带 path → 直链模式，HEAD 延迟 + `Range` GET 下载 |
| `speedtestMode: "all"` | `speed-mode=download` | 仅配置下载 URL，测延迟 + 下载，不测上传 |
| `filter: "all"` | `max-latency=100ms` / `min-download-speed=0` | 仅禁用速度阈值；延迟 >100ms 或 100% 丢包的节点在下载前剔除（不再完全等价于 `filter=all`） |
| `concurrency: 32` | `parallel=32` | 节点级并行（实测旧版 `concurrency` 为节点级）；`concurrent=2` 为 v1.9.0 新增的单节点下载连接并发，旧版无对应 |
| `timeout: 10` | `timeout=5s` | 单连接下载超时；延迟探测超时由 `max-latency` 决定（上限 3s） |
| `-f ""`（无协议过滤） | `f=.+` | 节点名正则，默认匹配全部 |
| `-o mixed_tested.json` | `-output mixed_tested.yaml` | 输出改为 Clash YAML |
| `removeDup: true` / `sortMethod: "speed"` | 内置去重 / 按下载速度降序 | 自动跳过无效/重复节点并排序 |
| `retryAttempts: 2` / `retryDelay: 5` | 无对应 | v1.9.0 无重试与重试间隔参数 |
| `downloadTimeout` / `downloadRetries` / `downloadBufferSize` | 无对应 | 旧 camelCase 键，singtools 0.2.0 实际忽略 |
| `bufferSize: 65536` / `detect: false` / `remoteIP: false` | 无对应 | 无缓冲区、探测与远端 IP 开关 |
| `-e fatal`（日志级别） | 无对应 | v1.9.0 无日志级别选项；无效/重复节点仅 warning 输出，不中断 |

注：`concurrent` 为 v1.9.0 新增的单节点下载/上传并发连接参数，旧 singtools 无对应；50MB 下载按 `concurrent` 分片，下不完也按实际字节数/耗时出速度。

### 方式 2️⃣：GitHub Actions自动运行 (推荐)

项目已配置GitHub Actions工作流，自动执行以上所有步骤：

- **触发方式**：
  - ⏰ 每天 **06:00** 和 **18:00** (北京时间 UTC+8)
  - 🎯 或手动触发 workflow_dispatch

- **工作流执行内容**：
  1. 删除过期的Release和Workflows
  2. 清理旧结果目录
  3. 安装Python依赖 (使用pip缓存)
  4. 去重频道列表和订阅链接
  5. 运行Telegram爬虫
  6. 启动subconverter容器并批量处理订阅
  7. Base64解码转换，并通过 subconverter (`target=clash`) 生成 `mixed.yaml`
  8. 缓存并从上游拉取最新 clash-speedtest Release，仅对本地 `mixed.yaml` 测速/过滤，生成 `mixed_tested.yaml`
  9. 通过 `tool/convert_tested.sh` 生成最终订阅 (`mixed_tested.txt` / `mixed_tested_clash.yaml`)
  10. 提交结果到仓库

---

## 📝 配置文件说明

### resource/channels.csv

Telegram频道配置文件，支持两种URL格式：

```csv
URL
https://t.me/s/channel_name
https://t.me/channel_name
```

每行一个频道URL。爬虫会自动转换为Web版本 (https://t.me/s/...) 用于爬取。

### resource/subList.csv

订阅链接配置文件，包含第三方订阅源：

```csv
URL
https://example.com/subscribe/user123
https://raw.githubusercontent.com/user/repo/main/subscribe
```

每行一个订阅链接。支持base64编码的订阅。

### tool/clash-speedtest.conf

clash-speedtest 的软件配置参数，CI 与本地运行共用。每行 `<上游 flag 名>=<值>`，空行与 `#` 注释会被忽略；值无需引号，由 `tool/clash-speedtest.sh` 逐元素构造 argv（不经过 shell 分词或 `eval`）。`-c` / `-output` 的路径由调用方传入。上游 v1.9.0 不支持独立的软件配置文件，也没有环境变量等价项，因此采用此配置文件 + 加载脚本的方式注入。

---

## 📤 输出结果说明

运行完成后，`results/` 目录下会生成以下文件：

### 核心输出文件

| 文件 | 说明 | 格式 |
|------|------|------|
| `mixed.txt` | 去重后的所有节点 | 纯文本，每行一个节点 |
| `mixed.yaml` | 测速输入，由 `mixed.txt` 经 subconverter (`target=clash`) 转换 | Clash YAML |
| `mixed_tested.yaml` | clash-speedtest 测速输出 | Clash YAML |
| `mixed_tested.txt` | 测速通过的节点（mixed 格式） | 纯文本 |
| `mixed_tested_clash.yaml` | 测速通过的节点（Clash 订阅格式） | Clash YAML |

### 协议分类文件

| 文件 | 说明 |
|------|------|
| `vmess.txt` / `vless.txt` / `ss.txt` / `trojan.txt` | 对应协议节点 |
| `hysteria2.txt` / `hysteria.txt` / `tuic.txt` / `juicity.txt` | 对应协议节点 |
| `socks.txt` / `anytls.txt` | 对应协议节点（不进入 `mixed.txt`） |
| `mixed.txt` | 除 `socks`、`anytls`、`juicity` 外的所有节点 |
| `telegram_raw_text.jsonl` | 爬取的频道原始文本 |

### 备份文件

- `resource/*.bak` - 去重前的备份文件，用于恢复

---

## 🔧 核心模块详解

### 1. `deduplicate.py` - URL有效性检测

**功能**：并发检测URL可用性，排除无效和慢速链接

**特点**：
- 🧵 并发处理 (10个线程)
- ⏱️ 5秒超时检测
- 🐌 慢速检测 (>1秒视为慢)
- 💾 自动备份 (.bak文件)
- 🔄 失败恢复机制

**使用**：
```bash
python deduplicate.py <input_file> <output_file>
```

**示例**：
```bash
python deduplicate.py resource/subList.csv resource/subList.csv
```

### 2. `telegram_crawler.py` - Telegram爬虫

**功能**：从Telegram公开频道爬取V2ray节点配置

**工作流程**：
1. 读取 `resource/channels.csv` 中的频道列表
2. 转换为Telegram Web版本URL
3. 解析HTML，提取消息中的节点配置
4. 使用正则表达式匹配各协议节点
5. 自动去重和分类

**协议注册表**：`myproject/protocols.py` 中的 `PROTOCOLS`、`ALIASES`（`hy2` → `hysteria2`）和 `MIXED_EXCLUDED_PROTOCOLS` 统一驱动协议前缀匹配与输出文件。

**配置**：
```python
CONCURRENT_REQUESTS = 16      # 并发请求数
DOWNLOAD_DELAY = 1           # 下载延迟
AUTOTHROTTLE_ENABLED = True  # 自动限速
```

### 3. `pipelines.py` - 数据处理管道

**功能**：将爬取的节点按协议类型分类保存

**处理流程**：
1. 创建 `results/` 目录
2. 为每种协议创建对应文件 (vmess.txt, vless.txt等)
3. 同时写入 `mixed.txt` (排除 `MIXED_EXCLUDED_PROTOCOLS` 中的协议)
4. 自动关闭文件流

**输出格式**：
```
vmess://ey[...]Qxd==
vless://uuid@domain.com:443?...
trojan://password@domain.com:443?...
```

### 4. GitHub Actions工作流

**配置文件**：`.github/workflows/Collector.yml`

**关键步骤**：

```yaml
- name: Deduplicate URLs
  # 并发检测URL有效性
  python deduplicate.py resource/subList.csv

- name: Run Scrapy spider
  # 爬取Telegram频道
  scrapy crawl telegram_crawler

- name: Start subconverter and process URLs
  # 批量处理订阅链接 (5个并发，支持重试)
  docker run subconverter:latest

- name: Speedtest
  # 缓存二进制，并在运行时解析、拉取 faceair/clash-speedtest 最新 Release
  # 软件参数由 tool/clash-speedtest.conf 注入，输入/输出路径由调用方传入
  bash tool/clash-speedtest.sh tool/clash-speedtest.conf mixed.yaml mixed_tested.yaml

- name: Commit Changes
  # 提交结果到仓库
  git commit -m "✔️ $(date) Collected"
```

**并发处理细节**：
- 每批最多5个链接
- 最多同时处理5个批次
- 单个请求最多重试3次
- 超时时间: 5秒

---

## 📊 监控与日志

### 日志级别配置

在 `myproject/settings.py` 中配置：

```python
LOG_LEVEL = 'WARNING'          # 全局日志级别
SPIDER_MODULES = ["myproject.spiders"]
```

在 `telegram_crawler.py` 中配置：

```python
custom_settings = {
    'LOG_LEVEL': 'ERROR',
    'RETRY_TIMES': 3,
    'DOWNLOAD_TIMEOUT': 30,
}
```

### 常见日志信息

```
✅ URL is reachable (took 0.23s)          # URL有效
❌ URL returned 404                        # 无效URL
⚠️ URL is slow (took 1.5s)                # 慢速检测
🔧 批次 1 请求: http://localhost:25500... # 批处理
✅ 批次 1 完成 (尝试 1)                    # 批处理成功
```

---

## 🐛 常见问题 (FAQ)

### Q1: 爬虫无法访问Telegram频道？

**解决方案**：
- 确保频道是 **公开频道** (public channel)
- 检查频道URL格式是否正确
- Telegram可能有区域限制，请配置代理

### Q2: subconverter容器启动失败？

**解决方案**：
```bash
# 检查Docker是否运行
docker ps

# 查看容器日志
docker logs subconverter_container

# 手动清理并重启
docker stop subconverter_container
docker rm subconverter_container
docker pull asdlokj1qpi23/subconverter:latest
```

### Q3: 测速时没有生成结果？

**解决方案**：
- 检查 `mixed.txt` 是否为空，以及 `mixed.yaml` 是否由 subconverter (`target=clash`) 正确生成
- 确认已下载 `clash-speedtest` 二进制并具有执行权限: `chmod +x clash-speedtest`
- 检查测速参数（`-server-url`、`-timeout`、`-concurrent`、`-parallel`、`-max-latency`）是否合适；`-max-latency 100ms` 同时作为 HEAD 探测超时，过严会大幅减少存活节点
- 无法访问 GitHub Releases 时，CI 会拉取上游最新 Release 失败；请检查网络并查看 Actions 下载日志

### Q4: GitHub Actions执行失败？

**解决方案**：
- 查看 Actions 日志找到具体错误
- 确保 secrets 配置正确 (GITHUB_TOKEN)
- 检查 resource/ 目录下的文件格式
- 确保仓库有写权限

### Q5: 如何加快爬虫速度？

**解决方案**：
在 `myproject/settings.py` 中修改：
```python
CONCURRENT_REQUESTS = 32        # 提高并发数
DOWNLOAD_DELAY = 0.5            # 降低延迟
AUTOTHROTTLE_TARGET_CONCURRENCY = 8  # 提高目标并发
```

### Q6: 测速工具二进制从哪里获取？需要手动更新吗？

**解决方案**：
- 仓库不提交测速二进制。CI 会缓存 clash-speedtest，并在每次工作流运行时解析、拉取 [faceair/clash-speedtest](https://github.com/faceair/clash-speedtest) 的最新 Release；上游版本更新时会自动下载新版本，无需手动更新二进制。
- 本地运行需自行从上游 Releases 下载对应平台的二进制并赋予执行权限。
- 若下载失败，请确认网络可访问 GitHub Releases，并查看 Actions 日志中的缓存与下载步骤。

---

## 🔐 隐私与安全

⚠️ **重要提示**：

1. 本项目仅用于 **学习和研究** 目的
2. 爬虫访问的频道均为 **公开频道**，尊重内容版权
3. 不存储任何个人信息或凭证
4. 建议运行时使用 **VPN或代理**，避免IP限制
5. 遵守当地法律法规

---

## 📈 性能参考

在标准GitHub Actions环境中的性能数据：

| 操作 | 耗时 | 数据量 |
|------|------|--------|
| URL去重 | ~1-2分钟 | 100-200个URLs |
| Telegram爬虫 | ~2-3分钟 | 10-20个频道 |
| 订阅处理 | ~3-5分钟 | 100-200个链接 |
| 节点测速 | ~10-15分钟 | 1000-2000个节点 |
| **总耗时** | **~15-30分钟** | - |

---

## 🤝 贡献指南

欢迎贡献代码、报告问题或提出建议！

### 开发流程

1. **Fork** 本项目
2. **创建特性分支**：`git checkout -b feature/YourFeature`
3. **提交更改**：`git commit -m 'Add YourFeature'`
4. **推送分支**：`git push origin feature/YourFeature`
5. **创建 Pull Request**

### 代码规范

- 遵循 **PEP 8** 风格指南
- 添加适当的注释和docstring
- 提交前运行测试验证
- 更新README说明新功能

### 报告问题

在GitHub Issues中报告问题时，请提供：
- 详细的问题描述
- 复现步骤
- 相关日志输出
- 系统环境信息 (OS, Python版本等)

---

## 📚 相关项目与资源

### 依赖项目

- **[Scrapy](https://scrapy.org/)** - Python爬虫框架
- **[subconverter](https://github.com/asdlokj1qpi233/subconverter)** - 订阅格式转换工具
- **[clash-speedtest](https://github.com/faceair/clash-speedtest)** - 基于 Clash YAML 的节点测速工具

### 相关文档

- [Telegram Bot API](https://core.telegram.org/bots/api)
- [V2ray协议规范](https://www.v2fly.org/)
- [Scrapy官方文档](https://docs.scrapy.org/)
- [GitHub Actions文档](https://docs.github.com/en/actions)

---

## 📄 许可证

本项目采用 **[MIT License](LICENSE)** 开源许可证。

```
MIT License

Copyright (c) 2024 V2rayCollector Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.
```

详见 [LICENSE](LICENSE) 文件。

---

## ✨ 致谢

感谢以下项目和贡献者：

- **[asdlokj1qpi233/subconverter](https://github.com/asdlokj1qpi233/subconverter)** - 强大的订阅转换工具
- **[faceair/clash-speedtest](https://github.com/faceair/clash-speedtest)** - 高效的 Clash 节点测速工具
- **[mrvcoder/V2rayCollector](https://github.com/mrvcoder/V2rayCollector)** - 原始项目灵感来源
- **所有贡献者和使用者**

---

<!-- ## 📞 联系方式

- 📧 Email: jagger235711@gmail.com
- 🐛 Issues: [GitHub Issues](https://github.com/jagger235711/V2rayCollector/issues)
- 💬 Discussions: [GitHub Discussions](https://github.com/jagger235711/V2rayCollector/discussions) -->

---

<div align="center">

**⭐ 如果这个项目对你有帮助，请给一个Star！ ⭐**

Made with ❤️ by V2rayCollector Contributors

[⬆ 回到顶部](#-v2raycollector---智能节点爬取与测速工具)

</div>
