---
title: Myelin Architecture
type: architecture
status: draft
created: 2026-06-07
---

## For human

本文档是 Myelin（个人认知髓鞘）的完整技术架构方案。在原三层认知模型（本我/自我/超我）基础上，深化加入了：人格行为画像层、时间线事实层、虚假信息校验、隐藏事实洞察、推理推导链。架构分 4 个 Stage 渐进实施：S-01 文件摄入+向量检索，S-02 知识图谱+事实校验，S-03 人格画像+洞察蒸馏+推理链，S-04 全自动化。所有 LLM 和 embedding 接口均预留为可插拔连接。

---

## Context

### Why Myelin

用户拥有大量分散的知识资产 -- 10 个群的三年聊天记录、海量私聊、会议纪要、业务文档、个人笔记。这些信息散落在不同媒介中，彼此孤立，无法形成系统化的认知网络。

传统方案无法解决的五个核心矛盾：

1. **存储 vs 理解**：笔记工具只存不"懂"，无法发现跨文档的隐含关联
2. **忠实 vs 洞察**：既要保留原文原意，又要提炼更高层的智慧和趋势
3. **静态 vs 演化**：知识随时间变化，新信息可能推翻旧结论，系统需要持续自我更新
4. **事实 vs 噪声**：聊天记录中大量重复、错误或过时的信息需要过滤
5. **信息 vs 人格**：信息背后的人是谁？他的决策风格和认知模式是什么？理解人才能真正理解信息

Myelin 的核心理念：不只存储知识，更要理解"谁在什么情境下说了什么"以及"这背后意味着什么"。

### Constraints

- **Local-First**：所有数据本地处理，不上云（群聊/私聊/业务数据高度敏感）
- **离线可用**：核心功能不依赖外部 API（LLM 用本地模型兜底）
- **渐进增强**：MVP 用嵌入式数据库，数据量增长后平滑迁移
- **接口可插拔**：LLM 和 embedding 模型预留标准接口，可接入本地/远程 API

## Current state

Greenfield 项目。无现有代码。已完成的准备工作：

- 三层认知模型（本我/自我/超我）概念设计
- 记忆生命周期五阶段设计（编码/巩固/检索/衰减/重构）
- 知识图谱数据模型（11 种节点 / 13 种关系）
- Skill 蒸馏 + 人格画像机制设计
- False info 校验 + 推理链机制设计
- MVP 技术选型确认

## Proposed architecture

### 增强型认知层模型

在原三层基础上，增加跨层特性维度：


```
                +---------------------------------------------------+
                |            跨层特性 (Cross-cutting)                |
                |  虚假信息校验 Fact Verifier                        |
                |  推理链引擎 Inference Chain Engine                 |
                +---------------------------------------------------+
                            |                    |
+---------------------------+--------------------+----------------------+
|  超我层 (Superego)        |  人格层 (Personality)                    |
|  智慧洞察层               |  人格行为画像 (Persona Wiki)             |
|  [洞察发现] [知识蒸馏]    |  [决策风格] [沟通模式]                   |
|  [趋势预测] [矛盾消解]    |  [认知偏好] [能力演进]                   |
|                           |  回答时参考人格画像做个性化              |
+---------------------------+------------------------------------------+
|  自我层 (Ego)             |  时间线事实层 (Timeline Facts)           |
|  结构化认知层             |  事实时间线校验                          |
|  [知识图谱] [实体关系]    |  [事件时间线] [决策演化]                |
|  [关联分析] [场景建模]    |  [矛盾检测] [版本追踪]                  |
+---------------------------+------------------------------------------+
|  本我层 (Id)              |  原始文件索引层                          |
|  原始记忆层               |  全文检索 + 向量索引                    |
|  [向量存储] [全文索引]    |  时间戳索引                             |
|  [原始文件] [元数据]      |  [来源追溯]                             |
+---------------------------+------------------------------------------+
```

### 系统层次

