# sc-grape

OpenRouter 模型活动统计快照采集器。本仓库由原始单文件 `requests` 脚本迁移为
degree36 0.4 项目结构，默认 CLI、标准输出和落盘格式保持不变。

## 功能

调用 OpenRouter 前端统计接口：

```text
GET https://openrouter.ai/api/frontend/stats/model-activity
```

默认采集 `openai/gpt-4o-mini-transcribe`（`variant=standard`）的 activity
统计 JSON，并在当前工作目录保存带时间戳的快照文件。

## 兼容性契约

迁移以原 `openrouter.py` 的默认行为为硬约束：

| 项目 | 原脚本行为 | 改造后 |
| --- | --- | --- |
| 入口 | `python openrouter.py`，无参数 | 相同；新增参数均有兼容默认值 |
| 请求 | 单次 GET，`trust_env=False`、`proxies={}`、`timeout=30` | 相同；`--timeout` 默认 30 秒，可覆盖 |
| 请求头 | `accept` / `referer` / Chrome UA | 相同；`referer` 由 `permaslug` 生成 |
| 标准输出 | 状态码横幅 + `前1000字符` + 保存路径 | 逐行一致 |
| 文件名 | `gpt4o_mini_transcribe_activity_<YYYYmmdd_HHMMSS>.json` | 默认模型完全一致 |
| JSON 内容 | `json.dump(data, ensure_ascii=False, indent=2)`，无尾随换行 | 相同 |
| 失败路径 | 打印 `请求失败:` 与异常文本，进程仍返回 0 | 相同 |

> 说明：原脚本没有分页、重试、鉴权 token 或 CSV/表格字段协议，本次迁移不额外引入这些行为。

## 目录结构

采用 degree36 0.4 的平铺项目结构（无需 `__init__.py`）：

```text
.
├── openrouter.py        # 兼容旧用法的 CLI 入口
├── settings.py          # PROJECT_NAME / PATHS 与采集参数
├── action.py            # degree36 HttpActionBase Action，保留 stdout 契约
├── downloader.py        # 项目级 HTTP 适配器，保留原 Session 语义
├── entity.py            # 单次快照的业务实体（run 元数据）
├── framework.py         # degree36 接入点（唯一 import 框架的文件）
├── tests/
│   └── test_openrouter.py
├── requirements.txt
├── pyproject.toml
└── README.md
```

## 安装

需要 Python >= 3.9：

```bash
pip install -r requirements.txt
```

生产环境的 Action 基类来自 degree36 0.4：

```python
from degree36.core.http_action_base import HttpActionBase
```

`framework.py` 在 degree36 未安装时提供一个仅包含 `run() -> on_run()` 的最小
fallback，用来保证原 CLI 在只有 `requests` 的环境里仍可启动。它不模拟任何框架
下载器、DAO、Checker 或 Dumper；生产环境应安装并使用真实框架。

> 框架不在 PyPI，按内部源安装。目标环境首次运行前如需要
> `degree36.project.json`，请在该环境执行框架检查，并把 `contract_version`
> 直接取自检查输出的 `rule_set_version`；本仓库不臆造该版本号。

## 运行示例

以下命令都在仓库根目录执行，不需要设置环境变量或 API token。

### 1. 安装依赖

```bash
python -m pip install -r requirements.txt
```

### 2. 默认运行（超时 30 秒）

```bash
python openrouter.py
```

等价于 `--permaslug openai/gpt-4o-mini-transcribe --variant standard
--timeout 30`。它会在当前工作目录写入
`gpt4o_mini_transcribe_activity_<YYYYmmdd_HHMMSS>.json`，控制台示例输出：

```text
============================================================
状态码: 200
============================================================

前1000字符:

{"data": ...}

数据已保存到: gpt4o_mini_transcribe_activity_20261208_153800.json
```

### 3. 自定义超时

`--timeout` 的单位是秒，接受浮点数，且必须大于 0。它只影响本次 HTTP GET 的
等待上限，不影响重试（本工具没有重试）或落盘格式：

```bash
# 网络较慢时放宽到 60 秒
python openrouter.py --timeout 60

# 希望快速失败时使用 2.5 秒
python openrouter.py --timeout 2.5
```

