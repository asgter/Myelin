from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
import tempfile

from myelin.config import Config
from myelin.graph.fact_verifier import Evidence, FactVerificationEngine
from myelin.graph.models import FactStatus
from myelin.graph.ner import NERPipeline
from myelin.graph.timeline import TimelineExtractor
from myelin.health import HealthMonitor
from myelin.inference import InferenceChainEngine
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.pipeline import IngestionPipeline
from myelin.ingest.store import VectorStore
from myelin.insights import InsightEngine
from myelin.persona.profile import PersonalityProfileBuilder
from myelin.persona.skills import SkillAggregator, SkillEvidenceExtractor
from myelin.persona.store import PersonaStore
from myelin.providers import registry
from myelin.search import HybridSearchEngine


class EffectEmbeddingProvider:
    def __init__(self, config=None) -> None:
        pass

    async def embed(self, text: str) -> list[float]:
        lower = text.lower()
        terms = [
            "vector",
            "search",
            "retrieval",
            "sqlite",
            "dependency",
            "delay",
            "alice",
            "bob",
            "decision",
            "expert",
        ]
        return [float(lower.count(term)) for term in terms] + [float(len(text) % 997)]


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str
    expectation: str
    improvement: str


def main() -> int:
    registry.register_embedding("effect", EffectEmbeddingProvider)
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "examples" / "effect_validation"
    report_path = root / "reports" / "effect_validation_report.md"
    checks: list[Check] = []

    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ["MYELIN_DB_DIR"] = str(Path(temp_dir) / "db")
        os.environ["MYELIN_EMBEDDING_PROVIDER"] = "effect"
        config = Config()
        provider = EffectEmbeddingProvider()
        vector_store = VectorStore(config.db_dir, use_chroma=False)
        fts_store = FTSStore(config.db_dir / "fulltext.db")
        pipeline = IngestionPipeline(provider, vector_store, fts_store)

        result = pipeline.ingest_directory_sync(data_dir)
        checks.append(
            Check(
                "import",
                result.files_processed == 8 and result.chunks >= 8,
                f"{result.files_processed} files, {result.chunks} chunks",
                "All 8 validation files are ingested and produce chunks.",
                "Improve parser/chunker/pipeline error handling or fix validation data format.",
            )
        )

        search = HybridSearchEngine(vector_store, fts_store)
        retrieval_results = search.search("vector retrieval architecture", asyncio.run(provider.embed("vector retrieval architecture")), top_k=3)
        checks.append(
            Check(
                "query",
                any("hybrid vector search" in item.text.lower() for item in retrieval_results),
                f"{len(retrieval_results)} results",
                "Hybrid retrieval returns the vector-search decision evidence.",
                "Tune embedding/search fusion or enrich decision validation data.",
            )
        )

        timeline_events = []
        for item in retrieval_results:
            timeline_events.extend(TimelineExtractor().extract(item.text))
        checks.append(
            Check(
                "timeline",
                any(event.event_type == "decision" for event in timeline_events),
                f"{len(timeline_events)} events",
                "Timeline extraction finds at least one decision event.",
                "Improve TimelineExtractor label parsing or add clearer dated decision examples.",
            )
        )

        chain = InferenceChainEngine().build("why hybrid retrieval?", retrieval_results)
        checks.append(
            Check(
                "explain",
                bool(chain.steps and chain.steps[0].evidence_chunk_ids),
                f"{len(chain.steps)} steps",
                "Explain mode returns evidence-backed inference steps.",
                "Improve InferenceChainEngine evidence propagation from search results.",
            )
        )

        all_text = "\n".join(path.read_text(encoding="utf-8") for path in data_dir.glob("*.md"))
        ner_result = asyncio.run(NERPipeline().extract(all_text))
        checks.append(
            Check(
                "ner",
                len(ner_result.nodes) >= 4 and len(ner_result.edges) >= 1,
                f"{len(ner_result.nodes)} nodes, {len(ner_result.edges)} edges",
                "NER extracts multiple entities and at least one relation.",
                "Improve rule patterns or add LLM refinement for entity/relation extraction.",
            )
        )

        skill_evidence = SkillEvidenceExtractor().extract(all_text, "effect_validation")
        skill_profiles = SkillAggregator().aggregate(skill_evidence)
        checks.append(
            Check(
                "skills",
                any(profile.person == "Alice" for profile in skill_profiles),
                f"{len(skill_profiles)} profiles",
                "Skill extraction identifies Alice skill evidence.",
                "Improve SkillEvidenceExtractor patterns or add more explicit skill evidence.",
            )
        )

        profile = PersonalityProfileBuilder().build("Alice", [all_text])
        PersonaStore(config.db_dir / "personas.db").save(profile, "person:alice")
        personas = PersonaStore(config.db_dir / "personas.db").list()
        checks.append(
            Check(
                "persona",
                "Alice" in personas and profile.decision_style.data_drivenness > 0.5,
                ", ".join(personas),
                "Persona profile stores Alice and captures data-driven style.",
                "Improve PersonalityProfileBuilder signals or persona storage integration.",
            )
        )

        fact_engine = FactVerificationEngine()
        verified = fact_engine.verify(
            "Delay came from dependency issue",
            [
                Evidence("incident", "Delay came from dependency issue", True, 0.9, datetime(2026, 6, 1)),
                Evidence("note", "Delay came from dependency issue", True, 0.8, datetime(2026, 6, 2)),
            ],
        )
        contradicted = fact_engine.verify(
            "A is true",
            [
                Evidence("old", "A is true", True, 0.4, datetime(2026, 4, 10)),
                Evidence("new", "A is true", False, 0.9, datetime(2026, 6, 6)),
            ],
        )
        checks.append(
            Check(
                "fact_verification",
                verified.status is FactStatus.VERIFIED and contradicted.status is FactStatus.CONTRADICTED,
                f"{verified.status.value}/{contradicted.status.value}",
                "Fact verifier marks supported facts VERIFIED and conflicted facts CONTRADICTED.",
                "Improve confidence scoring, contradiction weighting, or evidence normalization.",
            )
        )

        insights = InsightEngine().discover_hidden_insights([verified])
        checks.append(
            Check(
                "insight",
                bool(insights),
                f"{len(insights)} insights",
                "Insight engine discovers at least one dependency-delay insight.",
                "Improve hidden insight patterns or feed richer verified facts.",
            )
        )

        health = HealthMonitor(config).report()
        checks.append(
            Check(
                "health",
                health.storage_bytes > 0 and health.embedding_provider == "effect",
                f"{health.storage_bytes} bytes",
                "Health report reflects populated storage and active provider.",
                "Improve HealthMonitor storage/provider reporting.",
            )
        )

    for check in checks:
        status = "PASS" if check.passed else "FAIL"
        print(f"[{status}] {check.name}: {check.detail}")
        if not check.passed:
            print(f"  Expected: {check.expectation}")
            print(f"  Improve: {check.improvement}")
    failed = [check for check in checks if not check.passed]
    print(f"Summary: {len(checks) - len(failed)}/{len(checks)} checks passed")
    _write_report(report_path, checks)
    return 1 if failed else 0


def _write_report(path: Path, checks: list[Check]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    failed = [check for check in checks if not check.passed]
    lines = [
        "# Effect Validation Report",
        "",
        f"Summary: {len(checks) - len(failed)}/{len(checks)} checks passed",
        "",
        "## Checks",
        "",
    ]
    for check in checks:
        status = "PASS" if check.passed else "FAIL"
        lines.extend(
            [
                f"### {check.name}: {status}",
                "",
                f"- Detail: {check.detail}",
                f"- Expectation: {check.expectation}",
                f"- Improvement: {check.improvement if not check.passed else 'No action required.'}",
                "",
            ]
        )
    if failed:
        lines.extend(
            [
                "## Gate",
                "",
                "Project does not meet acceptance. Continue improving the failed modules or validation data before release.",
                "",
            ]
        )
    else:
        lines.extend(["## Gate", "", "Project meets the current effect validation gate.", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