```
+-------------------------------------------------------------------+
|  用户接口层                                                       |
|  [CLI (Typer)]  [API (FastAPI)]                                   |
|  (Web UI 后续阶段另行评估)                                         |
+-------------------------------------------------------------------+
        |                        |                        |
+-------v------------------------v------------------------v---------+
|  编排层 (Orchestrator)                                           |
|  +-------------------+  +-------------------+  +----------------+ |
|  | Ingestion Pipeline|  | Consolidation     |  | Fact Verifier  | |
|  | - 文件解析         |  | Engine            |  | - 交叉校验      | |
|  | - 分块+Embedding  |  | - 聚类分析         |  | - 矛盾检测      | |
|  | - NER抽取         |  | - 关系发现         |  | - 置信度评估    | |
|  +-------------------+  | - 矛盾消解         |  +----------------+ |
|  +-------------------+  | - 节点合并         |  +----------------+ |
|  | Query Engine      |  | - 洞察蒸馏         |  | Inference Chain| |
|  | - 查询理解        |  | - 人格画像更新     |  | - 推导路径追踪  | |
|  | - 三通道检索      |  | - 权重更新         |  | - 可解释推理    | |
|  | - 人格感知回答    |  +-------------------+  +----------------+ |
|  +-------------------+                                            |
+-------------------------------------------------------------------+
        |                        |                        |
+-------v------------------------v------------------------v---------+
|  认知引擎层 (Cognitive Engines)                                    |
|  +-------------------+  +-------------------+  +----------------+ |
|  | NER + Entity      |  | Relation         |  | Fact Verifier  | |
|  | Extraction Engine |  | Discovery Engine |  | Engine         | |
|  +-------------------+  +-------------------+  +----------------+ |
|  +-------------------+  +-------------------+  +----------------+ |
|  | Summary/          |  | Insight          |  | Personality    | |
|  | Abstraction Engine|  | Distillation E.  |  | Profile Engine | |
|  +-------------------+  +-------------------+  +----------------+ |
|                                                                   |
|  LLM Router: [本地 API] <-> [远程 API] (可插拔接口)               |
|  Embedding: [本地 API] <-> [远程 API] (可插拔接口)               |
+-------------------------------------------------------------------+
        |                        |                        |
+-------v------------------------v------------------------v---------+
|  存储层 (Storage)                                                 |
|  +-------------------+  +-------------------+  +----------------+ |
|  | 向量数据库         |  | 知识图谱          |  | 人格画像库     | |
|  | (ChromaDB)        |  | (NetworkX+SQLite) |  | (SQLite)       | |
|  +-------------------+  +-------------------+  +----------------+ |
|  +-------------------+  +-------------------+  +----------------+ |
|  | 全文索引           |  | 元数据+配置       |  | 事实校验缓存   | |
|  | (SQLite FTS5)     |  | (SQLite)          |  | (SQLite)       | |
|  +-------------------+  +-------------------+  +----------------+ |
|                                                                   |
|  /data 挂载卷: 用户原始知识文件 (Git忽略)                          |
+-------------------------------------------------------------------+
```

### 跨层特性详解

#### 1. 人格行为画像层 (Personality Layer)
位置：超我层的核心产出之一

**输入**：Skill 蒸馏结果 + 沟通模式分析 + 决策历史
**产出**：每人一份人格档案 (Persona Wiki)，包含：
- 决策风格 (激进/保守/数据驱动/直觉导向)
- 沟通模式 (直接/委婉/技术型/管理型)
- 认知偏好 (擅长技术/商业/协调/执行)
- 能力演进图谱 (技能随时间的增长曲线)
- 人际关系图谱 (常与谁协作/冲突)

**查询中的应用**：当查询涉及某人时，LLM 回答会参考其人格画像
- 例: "张三会怎么看待这个方案？" -> 系统检索张三的人格画像，基于其决策风格给出预测
- 例: "李四在XX决策中扮演了什么角色？" -> 回顾决策历史+人格画像综合回答

#### 2. 时间线事实层 (Timeline Facts Layer)
位置：自我层的增强维度

