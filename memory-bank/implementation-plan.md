# Myelin — Implementation Plan

## Stage 1: File Ingestion + Vector Storage (Id Layer)

**Goal:** Import local files, chunk, embed, store in ChromaDB+FTS5, CLI search.
**Dependencies:** embedding model API (Ollama/remote), Python 3.11+.

### T1.1: Project Scaffold
- Create: src/myelin/__init__.py
- Create: src/myelin/__main__.py (Typer CLI: import, query, status)
- Create: pyproject.toml with dependencies
- Create: .gitignore (data/, *.db, __pycache__/)
- Verify: `python -m myelin --help` shows 3 commands

### T1.2: Configuration Management
- Create: src/myelin/config.py (Config with TOML/env loading)
- Create: src/myelin/config.toml (default config)
- Support: data_dir, db_dir, llm/embedding provider settings
- Verify: `Config().llm_provider == "ollama"`

### T1.3: Pluggable Provider Interface
- Create: src/myelin/providers/ (base.py + __init__.py + ollama.py)
- Abstract: LLMProvider (chat, embed), EmbeddingProvider (embed)
- Create: ProviderRegistry for pluggable backends
- Verify: `registry.get_llm("ollama")` returns class

### T1.4: File Parser + Text Chunker
- Create: src/myelin/ingest/parser.py (FileParser with Extension registry)
- Default parsers: .txt, .md (auto-detect encoding)
- Create: src/myelin/ingest/chunker.py (semantic boundary at 512 tokens)
- Verify: parser.parse() returns ParsedDocument

### T1.5: Vector Store + Fulltext Store
- Create: src/myelin/ingest/store.py (VectorStore: ChromaDB, cosine sim)
- Create: src/myelin/ingest/fts_store.py (FTSStore: SQLite FTS5)
- store.add() writes to both; store.search() returns from both
- Verify: store.search(embedding) returns top-K

### T1.6: Ingestion Pipeline
- Create: src/myelin/ingest/pipeline.py
- pipeline.ingest_file(): parse -> chunk -> embed -> store
- pipeline.ingest_directory(): glob recursive ingestion
- Verify: pipeline.ingest_file() returns chunk count

### T1.7: CLI Full Integration
- Wire import_files -> pipeline.ingest_directory()
- Wire query -> embed -> vector_search -> print results
- Verify: `myelin import ./data && myelin query "test"`

### T1.8: Error Handling
- Skip unsupported/binary files with warning
- Handle large files (>100MB) with streaming chunker
- Graceful ChromaDB/embedding failure handling
- Import report: files processed, chunks, errors

---

## Stage 2: Knowledge Graph + Timeline + Fact Verification

**Requires:** Stage 1 complete, LLM API available.

### T2.1: Graph Data Models
- KGNode types: PERSON, CONCEPT, PROJECT, EVENT, DECISION
- KGEdge types: KNOWS, EXPERT_IN, DECIDED, RELATES_TO, CONTRADICTS
- TimelineEvent: event_type, timestamp, participants, version chain
- FactCheckRecord: claim, status (VERIFIED/PLAUSIBLE/CONTRADICTED/STALE)

### T2.2: Graph Store (NetworkX + SQLite)
- In-memory NetworkX with periodic SQLite serialization
- GraphStore: add_node(), add_edge(), bfs_traverse(hops=2)

### T2.3: NER Pipeline (rule + LLM)
- spaCy rule-based first pass (person/org/date)
- LLM refinement on high-confidence candidates
- Relation extraction for KNOWS/EXPERT_IN edges

### T2.4: Timeline Extraction
- Extract who-what-when triples with timestamps
- Version tracking: events can be superseded

### T2.5: Fact Verification Engine
- Cross-validate claims across multiple sources
- Mark contradictions (never delete, flag as CONTRADICTED)
- Confidence scoring: evidence_count, source_authority, recency

### T2.6: Hybrid Search + RRF Fusion
- Parallel: VectorSearch + GraphTraverse (BFS 2-hop) + FulltextSearch
- RRF fusion: reciprocal rank merge, no parameter tuning
- CLI: query --timeline for temporal view

---

## Stage 3: Personality Profiles + Insight + Inference

**Requires:** Stage 2 complete (knowledge graph + verified facts).

### T3.1: Skill Evidence Extraction
- Identify skill demonstrations from chat/problem-solving/proposals
- Aggregate evidence per person, score with confidence formula

### T3.2: Personality Profile Builder
- DecisionStyle: risk_preference, data_drivenness, speed, collaboration
- CommPattern: directness, technical_depth, assertiveness
- Cognitive bias identification from decision history

### T3.3: Persona Wiki + Query Integration
- Store personas in SQLite, link to KG Person nodes
- CLI: `myelin persona list`, `myelin persona show <name>`
- Query --persona-aware flag for personality-contextualized answers

### T3.4: Contradiction Resolution + Hidden Insights
- Auto-resolve contradictions (newer/higher-confidence wins, keep history)
- Pattern discovery across documents/decisions
- Hidden insights: implicit conclusions from explicit facts

### T3.5: Inference Chain Engine
- Traceable: premise -> InferenceStep -> conclusion
- Each step references evidence chunk IDs
- CLI: query --explain for chain output

---

## Stage 4: Automation + Memory Lifecycle

**Requires:** Stages 1-3 complete.

### T4.1: Nightly Consolidation (APScheduler)
- Pipeline: cluster -> discover_relations -> verify_facts -> resolve_contradictions -> distill_skills -> build_personas -> derive_insights -> update_weights
- Configurable schedule (default 02:00 daily)

### T4.2: Incremental Ingestion + Weight Decay
- File watcher: new/changed files only
- Node weight = age_decay x access_frequency x importance_boost
- Old nodes: rank lower, not deleted

### T4.3: Health Monitoring + Reports
- CLI: `myelin status` (storage, llm_calls, latency, graph_size)
- Consolidation report: entities, contradictions, insights
- Graceful degradation: LLM down -> rule-based fallback

---

## Dependencies

```
S-01 (self-contained) -> S-02 (needs S-01+LLM) -> S-03 (needs S-02) -> S-04 (needs all)
```

Each stage independently deployable and testable. Gate checkpoints between stages.
