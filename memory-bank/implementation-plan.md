# Myelin — Implementation Plan

## Stage 1: File Ingestion + Vector Storage (Id Layer)

**Goal:** Import local files, chunk, embed, store in ChromaDB+FTS5, CLI search.
**Dependencies:** embedding model API (Ollama/remote), Python 3.10+.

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

## Stage 5: Productization + Real-World Validation

**Requires:** Stages 1-4 complete.

### T5.1: Real Ollama Validation Harness
- Create: scripts/verify_ollama.py
- Check Ollama health and configured embedding model availability
- Run: import sample file -> query sample text with real provider
- Verify: command exits 0 when model is available; prints actionable guidance when not

### T5.2: Sample Data + Demo Script
- Create: examples/sample_notes/
- Create: scripts/demo_cli.py
- Include representative notes for ingestion, timeline, persona, and explain flows
- Verify: demo script runs against fake provider without external model

### T5.3: User Documentation
- Update: readMe.md
- Document environment setup, install, CLI usage, config env vars, testing commands
- Include Ollama model setup and troubleshooting
- Verify: README includes import/query/status/persona examples

### T5.4: CLI Usability Polish
- Add clear error messages for missing paths, empty query, unavailable embedding provider
- Add `--version`
- Keep command interfaces backward compatible
- Verify: CLI help and error cases are user-readable

### T5.5: Packaging + Release Check
- Add: MANIFEST.in or pyproject package-data config for config.toml
- Verify editable install, CLI entrypoint, full test suite
- Verify: `python -m unittest discover -s tests -v` passes

### T5.6: Final Effect Validation Dataset
- Create: examples/effect_validation/
- Include multi-source realistic notes for decisions, meetings, chat, incidents, skills, contradictions, and timeline
- Create: scripts/validate_effects.py
- Validate: import, query, timeline, explain, persona-aware, skill extraction, contradiction/insight, health report
- Verify: validation script runs against fake provider and prints pass/fail summary

### T5.7: Effect Quality Gate + Continuous Improvement Loop
- Update: scripts/validate_effects.py
- Add per-check improvement guidance for failed validation items
- Create: reports/effect_validation_report.md
- Rule: if any validation check fails, treat project as not meeting acceptance and continue improving the failing module/data
- Verify: validation script writes report and exits non-zero on failed checks

---

## Stage 6: P1 Core Value Fixes

**Requires:** Stages 1-5 complete. Addresses post-implementation review gaps G-01, G-03, G-04, G-05 and P1 LLM integration.

### P1.1: Real Consolidation Pipeline
- Update: src/myelin/consolidation.py
- Connect parser/chunker data to NER -> GraphStore -> FactVerifier -> InsightEngine -> Skill/Profile builders
- Persist graph/persona outputs and return meaningful ConsolidationReport counts
- Verify: consolidation over effect_validation data produces entities, relations, facts, skills, personas, insights

### P1.2: LLM Refinement for NER and Personality
- Update: src/myelin/graph/ner.py
- Update: src/myelin/persona/profile.py
- Wire optional LLM provider into refinement/analysis with robust JSON parsing and rule fallback
- Verify: fake LLM refinement changes entities/profile while fallback remains deterministic

### P1.3: Dedup + Graph Search Result Fix
- Update: src/myelin/ingest/pipeline.py
- Update: src/myelin/search.py
- Add content hash dedup on import to prevent repeated chunks
- Return graph result names/properties instead of raw node IDs
- Verify: re-import does not duplicate chunks; graph search returns readable node text

### P1.4: Start Consolidation Scheduler
- Update: src/myelin/__main__.py
- Add CLI command to run consolidation once and to start scheduler
- Verify: run-once consolidation reports non-zero counts on validation data; scheduler can be constructed and started/stopped in tests

### P1.5: Ollama End-to-End Integration Gate
- Update: scripts/verify_ollama.py
- Add optional pull guidance, timeout controls, and clear pass/skip/fail semantics
- Verify: fake Ollama end-to-end still passes; real missing model exits with actionable guidance

---

## Dependencies

```
S-01 (self-contained) -> S-02 (needs S-01+LLM) -> S-03 (needs S-02) -> S-04 (needs all) -> S-05 (needs all) -> S-06 (P1 fixes)
```

---

## Stage 7: P2 LLM Depth + Runtime Efficiency

**Requires:** Stage 6 complete. Addresses remaining design-depth gaps for real LLM reasoning, skill/insight distillation, and query runtime overhead.

### P2.1: Anthropic-Compatible LLM Provider
- Create: src/myelin/providers/anthropic.py
- Update: src/myelin/providers/__init__.py
- Update: src/myelin/config.py
- Support DeepSeek Anthropic-compatible settings via environment variables only: ANTHROPIC_AUTH_TOKEN, ANTHROPIC_BASE_URL, ANTHROPIC_MODEL
- Verify: registry.get_llm("anthropic") returns provider; mocked Anthropic response parses text content

### P2.2: LLM-Driven Skill, Insight, and Inference
- Update: src/myelin/persona/skills.py
- Update: src/myelin/insights.py
- Update: src/myelin/inference.py
- Add LLM JSON extraction/reasoning paths with deterministic rule fallback
- Verify: fake LLM changes skill evidence, hidden insights, and inference chain conclusions

