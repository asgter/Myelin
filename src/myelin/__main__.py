from __future__ import annotations

from pathlib import Path
import sys

from myelin import __version__

try:
    import typer
except ModuleNotFoundError:  # pragma: no cover - local fallback when dependencies are not installed
    typer = None

from myelin.config import Config
from myelin.ingest.fts_store import FTSStore
from myelin.ingest.pipeline import IngestionPipeline
from myelin.ingest.store import VectorStore
from myelin.providers import registry
from myelin.search import HybridSearchEngine
from myelin.runtime import run_sync
from myelin.graph.timeline import TimelineExtractor
from myelin.persona.store import PersonaStore
from myelin.inference import InferenceChainEngine
from myelin.health import HealthMonitor
from myelin.consolidation import ConsolidationEngine, NightlyConsolidationScheduler
from myelin.export import export_graph, export_graph_html, export_search_results
from myelin.graph.store import GraphStore
from myelin.web import remove_runtime_metadata, runtime_metadata, serve, write_runtime_metadata

if typer is not None:
    app = typer.Typer(
        name="myelin",
        help="Myelin personal cognition memory CLI.",
        no_args_is_help=True,
        invoke_without_command=True,
    )
else:
    app = None
persona_app = typer.Typer(help="Manage persona profiles.") if typer is not None else None
consolidate_app = typer.Typer(help="Run or schedule consolidation.") if typer is not None else None
export_app = typer.Typer(help="Export Myelin data.") if typer is not None else None
_VECTOR_STORE_CACHE: dict[str, VectorStore] = {}
_FTS_STORE_CACHE: dict[str, FTSStore] = {}


def version_callback(value: bool) -> None:
    if not value:
        return
    _echo(f"Myelin {__version__}")
    raise typer.Exit()


if typer is not None:

    @app.callback()
    def main(
        version: bool = typer.Option(False, "--version", help="Show Myelin version.", callback=version_callback),
    ) -> None:
        return


def import_files(path: Path) -> None:
    """Import local files into Myelin."""
    if not path.exists():
        raise SystemExit(f"Import failed: path does not exist: {path}")
    config = Config()
    try:
        pipeline = _build_pipeline(config)
    except KeyError as error:
        raise SystemExit(f"Import failed: {error}") from error
    if path.is_dir():
        result = pipeline.ingest_directory_sync(path)
        _echo(f"Imported {result.files_processed} files and {result.chunks} chunks.")
        if result.errors:
            _echo(f"Errors: {len(result.errors)}")
            for error in result.errors:
                _echo(f"- {error}")
        return
    try:
        chunks = pipeline.ingest_file_sync(path)
    except Exception as error:
        raise SystemExit(f"Import failed: {error}") from error
    _echo(f"Imported 1 file and {chunks} chunks. Errors: 0")


def query(question: str, top_k: int = 5, timeline: bool = False, persona_aware: bool = False, explain: bool = False) -> None:
    """Query Myelin memory."""
    if not question.strip():
        raise SystemExit("Query failed: question must not be empty.")
    config = Config()
    try:
        provider_cls = registry.get_embedding(config.embedding_provider)
    except KeyError as error:
        raise SystemExit(f"Query failed: {error}") from error
    embedding_provider = provider_cls(config)
    vector_store = _get_vector_store(config.db_dir)
    fts_store = _get_fts_store(config.db_dir / "fulltext.db")
    try:
        embedding = _run_embed(embedding_provider, question)
    except Exception as error:
        raise SystemExit(f"Embedding failed: {error}") from error
    results = HybridSearchEngine(vector_store, fts_store).search(question, embedding, top_k=top_k)
    if not results:
        _echo("No results found.")
        return
    if persona_aware:
        personas = PersonaStore(config.db_dir / "personas.db").list()
        _echo(f"Persona context: {', '.join(personas) if personas else 'none'}")
    if timeline:
        extractor = TimelineExtractor()
        for result in results:
            for event in extractor.extract(result.text):
                participants = ", ".join(event.participants) or "unknown"
                _echo(f"{event.timestamp.date().isoformat()} [{event.event_type}] {participants}: {event.description}")
        return
    if explain:
        chain = InferenceChainEngine().build(question, results)
        for index, step in enumerate(chain.steps, start=1):
            _echo(f"Step {index}: {step.conclusion}")
            _echo(f"Evidence: {', '.join(step.evidence_chunk_ids)}")
        _echo(chain.final_conclusion)
        return
    for index, result in enumerate(results, start=1):
        source = result.metadata.get("source_path", "unknown")
        _echo(f"[{index}] score={result.score:.3f} channel={result.source} source={source}")
        _echo(result.text)