**输入**：实体事件抽取 + 时间戳对齐
**产出**：
- 规范化事件时间线 (谁-何时-做了什么)
- 决策演化路径 (决策 A -> 被 B 取代 -> 最终 C)
- 版本化事实 (同一知识按时间版本存储)

#### 3. 虚假信息校验 (Fact Verifier)
位置：跨层通用引擎

**机制**：
- 同一主题的多来源交叉验证
- 时间一致性检查 (一个事实是否与同期的其他事实矛盾)
- 置信度评分 (基于证据数量、来源权威性、时间新鲜度)
- 矛盾标记 (不直接删除，标记为"待核实"状态)

#### 4. 隐藏事实洞察 + 推理推导 (Inference & Insight)
位置：超我层的核心引擎

**隐藏事实洞察**：从现有知识中推断未明言的结论
- 例: "张三多次反对微服务方案" -> 洞察"张三倾向于单体架构"
- 例: "李四在3个项目中都用了PostgreSQL" -> 洞察"李四擅长PostgreSQL"

**推理推导链**：每个洞察附带推导路径 (可追溯)
- 每个结论关联其前置证据
- 支持反事实推理: "如果张三没有参与，项目X的决策会有变化吗？"

### 核心数据流

**摄入管道**：
```
本地文件 (任何路径) -> Typer CLI
    -> FileParser (按后缀自动路由: .txt/.md/.pdf/.docx/聊天导出)
    -> TextChunker (语义边界分块, 256-512 tokens/块)
    -> VectorEncoder (模型接口 -> ChromaDB)   // 本我层
    -> NER Pipeline (规则+LLM -> NetworkX)     // 自我层
    -> Timeline Extractor (事件时间线 -> TimelineFact) // 时间线事实层
    -> FulltextIndex (-> SQLite FTS5)          // 本我层
```

**巩固管道 (每晚)**：
```
新增数据
    -> ClusterMemories (按主题聚类)
    -> DiscoverRelations (跨聚类关系发现)
    -> FactVerifier (交叉校验, 标记矛盾)
    -> ResolveContradictions (矛盾消解合并)
    -> MergeNodes (合并重复概念)
    -> DistillSkills (技能蒸馏 -> Skill节点)
    -> BuildPersona (人格画像聚合 -> Persona Wiki)
    -> DeriveInsights (隐藏事实洞察 + 推理链)
    -> UpdateWeights (节点权重更新)
```

**查询管道**：
```
自然语言查询
    -> QueryAnalyzer (意图分类 + 实体提取 + 时间范围 + 人格感知模式)
    -> Tri-Channel Parallel Search:
        1. VectorSearch (ChromaDB cosine sim, top-K)
        2. GraphTraverse (NetworkX BFS, 2-hop)
        3. FulltextSearch (FTS5 BM25)
    -> FactVerifier (对检索结果做事实一致性评分)
    -> PersonaLookup (如果查询涉及人物, 检索人格画像)
    -> InferenceChain (生成推导路径)
    -> ResultFusion (RRF 融合 + 置信度排序)
    -> LLM Answer Generator (上下文重组 + 人格感知回答 + 溯源引用)
    -> 返回: {answer, evidence_chain, personality_context, confidence, source_files}
```

### 模块接口定义

**IngestionPipeline**
```python
class FileParser:
    def parse(file_path: str) -> ParsedDocument:
        """按后缀路由到对应解析器, 返回统一格式"""

class NERPipeline:
    def extract_entities(chunk: Chunk) -> list[Entity]:
        """规则+LLM 两阶段抽取"""
    def extract_relations(entities: list[Entity], context: str) -> list[Relation]:

class TimelineExtractor:
    def extract_events(chunk: Chunk) -> list[TimelineEvent]:
        """从文本提取规范化时间线事件"""

class IngestionPipeline:
    def ingest_file(file_path: str) -> IngestResult:
    def ingest_directory(dir_path: str) -> IngestResult:
    def ingest_incremental() -> IngestResult:
```

