from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest


PYTHON = r"E:\app\miniforge3\envs\diting\python.exe"


class FakeOllamaHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path != "/api/tags":
            self.send_response(404)
            self.end_headers()
            return
        payload = json.dumps({"models": [{"name": "bge-m3:latest"}]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        text = body.get("prompt", "")
        embedding = [float(len(text) % 997), float(sum(ord(ch) for ch in text) % 997)]
        payload = json.dumps({"embedding": embedding}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:
        return


class FakeOllamaServer:
    def __enter__(self) -> "FakeOllamaServer":
        self.server = HTTPServer(("127.0.0.1", _free_port()), FakeOllamaHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        self.server.server_close()

    @property
    def url(self) -> str:
        host, port = self.server.server_address
        return f"http://{host}:{port}"


class CliIntegrationTests(unittest.TestCase):
    def test_cli_version(self) -> None:
        result = _run_cli(["--version"], {**os.environ, "PYTHONPATH": "src"})
        self.assertIn("Myelin", result.stdout)
        help_result = _run_cli(["--help"], {**os.environ, "PYTHONPATH": "src"})
        self.assertIn("consolidate", help_result.stdout)

    def test_cli_import_query_timeline_explain_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, FakeOllamaServer() as fake_ollama:
            root = Path(temp_dir)
            data = root / "data"
            data.mkdir()
            (data / "note.md").write_text(
                "2026-06-07 type:decision who:Alice what:Use vector search. "
                "test memory for myelin query",
                encoding="utf-8",
            )
            env = {
                **os.environ,
                "PYTHONPATH": "src",
                "MYELIN_DB_DIR": str(root / "db"),
                "MYELIN_EMBEDDING_BASE_URL": fake_ollama.url,
                "MYELIN_EMBEDDING_PROVIDER": "ollama",
            }

            imported = _run_cli(["import", str(data)], env)
            self.assertIn("Imported 1 files and 1 chunks.", imported.stdout)

            queried = _run_cli(["query", "test", "--top-k", "1"], env)
            self.assertIn("test memory for myelin query", queried.stdout)

            timeline = _run_cli(["query", "test", "--top-k", "1", "--timeline"], env)
            self.assertIn("2026-06-07 [decision]", timeline.stdout)

            explained = _run_cli(["query", "test", "--top-k", "1", "--explain"], env)
            self.assertIn("Evidence:", explained.stdout)

            status = _run_cli(["status"], env)
            self.assertIn("storage_bytes=", status.stdout)
            self.assertIn("embedding_provider=ollama", status.stdout)

    def test_verify_ollama_script_passes_with_fake_ollama(self) -> None:
        with FakeOllamaServer() as fake_ollama:
            env = {
                **os.environ,
                "PYTHONPATH": "src",
                "MYELIN_EMBEDDING_BASE_URL": fake_ollama.url,
                "MYELIN_EMBEDDING_PROVIDER": "ollama",
                "MYELIN_EMBEDDING_MODEL": "bge-m3",
            }
            result = subprocess.run(
                [PYTHON, "scripts/verify_ollama.py"],
                cwd=Path(__file__).resolve().parents[1],
                env=env,
                text=True,
                capture_output=True,
                check=True,
                timeout=30,
            )
            self.assertIn("PASS: Ollama validation passed", result.stdout)

    def test_verify_ollama_prints_pull_command(self) -> None:
        env = {**os.environ, "PYTHONPATH": "src"}
        result = subprocess.run(
            [PYTHON, "scripts/verify_ollama.py", "--pull-command", "--timeout", "0.1"],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertIn("ollama pull bge-m3", result.stdout)

    def test_demo_cli_runs_without_external_model(self) -> None:
        env = {**os.environ, "PYTHONPATH": "src"}
        result = subprocess.run(
            [PYTHON, "scripts/demo_cli.py"],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        self.assertIn("== import ==", result.stdout)
        self.assertIn("== status ==", result.stdout)
        self.assertIn("Persona context: Alice", result.stdout)

    def test_effect_validation_dataset_passes(self) -> None:
        env = {**os.environ, "PYTHONPATH": "src"}
        result = subprocess.run(
            [PYTHON, "scripts/validate_effects.py"],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            text=True,
            capture_output=True,
            check=True,
            timeout=60,
        )
        self.assertIn("Summary: 10/10 checks passed", result.stdout)

    def test_release_scripts_exist(self) -> None:
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / "scripts" / "start_myelin_web.ps1").exists())
        self.assertTrue((root / "scripts" / "stop_myelin_web.ps1").exists())
        self.assertTrue((root / "scripts" / "check_myelin_web.ps1").exists())


def _run_cli(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PYTHON, "-m", "myelin", *args],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


if __name__ == "__main__":
    unittest.main()
