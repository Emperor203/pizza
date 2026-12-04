import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import load_env
from storage import Storage

load_env(ROOT_DIR / ".env")

ALLOWED_STATUSES = {"new", "cooking", "delivering", "done", "cancelled"}


def get_admin_pin() -> str:
    return os.getenv("ADMIN_PIN", "").strip() or "admin123"


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _is_authorized(self) -> bool:
        pin = (self.headers.get("X-Admin-Pin") or "").strip()
        return bool(pin and pin == get_admin_pin())

    def do_GET(self) -> None:
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Noto'g'ri admin PIN"})
            return

        storage = Storage()
        orders = storage.list_all_orders(limit=50)
        self._send_json(200, {"ok": True, "orders": orders})

    def do_POST(self) -> None:
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Noto'g'ri admin PIN"})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            self._send_json(400, {"ok": False, "error": "Invalid JSON"})
            return

        try:
            order_id = int(data.get("order_id") or 0)
        except (TypeError, ValueError):
            order_id = 0

        status = str(data.get("status") or "").strip()
        if order_id <= 0 or status not in ALLOWED_STATUSES:
            self._send_json(400, {"ok": False, "error": "Noto'g'ri order_id yoki status"})
            return

        storage = Storage()
        updated = storage.update_order_status(order_id, status)
        self._send_json(200, {"ok": True, "updated": updated})