**FactVerifier (新增)**
```python
class FactVerifier:
    def cross_validate(entity: str, claim: str) -> FactVerdict:
        """多来源交叉验证事实"""
    def check_temporal_consistency(event: TimelineEvent) -> ConsistencyScore:
        """时间一致性检查"""
    def resolve_contradictions(target_id: str) -> ResolutionResult:
        """消解矛盾, 保留演化历史"""
    def confidence_score(evidence_count: int, source_authority: float, recency: float) -> float:
        """置信度综合评分"""
```

**PersonalityEngine (新增)**
```python
class PersonalityEngine:
    def build_persona(person_id: str, skills: list[Skill], history: list[Event]) -> Persona:
        """从技能+历史构建人格画像"""
    def analyze_decision_style(decisions: list[Decision]) -> DecisionStyle:
        """分析决策风格维度"""
    def analyze_communication_pattern(messages: list[Message]) -> CommPattern:
        """分析沟通模式"""
    def get_persona_context(person_id: str, query_context: str) -> PersonaContext:
        """返回与查询相关的人格上下文, 供 LLM 回答参考"""
```

**InferenceChainEngine (新增)**
```python
class InferenceChainEngine:
    def derive_hidden_insight(nodes: list[KGNode], relations: list[KGEdge]) -> Insight:
        """从现有知识推导隐含结论"""
    def trace_reasoning_path(conclusion_id: str) -> list[EvidencePath]:
        """追溯推导路径"""
    def counterfactual_reasoning(
        conditions: dict, hypothesis: str
    ) -> list[CounterfactualResult]:
        """反事实推理: 如果条件改变, 结论会如何?"""
```

**QueryEngine (修订)**
```python
class QueryEngine:
    async def query(
        question: str,
        layer: str = "auto",
        persona_aware: bool = True  # 是否人格感知回答
    ) -> QueryResult:
        """主查询入口, 支持人格感知模式"""

### 数据模型 Schema (修订版)

```python
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# === 本我层 Schema ===
@dataclass
class Chunk:
    id: str                    # sha256(content)
    content: str
    source_file: str
    source_type: str           # chat/doc/note/meeting
    timestamp: datetime
    metadata: dict
    embedding: list[float]
    created_at: datetime

# === 知识图谱节点 Schema ===
@dataclass
class KGNode:
    id: str
    type: str                  # PERSON | CONCEPT | PROJECT | EVENT | ...
    name: str
    properties: dict
    confidence: float
    evidence_count: int
    last_updated: datetime
    decay_score: float

@dataclass
class KGEdge:
    source_id: str
    target_id: str
    type: str
    properties: dict
    confidence: float
    created_at: datetime

# === 时间线事实层 Schema (新增) ===
@dataclass
class TimelineEvent:
    id: str
    event_type: str            # decision | milestone | problem | resolution
    title: str
    description: str
    timestamp: datetime
    participants: list[str]    # 相关人物 ID
    project: str               # 所属项目
    source_chunk_ids: list[str]
    confidence: float
    version: int               # 版本号, 支持事件修订
    superseded_by: str | None  # 被哪个新版本取代

# === 事实校验 Schema (新增) ===
class FactStatus(Enum):
    VERIFIED = "verified"       # 多来源确认
    PLAUSIBLE = "plausible"     # 单来源, 无矛盾
    CONTRADICTED = "contradicted"  # 存在矛盾证据
    STALE = "stale"            # 已被新事实取代

@dataclass
class FactCheckRecord:
    fact_id: str
    claim: str
    status: FactStatus
    evidence_sources: list[str]
    contradiction_sources: list[str]
    confidence: float
    last_checked: datetime

# === 人格行为画像 Schema (新增) ===
@dataclass
class Persona:
    person_id: str
    name: str
    decision_style: DecisionStyle
    comm_pattern: CommPattern
    cognitive_bias: list[CognitiveBias]
    skill_vector: list[Skill]       # 能力列表
    relationship_graph: list[Relation]  # 人际网络
    timeline_summary: str           # 关键事件摘要
    last_updated: datetime

