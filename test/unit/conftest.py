"""Shared fixtures for tmb unit tests (offline, deterministic, no real LLM)."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


@pytest.fixture()
def cfg_isolated(monkeypatch, tmp_path):
    """Point tmb.config.CONFIG_PATH at a tmp file and clear TMB_* env vars."""
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr("tmb.config.CONFIG_PATH", cfg_path)
    for k in ("TMB_ENDPOINT", "TMB_MODEL", "TMB_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    return cfg_path


@pytest.fixture()
def tmp_project(tmp_path):
    """A small Python source tree with source-cloud SDK markers.

    src/uploader.py uses boto3 (migratable, green),
    src/keep.py is blue (no change), requirements.txt is a build change.
    """
    p = tmp_path / "demo"
    (p / "src").mkdir(parents=True)
    (p / "src" / "uploader.py").write_text(
        "import boto3\n"
        "import boto3.s3\n"
        "\n"
        "def upload(client, bucket, key, data):\n"
        "    return client.put_object(Bucket=bucket, Key=key, Body=data)\n"
        "\n"
        "def download(client, bucket, key):\n"
        "    return client.get_object(Bucket=bucket, Key=key)\n"
    )
    (p / "src" / "keep.py").write_text(
        "# this file needs no change\n"
        "VALUE = 42\n"
    )
    (p / "requirements.txt").write_text("boto3==1.26.0\n")
    (p / "README.md").write_text("# demo project\n")
    return p


# --- fake OpenAI-compatible gateway -----------------------------------------

PHASE_MARKERS = [
    ("assess", "Using the local inventory below"),
    ("plan", "Produce a structured Tencent Cloud migration plan"),
    ("testplan", 'produce a "test plan"'),
    ("transform", "Apply the specified Tencent Cloud migration"),
    ("heal", "The previous migration attempt failed"),
    ("report", 'produce an "execution report"'),
]


def detect_phase(user_text):
    """Pick the phase a request belongs to by a phrase unique to its prompt body."""
    for name, marker in PHASE_MARKERS:
        if marker in user_text:
            return name
    return "unknown"


class FakeGateway:
    """Threaded OpenAI-compatible chat-completions server with scripted replies.

    Phase detection on the last user message (see detect_phase). `replies`
    maps phase -> chat content; "_tools" maps to an optional tool_calls list
    (used by agent-loop tests). Every request body is recorded in `.calls`.
    """

    def __init__(self, replies=None, models=("fake-model",)):
        self.replies = dict(replies or {})
        self.models = list(models)
        self.calls = []
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self.port = self._httpd.server_address[1]
        self.thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self.thread.start()

    def endpoint(self):
        return f"http://127.0.0.1:{self.port}/v1"

    def close(self):
        self._httpd.shutdown()
        self._httpd.server_close()

    def _make_handler(self):
        gw = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj, code=200):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/v1/models":
                    self._send({"object": "list", "data": [
                        {"id": m, "object": "model", "owned_by": "library"}
                        for m in gw.models]})
                else:
                    self._send({"error": "not found"}, 404)

            def do_POST(self):
                if self.path != "/v1/chat/completions":
                    self._send({"error": "not found"}, 404)
                    return
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                req = json.loads(raw.decode("utf-8"))
                gw.calls.append(req)
                user = ""
                for m in req.get("messages", []):
                    if m.get("role") == "user":
                        user = m.get("content", "")
                phase = detect_phase(user)
                if req.get("tools"):
                    msg = {"role": "assistant", "content": "",
                           "tool_calls": gw.replies.get("_tools") or []}
                else:
                    content = gw.replies.get(phase)
                    if content is None:
                        content = "# fallback reply\n\n(no canned reply for phase {phase})".format(phase=phase)
                    msg = {"role": "assistant", "content": content, "reasoning": ""}
                self._send({
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
                })

        return Handler


@pytest.fixture()
def make_gateway():
    gws = []

    def _make(replies=None, models=("fake-model",)):
        gw = FakeGateway(replies, models)
        gws.append(gw)
        return gw

    yield _make
    for gw in gws:
        gw.close()
