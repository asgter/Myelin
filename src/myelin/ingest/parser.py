from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class ParsedDocument:
    path: Path
    text: str
    metadata: dict[str, str]


ParserFunc = Callable[[Path], ParsedDocument]


class FileParser:
    def __init__(self) -> None:
        self._parsers: dict[str, ParserFunc] = {}
        self.register(".txt", self._parse_text)
        self.register(".md", self._parse_text)

    def register(self, extension: str, parser: ParserFunc) -> None:
        normalized = extension.lower()
        if not normalized.startswith("."):
            normalized = f".{normalized}"
        self._parsers[normalized] = parser

    def parse(self, file_path: str | Path) -> ParsedDocument:
        path = Path(file_path)
        parser = self._parsers.get(path.suffix.lower())
        if parser is None:
            raise ValueError(f"Unsupported file extension: {path.suffix}")
        return parser(path)

    def _parse_text(self, path: Path) -> ParsedDocument:
        text, encoding = _read_text_auto(path)
        return ParsedDocument(
            path=path,
            text=text,
            metadata={
                "source_path": str(path),
                "file_name": path.name,
                "extension": path.suffix.lower(),
                "encoding": encoding,
            },
        )


def _read_text_auto(path: Path) -> tuple[str, str]:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "latin-1"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", data, 0, len(data), "Unable to detect text encoding")
