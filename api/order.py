import html
import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from bot import TelegramAPI, load_env
from menu_data import PIZZA_SIZES, calculate_price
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

        pizza = str(data.get("pizza") or "").strip()
        size_key = str(data.get("size") or "medium").strip()
        size_label = PIZZA_SIZES.get(size_key, size_key)
        address = str(data.get("address") or "").strip()
        customer_name = str(data.get("customer_name") or "").strip()
        try:
            quantity = max(1, int(data.get("quantity") or 1))
        except (TypeError, ValueError):
            quantity = 1

        if not pizza or not address:
            self._send_json(
                400,
                {"ok": False, "error": "Pizza va manzil kiritilishi shart."},
            )
            return

        storage = Storage()
        if chat_id and customer_name:
            storage.save_user(chat_id, name=customer_name)

        total_price = calculate_price(pizza, size_key, quantity=quantity)
        order_id = storage.create_order(
            chat_id=chat_id,
            customer_name=customer_name,
            pizza=pizza,
            size=size_label,
            quantity=quantity,
            address=address,
            total_price=total_price,
        )

        token = os.getenv("BOT_TOKEN", "").strip()
        admin_chat_id = os.getenv("ADMIN_CHAT_ID", "").strip()
        if token:
            api = TelegramAPI(token, default_timeout=10)
            summary = (
                f"✅ <b>Buyurtma #{order_id} qabul qilindi!</b>\n\n"
                f"🍕 Pitsa: <b>{html.escape(pizza)}</b> x{quantity}\n"
                f"📏 O'lcham: <b>{html.escape(size_label)}</b>\n"
                f"📍 Manzil: <b>{html.escape(address)}</b>\n"
                f"💰 Jami: <b>{total_price:,} so'm</b>"
            )
            if chat_id > 0:
                try:
                    api.send_message(chat_id, summary)
                except Exception as exc:
                    logger.warning("Failed to notify user %s: %s", chat_id, exc)
            if admin_chat_id:
                try:
                    api.send_message(
                        int(admin_chat_id),
                        f"🆕 <b>Mini App buyurtma #{order_id}</b>\n"
                        f"👤 Mijoz: <b>{html.escape(customer_name or str(chat_id))}</b>\n\n"
                        f"🍕 Pitsa: <b>{html.escape(pizza)}</b> x{quantity}\n"
                        f"📏 O'lcham: <b>{html.escape(size_label)}</b>\n"
                        f"📍 Manzil: <b>{html.escape(address)}</b>\n"
                        f"💰 Jami: <b>{total_price:,} so'm</b>",
                    )
                except Exception as exc:
                    logger.warning("Failed to notify admin: %s", exc)

        self._send_json(
            200,
            {"ok": True, "order_id": order_id, "total_price": total_price},
        )
