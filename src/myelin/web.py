from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import parse_qs, urlparse

from myelin.config import Config
from myelin.consolidation import ConsolidationEngine, NightlyConsolidationScheduler
from myelin.export import export_graph_html, graph_payload
from myelin.graph.store import GraphStore
from myelin.health import HealthMonitor
from myelin.inference import InferenceChainEngine
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.store import VectorStore
from myelin.persona.store import PersonaStore
from myelin.providers import registry
from myelin.providers.base import LLMProvider
from myelin.runtime import run_sync
from myelin.search import HybridSearchEngine, SearchResult


def runtime_metadata(config: Config, host: str, port: int) -> dict[str, object]:
    return {
        "pid": os.getpid(),
        "host": host,
        "port": port,
        "url": f"http://{host}:{port}",
        "db_dir": str(config.db_dir),
    }


def write_runtime_metadata(path: str | Path, metadata: dict[str, object]) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def remove_runtime_metadata(path: str | Path) -> None:
    output = Path(path)
    output.unlink(missing_ok=True)


def build_dashboard_state(config: Config | None = None) -> dict[str, object]:
    config = config or Config()
    health = HealthMonitor(config).report()
    graph_store = GraphStore(config.db_dir / "graph.db")
    personas = PersonaStore(config.db_dir / "personas.db").list()
    graph = graph_payload(graph_store)
    return {
        "health": {
            "db_dir": str(health.db_dir),
            "storage_bytes": health.storage_bytes,
            "llm_provider": health.llm_provider,
            "embedding_provider": health.embedding_provider,
            "graph_nodes": health.graph_nodes,
            "graph_edges": health.graph_edges,
            "degradation": health.degradation,
        },
        "graph": {
            "nodes": graph["nodes"][:50],
            "edges": graph["edges"][:50],
            "node_count": len(graph["nodes"]),
            "edge_count": len(graph["edges"]),
        },
        "personas": personas[:50],
    }


def search_fulltext(config: Config, query: str, top_k: int = 10) -> list[dict[str, object]]:
    return [_result_dict(result) for result in search_memory_results(config, query, top_k=top_k, force_fulltext=True)]


def search_memory(config: Config, query: str, top_k: int = 10) -> list[dict[str, object]]:
    return [_result_dict(result) for result in search_memory_results(config, query, top_k=top_k)]


def search_memory_results(
    config: Config,
    query: str,
    top_k: int = 10,
    force_fulltext: bool = False,
) -> list[SearchResult]:
    if not query.strip():
        return []
    if force_fulltext:
        return _search_fulltext_results(config, query, top_k=top_k)
    try:
        provider_cls = registry.get_embedding(config.embedding_provider)
        embedding_provider = provider_cls(config)
        embedding = _embed_sync(embedding_provider, query)
        return HybridSearchEngine(
            VectorStore(config.db_dir, use_chroma=False),
            FTSStore(config.db_dir / "fulltext.db"),
        ).search(query, embedding, top_k=top_k)
    except Exception:
        return _search_fulltext_results(config, query, top_k=top_k)


def build_explanation(config: Config, query: str, results: list[SearchResult]) -> dict[str, object] | None:
    if not query.strip() or not results:
        return None
    chain = _build_inference_sync(InferenceChainEngine(_build_llm_provider(config)), query, results)
    return {
        "question": chain.question,
        "final_conclusion": chain.final_conclusion,
        "steps": [
            {
                "premise": step.premise,
                "conclusion": step.conclusion,
                "evidence_chunk_ids": list(step.evidence_chunk_ids),
            }
            for step in chain.steps
        ],
    }