@dataclass
class DecisionStyle:
    risk_preference: float     # -1.0(极度保守) ~ 1.0(极度冒险)
    data_drivenness: float     # 0.0(直觉) ~ 1.0(数据驱动)
    speed_preference: float    # 0.0(深思熟虑) ~ 1.0(快速决策)
    collaboration: float       # 0.0(独立决策) ~ 1.0(集体决策)

@dataclass
class CommPattern:
    directness: float          # 0.0(委婉) ~ 1.0(直接)
    technical_depth: float     # 0.0(业务语言) ~ 1.0(技术语言)
    assertiveness: float       # 0.0(附和型) ~ 1.0(主导型)
    emotion_tone: str          # positive/neutral/negative 主导情感

# === 推理链 Schema (新增) ===
@dataclass
class InferenceChain:
    id: str
    conclusion: str
    confidence: float
    steps: list[InferenceStep]
    created_at: datetime

@dataclass
class InferenceStep:
    step_number: int
    premise: str               # 前置条件
    evidence_refs: list[str]   # 引用证据 ID
    reasoning: str             # 推理过程描述
    confidence: float

# === Skill 蒸馏 Schema ===
@dataclass
class Skill:
    id: str
    name: str
    person_id: str
    domain: str
    evidence: list[Evidence]
    confidence: float
    trend: str                 # stable | improving | declining
    last_updated: datetime

@dataclass
class Evidence:
    source_chunk_id: str
    source_type: str
    excerpt: str
    confidence: float
```

### 技术决策矩阵

| 决策 | 选项 | 选择 | 理由 |
|------|------|------|------|
| 向量维度 | 768/1024/1536 | 1024 (BGE-M3) | 中文最优，平衡精度与存储 |
| 分块策略 | 固定/语义/Hybrid | 语义边界优先 | 保留完整语义单元 |
| 图遍历 | DFS/BFS/双向 | BFS 2-hop | 够用且可控 |
| 结果融合 | RRF/Weighted/ML | RRF | 零调参，抗噪声 |
| 实体抽取 | 纯规则/纯LLM/两阶段 | 规则+LLM双阶段 | 低成本+高质量 |
| 任务调度 | Celery/Prefect/Apscheduler | APScheduler | 零依赖嵌入式 |
| LLM连接 | 固定/可插拔 | **可插拔接口** | 适配本地/远程切换 |
| Embedding | 固定/可插拔 | **可插拔接口** | 适配本地/远程切换 |

### 可插拔 LLM/Embedding 接口设计

```python
# === LLM 接口 (可插拔) ===
class LLMProvider(ABC):
    @abstractmethod
    async def chat(self, messages: list[dict], **kwargs) -> str:
        """标准聊天接口, 兼容 OpenAI Chat API 格式"""

    @abstractmethod
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """标准 embedding 接口"""

# 实现: 本地 Ollama
class OllamaProvider(LLMProvider):
    def __init__(self, base_url: str = "http://localhost:11434"):
        self.base_url = base_url

# 实现: 远程 API (OpenAI/Claude 兼容)
class RemoteAPIProvider(LLMProvider):
    def __init__(self, api_key: str, base_url: str, model: str):
        ...

