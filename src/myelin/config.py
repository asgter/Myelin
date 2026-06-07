from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - compatibility for local 3.10 envs
    tomllib = None


DEFAULT_CONFIG_PATH = Path(__file__).with_name("config.toml")


@dataclass
class Config:
    data_dir: Path = Path("data")
    db_dir: Path = Path("data/db")
    llm_provider: str = "ollama"
    llm_model: str = "llama3.1"
    llm_base_url: str = "http://localhost:11434"
    llm_api_key: str = ""
    embedding_provider: str = "ollama"
    embedding_model: str = "bge-m3"
    embedding_base_url: str = "http://localhost:11434"
    consolidation_hour: int = 2
    consolidation_minute: int = 0

    def __init__(self, config_path: Path | str | None = None) -> None:
        values = _load_config(Path(config_path) if config_path else DEFAULT_CONFIG_PATH)
        self.data_dir = Path(_env("MYELIN_DATA_DIR", values, "data_dir", "data"))
        self.db_dir = Path(_env("MYELIN_DB_DIR", values, "db_dir", "data/db"))
        self.llm_provider = _env("MYELIN_LLM_PROVIDER", values, "llm.provider", "ollama")
        self.llm_model = _env_any(("MYELIN_LLM_MODEL", "ANTHROPIC_MODEL"), values, "llm.model", "llama3.1")
        self.llm_base_url = _env_any(("MYELIN_LLM_BASE_URL", "ANTHROPIC_BASE_URL"), values, "llm.base_url", "http://localhost:11434")
        self.llm_api_key = _env_any(("MYELIN_LLM_API_KEY", "ANTHROPIC_AUTH_TOKEN"), values, "llm.api_key", "")
        self.embedding_provider = _env("MYELIN_EMBEDDING_PROVIDER", values, "embedding.provider", "ollama")
        self.embedding_model = _env("MYELIN_EMBEDDING_MODEL", values, "embedding.model", "bge-m3")
        self.embedding_base_url = _env("MYELIN_EMBEDDING_BASE_URL", values, "embedding.base_url", "http://localhost:11434")
        self.consolidation_hour = int(_env("MYELIN_CONSOLIDATION_HOUR", values, "consolidation.hour", "2"))
        self.consolidation_minute = int(_env("MYELIN_CONSOLIDATION_MINUTE", values, "consolidation.minute", "0"))


def _load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    if tomllib is not None:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    return _parse_simple_toml(path.read_text(encoding="utf-8"))


def _env(name: str, values: dict[str, Any], key: str, default: str) -> str:
    return os.getenv(name) or str(_get_nested(values, key, default))


def _env_any(names: tuple[str, ...], values: dict[str, Any], key: str, default: str) -> str:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return str(_get_nested(values, key, default))


def _get_nested(values: dict[str, Any], key: str, default: str) -> Any:
    current: Any = values
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _parse_simple_toml(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    current = data
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            current = data.setdefault(section, {})
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        current[key.strip()] = value.strip().strip('"')
    return data