### P2.3: Config-Driven LLM Wiring in Consolidation
- Update: src/myelin/consolidation.py
- Wire configured LLM provider into NER, SkillExtractor, PersonalityProfileBuilder, and InsightEngine
- Keep graceful degradation when provider is unavailable
- Verify: fake LLM provider affects consolidation outputs while fallback remains stable

### P2.4: Query Store Reuse
- Update: src/myelin/__main__.py
- Cache VectorStore/FTSStore instances per db path inside the CLI process
- Verify: repeated query calls reuse store instances

---

## Stage 8: P3 Product Extensions

**Requires:** Stage 7 complete. Addresses remaining product extension gaps after core memory and LLM depth are complete.

### P3.1: Data Export
- Create: src/myelin/export.py
- Update: src/myelin/__main__.py
- Export graph nodes/edges as JSON
- Export query results as JSON
- Verify: CLI can export graph and query results to files

### P3.2: Graph Visualization
- Update: src/myelin/export.py
- Update: src/myelin/__main__.py
- Export graph nodes/edges as self-contained HTML visualization
- Include node labels, edge labels, graph stats, and text filtering
- Verify: CLI can export a graph HTML file with embedded graph data and SVG rendering code

### P3.3: Web UI
- Create: src/myelin/web.py
- Update: src/myelin/__main__.py
- Provide local dashboard with status, search, personas, graph overview, and export links
- Use Python standard library server to avoid extra runtime dependency
- Verify: HTTP endpoints return status/graph/persona data; CLI exposes `web` command

---

## Stage 9: P4 Reliability Polish

**Requires:** Stage 8 complete. Addresses remaining optional reliability polish after planned P1-P3 delivery is complete.

### P4.1: Import Recovery Hardening
- Update: src/myelin/ingest/pipeline.py
- Continue directory imports when parser, embedding, vector store, or fulltext store fails for one file/chunk
- Preserve strict `ingest_file()` behavior for direct single-file calls
- Verify: a failed chunk records an error while other files/chunks continue importing

### P4.2: Search Query Robustness
- Update: src/myelin/ingest/fts_store.py
- Sanitize natural-language fulltext queries before SQLite FTS5 MATCH
- Return no results for empty/punctuation-only queries instead of raising
- Verify: queries containing quotes, colons, parentheses, and punctuation do not crash search

### P4.3: Runtime Process Polish
- Update: src/myelin/web.py
- Update: src/myelin/__main__.py
- Add Web readiness endpoint and optional PID/runtime metadata file
- Improve CLI visibility for long-running local Web server startup
- Verify: readiness API returns process metadata; CLI can write runtime metadata

### P4.4: Web Search Alignment
- Update: src/myelin/web.py
- Align Web search with CLI hybrid retrieval when embedding provider is available
- Fall back to fulltext search when embedding/vector search is unavailable
- Verify: Web search uses hybrid results with fake embeddings and still returns FTS results on embedding failure

---

## Stage 10: P5 Delivery Polish

**Requires:** Stage 9 complete. Focuses on delivery readiness, operator ergonomics, and maintainability after planned MVP completion.

### P5.1: Documentation Closeout
- Update: readMe.md
- Document environment setup, editable install, import/query/persona/status/consolidate usage
- Document `web`, `export graph-html`, `--runtime-file`, and DeepSeek/Anthropic-compatible configuration
- Verify: README includes runnable examples for the new delivery-facing commands

### P5.2: Web UI Depth
- Update: src/myelin/web.py
- Update: src/myelin/__main__.py
- Add search explanation chain view, persona detail page, embedded graph HTML preview, and one-click consolidation trigger
- Verify: Web endpoints/pages cover explanations, persona details, graph preview, and consolidation action

### P5.3: Async and Runtime Unification
- Update: src/myelin/__main__.py
- Update: runtime helper modules as needed
- Reduce scattered `asyncio.run()` wrappers behind a more unified runtime execution layer
- Verify: CLI commands still pass and shared runtime helpers are exercised in tests

### P5.4: Release Shape
- Create: Windows-friendly startup scripts and release notes as needed
- Update: runtime metadata cleanup behavior and packaging/deployment instructions
- Verify: one-command startup path is documented and runtime file lifecycle is covered

---

## Stage 11: P6 Critical Fixes and Optimizations

**Requires:** Stage 10 complete. Focuses on post-audit correctness fixes, security hardening, and targeted performance cleanup without changing public interfaces.

### P6.1: Critical Scheduler, Security, Parsing, and Runtime Optimizations
- Update: src/myelin/__main__.py
- Update: src/myelin/providers/anthropic.py
- Create: shared JSON parsing helper module as needed and route inference/ner/profile/skills/insights through it
- Update: src/myelin/config.py
- Update: src/myelin/ingest/store.py
- Update: src/myelin/health.py
- Update: src/myelin/consolidation.py
- Update: related tests
- Fix: scheduler lifecycle bug in `consolidate start`
- Fix: avoid duplicate Anthropic auth headers
- Refactor: extract duplicated `_loads_json_object()` helper into shared module
- Refactor: replace frozen mutable-init `Config` pattern with a clearer mutable or builder-based approach
- Optimize: write to Chroma only when `use_chroma=True`
- Optimize: avoid loading full graph into memory for health counts only
- Optimize: build persona profiles concurrently during consolidation
- Verify: targeted and full test suite pass; effect validation remains green

---

Each stage independently deployable and testable. Gate checkpoints between stages.
