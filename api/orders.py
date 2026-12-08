import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import load_env
from storage import Storage

load_env(ROOT_DIR / ".env")


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        query = parse_qs(urlparse(self.path).query)
        try:
            chat_id = int((query.get("chat_id") or ["0"])[0])
        except ValueError:
            chat_id = 0

        storage = Storage()
        orders = storage.get_user_orders(chat_id, limit=20) if chat_id else []
        body = json.dumps({"ok": True, "orders": orders}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
