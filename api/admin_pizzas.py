import json
import os
import re
import sys
import uuid
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import load_env
from menu_data import get_all_pizzas
from storage import Storage

load_env(ROOT_DIR / ".env")


def get_admin_pin() -> str:
    return os.getenv("ADMIN_PIN", "").strip() or "admin123"


def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return f"custom_{base or 'pizza'}_{uuid.uuid4().hex[:6]}"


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
        storage = Storage()
        pizzas = get_all_pizzas(storage)
        self._send_json(200, {"ok": True, "pizzas": pizzas})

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

        name = str(data.get("name") or "").strip()
        description = str(data.get("description") or "").strip()
        image = str(data.get("image") or "/images/margherita.jpg").strip()
        try:
            price_small = int(data.get("price_small") or 0)
            price_medium = int(data.get("price_medium") or 0)
            price_large = int(data.get("price_large") or 0)
        except (TypeError, ValueError):
            self._send_json(400, {"ok": False, "error": "Narxlar son bo'lishi kerak"})
            return

        if not name or not description or price_small <= 0 or price_medium <= 0 or price_large <= 0:
            self._send_json(
                400,
                {"ok": False, "error": "Nomi, tarkibi va barcha 3 ta narx kiritilishi shart"},
            )
            return

        storage = Storage()
        pizza = storage.add_custom_pizza(
            pizza_id=slugify(name),
            name=name,
            description=description,
            price_small=price_small,
            price_medium=price_medium,
            price_large=price_large,
            image=image,
        )
        self._send_json(200, {"ok": True, "pizza": pizza})

    def do_DELETE(self) -> None:
        if not self._is_authorized():
            self._send_json(401, {"ok": False, "error": "Noto'g'ri admin PIN"})
            return

        query = parse_qs(urlparse(self.path).query)
        pizza_id = (query.get("id") or [""])[0].strip()
        if not pizza_id:
            self._send_json(400, {"ok": False, "error": "id kerak"})
            return

        storage = Storage()
        deleted = storage.delete_custom_pizza(pizza_id)
        self._send_json(200, {"ok": True, "deleted": deleted})
