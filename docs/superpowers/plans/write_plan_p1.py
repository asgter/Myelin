"""Write implementation plan - Part 1: Header + Project scaffold"""
import pathlib

content = r'''# Myelin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build Myelin - a personal knowledge system that ingests local files, builds vector/search indices, constructs a knowledge graph with timeline facts, verifies information, generates personality profiles, distills insights, and runs automated nightly consolidation.

**Architecture:** Four sequential stages. S-01 builds the Id layer (file -> chunk -> vector + fulltext search with CLI). S-02 adds the Ego layer (NER + knowledge graph + timeline facts + fact verification). S-03 adds the Superego layer (skill distillation + personality profiles + inference chains). S-04 adds automation (nightly consolidation + weight decay + monitoring). All LLM/embedding providers use pluggable interfaces.

**Tech Stack:** Python 3.11+, Typer (CLI), ChromaDB (vectors), SQLite + FTS5 (fulltext), NetworkX (graph), APScheduler (tasks), Pydantic (models).

**Architecture ref:** `.workflow_artifacts/myelin/architecture.md`

---

## Stage 1: 文件解析 + 向量存储（本我层底层）

Creates the foundation: ingest local files, chunk text, generate embeddings, store in ChromaDB + FTS5, provide CLI search.

### Task 1.1: Project Scaffold

**Files:**
- Create: `src/myelin/__init__.py`
- Create: `src/myelin/__main__.py`
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `.gitignore`

- [ ] **Step 1: Create pyproject.toml**

```toml
[project]
name = "myelin"
version = "0.1.0"
description = "Personal knowledge myelin system"
requires-python = ">=3.11"
dependencies = [
    "typer>=0.9",
    "chromadb>=0.4.0",
    "sqlite-utils>=3.0",
    "networkx>=3.0",
    "pydantic>=2.0",
    "apscheduler>=3.10",
    "numpy>=1.24",
    "tomli>=2.0",
    "sentence-transformers>=2.2",
]

[project.scripts]
myelin = "myelin.__main__:app"
```

- [ ] **Step 2: Create requirements.txt**

```
-r src/myelin/requirements.txt
```

- [ ] **Step 3: Create __init__.py**

```python
"""Myelin - Personal knowledge myelin system."""
__version__ = "0.1.0"
```

- [ ] **Step 4: Create __main__.py (CLI entry point)**

```python
"""Myelin CLI entry point."""
import typer

app = typer.Typer(name="myelin", help="Personal knowledge myelin system")


@app.command()
def import_files(
    path: str = typer.Argument(..., help="File or directory path to import"),
    recursive: bool = typer.Option(True, "--recursive", "-r", help="Recurse into subdirectories"),
):
    """Import knowledge files into Myelin."""
    typer.echo(f"Importing: {path}")


@app.command()
def query(
    question: str = typer.Argument(..., help="Natural language query"),
    top_k: int = typer.Option(10, "--top-k", "-k", help="Number of results"),
):
    """Query your knowledge base."""
    typer.echo(f"Query: {question}")


@app.command()
def status():
    """Show system status."""
    typer.echo("Myelin status: running")


if __name__ == "__main__":
    app()
```

- [ ] **Step 5: Create .gitignore**

```
data/
**/*.db
**/*.chroma
__pycache__/
.env
.myelin/
```

- [ ] **Step 6: Verify CLI works**

Run: `python -m myelin --help`
Expected: shows import, query, status commands
'''

p = pathlib.Path(r"D:\Projects\cxmt\diting\docs\superpowers\plans\2026-06-07-myelin-implementation.md")
p.write_text(content, encoding="utf-8")
print(f"Part 1 written: {len(content)} chars")
