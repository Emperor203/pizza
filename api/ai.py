import json
import logging
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import load_env
from gemini_ai import GeminiAssistant
from storage import Storage

load_env(ROOT_DIR / ".env")
logger = logging.getLogger(__name__)


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        query = parse_qs(urlparse(self.path).query)
        try:
            chat_id = int((query.get("chat_id") or ["0"])[0])
        except ValueError:
            chat_id = 0

        storage = Storage()
        history = storage.get_chat_history(chat_id, limit=20) if chat_id else []
        self._send_json(200, {"ok": True, "history": history})

    def do_POST(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON"})
            return

        try:
            chat_id = int(data.get("chat_id") or 0)
        except (TypeError, ValueError):
            chat_id = 0

        message = str(data.get("message") or "").strip()
        user_name = str(data.get("user_name") or "").strip()

        if not message:
            self._send_json(400, {"ok": False, "error": "Message is required"})
            return

        storage = Storage()
        if chat_id and user_name and not storage.get_user(chat_id):
            storage.save_user(chat_id, name=user_name)

        assistant = GeminiAssistant(storage)
        reply = assistant.ask(chat_id or 0, message, user_name=user_name)
        self._send_json(200, {"ok": True, "reply": reply})
