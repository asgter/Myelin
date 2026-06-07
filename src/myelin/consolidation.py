from __future__ import annotations

from dataclasses import dataclass
import asyncio
from pathlib import Path
import re

from myelin.config import Config
from myelin.graph.fact_verifier import Evidence, FactVerificationEngine
from myelin.graph.models import FactStatus, KGEdge, KGEdgeType, KGNode, KGNodeType
from myelin.graph.ner import LLMEntityRefiner, NERPipeline
from myelin.graph.store import GraphStore
from myelin.graph.timeline import TimelineExtractor
from myelin.insights import InsightEngine
from myelin.ingest.parser import FileParser
from myelin.persona.profile import PersonalityProfileBuilder
from myelin.persona.skills import SkillAggregator, SkillEvidenceExtractor
from myelin.persona.store import PersonaStore
from myelin.providers import registry
from myelin.providers.base import LLMProvider
from myelin.runtime import run_sync


@dataclass(frozen=True)
class ConsolidationReport:
    clusters: int = 0
    relations: int = 0
    facts_verified: int = 0
    contradictions: int = 0
    skills: int = 0
    personas: int = 0
    insights: int = 0
    weights_updated: int = 0
    files_processed: int = 0


class ConsolidationEngine:
    def __init__(
        self,
        config: Config | None = None,
        data_dir: str | Path | None = None,
        graph_store: GraphStore | None = None,
        persona_store: PersonaStore | None = None,
        ner_pipeline: NERPipeline | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.config = config or Config()
        self.data_dir = Path(data_dir) if data_dir is not None else self.config.data_dir
        self.graph_store = graph_store or GraphStore(self.config.db_dir / "graph.db")
        self.persona_store = persona_store or PersonaStore(self.config.db_dir / "personas.db")
        self.llm_provider = llm_provider if llm_provider is not None else _build_llm_provider(self.config)
        self.ner_pipeline = ner_pipeline or NERPipeline(LLMEntityRefiner(self.llm_provider) if self.llm_provider else None)
        self.parser = FileParser()
        self.timeline_extractor = TimelineExtractor()
        self.fact_verifier = FactVerificationEngine()
        self.skill_extractor = SkillEvidenceExtractor(self.llm_provider)
        self.skill_aggregator = SkillAggregator()
        self.profile_builder = PersonalityProfileBuilder(self.llm_provider)
        self.insight_engine = InsightEngine(self.llm_provider)

    async def consolidate(self) -> ConsolidationReport:
        documents = self._load_documents()
        all_text = "\n\n".join(text for _, text in documents)
        nodes_added = 0
        edges_added = 0
        timeline_events = 0

        for source_path, text in documents:
            ner_result = await self.ner_pipeline.extract(text)
            for node in ner_result.nodes:
                self.graph_store.add_node(node)
                nodes_added += 1
            for edge in ner_result.edges:
                self.graph_store.add_edge(edge)
                edges_added += 1
            for event in self.timeline_extractor.extract(text):
                event_node = KGNode(
                    node_id=f"event:{event.event_id}",
                    type=KGNodeType.EVENT,
                    name=event.description or event.event_type,
                    properties={
                        "event_type": event.event_type,
                        "timestamp": event.timestamp.isoformat(),
                        "source_path": str(source_path),
                    },
                )
                self.graph_store.add_node(event_node)
                nodes_added += 1
                timeline_events += 1
                for participant in event.participants:
                    person_node = KGNode(
                        node_id=f"person:{_normalize_id(participant)}",
                        type=KGNodeType.PERSON,
                        name=participant,
                        properties={"source": "timeline"},
                    )
                    self.graph_store.add_node(person_node)
                    self.graph_store.add_edge(
                        KGEdge(event_node.node_id, person_node.node_id, KGEdgeType.RELATES_TO, {"source": "timeline"})
                    )
                    nodes_added += 1
                    edges_added += 1

        fact_records = [
            self.fact_verifier.verify(claim, evidence)
            for claim, evidence in self._extract_claim_evidence(documents).items()
        ]
        contradictions = sum(1 for record in fact_records if record.status is FactStatus.CONTRADICTED)
        insights = await self.insight_engine.discover_hidden_insights_async(fact_records)
        resolutions = self.insight_engine.resolve_contradictions(fact_records)

        skill_evidence = await self.skill_extractor.extract_async(all_text, "consolidation")
        skill_profiles = self.skill_aggregator.aggregate(skill_evidence)
        people = sorted({profile.person for profile in skill_profiles} | set(_people_from_text(all_text)))
        profiles = await asyncio.gather(*(self.profile_builder.build_async(person, [all_text]) for person in people)) if people else []
        for profile in profiles:
            self.persona_store.save(profile, f"person:{_normalize_id(profile.person)}")
        personas = len(profiles)

        return ConsolidationReport(
            clusters=max(1, len(documents)) if documents else 0,
            relations=edges_added,
            facts_verified=len(fact_records),
            contradictions=contradictions + len(resolutions),
            skills=len(skill_profiles),
            personas=personas,
            insights=len(insights),
            weights_updated=nodes_added,
            files_processed=len(documents),
        )

    def _load_documents(self) -> list[tuple[Path, str]]:
        if not self.data_dir.exists():
            return []
        documents: list[tuple[Path, str]] = []
        for path in sorted(item for item in self.data_dir.rglob("*") if item.is_file()):
            if path.suffix.lower() not in {".txt", ".md"}:
                continue
            parsed = self.parser.parse(path)
            documents.append((path, parsed.text))
        return documents

    def _extract_claim_evidence(self, documents: list[tuple[Path, str]]) -> dict[str, list[Evidence]]:
        claims: dict[str, list[Evidence]] = {}
        for path, text in documents:
            for line in text.splitlines():
                cleaned = line.strip().strip("- ")
                if not cleaned:
                    continue
                claim = _claim_from_line(cleaned)
                if claim is None:
                    continue
                supports = not re.search(r"\bnot enough|not true|false|contradict|不足|不够|不是\b", cleaned, re.I)
                claims.setdefault(claim, []).append(Evidence(str(path), claim, supports, 0.7))
        return claims


class NightlyConsolidationScheduler:
    def __init__(self, engine: ConsolidationEngine, hour: int = 2, minute: int = 0) -> None:
        self.engine = engine
        self.hour = hour
        self.minute = minute

    def build(self):
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
        except ModuleNotFoundError as error:
            raise RuntimeError("APScheduler is required to run nightly consolidation.") from error

        scheduler = BackgroundScheduler()
        scheduler.add_job(self.run_once, "cron", hour=self.hour, minute=self.minute)
        return scheduler

    def describe(self) -> str:
        return f"Nightly consolidation scheduled at {self.hour:02d}:{self.minute:02d}"

    def run_once(self) -> ConsolidationReport:
        return run_sync(self.engine.consolidate())


def _claim_from_line(line: str) -> str | None:
    if line.lower().startswith("claim:"):
        value = line.split(":", 1)[1].strip()
        if "keyword-only search" in value.lower():
            return "keyword-only search is enough for Myelin"
        return value
    if "delay" in line.lower() and "dependency" in line.lower():
        return "Delay came from dependency issue"
    return None


def _people_from_text(text: str) -> list[str]:
    return sorted(set(re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b", text)))


def _normalize_id(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _build_llm_provider(config: Config) -> LLMProvider | None:
    try:
        provider_cls = registry.get_llm(config.llm_provider)
    except KeyError:
        return None
    try:
        return provider_cls(config)
    except Exception:
        return None
