# Myelin

Myelin 是一个 local-first 的个人认知记忆系统。它从本地文件中提取文本、构建向量索引和全文索引，并在此基础上生成知识图谱、人物画像、洞察和可解释推理结果。

当前项目已经完成：

- 本地文件导入与去重
- 向量检索 + SQLite FTS5 混合检索
- 知识图谱、时间线、事实校验
- 人格画像、技能证据、洞察、推理链
- 定时 consolidation
- JSON / HTML 导出
- 本地 Web UI

## 环境要求

- Python `3.10+`
- 推荐环境：Miniforge `diting`

已知本机环境：

- Miniforge: `E:\app\miniforge3`
- Python: `E:\app\miniforge3\envs\diting\python.exe`

激活命令：

```cmd
CALL E:\app\miniforge3\Scripts\activate.bat diting
```

如果不想先激活环境，也可以直接用完整 Python 路径运行命令。

## 安装

项目使用 `src/` 布局。推荐先进入项目目录，再执行：

```powershell
E:\app\miniforge3\envs\diting\python.exe -m pip install -e .
```

如果只是本地直接运行，也可以显式设置 `PYTHONPATH`：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin --help
```

## 配置

默认配置文件位于 `src/myelin/config.toml`。

常用环境变量：

- `MYELIN_DATA_DIR`
- `MYELIN_DB_DIR`
- `MYELIN_LLM_PROVIDER`
- `MYELIN_LLM_MODEL`
- `MYELIN_LLM_BASE_URL`
- `MYELIN_LLM_API_KEY`
- `MYELIN_EMBEDDING_PROVIDER`
- `MYELIN_EMBEDDING_MODEL`
- `MYELIN_EMBEDDING_BASE_URL`
- `MYELIN_CONSOLIDATION_HOUR`
- `MYELIN_CONSOLIDATION_MINUTE`

默认配置下：

- LLM provider: `ollama`
- LLM model: `llama3.1`
- embedding provider: `ollama`
- embedding model: `bge-m3`

## Ollama 配置

如果使用本地 Ollama，至少需要准备 embedding 模型：

```powershell
ollama pull bge-m3
```

然后可以运行端到端验证脚本：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe scripts\verify_ollama.py
```

当模型不可用时，脚本会输出可执行的修复提示。

## DeepSeek / Anthropic 兼容配置

项目已经支持 Anthropic Messages 兼容接口，可直接接入 DeepSeek 的兼容端点。

先设置：

```powershell
$env:MYELIN_LLM_PROVIDER="anthropic"
$env:ANTHROPIC_BASE_URL="https://api.deepseek.com/anthropic"
$env:ANTHROPIC_MODEL="deepseek-v4-flash"
$env:ANTHROPIC_AUTH_TOKEN="你的密钥"
```

说明：

- `MYELIN_LLM_PROVIDER=anthropic` 会启用 Anthropic 兼容 provider
- `ANTHROPIC_BASE_URL`、`ANTHROPIC_MODEL`、`ANTHROPIC_AUTH_TOKEN` 会被自动读取
- 不要把真实密钥写进仓库或配置文件

## CLI 快速开始

查看帮助：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin --help
```

导入目录：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin import examples\sample_notes
```

普通查询：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin query "vector search"
```

时间线查询：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin query "vector search" --timeline
```

推理链查询：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin query "vector search" --explain
```

带 persona 上下文的查询：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin query "vector search" --persona-aware
```

人物画像：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin persona list
E:\app\miniforge3\envs\diting\python.exe -m myelin persona show Alice
```

健康状态：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin status
```

## Consolidation

立即执行一次 consolidation：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin consolidate run
```

指定目录执行一次 consolidation：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin consolidate run examples\effect_validation
```

启动定时 scheduler：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin consolidate start
```

默认调度时间来自：

- `MYELIN_CONSOLIDATION_HOUR`
- `MYELIN_CONSOLIDATION_MINUTE`

## 导出功能

导出图谱 JSON：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin export graph reports\graph.json
```

导出查询结果 JSON：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin export query "vector search" reports\query.json
```

导出图谱 HTML 可视化：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin export graph-html reports\graph_visualization.html
```

`graph-html` 会生成一个自包含 HTML 文件，包含：

