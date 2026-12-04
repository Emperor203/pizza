import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import PizzaBot, TelegramAPI, load_env

logger = logging.getLogger(__name__)
load_env(ROOT_DIR / ".env")

_BOT_INSTANCE: PizzaBot | None = None
_SEEN_UPDATES: list[int] = []


def _is_duplicate_update(update_id: Any) -> bool:
    if not isinstance(update_id, int):
        return False
    if update_id in _SEEN_UPDATES:
        return True
    _SEEN_UPDATES.append(update_id)
    if len(_SEEN_UPDATES) > 200:
        del _SEEN_UPDATES[:100]
    return False


def get_bot() -> PizzaBot:
    global _BOT_INSTANCE
    if _BOT_INSTANCE is None:
        token = os.getenv("BOT_TOKEN", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN environment variable is not set")
        api = TelegramAPI(token, default_timeout=10)
        _BOT_INSTANCE = PizzaBot(api, admin_chat_id=os.getenv("ADMIN_CHAT_ID", ""))
    return _BOT_INSTANCE


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        token_configured = bool(os.getenv("BOT_TOKEN", "").strip())
        self._send_json(
            200,
            {
                "ok": True,
                "service": "pizza-telegram-bot",
                "bot_token_configured": token_configured,
                "webhook_path": "/api/webhook",
            },
        )

    def do_POST(self) -> None:
        expected_secret = os.getenv("WEBHOOK_SECRET", "").strip()
        if expected_secret:
            received_secret = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if received_secret != expected_secret:
                self._send_json(403, {"ok": False, "error": "Forbidden"})
                return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            update = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            logger.warning("Invalid JSON payload: %s", exc)
            self._send_json(400, {"ok": False, "error": "Invalid JSON"})
            return

        try:
            if not _is_duplicate_update(update.get("update_id")):
                get_bot().handle_update(update)
        except Exception as exc:
            logger.exception("Error handling Telegram update: %s", exc)

        self._send_json(200, {"ok": True})