# 配置切换
config = {
    "llm": {"provider": "ollama", "base_url": "http://localhost:11434"},
    "embedding": {"provider": "remote_api", "api_key": "sk-...", "model": "BGE-M3"},
}
```

### Integration analysis

| 集成点 | 涉及模块 | 通信方式 | 关键约束 |
|--------|---------|----------|---------|
| 摄入->存储 | Ingestion -> ChromaDB/SQLite | 进程内 API | 吞吐~50 chunk/s |
| 巩固->图 | Consolidation -> NetworkX | 进程内 API | O(V+E)，防OOM |
| 查询->检索 | Query -> VectorSearch | 进程内 API | top-K <500ms |
| 查询->LLM | Query -> LLM Provider | HTTP/子进程 | 3-30s，需降级 |
| 事实校验 | FactVerifier -> Graph/SQLite | 进程内 API | 需批量操作队列 |
| 人格画像 | Personality -> Graph | 进程内 API | 巩固周期更新 |

### 降级策略

- **LLM 不可用**：降级为纯向量+全文检索 + 缓存的人格画像（静态回答）
- **ChromaDB 不可用**：降级为全文搜索
- **知识图谱不可用**：降级为纯向量搜索
- **巩固失败**：标记失败，次日重试

### Risk register

| id | risk | likelihood | impact | mitigation | rollback |
|----|------|-----------|--------|-----------|----------|
| R-01 | 聊天记录解析格式变化 | H | M | 插件式解析器 | 回退旧版本 |
| R-02 | 10万+节点后图查询变慢 | M | H | NetworkX 序列化到 SQLite，评估迁移 Kuzu | 切回纯向量检索 |
| R-03 | LLM 抽取/人格画像不稳定 | M | H | 多轮一致性校验 + 置信度阈值 | 关闭 LLM |
| R-04 | 人格画像刻板化 | M | M | 定期重新评估 + 新证据权重高 | 重置画像 |
| R-05 | 虚假信息校验误杀 | M | M | 不删除仅标记"待核实" | 清除标记 |
| R-06 | Windows BGE-M3 兼容性 | M | M | 显式声明 onnxruntime 依赖 | 切换 API 模式 |

### De-risking strategy

1. **Phase 1 最小验证**：先跑通一条链路（文件->分块->embedding->检索）
2. **人格画像测试**：用 3-5 人的真实聊天数据验证画像准确度
3. **LLM 降级预案**：每个 LLM 功能都有非 LLM 降级路径
4. **渐进复杂度**：人格画像先做基础版（仅 Skill + 风格），后续加入深层心理维度

## Stage decomposition

### Stage 1: 文件解析 + 向量存储（本我层底层）

**Scope**:
- FileParser 支持 .txt/.md/.pdf/.docx/聊天导出 (可扩展)
- TextChunker 按语义边界分块 (256-512 tokens)
- VectorEncoder 通过标准接口调用 embedding 模型
- ChromaDB 写入+检索
- SQLite FTS5 全文索引
- Typer CLI: `myelin import <file|dir>` / `myelin query "<question>"`
- 预留 LLM Provider 接口 (但 S-01 不实际调用 LLM)

**Exclusions**:
- 不做聊天专用解析 (按统一文本处理)
- 不做知识图谱
- 不做增量导入
- 不做 Web UI / HTML report

**Prerequisites**: embedding 模型接口可用 (本地/远程)、ChromaDB

**Complexity**: L

**Key risks**:
- 大文件分块性能 (>100MB)
- embedding 接口兼容性

**Testing strategy**:
- unit: parser 文本提取正确性
- unit: chunk 边界不切断完整句子
- integration: 导入后语义搜索可召回

**Rollback plan**: 删除 ChromaDB 和 SQLite 文件

### Stage 2: LLM 实体抽取 + 知识图谱 + 时间线事实层（自我层 + 事实校验）

**Scope**:
- NERPipeline 规则初筛 + LLM 精筛
- 知识图谱写入 NetworkX + SQLite
- TimelineExtractor 事件时间线抽取
- FactVerifier 基础版 (交叉校验 + 矛盾标记)
- 混合检索: VectorSearch + GraphTraverse + FulltextSearch
- RRF 结果融合
- CLI 查询增加 `--timeline` 参数
- LLM Provider 接口正式接入

**Exclusions**:
- 不做矛盾自动消解 (仅标记)
- 不做人格画像
- 不做洞察蒸馏

**Prerequisites**: S-01 + LLM API 可用

**Complexity**: XL (LLM 集成 + 图 + 事实校验三模块并行)

**Key risks**:
- LLM 实体抽取 token 消耗
- 事实校验假阳性

**Testing strategy**:
- unit: 实体抽取 precision/recall >0.7
- unit: 时间线事件抽取准确性
- integration: 混合检索 Recall@10 优于纯向量 >20%
- eval: 事实校验与人工判断一致性 >0.7

**Rollback plan**: 删除 NetworkX 和 TimelineEvent 表

### Stage 3: Skill蒸馏 + 人格画像 + 推理链（超我层 + 人格层）

**Scope**:
- Skill 蒸馏引擎: 从聊天记录识别能力展示
- PersonalityEngine: 人格行为画像构建 (Persona Wiki)
- Inconsistency Resolver: 矛盾自动消解
- Insight Distiller: 隐藏事实洞察发现
- InferenceChainEngine: 推导路径追踪
- CLI 查询增加 `--persona-aware` 标志 (人格感知回答)
- CLI 增加: `myelin persona list` / `myelin persona show <name>`
- CLI 增加: `myelin insight <topic>` (洞察查询)

**Exclusions**:
- 不做自动化衰减 (S-04)
- 不做定时巩固 (S-04)
- 不做反事实推理 (高级特性, 后续迭代)

**Prerequisites**: S-02 (需要知识图谱和事实校验基础)

**Complexity**: L

**Key risks**:
- 人格画像刻板化 / 假阳性
- 隐藏洞察实用性不足

**Testing strategy**:
- unit: 矛盾检测召回率 >0.8
- eval: 人格画像与人工评估一致性 >0.6
- e2e: 人格感知回答与普通回答可区分
- eval: 洞察新颖性评分

**Rollback plan**: 移除 Persona 和 Insight 表

### Stage 4: 自动化记忆生命周期

**Scope**:
- APScheduler 定时巩固 (每晚)
- 增量摄入 (文件变更检测)
- 权重衰减机制 (时间+访问)
- 巩固报告 (CLI 输出)
- 健康监控: 存储用量、LLM 调用、检索延迟
- 配置热加载

**Exclusions**:
- 不做多用户
- 不做分布式

**Prerequisites**: S-01..S-03

**Complexity**: M

**Key risks**:
- 增量巩固追赶延迟
- 权重衰减过度

**Rollback plan**: 停 APScheduler, 回退手动模式

## Stage Summary Table

| Stage | Description | Complexity | Dependencies | Key Risk |
|-------|-------------|-----------|-------------|----------|
| S-01 | 文件解析+向量存储 (本我层) | L | embedding 接口 | Windows 兼容性 |
| S-02 | 知识图谱+时间线+事实校验 (自我层) | XL | S-01, LLM API | LLM token 消耗 |
| S-03 | 人格画像+洞察蒸馏+推理链 (超我层) | L | S-02 | 人格假阳性 |
| S-04 | 自动化记忆生命周期 | M | S-01..S-03 | 增量巩固延迟 |

## Next Steps

1. [S-01 Ready] **Phase 1 (S-01)** -- 可进入实施
2. [S-02 Blocked by S-01] 依赖 S-01 完成
3. [S-03 Blocked by S-02] 依赖 S-02 完成
4. [S-04 Blocked by S-01..S-03] 依赖前三个阶段

## Open questions

- **首批数据范围**：全量导入还是最近6个月？
- **聊天导出格式**：具体来源（微信/企微/钉钉/Telegram）？
- **人格画像粒度**：粗粒度（3-5维）还是细粒度（10+维）？
- **反事实推理**：是否需要用户明确指定假设场景？

## Appendix

### A. 配置管理方案

配置文件位于 `~/.myelin/config.toml`，支持 CLI 参数覆盖。

```toml
[paths]
data_dir = "/data/knowledge"       # 知识文件目录
db_dir = "~/.myelin/data"          # 数据库目录

