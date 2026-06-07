from __future__ import annotations

import asyncio
import os
from pathlib import Path
import tempfile

from myelin import __main__ as cli
from myelin.ingest.store import VectorStore
from myelin.persona.profile import PersonalityProfileBuilder
from myelin.persona.store import PersonaStore
from myelin.providers import registry


class DemoEmbeddingProvider:
    def __init__(self, config=None) -> None:
        pass

    async def embed(self, text: str) -> list[float]:
        return [float(len(text) % 997), float(sum(ord(ch) for ch in text) % 997)]


def main() -> int:
    registry.register_embedding("demo", DemoEmbeddingProvider)
    sample_dir = Path(__file__).resolve().parents[1] / "examples" / "sample_notes"
    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ["MYELIN_DB_DIR"] = str(Path(temp_dir) / "db")
        os.environ["MYELIN_EMBEDDING_PROVIDER"] = "demo"
        persona_store = PersonaStore(Path(os.environ["MYELIN_DB_DIR"]) / "personas.db")
        persona_store.save(
            PersonalityProfileBuilder().build("Alice", ["data evidence architecture review decide quickly"]),
            "person:alice",
        )

        print("== import ==")
        original_vector_store = cli.VectorStore
        cli.VectorStore = lambda db_dir: VectorStore(db_dir, use_chroma=False)
        try:
            cli.import_files(sample_dir)
            print("\n== query ==")
            cli.query("vector search", top_k=2)
            print("\n== timeline ==")
            cli.query("vector search", top_k=2, timeline=True)
            print("\n== explain ==")
            cli.query("vector search", top_k=2, explain=True)
            print("\n== persona ==")
            cli.query("vector search", top_k=1, persona_aware=True)
            print("\n== status ==")
            cli.status()
        finally:
            cli.VectorStore = original_vector_store
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
