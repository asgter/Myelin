from __future__ import annotations

from dataclasses import dataclass

from myelin.graph.store import GraphStore
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.store import VectorStore


@dataclass(frozen=True)
class SearchResult:
    result_id: str
    text: str
    source: str
    score: float
    metadata: dict[str, str]


class HybridSearchEngine:
    def __init__(
        self,
        vector_store: VectorStore,
        fts_store: FTSStore,
        graph_store: GraphStore | None = None,
        rrf_k: int = 60,
    ) -> None:
        self.vector_store = vector_store
        self.fts_store = fts_store
        self.graph_store = graph_store
        self.rrf_k = rrf_k

    def search(
        self,
        query_text: str,
        query_embedding: list[float],
        graph_start_id: str | None = None,
        top_k: int = 5,
    ) -> list[SearchResult]:
        ranked_lists: list[list[SearchResult]] = [
            [
                SearchResult(item.chunk_id, item.text, "vector", item.score, item.metadata)
                for item in self.vector_store.search(query_embedding, top_k=top_k)
            ],
            [
                SearchResult(item.chunk_id, item.text, "fulltext", -item.score, item.metadata)
                for item in self.fts_store.search(query_text, top_k=top_k)
            ],
        ]
        if self.graph_store is not None and graph_start_id:
            ranked_lists.append(
                [
                    _graph_result(self.graph_store, node_id)
                    for node_id in self.graph_store.bfs_traverse(graph_start_id, hops=2)
                ]
            )
        return self._rrf_fuse(ranked_lists, top_k)

    def _rrf_fuse(self, ranked_lists: list[list[SearchResult]], top_k: int) -> list[SearchResult]:
        scores: dict[str, float] = {}
        best: dict[str, SearchResult] = {}
        for ranked in ranked_lists:
            for rank, item in enumerate(ranked, start=1):
                scores[item.result_id] = scores.get(item.result_id, 0.0) + 1.0 / (self.rrf_k + rank)
                if item.result_id not in best or item.score > best[item.result_id].score:
                    best[item.result_id] = item
        fused = [
            SearchResult(
                result_id=result_id,
                text=best[result_id].text,
                source=best[result_id].source,
                score=score,
                metadata=best[result_id].metadata,
            )
            for result_id, score in scores.items()
        ]
        return sorted(fused, key=lambda item: item.score, reverse=True)[:top_k]


def _graph_result(graph_store: GraphStore, node_id: str) -> SearchResult:
    data = graph_store.graph.nodes.get(node_id, {})
    name = str(data.get("name") or node_id)
    node_type = str(data.get("type") or "UNKNOWN")
    properties = data.get("properties") if isinstance(data.get("properties"), dict) else {}
    text = f"{name} ({node_type})"
    if properties:
        rendered = ", ".join(f"{key}={value}" for key, value in sorted(properties.items()))
        text = f"{text}: {rendered}"
    metadata = {str(key): str(value) for key, value in properties.items()}
    metadata["node_id"] = node_id
    metadata["node_type"] = node_type
    return SearchResult(node_id, text, "graph", 1.0, metadata)