- 节点/边渲染
- 节点类型配色
- 边标签
- 图谱统计
- 搜索过滤
- 节点详情面板

## Web UI

启动本地 Web UI：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin web --host 127.0.0.1 --port 8765
```

启动时写出 runtime 元数据文件：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m myelin web --host 127.0.0.1 --port 8765 --runtime-file data\web\runtime.json
```

启动后可访问：

- Web 首页：`http://127.0.0.1:8765`
- readiness API：`http://127.0.0.1:8765/api/ready`
- status API：`http://127.0.0.1:8765/api/status`
- graph API：`http://127.0.0.1:8765/api/graph`
- personas API：`http://127.0.0.1:8765/api/personas`

`--runtime-file` 输出的 JSON 会包含：

- `pid`
- `host`
- `port`
- `url`
- `db_dir`

这适合给脚本、启动器或外部监控读取。

停止 Web 进程后，如果是通过 CLI `web --runtime-file ...` 启动，runtime 文件会自动清理。

## Windows 一键启动

项目提供了 Windows 友好的 PowerShell 脚本：

- `scripts/start_myelin_web.ps1`
- `scripts/check_myelin_web.ps1`
- `scripts/stop_myelin_web.ps1`

启动：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_myelin_web.ps1
```

检查运行状态：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check_myelin_web.ps1
```

停止：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop_myelin_web.ps1
```

这些脚本会默认使用：

- Python: `E:\app\miniforge3\envs\diting\python.exe`
- URL: `http://127.0.0.1:8765`
- runtime file: `data\web_runtime\runtime.json`
- log file: `data\web_runtime\web.log`

适合本机长期运行和人工运维。

## 打包与部署

项目已经配置了可编辑安装和包入口：

```powershell
E:\app\miniforge3\envs\diting\python.exe -m pip install -e .
myelin --help
```

`pyproject.toml` 当前已包含：

- `requires-python = ">=3.10"`
- `project.scripts.myelin`
- `src/myelin/config.toml` 的 wheel 打包包含

如果要做最小部署，至少准备：

1. Python `3.10+`
2. 项目源码
3. `pip install -e .`
4. embedding provider 可用
5. 如果用 DeepSeek/Anthropic，提前设置环境变量

推荐部署后的检查顺序：

1. `myelin --help`
2. `myelin status`
3. `python scripts/verify_ollama.py`
4. `myelin import examples\sample_notes`
5. `myelin web --runtime-file data\web_runtime\runtime.json`

## Demo

无需真实 Ollama 模型的本地演示：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe scripts\demo_cli.py
```

它会基于 `examples/sample_notes/` 跑通一套最小演示流程。

## 测试

运行全量单元测试和集成测试：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe -m unittest discover -s tests -v
```

运行最终效果验证：

```powershell
$env:PYTHONPATH="src"
E:\app\miniforge3\envs\diting\python.exe scripts\validate_effects.py
```

当前基线结果：

- 单元/集成测试：`62/62 OK`
- 效果验证：`10/10 checks passed`

## 项目结构

- `memory-bank/`：设计文档、实施计划、进度跟踪
- `src/myelin/`：核心源码
- `examples/sample_notes/`：演示数据
- `examples/effect_validation/`：效果验证数据
- `scripts/`：验证和演示脚本
- `tests/`：单元测试与集成测试

## 常见问题

### 1. `query` 或 `export query` 提示 embedding 失败

先确认：

- embedding provider 配置正确
- Ollama 已启动
- `bge-m3` 已拉取

验证命令：

```powershell
ollama list
```

### 2. Web 启动了但想确认是否真的 ready

直接访问：

```text
http://127.0.0.1:8765/api/ready
```

如果你使用了 `--runtime-file`，也可以直接读取 runtime JSON。

### 3. 使用 DeepSeek 配置后没有生效

确认以下变量在当前 shell 中已经设置：

- `MYELIN_LLM_PROVIDER=anthropic`
- `ANTHROPIC_BASE_URL`
- `ANTHROPIC_MODEL`
- `ANTHROPIC_AUTH_TOKEN`

## 许可与数据说明

本项目是 local-first 设计，默认数据保存在本地目录中。请自行管理导入文件、数据库文件和包含敏感信息的导出结果。
