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
from menu_data import (
    PIZZA_SIZES,
    calculate_drink_price,
    calculate_extras_price,
    calculate_price,
    calculate_sauce_price,
)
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
        drink = str(data.get("drink") or "").strip()
        sauce = str(data.get("sauce") or "").strip()
        raw_extras = data.get("extras") or []
        raw_exclusions = data.get("exclusions") or []
        extras = [str(x).strip() for x in raw_extras if str(x).strip()] if isinstance(raw_extras, list) else []
        exclusions = [str(x).strip() for x in raw_exclusions if str(x).strip()] if isinstance(raw_exclusions, list) else []
        address = str(data.get("address") or "").strip()
        note = str(data.get("note") or "").strip()
        customer_name = str(data.get("customer_name") or "").strip()
        try:
            quantity = max(0, int(data.get("quantity") or (1 if pizza else 0)))
        except (TypeError, ValueError):
            quantity = 1 if pizza else 0
        try:
            drink_quantity = max(0, int(data.get("drink_quantity") or (1 if drink else 0)))
        except (TypeError, ValueError):
            drink_quantity = 1 if drink else 0
        try:
            sauce_quantity = max(0, int(data.get("sauce_quantity") or (1 if sauce else 0)))
        except (TypeError, ValueError):
            sauce_quantity = 1 if sauce else 0

        raw_lat = data.get("latitude")
        raw_lon = data.get("longitude")
        latitude: float | None = None
        longitude: float | None = None
        if raw_lat is not None and raw_lon is not None:
            try:
                latitude = float(raw_lat)
                longitude = float(raw_lon)
            except (TypeError, ValueError):
                latitude = None
                longitude = None

        has_item = bool((pizza and quantity > 0) or (drink and drink_quantity > 0) or (sauce and sauce_quantity > 0))
        if not has_item or (not address and (latitude is None or longitude is None)):
            self._send_json(
                400,
                {"ok": False, "error": "Kamida bitta mahsulot va manzil (yoki GPS joylashuv) kiritilishi shart."},
            )
            return

        if not address and latitude is not None and longitude is not None:
            address = f"GPS: {latitude:.6f}, {longitude:.6f}"
        full_address = f"{address} ({note})" if note else address

        storage = Storage()
        if chat_id and customer_name:
            storage.save_user(chat_id, name=customer_name)

        extras_per_pizza = calculate_extras_price(extras) if (pizza and quantity > 0) else 0
        total_price = (
            (calculate_price(pizza, size_key, quantity=quantity, storage=storage) + extras_per_pizza * quantity if pizza and quantity > 0 else 0)
            + (calculate_drink_price(drink, drink_quantity) if drink and drink_quantity > 0 else 0)
            + (calculate_sauce_price(sauce, sauce_quantity) if sauce and sauce_quantity > 0 else 0)
        )
        parts = []
        if pizza and quantity > 0:
            mods = [f"+{x}" for x in extras] + list(exclusions)
            mod_str = f" [{', '.join(mods)}]" if mods else ""
            parts.append(f"{pizza}{mod_str} x{quantity}")
        if drink and drink_quantity > 0:
            parts.append(f"{drink} x{drink_quantity}")
        if sauce and sauce_quantity > 0:
            parts.append(f"{sauce} x{sauce_quantity}")
        order_label = " + ".join(parts)
        order_id = storage.create_order(
            chat_id=chat_id,
            customer_name=customer_name,
            pizza=order_label,
            size=size_label if (pizza and quantity > 0) else "-",
            quantity=quantity or 1,
            address=full_address,
            latitude=latitude,
            longitude=longitude,
            total_price=total_price,
        )

        token = os.getenv("BOT_TOKEN", "").strip()
        admin_chat_id = os.getenv("ADMIN_CHAT_ID", "").strip()
        if token:
            api = TelegramAPI(token, default_timeout=10)
            loc_line = ""
            if latitude is not None and longitude is not None:
                maps_url = f"https://maps.google.com/?q={latitude},{longitude}"
                loc_line = f'\n🗺 <a href="{maps_url}">Xaritada ochish</a>'
            pizza_line = (
                f"🍕 Pitsa: <b>{html.escape(pizza)}</b> x{quantity} ({html.escape(size_label)})\n"
                if (pizza and quantity > 0)
                else ""
            )
            drink_line = (
                f"🥤 Ichimlik: <b>{html.escape(drink)}</b> x{drink_quantity}\n"
                if (drink and drink_quantity > 0)
                else ""
            )
            sauce_line = (
                f"🥣 Sous: <b>{html.escape(sauce)}</b> x{sauce_quantity}\n"
                if (sauce and sauce_quantity > 0)
                else ""
            )

            note_line = f"\n💬 Kuryer uchun: <b>{html.escape(note)}</b>" if note else ""

            summary = (
                f"✅ <b>Buyurtma #{order_id} qabul qilindi!</b>\n\n"
                f"{pizza_line}{drink_line}{sauce_line}"
                f"📍 Manzil: <b>{html.escape(address)}</b>"
                f"{note_line}"
                f"{loc_line}\n"
                f"💰 Jami: <b>{total_price:,} so'm</b>"
            )
            if chat_id > 0:
                try:
                    api.send_message(chat_id, summary, disable_web_page_preview=True)
                    if latitude is not None and longitude is not None:
                        api.send_location(chat_id, latitude, longitude)
                except Exception as exc:
                    logger.warning("Failed to notify user %s: %s", chat_id, exc)
            if admin_chat_id:
                try:
                    admin_id = int(admin_chat_id)
                    api.send_message(
                        admin_id,
                        f"🆕 <b>Mini App buyurtma #{order_id}</b>\n"
                        f"👤 Mijoz: <b>{html.escape(customer_name or str(chat_id))}</b>\n\n"
                        f"{pizza_line}{drink_line}{sauce_line}"
                        f"📍 Manzil: <b>{html.escape(address)}</b>"
                        f"{note_line}"
                        f"{loc_line}\n"
                        f"💰 Jami: <b>{total_price:,} so'm</b>",
                        disable_web_page_preview=True,
                    )
                    if latitude is not None and longitude is not None:
                        api.send_location(admin_id, latitude, longitude)
                except Exception as exc:
                    logger.warning("Failed to notify admin: %s", exc)

        self._send_json(
            200,
            {"ok": True, "order_id": order_id, "total_price": total_price},
        )
