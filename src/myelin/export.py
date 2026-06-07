from __future__ import annotations

from dataclasses import asdict
import html
import json
from pathlib import Path
from typing import Any

from myelin.graph.store import GraphStore
from myelin.search import SearchResult


def export_graph(graph_store: GraphStore, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = graph_payload(graph_store)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_graph_html(graph_store: GraphStore, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = graph_payload(graph_store)
    document = _render_graph_html(payload)
    path.write_text(document, encoding="utf-8")
    return path


def export_search_results(results: list[SearchResult], output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "results": [
            {
                **asdict(result),
                "metadata": dict(result.metadata),
            }
            for result in results
        ]
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def graph_payload(graph_store: GraphStore) -> dict[str, Any]:
    return {
        "nodes": [
            {
                "id": node_id,
                "type": str(data.get("type", "")),
                "name": str(data.get("name", "")),
                "properties": _dict(data.get("properties")),
            }
            for node_id, data in sorted(graph_store.graph.nodes(data=True), key=lambda item: str(item[0]))
        ],
        "edges": [
            {
                "source": source,
                "target": target,
                "type": str(data.get("type", key)),
                "properties": _dict(data.get("properties")),
            }
            for source, target, key, data in sorted(
                graph_store.graph.edges(keys=True, data=True),
                key=lambda item: (str(item[0]), str(item[1]), str(item[2])),
            )
        ],
    }


def _dict(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _render_graph_html(payload: dict[str, Any]) -> str:
    node_count = len(payload["nodes"])
    edge_count = len(payload["edges"])
    graph_json = html.escape(json.dumps(payload, ensure_ascii=False), quote=False)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Myelin Graph</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #172026;
      --muted: #59636b;
      --line: #d6dde2;
      --panel: #f6f8f9;
      --person: #1f7a8c;
      --concept: #6b5b95;
      --project: #2e7d32;
      --event: #b45f06;
      --decision: #a23b72;
      --other: #607d8b;
    }}
    body {{
      margin: 0;
      font-family: Arial, Helvetica, sans-serif;
      color: var(--ink);
      background: #ffffff;
    }}
    header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 14px 18px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
    }}
    h1 {{
      margin: 0;
      font-size: 18px;
      font-weight: 700;
      letter-spacing: 0;
    }}
    .stats {{
      color: var(--muted);
      font-size: 13px;
      white-space: nowrap;
    }}
    main {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) 300px;
      min-height: calc(100vh - 58px);
    }}
    .canvas {{
      min-height: 640px;
      overflow: hidden;
    }}
    aside {{
      border-left: 1px solid var(--line);
      padding: 14px;
      background: #fbfcfd;
    }}
    input {{
      width: 100%;
      box-sizing: border-box;
      padding: 9px 10px;
      border: 1px solid var(--line);
      border-radius: 6px;
      font-size: 14px;
    }}
    .legend {{
      display: grid;
      gap: 8px;
      margin-top: 14px;
      font-size: 13px;
      color: var(--muted);
    }}
    .legend span {{
      display: flex;
      align-items: center;
      gap: 8px;
    }}
    .swatch {{
      width: 10px;
      height: 10px;
      border-radius: 50%;
      display: inline-block;
    }}
    #details {{
      margin-top: 18px;
      font-size: 13px;
      color: var(--muted);
      line-height: 1.45;
      word-break: break-word;
    }}
    svg {{
      width: 100%;
      height: 100%;
      min-height: 640px;
      display: block;
      background: #fff;
    }}
    line {{
      stroke: #a8b3ba;
      stroke-width: 1.4;
      opacity: .75;
    }}
    .node circle {{
      stroke: #fff;
      stroke-width: 2;
      cursor: pointer;
    }}
    .node text {{
      font-size: 12px;
      fill: var(--ink);
      pointer-events: none;
    }}
    .edge-label {{
      font-size: 10px;
      fill: #6a737b;
      pointer-events: none;
    }}
    .hidden {{
      opacity: .08;
    }}
    @media (max-width: 760px) {{
      main {{
        grid-template-columns: 1fr;
      }}
      aside {{
        border-left: 0;
        border-top: 1px solid var(--line);
      }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>Myelin Graph</h1>
    <div class="stats">{node_count} nodes · {edge_count} edges</div>
  </header>
  <main>
    <section class="canvas">
      <svg id="graph" role="img" aria-label="Myelin knowledge graph visualization"></svg>
    </section>
    <aside>
      <input id="filter" type="search" placeholder="Filter nodes or edges">
      <div class="legend">
        <span><i class="swatch" style="background:var(--person)"></i>Person</span>
        <span><i class="swatch" style="background:var(--concept)"></i>Concept</span>
        <span><i class="swatch" style="background:var(--project)"></i>Project</span>
        <span><i class="swatch" style="background:var(--event)"></i>Event</span>
        <span><i class="swatch" style="background:var(--decision)"></i>Decision</span>
      </div>
      <div id="details">Select a node to inspect its properties.</div>
    </aside>
  </main>
  <script type="application/json" id="graph-data">{graph_json}</script>
  <script>
    const graph = JSON.parse(document.getElementById("graph-data").textContent);
    const svg = document.getElementById("graph");
    const details = document.getElementById("details");
    const width = 1100;
    const height = 720;
    svg.setAttribute("viewBox", `0 0 ${{width}} ${{height}}`);

    const colors = {{
      PERSON: "#1f7a8c",
      CONCEPT: "#6b5b95",
      PROJECT: "#2e7d32",
      EVENT: "#b45f06",
      DECISION: "#a23b72"
    }};
    const centerX = width / 2;
    const centerY = height / 2;
    const radius = Math.min(width, height) * 0.36;
    const nodes = graph.nodes.map((node, index) => {{
      const angle = (index / Math.max(1, graph.nodes.length)) * Math.PI * 2;
      return {{
        ...node,
        x: centerX + Math.cos(angle) * radius,
        y: centerY + Math.sin(angle) * radius
      }};
    }});
    const byId = new Map(nodes.map(node => [node.id, node]));

    function text(value) {{
      return document.createTextNode(value == null ? "" : String(value));
    }}
    function el(name, attrs = {{}}) {{
      const node = document.createElementNS("http://www.w3.org/2000/svg", name);
      for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
      return node;
    }}
    function matches(item, term) {{
      if (!term) return true;
      return JSON.stringify(item).toLowerCase().includes(term);
    }}
    function render(term = "") {{
      svg.innerHTML = "";
      const lower = term.toLowerCase().trim();
      const visibleNodeIds = new Set(nodes.filter(node => matches(node, lower)).map(node => node.id));
      const edgeLayer = el("g");
      const nodeLayer = el("g");
      svg.appendChild(edgeLayer);
      svg.appendChild(nodeLayer);

      for (const edge of graph.edges) {{
        const source = byId.get(edge.source);
        const target = byId.get(edge.target);
        if (!source || !target) continue;
        const visible = !lower || visibleNodeIds.has(edge.source) || visibleNodeIds.has(edge.target) || matches(edge, lower);
        const line = el("line", {{
          x1: source.x, y1: source.y, x2: target.x, y2: target.y,
          class: visible ? "" : "hidden"
        }});
        edgeLayer.appendChild(line);
        const label = el("text", {{
          x: (source.x + target.x) / 2,
          y: (source.y + target.y) / 2,
          class: visible ? "edge-label" : "edge-label hidden"
        }});
        label.appendChild(text(edge.type));
        edgeLayer.appendChild(label);
      }}

      for (const node of nodes) {{
        const visible = matches(node, lower);
        const group = el("g", {{ class: visible ? "node" : "node hidden" }});
        const circle = el("circle", {{
          cx: node.x,
          cy: node.y,
          r: 16,
          fill: colors[node.type] || "#607d8b"
        }});
        circle.addEventListener("click", () => {{
          details.innerHTML = `<strong>${{escapeHtml(node.name || node.id)}}</strong><br>${{escapeHtml(node.type)}}<br><br><code>${{escapeHtml(JSON.stringify(node.properties, null, 2))}}</code>`;
        }});
        const label = el("text", {{ x: node.x + 20, y: node.y + 4 }});
        label.appendChild(text(node.name || node.id));
        group.appendChild(circle);
        group.appendChild(label);
        nodeLayer.appendChild(group);
      }}
    }}
    function escapeHtml(value) {{
      return String(value).replace(/[&<>"']/g, ch => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}}[ch]));
    }}
    document.getElementById("filter").addEventListener("input", event => render(event.target.value));
    render();
  </script>
</body>
</html>
"""