def status() -> None:
    """Show Myelin system status."""
    config = Config()
    report = HealthMonitor(config).report()
    _echo(f"data_dir={config.data_dir}")
    _echo(f"db_dir={report.db_dir}")
    _echo(f"storage_bytes={report.storage_bytes}")
    _echo(f"llm_provider={report.llm_provider}")
    _echo(f"embedding_provider={report.embedding_provider}")
    _echo(f"graph_nodes={report.graph_nodes}")
    _echo(f"graph_edges={report.graph_edges}")
    _echo(f"degradation={report.degradation}")


def persona_list() -> None:
    config = Config()
    people = PersonaStore(config.db_dir / "personas.db").list()
    for person in people:
        _echo(person)


def persona_show(name: str) -> None:
    config = Config()
    profile = PersonaStore(config.db_dir / "personas.db").get(name)
    if profile is None:
        raise SystemExit(f"Persona not found: {name}")
    _echo(str(profile))


def consolidate_run(path: Path | None = typer.Argument(None) if typer is not None else None) -> None:
    config = Config()
    data_dir = path if path is not None else config.data_dir
    report = NightlyConsolidationScheduler(ConsolidationEngine(config=config, data_dir=data_dir)).run_once()
    _echo(
        "Consolidation complete: "
        f"files={report.files_processed}, relations={report.relations}, facts={report.facts_verified}, "
        f"contradictions={report.contradictions}, skills={report.skills}, personas={report.personas}, insights={report.insights}"
    )


def consolidate_start() -> None:
    config = Config()
    scheduler = NightlyConsolidationScheduler(
        ConsolidationEngine(config=config),
        hour=config.consolidation_hour,
        minute=config.consolidation_minute,
    )
    built = scheduler.build()
    built.start()
    try:
        _echo(scheduler.describe())
        _echo("Press Ctrl+C to stop.")
        import time

        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        _echo("Stopping nightly consolidation scheduler.")
    finally:
        built.shutdown(wait=False)


def export_graph_command(output: Path) -> None:
    config = Config()
    path = export_graph(GraphStore(config.db_dir / "graph.db"), output)
    _echo(f"Exported graph to {path}")


def export_graph_html_command(output: Path) -> None:
    config = Config()
    path = export_graph_html(GraphStore(config.db_dir / "graph.db"), output)
    _echo(f"Exported graph visualization to {path}")


def export_query_command(question: str, output: Path, top_k: int = 5) -> None:
    if not question.strip():
        raise SystemExit("Export failed: question must not be empty.")
    config = Config()
    try:
        provider_cls = registry.get_embedding(config.embedding_provider)
    except KeyError as error:
        raise SystemExit(f"Export failed: {error}") from error
    embedding_provider = provider_cls(config)
    try:
        embedding = _run_embed(embedding_provider, question)
    except Exception as error:
        raise SystemExit(f"Embedding failed: {error}") from error
    results = HybridSearchEngine(
        _get_vector_store(config.db_dir),
        _get_fts_store(config.db_dir / "fulltext.db"),
    ).search(question, embedding, top_k=top_k)
    path = export_search_results(results, output)
    _echo(f"Exported {len(results)} query results to {path}")


