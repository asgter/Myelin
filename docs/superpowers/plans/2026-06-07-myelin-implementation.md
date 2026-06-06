# Myelin Implementation Plan

## Stage 1: File Ingestion + Vector Storage

### Task 1.1: Project Scaffold

Files:
- Create: src/myelin/__init__.py
- Create: src/myelin/__main__.py

"""toml"""
[project]
name = "myelin"
dependencies = [
    "typer>=0.9",
    "chromadb>=0.4.0",
]
"""

### Task 1.2: Configuration Management

File: src/myelin/config.py

"""python"""
import os
from pathlib import Path

class Config:
    def __init__(self):
        self.data_dir = Path("./data")
        self.llm_provider = "ollama")

"""

### Task 1.3: Provider Interface

Files: providers/base.py, providers/__init__.py

---

## Stage 2: Knowledge Graph + Timeline + Fact Verification

Requires: Stage 1 + LLM API.

Key modules:
- NER pipeline: spaCy + LLM refinement
- NetworkX graph + SQLite persistence
- Timeline event extraction
- Fact cross-verification engine
- Hybrid search: Vector + Graph + Fulltext

---

## Stage 3: Personality Profiles + Insight Distillation

Requires: Stage 2.

Key modules:
- Skill evidence extraction and scoring
- Personality profile builder
- Hidden insight discovery
- Inference chain tracing

---

## Stage 4: Automation + Memory Lifecycle

Requires: Stages 1-3.

Key modules:
- APScheduler nightly consolidation
- Incremental file watcher
- Weight decay algorithm
- Health monitoring

---

## Next Steps

1. Implement S-01 (this plan)
2. Review + gate before S-02
3. S-02 depends on S-01 completion
4. S-03 depends on S-02 completion
5. S-04 depends on S-01..S-03