[llm]
provider = "ollama"                # ollama | remote_api
[llm.ollama]
base_url = "http://localhost:11434"
model = "qwen2.5:14b"
[llm.remote_api]                   # 兼容 OpenAI/Claude API
base_url = "https://api.anthropic.com"
api_key = "${ANTHROPIC_API_KEY}"   # 环境变量引用
model = "claude-sonnet-4-6"

[embedding]
provider = "ollama"                # ollama | remote_api
model = "bge-m3"

[consolidation]
schedule = "daily"                 # daily | weekly | manual
time = "02:00"                     # 执行时间
incremental = true                 # 增量巩固

[query]
default_layer = "auto"             # id | ego | superego | auto
persona_aware = true               # 默认人格感知
top_k = 10
```

### B. /data 目录结构

```
/data/knowledge/                   # 用户知识文件根目录
|-- chats/                         # 聊天记录
|   |-- group-01/                  # 每个群一个子目录
|   |   |-- 2023-01.md
|   |   |-- 2023-02.md
|   |   +-- ...
|   |-- group-02/
|   +-- private/                   # 私聊
|       |-- person-a.md
|       +-- person-b.md
|-- meetings/                      # 会议纪要
|   |-- 2024-Q1/                   # 按季度组织
|   |   +-- ...
|   +-- 2024-Q2/
|-- docs/                          # 业务文档
|   |-- project-x/                 # 按项目组织
|   |   +-- ...
|   +-- standards/
|-- notes/                         # 个人笔记
|   +-- ...
+-- .myelinignore                  # 忽略列表 (同 .gitignore 格式)
```

### C. 项目目录结构

```
myelin/
|-- .workflow_artifacts/
|   +-- myelin/
|       |-- architecture.md
|       +-- cost-ledger.md
|-- memory-bank/
|   |-- project-design-doc.md
|   |-- architecture.md
|   |-- implementation-plan.md
|   +-- progress.md
|-- src/
|   +-- myelin/
|       |-- __init__.py
|       |-- __main__.py            # CLI 入口
|       |-- config.py              # 配置管理
|       |-- models.py              # 公共数据模型
|       |-- providers/             # 可插拔 Provider
|       |   |-- base.py            # LLMProvider, EmbeddingProvider ABC
|       |   |-- ollama.py
|       |   +-- remote_api.py
|       |-- ingest/
|       |   |-- parser.py
|       |   |-- chunker.py
|       |   |-- encoder.py
|       |   +-- pipeline.py
|       |-- graph/
|       |   |-- models.py
|       |   |-- store.py
|       |   |-- ner.py
|       |   |-- timeline.py        # 时间线抽取
|       |   +-- relations.py
|       |-- verify/
|       |   |-- fact_checker.py    # 事实校验
|       |   +-- contradiction.py
|       |-- persona/               # 人格画像 (S-03)
|       |   |-- builder.py
|       |   |-- analyzer.py
|       |   +-- wiki.py
|       |-- inference/             # 推理链 (S-03)
|       |   |-- chain.py
|       |   +-- insights.py
|       |-- retrieval/
|       |   |-- vector.py
|       |   |-- graph_search.py
|       |   |-- fulltext.py
|       |   +-- fusion.py
|       |-- consolidate/
|       |   |-- engine.py
|       |   |-- cluster.py
|       |   +-- distill.py
|       +-- api/
|           +-- routes.py
|-- data/                          # 用户知识文件 (gitignored)
|-- tests/
|-- requirements.txt
+-- Dockerfile
```

### D. 依赖清单 (MVP)

```
# 核心
chromadb>=0.4.0
networkx>=3.0
fastapi>=0.100
uvicorn[standard]
typer>=0.9
sqlite-utils>=3.0
apscheduler>=3.10

# NLP
sentence-transformers>=2.2   # BGE-M3 需要 onnxruntime (Windows 兼容)
spacy>=3.5
zh_core_web_sm>=3.5

# LLM (可插拔, 按需选择)
# openai>=1.0                 # 兼容 OpenAI/Claude API
# ollama>=0.1                 # 本地 ollama

# 工具
pydantic>=2.0
python-multipart
numpy>=1.24
tomli>=2.0                   # TOML 配置解析
```

## Revision history

| Date | Change | Author |
|------|--------|--------|
| 2026-06-07 | Initial architecture design | Architect |
| 2026-06-07 | V2: Added personality layer, timeline facts, fact verifier, inference chain, persona-aware queries. Removed Web UI/HTML report. Added config schema and /data structure. | Architect |