请求超时后仍沿用原脚本的失败路径：打印 `请求失败:` 和异常文本，进程退出码为
0，且不会生成快照文件。`0`、负数、`nan`/`inf` 和非数字会作为命令行参数错误
直接拒绝（退出码 2），不会发起请求。

### 4. 指定模型、输出目录和超时

```bash
python openrouter.py \
  --permaslug x-ai/grok-4.3-20260430 \
  --variant standard \
  --output-dir ./data \
  --timeout 15
```

输出目录不存在时会自动创建。默认模型的文件名保持旧脚本的
`gpt4o_mini_transcribe_activity_*` 不变；其他模型使用由 `--permaslug` 推导出的
确定性文件名。

### 5. 查看帮助

```bash
python openrouter.py --help
```

可用参数：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--permaslug` | `openai/gpt-4o-mini-transcribe` | OpenRouter 模型标识 |
| `--variant` | `standard` | activity variant |
| `--output-dir` | 当前工作目录 | 快照输出目录（不存在时自动创建） |
| `--timeout` | `30` | HTTP 请求超时秒数（浮点数，必须 > 0） |
| `--preview-chars` | `1000` | stdout 预览字符数 |

## 测试

测试使用 `FakeSession` 替换传输边界，不访问真实站点：

```bash
python -m unittest discover -s tests -v
# 或
python -m pytest -q
```

覆盖范围：

- 默认文件名与旧脚本逐字符一致；
- 成功路径 stdout、JSON 缩进/UTF-8 内容与无尾随换行；
- 非 ASCII 内容以原文写入（不转义为 `\uXXXX`）；
- 请求失败、JSON 解析失败和写入失败时的旧版错误输出；
- 失败路径不会误打印“数据已保存到”；
- 非 200 响应仍按原逻辑解析保存；
- 打印的文件名与真实落盘文件始终一致；
- 默认预览恰好 1000 字符；
- 请求 URL、参数、请求头、超时、证书校验与 Session 设置；
- 自建 Session 被关闭、注入 Session 保持打开；
- 无参数 CLI 在当前目录落盘、可选参数（permaslug/variant/timeout/preview）透传；
- `--timeout` 默认 30 秒、接受小数秒，并拒绝 0、负数、`nan`/`inf` 和非数字；
- CLI 默认超时与显式 `--timeout` 都透传到 Downloader 和实际 HTTP 请求；
- CLI 请求失败仍返回 0 且不写文件。

安装 degree36 的环境还会额外校验 Action 的 MRO 包含真实
`degree36.core.http_action_base.HttpActionBase`；未安装时该条测试跳过，其余
离线用例不跳过。

## 设计说明

- **为什么使用项目级 Downloader 而不是框架内置 `RequestsDownloader`**：
  内置下载器硬编码 `verify=False`，且默认对请求异常重试；原脚本使用默认证书
  校验且没有重试。直接替换会静默改变网络行为，因此这里用 `downloader.py`
  显式保留原语义。
- **为什么不使用 `CsvDao` / `EntityBase`**：原脚本输出的是整段原始 JSON 快照，
  没有表格列协议。强行映射业务列会改变输出格式；`entity.py` 只保存本次 run 的
  元数据，`payload` 保持原样。
- **Action 显式实现 `run()`**：保留原脚本“单次执行、失败仍返回 0”的语义，
  避免依赖不同框架小版本的默认 run 行为；`finally` 中显式关闭由 Downloader
  自己创建的 Session，调用方注入的 Session 不会被关闭。
- **网络行为**：本次改造未访问真实站点；测试设计为全部离线。

## 已知限制

- 原脚本没有分页和去重逻辑，本迁移也未新增。
- `settings.PATHS` 目前是最小映射（仅 `base`）；目标 0.4 版本若要求
  `ProjectPaths` 类型，应按该版本源码的字段名替换。由于本机无法读取框架源码，
  未臆造 import 路径或构造参数。
- 真实站点集成、目标框架版本校验与 `degree36.project.json` 生成需在具备
  degree36 内部源的环境执行。