def render_dashboard(
    state: dict[str, object],
    query: str = "",
    results: list[dict[str, object]] | None = None,
    explanation: dict[str, object] | None = None,
    notice: str = "",
    explain_enabled: bool = False,
) -> str:
    results = results or []
    health = state["health"]
    graph = state["graph"]
    personas = state["personas"]
    result_items = "\n".join(
        f"""
        <article class="result">
          <div class="meta">
            id={_escape(str(item.get("id", "")))} |
            channel={_escape(str(item.get("channel", "")))} |
            score={float(item.get("score", 0.0)):.3f}
          </div>
          <p>{_escape(str(item.get("text", "")))}</p>
        </article>
        """
        for item in results
    )
    persona_items = "\n".join(
        f'<li><a href="/persona?name={_escape_attr(str(person))}">{_escape(str(person))}</a><span>detail</span></li>'
        for person in personas
    ) or "<li>No personas yet</li>"
    node_items = "\n".join(
        f"<li><strong>{_escape(str(node.get('name', '')))}</strong><span>{_escape(str(node.get('type', '')))}</span></li>"
        for node in graph["nodes"]
    )
    explanation_html = _render_explanation(explanation)
    notice_html = f'<div class="notice">{_escape(notice)}</div>' if notice else ""
    explain_checked = "checked" if explain_enabled else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Myelin Workspace</title>
  <style>
    :root {{
      --ink: #182026;
      --muted: #66727a;
      --line: #d7dde2;
      --panel: #f6f8f9;
      --accent: #1f7a8c;
      --accent-2: #7a5c2e;
      --good: #2e7d32;
      --notice: #eef7f9;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      font-family: Arial, Helvetica, sans-serif;
      background: #fff;
    }}
    header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 14px 20px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    h1 {{ margin: 0; font-size: 19px; letter-spacing: 0; }}
    main {{
      display: grid;
      grid-template-columns: 260px minmax(0, 1fr) 320px;
      min-height: calc(100vh - 57px);
    }}
    aside, section {{ padding: 16px; }}
    aside {{ border-right: 1px solid var(--line); background: #fbfcfd; }}
    .right {{ border-left: 1px solid var(--line); border-right: 0; }}
    h2 {{ margin: 0 0 10px; font-size: 15px; letter-spacing: 0; }}
    .metric {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 10px;
      padding: 8px 0;
      border-bottom: 1px solid var(--line);
      font-size: 13px;
    }}
    .metric span:first-child {{ color: var(--muted); }}
    form {{
      display: flex;
      gap: 8px;
      margin-bottom: 14px;
      align-items: center;
      flex-wrap: wrap;
    }}
    input[type="search"], input[type="text"] {{
      flex: 1;
      min-width: 0;
      padding: 10px 11px;
      border: 1px solid var(--line);
      border-radius: 6px;
      font-size: 14px;
    }}
    button, a.button {{
      border: 1px solid var(--accent);
      border-radius: 6px;
      background: var(--accent);
      color: #fff;
      padding: 10px 12px;
      font-size: 14px;
      text-decoration: none;
      cursor: pointer;
    }}
    .toolbar {{
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }}
    .toolbar a.button,
    .toolbar button {{
      background: #fff;
      color: var(--accent);
    }}
    .toolbar form {{
      margin: 0;
    }}
    .toggle {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      color: var(--muted);
      font-size: 13px;
    }}
    .notice {{
      margin-bottom: 14px;
      padding: 12px;
      border: 1px solid #b9d8de;
      border-radius: 8px;
      background: var(--notice);
      color: var(--ink);
      font-size: 13px;
    }}
    .result, .panel {{
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      margin-bottom: 10px;
    }}
    .result p {{ margin: 6px 0 0; line-height: 1.45; }}
    .meta {{ color: var(--muted); font-size: 12px; }}
    ul {{
      list-style: none;
      padding: 0;
      margin: 0;
      display: grid;
      gap: 8px;
    }}
    li {{
      display: flex;
      justify-content: space-between;
      gap: 10px;
      border-bottom: 1px solid var(--line);
      padding-bottom: 7px;
      font-size: 13px;
    }}
    li span {{ color: var(--muted); }}
    li a {{
      color: var(--accent);
      text-decoration: none;
    }}
    .empty {{
      color: var(--muted);
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 18px;
    }}
    .step {{
      padding-top: 10px;
      margin-top: 10px;
      border-top: 1px solid var(--line);
    }}
    .step:first-child {{
      padding-top: 0;
      margin-top: 0;
      border-top: 0;
    }}
    @media (max-width: 900px) {{
      main {{ grid-template-columns: 1fr; }}
      aside, .right {{ border: 0; border-bottom: 1px solid var(--line); }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>Myelin Workspace</h1>
    <div class="meta">{_escape(str(health["db_dir"]))}</div>
  </header>
  <main>
    <aside>
      <h2>Status</h2>
      <div class="metric"><span>Storage</span><strong>{int(health["storage_bytes"])}</strong></div>
      <div class="metric"><span>Graph nodes</span><strong>{int(health["graph_nodes"])}</strong></div>
      <div class="metric"><span>Graph edges</span><strong>{int(health["graph_edges"])}</strong></div>
      <div class="metric"><span>LLM</span><strong>{_escape(str(health["llm_provider"]))}</strong></div>
      <div class="metric"><span>Embedding</span><strong>{_escape(str(health["embedding_provider"]))}</strong></div>
    </aside>
    <section>
      <div class="toolbar">
        <a class="button" href="/api/status">Status JSON</a>
        <a class="button" href="/api/graph">Graph JSON</a>
        <a class="button" href="/api/personas">Personas JSON</a>
        <a class="button" href="/graph-preview">Graph Preview</a>
        <form method="post" action="/actions/consolidate">
          <button type="submit">Run Consolidation</button>
        </form>
      </div>
      {notice_html}
      <form method="get" action="/">
        <input type="search" name="q" value="{_escape(query)}" placeholder="Search local memory">
        <label class="toggle">
          <input type="checkbox" name="explain" value="1" {explain_checked}>
          Explain
        </label>
        <button type="submit">Search</button>
      </form>
      {result_items if results else '<div class="empty">No search results yet.</div>'}
      {explanation_html}
    </section>
    <aside class="right">
      <h2>Personas</h2>
      <ul>{persona_items}</ul>
      <h2 style="margin-top:18px">Graph</h2>
      <div class="metric"><span>Total nodes</span><strong>{int(graph["node_count"])}</strong></div>
      <div class="metric"><span>Total edges</span><strong>{int(graph["edge_count"])}</strong></div>
      <ul style="margin-top:10px">{node_items}</ul>
    </aside>
  </main>
</body>
</html>
"""


def render_persona_detail(person: str, profile: dict[str, object]) -> str:
    decision = profile.get("decision_style", {})
    communication = profile.get("communication", {})
    biases = profile.get("cognitive_biases", [])
    bias_items = "".join(f"<li>{_escape(str(item))}</li>" for item in biases) if isinstance(biases, list) and biases else "<li>None</li>"
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Persona: {_escape(person)}</title>
  <style>
    body {{ margin: 0; font-family: Arial, Helvetica, sans-serif; color: #182026; background: #fff; }}
    main {{ max-width: 920px; margin: 0 auto; padding: 24px; }}
    a {{ color: #1f7a8c; text-decoration: none; }}
    h1 {{ margin: 0 0 14px; font-size: 24px; }}
    h2 {{ margin: 18px 0 10px; font-size: 16px; }}
    .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
    .panel {{ border: 1px solid #d7dde2; border-radius: 8px; padding: 14px; }}
    .metric {{ display: grid; grid-template-columns: 1fr auto; gap: 10px; padding: 7px 0; border-bottom: 1px solid #d7dde2; }}
    .metric:last-child {{ border-bottom: 0; }}
    .metric span:first-child {{ color: #66727a; }}
    ul {{ margin: 0; padding-left: 18px; }}
    @media (max-width: 720px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <main>
    <p><a href="/">Back to workspace</a></p>
    <h1>{_escape(person)}</h1>
    <div class="grid">
      <section class="panel">
        <h2>Decision Style</h2>
        {_metric("Risk preference", decision.get("risk_preference", 0.0))}
        {_metric("Data drivenness", decision.get("data_drivenness", 0.0))}
        {_metric("Speed", decision.get("speed", 0.0))}
        {_metric("Collaboration", decision.get("collaboration", 0.0))}
      </section>
      <section class="panel">
        <h2>Communication</h2>
        {_metric("Directness", communication.get("directness", 0.0))}
        {_metric("Technical depth", communication.get("technical_depth", 0.0))}
        {_metric("Assertiveness", communication.get("assertiveness", 0.0))}
      </section>
    </div>
    <section class="panel" style="margin-top:12px">
      <h2>Cognitive Biases</h2>
      <ul>{bias_items}</ul>
    </section>
  </main>
</body>
</html>
"""


def render_graph_preview(graph_html: str) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Myelin Graph Preview</title>
  <style>
    body {{ margin: 0; font-family: Arial, Helvetica, sans-serif; color: #182026; background: #fff; }}
    header {{ display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid #d7dde2; background: #f6f8f9; }}
    a {{ color: #1f7a8c; text-decoration: none; }}
    iframe {{ display: block; width: 100%; height: calc(100vh - 57px); border: 0; }}
  </style>
</head>
<body>
  <header>
    <strong>Graph Preview</strong>
    <a href="/">Back to workspace</a>
  </header>
  <iframe srcdoc="{_escape_attr(graph_html)}" title="Myelin graph preview"></iframe>
</body>
</html>
"""


def serve(config: Config | None = None, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    config = config or Config()
    metadata = runtime_metadata(config, host, port)

    class MyelinHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/ready":
                self._json({"status": "ok", **metadata})
                return
            if parsed.path == "/api/status":
                self._json(build_dashboard_state(config)["health"])
                return
            if parsed.path == "/api/graph":
                self._json(graph_payload(GraphStore(config.db_dir / "graph.db")))
                return
            if parsed.path == "/api/personas":
                self._json({"personas": PersonaStore(config.db_dir / "personas.db").list()})
                return
            if parsed.path == "/api/persona":
                person = parse_qs(parsed.query).get("name", [""])[0]
                profile = PersonaStore(config.db_dir / "personas.db").get(person)
                if profile is None:
                    self.send_error(404, "Persona not found")
                    return
                self._json(profile)
                return
            if parsed.path == "/api/explain":
                query = parse_qs(parsed.query).get("q", [""])[0]
                results = search_memory_results(config, query)
                self._json(build_explanation(config, query, results) or {"question": query, "steps": [], "final_conclusion": ""})
                return
            if parsed.path == "/persona":
                person = parse_qs(parsed.query).get("name", [""])[0]
                profile = PersonaStore(config.db_dir / "personas.db").get(person)
                if profile is None:
                    self.send_error(404, "Persona not found")
                    return
                self._html(render_persona_detail(person, profile))
                return
            if parsed.path == "/graph-preview":
                self._html(render_graph_preview(_graph_preview_html(config)))
                return
            if parsed.path != "/":
                self.send_error(404)
                return
            query = parse_qs(parsed.query).get("q", [""])[0]
            explain_enabled = parse_qs(parsed.query).get("explain", [""])[0] == "1"
            state = build_dashboard_state(config)
            raw_results = search_memory_results(config, query)
            explanation = build_explanation(config, query, raw_results) if explain_enabled else None
            self._html(render_dashboard(state, query, [_result_dict(result) for result in raw_results], explanation, explain_enabled=explain_enabled))

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/actions/consolidate":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            form_data = parse_qs(self.rfile.read(length).decode("utf-8")) if length else {}
            query = form_data.get("q", [""])[0]
            explain_enabled = form_data.get("explain", [""])[0] == "1"
            report = NightlyConsolidationScheduler(ConsolidationEngine(config=config)).run_once()
            notice = (
                "Consolidation complete: "
                f"files={report.files_processed}, relations={report.relations}, facts={report.facts_verified}, "
                f"skills={report.skills}, personas={report.personas}, insights={report.insights}"
            )
            state = build_dashboard_state(config)
            raw_results = search_memory_results(config, query)
            explanation = build_explanation(config, query, raw_results) if explain_enabled else None
            self._html(render_dashboard(state, query, [_result_dict(result) for result in raw_results], explanation, notice, explain_enabled))

        def log_message(self, format: str, *args) -> None:
            return

        def _json(self, payload: object) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _html(self, body_text: str) -> None:
            body = body_text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return ThreadingHTTPServer((host, port), MyelinHandler)


def _build_llm_provider(config: Config) -> LLMProvider | None:
    try:
        provider_cls = registry.get_llm(config.llm_provider)
    except KeyError:
        return None
    try:
        return provider_cls(config)
    except Exception:
        return None


def _build_inference_sync(engine: InferenceChainEngine, question: str, results: list[SearchResult]):
    return run_sync(engine.build_async(question, results))


def _embed_sync(embedding_provider: object, text: str) -> list[float]:
    return run_sync(embedding_provider.embed(text))


def _escape(value: str) -> str:
    return html.escape(value, quote=True)


def _escape_attr(value: str) -> str:
    return html.escape(value, quote=True)


def _graph_preview_html(config: Config) -> str:
    graph_store = GraphStore(config.db_dir / "graph.db")
    with tempfile.NamedTemporaryFile("w+", encoding="utf-8", suffix=".html", delete=False) as handle:
        preview_path = Path(handle.name)
    try:
        export_graph_html(graph_store, preview_path)
        return preview_path.read_text(encoding="utf-8")
    finally:
        preview_path.unlink(missing_ok=True)


def _metric(label: str, value: object) -> str:
    try:
        rendered = f"{float(value):.2f}"
    except (TypeError, ValueError):
        rendered = str(value)
    return f'<div class="metric"><span>{_escape(label)}</span><strong>{_escape(rendered)}</strong></div>'


def _render_explanation(explanation: dict[str, object] | None) -> str:
    if not explanation:
        return ""
    steps = explanation.get("steps", [])
    step_html = ""
    if isinstance(steps, list):
        step_html = "\n".join(
            f"""
            <div class="step">
              <div class="meta">Evidence: {", ".join(_escape(str(item)) for item in step.get("evidence_chunk_ids", [])) if isinstance(step, dict) else ""}</div>
              <p><strong>Premise:</strong> {_escape(str(step.get("premise", ""))) if isinstance(step, dict) else ""}</p>
              <p><strong>Conclusion:</strong> {_escape(str(step.get("conclusion", ""))) if isinstance(step, dict) else ""}</p>
            </div>
            """
            for step in steps
            if isinstance(step, dict)
        )
    return f"""
    <section class="panel">
      <h2>Explanation</h2>
      <p>{_escape(str(explanation.get("final_conclusion", "")))}</p>
      {step_html or '<div class="empty">No explanation steps available.</div>'}
    </section>
    """


def _result_dict(result: SearchResult) -> dict[str, object]:
    return {
        "id": result.result_id,
        "text": result.text,
        "score": result.score,
        "metadata": result.metadata,
        "channel": result.source,
    }


def _search_fulltext_results(config: Config, query: str, top_k: int) -> list[SearchResult]:
    try:
        results = FTSStore(config.db_dir / "fulltext.db").search(query, top_k=top_k)
    except Exception:
        return []
    return [
        SearchResult(result.chunk_id, result.text, "fulltext", result.score, result.metadata)
        for result in results
    ]