def web(host: str = "127.0.0.1", port: int = 8765, runtime_file: Path | None = None) -> None:
    """Start the local Myelin web workspace with dashboard, personas, graph preview, and actions."""
    config = Config()
    server = serve(config, host=host, port=port)
    metadata = runtime_metadata(config, host, port)
    if runtime_file is not None:
        write_runtime_metadata(runtime_file, metadata)
    _echo(f"Myelin web UI running at http://{host}:{port}")
    _echo(f"Ready endpoint: http://{host}:{port}/api/ready")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _echo("Stopping Myelin web UI.")
    finally:
        server.server_close()
        if runtime_file is not None:
            remove_runtime_metadata(runtime_file)


def _build_pipeline(config: Config) -> IngestionPipeline:
    provider_cls = registry.get_embedding(config.embedding_provider)
    embedding_provider = provider_cls(config)
    vector_store = _get_vector_store(config.db_dir)
    fts_store = _get_fts_store(config.db_dir / "fulltext.db")
    return IngestionPipeline(embedding_provider, vector_store, fts_store)


def _run_embed(embedding_provider: object, text: str) -> list[float]:
    return run_sync(embedding_provider.embed(text))


def _get_vector_store(db_dir: Path) -> VectorStore:
    key = str(Path(db_dir).resolve())
    if key not in _VECTOR_STORE_CACHE:
        _VECTOR_STORE_CACHE[key] = VectorStore(Path(key))
    return _VECTOR_STORE_CACHE[key]


def _get_fts_store(db_path: Path) -> FTSStore:
    key = str(Path(db_path).resolve())
    if key not in _FTS_STORE_CACHE:
        _FTS_STORE_CACHE[key] = FTSStore(Path(key))
    return _FTS_STORE_CACHE[key]


def _clear_store_cache() -> None:
    _VECTOR_STORE_CACHE.clear()
    _FTS_STORE_CACHE.clear()


def _echo(message: str) -> None:
    if typer is not None:
        typer.echo(message)
        return
    print(message)


def _fallback_main(argv: list[str]) -> None:
    if not argv or argv[0] in {"-h", "--help"}:
        print("Usage: python -m myelin [import|query|status] ...")
        print("Commands: import, query, status")
        return
    if argv[0] == "--version":
        print(f"Myelin {__version__}")
        return
    command, *args = argv
    if command == "import" and args:
        import_files(Path(args[0]))
        return
    if command == "query" and args:
        query(" ".join(args))
        return
    if command == "status":
        status()
        return
    if command == "persona" and args[:1] == ["list"]:
        persona_list()
        return
    if command == "persona" and len(args) >= 2 and args[0] == "show":
        persona_show(args[1])
        return
    if command == "consolidate" and args[:1] == ["run"]:
        consolidate_run(Path(args[1]) if len(args) > 1 else None)
        return
    if command == "consolidate" and args[:1] == ["start"]:
        consolidate_start()
        return
    if command == "export" and len(args) >= 2 and args[0] == "graph":
        export_graph_command(Path(args[1]))
        return
    if command == "export" and len(args) >= 2 and args[0] == "graph-html":
        export_graph_html_command(Path(args[1]))
        return
    if command == "export" and len(args) >= 3 and args[0] == "query":
        export_query_command(args[1], Path(args[2]))
        return
    if command == "web":
        web()
        return
    raise SystemExit(f"Unknown or incomplete command: {command}")


if typer is not None:
    app.command("import")(import_files)
    app.command()(query)
    app.command()(status)
    persona_app.command("list")(persona_list)
    persona_app.command("show")(persona_show)
    app.add_typer(persona_app, name="persona")
    consolidate_app.command("run")(consolidate_run)
    consolidate_app.command("start")(consolidate_start)
    app.add_typer(consolidate_app, name="consolidate")
    export_app.command("graph")(export_graph_command)
    export_app.command("graph-html")(export_graph_html_command)
    export_app.command("query")(export_query_command)
    app.add_typer(export_app, name="export")
    app.command()(web)


if __name__ == "__main__":
    if typer is not None:
        app()
    else:
        _fallback_main(sys.argv[1:])
